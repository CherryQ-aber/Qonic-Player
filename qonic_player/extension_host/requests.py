"""Finite asynchronous requests. The router lock protects admission and terminal transitions."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from threading import Condition, Event, Thread
from time import monotonic
from typing import TYPE_CHECKING
from weakref import ref

from qonic_extension_api import Completion, ErrorCode, Operation, Outcome, Request, SDKError

from .contracts import validate
from .mailbox import MAX_PENDING, OUTSTANDING, Trace, dispatch, trace

if TYPE_CHECKING:
    from .interop import Binding, Endpoint, Registry


class Receipt:
    """No future.wait, callback list, provider object or strong reference to a retired host."""

    def __init__(self, ledger: Ledger, key: str):
        self._ledger = ref(ledger)
        self._key = key
        self._result: Outcome | None = None

    @property
    def request_id(self) -> str:
        return self._key

    @property
    def result(self) -> Outcome | None:
        return self._result

    def cancel(self) -> bool:
        ledger = self._ledger()
        return bool(ledger and ledger.cancel(self._key))


@dataclass(slots=True)
class Pending:
    caller: Endpoint
    binding: Binding
    operation: Operation
    request: Request
    callback: Completion | None
    receipt: Receipt
    deadline: float
    signal: Event
    path: Trace
    resume: Trace
    started: bool = False


class Ledger:
    def __init__(self, registry: Registry, clock: Callable[[], float] = monotonic):
        self._registry = registry
        self._clock = clock
        self._changed = Condition(registry.lock)
        self._timer: Thread | None = None
        self._pending: dict[str, Pending] = {}

    def submit(self, caller: Endpoint, binding: Binding, operation: Operation, request: Request,
               callback: Completion | None) -> Receipt:
        # Admission, queue reservation and the deadline share one linearization point.
        stats = self._registry.stats
        own = [p for p in self._pending.values() if p.caller is caller]
        if len(self._pending) >= MAX_PENDING or len(own) + caller._lane.replies >= OUTSTANDING:
            stats.busy += 1
            raise SDKError(ErrorCode.QUEUE_FULL)
        if request.idempotency_key and any(
                p.binding is binding and p.request.operation == request.operation
                and p.request.idempotency_key == request.idempotency_key for p in own):
            raise SDKError(ErrorCode.INVALID_ARGUMENT)
        signal, previous = Event(), trace()
        path = previous.forward(caller._id, binding.owner._id, request.correlation_id,
                                request.mode == "query", cancelled=signal)
        key = request.request_id
        receipt = Receipt(self, key)
        item = Pending(caller, binding, operation, request, callback, receipt,
                       self._clock() + request.timeout_ms / 1000, signal, path,
                       replace(previous, correlation=path.correlation, hops=path.hops))
        binding.owner._lane.post(("job", key), lambda: self._execute(key))
        if self._timer is None:
            worker = Thread(target=self._deadlines, name="QonicServiceDeadline", daemon=True)
            try:
                worker.start()
            except (OSError, RuntimeError):
                binding.owner._lane.discard(("job", key))
                raise SDKError(ErrorCode.CAPABILITY_UNAVAILABLE) from None
            self._timer = worker
        self._pending[key] = item
        stats.pending_peak = max(stats.pending_peak, len(self._pending))
        self._changed.notify()
        return receipt

    def _execute(self, key: str) -> None:
        with self._changed:
            item = self._pending.get(key)
            if not item or self._expire(item):
                return
            if not self._valid(item):
                self._finish(item, ErrorCode.STALE_GENERATION)
                return
            handler = item.binding.handlers[item.operation.name]
            item.started = True
        error, output, fatal = None, None, False
        try:
            with dispatch(item.path):
                value = handler(item.request, item.signal.is_set)
                error = ErrorCode.INVALID_PAYLOAD
                output = validate(item.operation.outputs, value)
                error = None
        except BaseException as exc:
            fatal = not isinstance(exc, Exception)
            error = error or ErrorCode.PROVIDER_FAILED
        with self._changed:
            if error:
                self._registry.stats.failures += 1
            if key not in self._pending:
                self._registry.stats.late += 1
            elif not self._expire(item):
                if not self._valid(item):
                    self._finish(item, ErrorCode.STALE_GENERATION)
                else:
                    self._finish(item, error, output)
        if fatal:
            self._registry.fail(item.binding.owner)

    def _valid(self, item: Pending) -> bool:
        return (item.caller._ready and item.binding.owner._ready
                and self._registry.bindings.get(item.request.service_id) is item.binding)

    def _finish(self, item: Pending, error: ErrorCode | None, output: dict | None = None) -> None:
        key = item.request.request_id
        del self._pending[key]
        self._changed.notify()
        if not item.started:
            item.binding.owner._lane.discard(("job", key))
        cause = None
        if error:
            item.signal.set()
            if item.started and item.request.mode == "command":
                error, cause = ErrorCode.RESULT_UNKNOWN, error
        result = Outcome(key, item.request.correlation_id, output, error, cause)
        item.receipt._result = result
        self._registry.stats.completed += 1
        if item.callback is not None and item.caller._ready:
            caller, callback = item.caller, item.callback
            # A reply cannot resurrect a registration, and the queued closure
            # must not retain an implementation, handler map or provider instance.
            sid, token = item.request.service_id, item.binding.token
            path = item.resume

            def complete():
                with self._changed:
                    current = self._registry.bindings.get(sid)
                    if (not caller._ready or path.cancelled is not None and path.cancelled.is_set()
                            or not error and (not current or current.token != token)):
                        return
                with dispatch(path):
                    callback(result)

            try:
                caller._lane.post(("reply", key), complete)
            except SDKError:
                # The handle remains terminal even if the OS cannot start a callback lane.
                self._registry.stats.dropped += 1

    def _expire(self, item: Pending) -> bool:
        if self._clock() < item.deadline:
            return False
        self._finish(item, ErrorCode.REQUEST_TIMEOUT)
        return True

    def expire(self) -> None:
        """Also used with a controlled monotonic clock in the pressure tests."""
        with self._changed:
            for item in tuple(self._pending.values()):
                self._expire(item)

    def stop_idle_timer(self) -> None:
        self._changed.notify_all()

    def _deadlines(self) -> None:
        with self._changed:
            while True:
                self.expire()
                if self._pending:
                    until = min(p.deadline for p in self._pending.values())
                    self._changed.wait(max(0, until - self._clock()))
                else:
                    # Absorb bursts without creating a thread per sequential request.
                    if self._registry._peers:
                        self._changed.wait(.25)
                    if not self._pending:
                        self._timer = None
                        return

    def cancel(self, key: str) -> bool:
        path = trace()
        if path.readonly:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        if path.cancelled is not None and path.cancelled.is_set():
            raise SDKError(ErrorCode.STALE_GENERATION)
        with self._changed:
            item = self._pending.get(key)
            if not item or self._expire(item):
                return False
            self._finish(item, ErrorCode.REQUEST_CANCELLED)
            return True

    def withdraw(self, *, peer: Endpoint | None = None, binding: Binding | None = None) -> None:
        for item in tuple(self._pending.values()):
            if item.caller is peer or item.binding is binding:
                self._finish(item, ErrorCode.STALE_GENERATION)
