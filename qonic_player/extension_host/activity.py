"""One revocable, ordered stream per consenting activation. No GUI work on this lane."""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from threading import Condition, Thread, current_thread
from time import monotonic
from typing import Callable
from uuid import uuid4

from qonic_extension_api.activity import Activity, Holdings

_MEMBERSHIP_CHANGES = frozenset(("favorite.changed", "library.changed", "playlists.changed",
                                "playlist.created", "playlist.deleted"))


@dataclass(frozen=True, slots=True)
class ActivityPort:
    scope: str
    wake: Callable[[], None]
    inventory: Callable[..., Holdings]
    # Survives extension reload within this host, never across player profiles.
    suspended: set[tuple[str, str]] = field(default_factory=set, compare=False, repr=False)


class SourceBinding:
    """One per activation. Only the ordered delivery lane touches this marker."""

    def __init__(self):
        self._controller = None
        self._source = self._stamp = self._token = ""

    def resolve(self, controller, source, stamp):
        # Keep the last known stamp across a temporary loss of proof. Never
        # join two different physical files just because a queue row survived.
        # Different expired weak references both dereference to None. They
        # cannot establish continuity across two retired player instances.
        current = controller()
        same_controller = self._controller is controller or (
            self._controller is not None and current is not None and self._controller() is current)
        if (not same_controller or self._source != source or self._stamp and stamp and self._stamp != stamp):
            self._controller, self._source = controller, source
            self._stamp = ""
            self._token = uuid4().hex
        if stamp:
            self._stamp = stamp
        return self._token


class Delivery:
    """A single bounded FIFO; the in-flight batch remains owned until acknowledged.

    A deferred conversion may use a local file identity or a read-only library
    snapshot. Only the resulting API values can reach the subscriber.
    """

    def __init__(self, port, consume, refresh, metadata, *, capacity=512, retry_seconds=15.0,
                 identity_scope="", binding=None):
        self.identity_scope, self.binding = identity_scope, binding
        self.port, self._consume, self._refresh = port, consume, refresh
        self.capacity, self.retry_seconds = capacity, retry_seconds
        self._gate = Condition()
        self._queue = deque()
        self._accepting = True
        self._closing = self._dirty = False
        self._stalled = False
        self._through = 0
        self._revision = 0
        self.metadata = metadata
        self.problem = ""
        self.pending = self.peak = self.retries = self.accepted = self.committed = self.rejected = 0
        self.max_delay = 0.
        self._worker = Thread(target=self._run, name="QonicActivity", daemon=True)
        self._worker.start()

    @property
    def live(self):
        return self._accepting

    def _notify(self):
        with self._gate:
            if self._closing or self._dirty:
                return
            self._dirty = True
        try:
            self.port.wake()
        except RuntimeError:
            pass  # A queued projection cannot outlive the GUI.

    def invalidate(self):
        self._notify()

    def project(self):
        """Called only by the serialized command worker, never the delivery worker."""
        with self._gate:
            if not self._dirty or self._closing:
                return
            self._dirty = False
        problem = self.problem
        self._refresh(problem)
        return problem

    def holdings_revision(self):
        with self._gate:
            return self._revision

    def submit(self, item, *, continuous=False, kind=None, expected=None):
        if type(item) is not Activity and not callable(item):
            raise TypeError("Expected an activity or a host conversion")
        with self._gate:
            if expected is not None and expected != self._revision:
                return False
            if not self._accepting:
                self.rejected += 1
                return False
            if self.pending < self.capacity:
                if (item.kind if type(item) is Activity else kind) in _MEMBERSHIP_CHANGES:
                    self._revision += 1
                self._queue.append((monotonic(), item, continuous))
                self.accepted += 1
                self.pending += 1
                self.peak = max(self.peak, self.pending)
                self._gate.notify()
                return True
            self.rejected += 1
            self.problem = "记录队列已满，已暂停接收。请检查本地存储后恢复记录。"
            self._accepting = False
        self._notify()
        return False

    def _failed(self):
        with self._gate:
            self._accepting = False
            self._stalled = True
            # No further retries on a stalled grant. Keep the unconfirmed
            # count and explicit error, release any outstanding WAL readers.
            self._queue.clear()
            self._gate.notify_all()
            self.problem = "本地记录未能保存，已暂停接收。请检查磁盘和档案后重试。"
        self._notify()

    def drain(self, timeout=3.0):
        """Control worker only. Order an archive operation after accepted inputs."""
        with self._gate:
            target = self._through = self.accepted
            self._gate.notify_all()
            self._gate.wait_for(lambda: self.committed >= target or self._stalled, timeout)
            if self.committed < target:
                raise TimeoutError("Earlier observations have not been committed")

    def _run(self):
        while True:
            with self._gate:
                self._gate.wait_for(lambda: self._queue or not self._accepting)
                if not self._queue:
                    return
                # Only consecutive progress observations wait for a checkpoint.
                # Pause, natural end, user actions and revocation force a flush.
                self._gate.wait_for(lambda: not self._accepting or self.committed < self._through
                                    or len(self._queue) >= 16
                                    or not all(x[2] for x in self._queue),
                                    timeout=max(0., self._queue[0][0] + 4.0 - monotonic()))
                items = [self._queue.popleft() for _ in range(min(32, len(self._queue)))]
            batch = None
            deadline = monotonic() + self.retry_seconds
            delay = .025
            while True:
                try:
                    if batch is None:
                        values = tuple(v() if callable(v) else v for _, v, _ in items)
                        if not all(type(v) is Activity for v in values):
                            raise ValueError("Invalid activity conversion")
                        batch = values
                    changed = self._consume(batch)
                    if type(changed) is not bool:
                        raise ValueError("Missing batch acknowledgement")
                except Exception:
                    with self._gate:
                        if monotonic() >= deadline or self._closing and delay >= .2:
                            self._failed()
                            return
                        self.retries += 1
                        self._gate.wait_for(lambda: self._closing, timeout=delay)
                        delay = min(.5, delay * 2)
                except BaseException:
                    self._failed()
                    return
                else:
                    with self._gate:
                        self.pending -= len(items)
                        self.committed += len(items)
                        self.max_delay = max(self.max_delay, monotonic() - items[0][0])
                        self._gate.notify_all()
                    if changed:
                        self._notify()
                    # Drop references to short-lived player metadata before idling.
                    del items, batch, values
                    break

    def stop_intake(self):
        """Seal the stream immediately. Already accepted batches still belong to this grant."""
        with self._gate:
            self._accepting = False
            self._gate.notify_all()

    def close(self):
        with self._gate:
            self._accepting = False
            self._closing = True
            self._gate.notify_all()
        if self._worker is not current_thread():
            self._worker.join(2.5)
        if self._worker.is_alive() or self.pending:
            raise TimeoutError("Unconfirmed activities at shutdown")
