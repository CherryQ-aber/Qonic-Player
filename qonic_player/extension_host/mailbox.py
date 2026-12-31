"""One bounded, lazy serial lane per activation. All callbacks run outside the router lock."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from threading import Condition, Event, Thread, current_thread, local

from qonic_extension_api import ErrorCode, SDKError

MAX_PEERS = 16
QUEUE_LIMIT = 64
OUTSTANDING = 32
MAX_PENDING = 128
MAX_HOPS = 8


@dataclass(frozen=True, slots=True)
class Trace:
    owners: tuple[str, ...] = ()
    correlation: str = ""
    readonly: bool = False
    hops: int = 0
    command_from: str = ""
    cancelled: Event | None = None

    def forward(self, owner: str, target: str, correlation: str, readonly: bool, *,
                fact: bool = False, cancelled: Event | None = None) -> Trace:
        if self.readonly and not readonly:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        path = (*self.owners, owner)
        # A command can produce a fact for its own subscriber. This one-way
        # delivery keeps the route, so the subscriber cannot bounce it back.
        if (target in path and not (fact and self.command_from == target)) or self.hops >= MAX_HOPS:
            raise SDKError(ErrorCode.DEPENDENCY_CYCLE)
        return Trace(path, correlation, readonly, self.hops + 1, "" if fact or readonly else owner, cancelled)


_local = local()


def in_callback() -> bool:
    return getattr(_local, "active", False)


def trace() -> Trace:
    return getattr(_local, "trace", Trace())


@contextmanager
def dispatch(path: Trace):
    _local.trace = path
    try:
        yield
    finally:
        del _local.trace


@dataclass(slots=True)
class Counters:
    pending_peak: int = 0
    queue_peak: int = 0
    busy: int = 0
    failures: int = 0
    dropped: int = 0
    delivered: int = 0
    late: int = 0
    completed: int = 0


class Mailbox:
    """Normal capacity plus at most 32 reserved replies and 32 coalescing status slots."""

    def __init__(self, lock, stats: Counters, abort: Callable[[], None]):
        self._abort = abort
        self._condition = Condition(lock)
        self._stats = stats
        self._jobs: OrderedDict[tuple, Callable[[], None]] = OrderedDict()
        self._thread: Thread | None = None
        self._closed = False
        self._after: Callable[[], None] | None = None
        self._queued = 0
        self.replies = 0

    def post(self, key: tuple, work: Callable[[], None]) -> None:
        # Called under the shared lock. Work is an internal ticket, not a plugin method.
        if self._closed:
            raise SDKError(ErrorCode.STALE_GENERATION)
        if key not in self._jobs:
            if key[0] == "job":
                if self._queued >= QUEUE_LIMIT:
                    self._stats.busy += 1
                    raise SDKError(ErrorCode.QUEUE_FULL)
                self._queued += 1
            elif key[0] == "reply":
                self.replies += 1
        self._jobs[key] = work
        if self._thread is None:
            worker = Thread(target=self._run, name="QonicService", daemon=True)
            try:
                worker.start()
            except (RuntimeError, OSError):
                self.discard(key)
                raise SDKError(ErrorCode.CAPABILITY_UNAVAILABLE) from None
            self._thread = worker
        self._stats.queue_peak = max(self._stats.queue_peak, len(self._jobs))
        self._condition.notify()

    def discard(self, key: tuple) -> None:
        if self._jobs.pop(key, None) is not None:
            self._queued -= int(key[0] == "job")
            self.replies -= int(key[0] == "reply")

    def discard_matching(self, marker: str) -> None:
        for key in tuple(self._jobs):
            if marker in key[1:]:
                self.discard(key)

    def _run(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._jobs)
                if self._closed:
                    after, self._after = self._after, None
                    self._thread = None
                    break
                key = next(iter(self._jobs))
                job = self._jobs[key]
                self.discard(key)
            try:
                _local.active = True
                job()
            except BaseException as exc:
                with self._condition:
                    self._stats.failures += 1
                if not isinstance(exc, Exception):
                    self._abort()
            finally:
                _local.active = False
                del job
        if after:
            after()

    def stop(self) -> None:
        self._closed = True
        self._jobs.clear()
        self._abort = lambda: None
        self._queued = self.replies = 0
        self._condition.notify_all()

    def quiesce(self, after: Callable[[], None], timeout: float) -> bool:
        """Do not tear down plugin resources under an executing callback."""
        worker = self._thread
        if worker is not None and worker is not current_thread():
            worker.join(timeout)
        with self._condition:
            if self._thread is None:
                return True
            # A stuck handler cannot block other lanes or the GUI. Its owner
            # is quarantined and may not reactivate before a process restart.
            self._after = after
            return False
