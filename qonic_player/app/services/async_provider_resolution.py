"""Opt-in owner-thread scheduling for one resolver. No player or platform dependencies."""

from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future
from threading import BoundedSemaphore, Thread
import time

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from qonic_player.app.services.provider_resolution import (
    ResolutionGate, ResolutionTask, StreamResolver,
)
from qonic_player.domain.media.provider import ProviderRef, ResolutionError, ResolveReply, StreamLease


def _now_ms() -> int:
    return time.monotonic_ns() // 1_000_000


def _run(task: ResolutionTask, future: Future[ResolveReply], slots: BoundedSemaphore) -> None:
    # No QObject references or callbacks from a detached worker, even after close.
    try:
        reply = task.run()
    finally:
        slots.release()
    if not task.cancelled.is_set():
        future.set_result(reply)


class AsyncResolution(QObject):
    """Call on the Qt owner thread. Only synchronous owner-side receivers may hand off a lease."""

    finished = Signal(object, object)  # task, lease or ResolutionError
    revoked = Signal(object, object)  # exact lease, reason

    def __init__(
        self, gate: ResolutionGate, context: Callable[[], tuple[int | None, int]],
        parent: QObject | None = None, *, staged: bool = False,
    ) -> None:
        super().__init__(parent)
        self._gate = gate
        self._context = context
        self._pending: tuple[ResolutionTask, Future[ResolveReply] | None] | None = None
        self._staged = staged
        self._candidate = None
        self._active: StreamLease | None = None
        # Keep the immutable token bound to resources and analysis. Only the
        # owner may extend the deadline of a successfully reviewed live token.
        self._active_until = 0
        # One replacement may progress even if its predecessor ignores cancellation.
        # A staged player may retain only its latest intent while both workers unwind.
        self._slots = BoundedSemaphore(2)
        self._closed = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._poll)

    def bind(self, resolver: StreamResolver | None) -> None:
        if self._closed:
            return
        self._candidate = None
        self._gate.bind(resolver)
        previous = self._active
        self.cancel()
        if previous is not None:
            self.revoke(previous)

    def begin(self, target: ProviderRef, timeout_ms: int) -> ResolutionTask | ResolutionError:
        if self._closed:
            return ResolutionError.UNAVAILABLE
        if type(timeout_ms) is not int or timeout_ms <= 0:
            return ResolutionError.TIMEOUT
        self.cancel()
        # A synchronous cancellation listener may already have closed or replaced us.
        if self._closed or self._pending is not None:
            return ResolutionError.STALE
        deadline = _now_ms() + timeout_ms
        try:
            generation, intent = self._context()
        except Exception:
            return ResolutionError.DENIED
        task = self._gate.begin(target, generation, intent, deadline)
        if isinstance(task, ResolutionError):
            return task
        if _now_ms() >= deadline:
            self._gate.cancel(task)
            return ResolutionError.TIMEOUT
        future = self._dispatch(task)
        if future is None and not self._staged:
            self._gate.cancel(task)
            return ResolutionError.UNAVAILABLE
        self._pending = (task, future)
        self._schedule()
        return task

    def _dispatch(self, task):
        if not self._slots.acquire(blocking=False):
            return None
        future: Future[ResolveReply] = Future()
        worker = Thread(target=_run, args=(task, future, self._slots),
                        name="qonic-resolver", daemon=True)
        try:
            worker.start()
        except RuntimeError:
            self._slots.release()
            future.set_result(ResolveReply(task.request, ResolutionError.UNAVAILABLE))
        return future

    def cancel(self, task: ResolutionTask | None = None) -> None:
        if self._pending and (task is None or task is self._pending[0]):
            self._reject(self._pending[0], ResolutionError.CANCELLED)

    def _reject(self, task: ResolutionTask, reason: ResolutionError) -> None:
        self._pending = None
        self._gate.cancel(task)
        self._schedule()
        self.finished.emit(task, reason)

    def revoke(self, lease: StreamLease, reason: ResolutionError = ResolutionError.DENIED) -> None:
        if self._active is not None and self._active is lease:
            self._active = None
            self._active_until = 0
            self._schedule()
            self.revoked.emit(lease, reason)

    def offered(self, lease: StreamLease) -> bool:
        return self._candidate is lease and not self._closed and _now_ms() < lease.expires_ms

    def accept(self, lease: StreamLease) -> bool:
        """Owner-thread acknowledgement, inside finished, after the backend confirmed load."""
        if not self.offered(lease):
            return False
        self._candidate = None
        previous, self._active = self._active, lease
        self._active_until = lease.expires_ms
        self._schedule()
        if previous is not None:
            self.revoked.emit(previous, ResolutionError.CANCELLED)
        return self.is_current(lease)

    def renew(self, lease: StreamLease, lifetime_ms: int) -> bool:
        """Extend only the exact staged lease. Late reviews cannot revive it."""
        now = _now_ms()
        if (not self._staged or self._closed or self._active is not lease
                or now >= self._active_until or type(lifetime_ms) is not int
                or now + lifetime_ms <= self._active_until):
            return False
        self._active_until = now + lifetime_ms
        self._schedule()
        return True

    def is_current(self, lease: StreamLease) -> bool:
        return (self._active is not None and self._active is lease
                and _now_ms() < self._active_until and not self._closed)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        self._gate.bind(None)
        self.cancel()
        if self._active is not None:
            self.revoke(self._active)

    def _schedule(self) -> None:
        self._timer.stop()
        if self._closed:
            return
        now = _now_ms()
        delay = None
        if self._pending:
            delay = min(10, self._pending[0].request.deadline_ms - now)
        if self._active is not None:
            delay = min(self._active_until - now, delay if delay is not None else 60_000)
        if delay is not None:
            self._timer.start(max(1, delay))

    def _poll(self) -> None:
        if self._closed:
            return
        if self._active is not None and _now_ms() >= self._active_until:
            self.revoke(self._active, ResolutionError.EXPIRED)
        if not self._pending:
            self._schedule()
            return
        task, future = self._pending
        request = task.request
        if _now_ms() >= request.deadline_ms:
            self._reject(task, ResolutionError.TIMEOUT)
            return
        try:
            generation, intent = self._context()
        except Exception:
            self._reject(task, ResolutionError.DENIED)
            return
        if (generation, intent) != (request.source_generation, request.intent_generation):
            self._reject(task, ResolutionError.STALE)
            return
        if task.cancelled.is_set():
            self.cancel(task)
            return
        if future is None:
            self._pending = (task, self._dispatch(task))
            self._schedule()
            return
        if not future.done():
            self._schedule()
            return
        result = self._gate.take(task, future.result(), generation, intent, _now_ms())
        if not self._pending or self._pending[0] is not task:
            return
        self._pending = None
        previous = None
        if isinstance(result, StreamLease):
            # Validators can take time. Never deliver an already expired result.
            now = _now_ms()
            if now >= request.deadline_ms:
                result = ResolutionError.TIMEOUT
            elif now >= result.expires_ms:
                result = ResolutionError.EXPIRED
            else:
                # Use a fresh identity even if the adapter returns a cached object.
                result = StreamLease(result.source, result.expires_ms, result.url)
                if self._staged:
                    # No acknowledgement means the previously confirmed lease retains ownership.
                    self._candidate = result
                    try:
                        self.finished.emit(task, result)
                    finally:
                        self._candidate = None
                        self._schedule()
                    return
                previous, self._active = self._active, result
                self._active_until = result.expires_ms
        if result is ResolutionError.TIMEOUT:
            task.cancelled.set()
        self._schedule()
        self.finished.emit(task, result)
        if previous is not None:
            self.revoked.emit(previous, ResolutionError.CANCELLED)
