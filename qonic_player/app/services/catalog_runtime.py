"""Explicit, session-only catalog bindings and latest-request-wins dispatch."""

from __future__ import annotations

from concurrent.futures import Future
from dataclasses import dataclass, field
from threading import BoundedSemaphore, Event, Thread
import time
from typing import Callable, Protocol

from PySide6.QtCore import QObject, QTimer, Signal

from qonic_player.domain.media.catalog import (
    CatalogIssue, CatalogItem, CatalogPage, CatalogQuery, Kind, MediaCheck,
)
from qonic_player.domain.media.provider import Capability, ResolutionError


@dataclass(frozen=True, slots=True)
class CatalogPolicy:
    provider_id: str
    name: str
    kinds: frozenset[Kind]
    capabilities: frozenset[Capability]
    media_check: bool = False
    notices: tuple[tuple[str, str], ...] = ()
    modes: frozenset[str] = frozenset()
    search: bool = True


class CatalogProvider(Protocol):
    provider_id: str
    capabilities: frozenset[Capability]

    def browse(self, query: CatalogQuery, cancelled: Event) -> CatalogPage | CatalogIssue | ResolutionError: ...
    def check(self, item: CatalogItem, cancelled: Event) -> MediaCheck | ResolutionError: ...


@dataclass(slots=True, eq=False)
class _Request:
    serial: int
    source: str
    target: CatalogQuery | CatalogItem
    deadline: float
    cancel: Event = field(default_factory=Event)
    result: Future = field(default_factory=Future)
    started: bool = False
    scoped_check: Callable[[CatalogItem, Event], MediaCheck | ResolutionError] | None = None
    scoped_browse: Callable[[CatalogQuery, Event], CatalogPage | ResolutionError] | None = None


def _execute(job: _Request, adapter: CatalogProvider, slots: BoundedSemaphore) -> None:
    # Only immutable inputs and a cancellation token cross into the adapter.
    try:
        if job.cancel.is_set() or time.monotonic() >= job.deadline:
            return
        try:
            if isinstance(job.target, CatalogQuery):
                method = job.scoped_browse if job.target.mode == "recommend" else adapter.browse
            else:
                method = job.scoped_check if job.target.recording.scope else adapter.check
            value = method(job.target, job.cancel) if method else ResolutionError.AUTH_REQUIRED
        except TimeoutError:
            value = ResolutionError.TIMEOUT
        except OSError:
            value = ResolutionError.NETWORK
        except Exception:
            value = ResolutionError.UNAVAILABLE
        if not job.cancel.is_set():
            job.result.set_result(value)
    finally:
        slots.release()


class CatalogRuntime(QObject):
    """One visible catalog request. Registration and policy belong to the host."""

    finished = Signal(object, object)  # original target, validated page/check or error
    bindingChanged = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._sources: dict[str, tuple[CatalogPolicy, CatalogProvider]] = {}
        self._enabled: set[str] = set()
        self._serial = 0
        self._pending: _Request | None = None
        self._closed = False
        self._slots = BoundedSemaphore(2)
        self._timer = QTimer(self, interval=15)
        self._timer.timeout.connect(self._poll)

    def register(self, policy: CatalogPolicy, adapter: CatalogProvider) -> None:
        if self._closed or policy.provider_id != adapter.provider_id:
            raise ValueError("Unexpected provider")
        self.disable(policy.provider_id)
        self._sources[policy.provider_id] = (policy, adapter)
        self.bindingChanged.emit(policy.provider_id)

    def registered(self, source: str) -> bool:
        return source in self._sources

    def policy(self, source: str) -> CatalogPolicy:
        return self._sources[source][0]

    def capabilities(self, source: str) -> frozenset[Capability]:
        try:
            policy, adapter = self._sources[source]
            if adapter.provider_id == source and getattr(adapter, "available", True):
                return policy.capabilities.intersection(adapter.capabilities)
        except Exception:
            pass
        return frozenset()

    def enable(self, source: str) -> bool:
        if self._closed or Capability.CATALOG not in self.capabilities(source):
            return False
        self._enabled.add(source)
        return True

    def enabled(self, source: str) -> bool:
        return source in self._enabled

    def disable(self, source: str) -> None:
        if self._pending and self._pending.source == source:
            self.cancel()
        if source in self._enabled:
            self._enabled.discard(source)
            self.bindingChanged.emit(source)

    def cancel(self) -> None:
        self._timer.stop()
        if self._pending:
            self._pending.cancel.set()
            self._pending = None

    def close(self) -> None:
        self._closed = True
        self.cancel()
        for source in tuple(self._enabled):
            self.disable(source)
        self._sources.clear()

    def _allowed(self, source, target):
        caps = self.capabilities(source)
        if not self.enabled(source) or Capability.CATALOG not in caps:
            return False
        policy = self.policy(source)
        if isinstance(target, CatalogItem):
            return (policy.media_check and target.checkable and target.recording is not None
                    and target.key.provider == source and Kind.TRACK in policy.kinds)
        if not isinstance(target, CatalogQuery) or not isinstance(target.kind, Kind):
            return False
        parent = target.parent
        if target.text and not policy.search:
            return False
        if target.mode and target.mode not in policy.modes:
            return False
        if target.mode == "mixed" and (parent or target.kind != Kind.TRACK or target.offset):
            return False
        if (target.kind not in policy.kinds or not 0 <= target.offset <= 10000
                or len(target.text) > 96 or (parent and (
                    parent.key.provider != source or parent.key.kind not in policy.kinds))):
            return False
        return (target.mode != "mixed" and target.kind != Kind.PLAYLIST and not (parent and parent.key.kind == Kind.PLAYLIST)
                or Capability.PLAYLIST_READ in caps)

    def request(self, source: str, target: CatalogQuery | CatalogItem, *, timeout=15.0, scoped_check=None,
                scoped_browse=None) -> None:
        self.cancel()
        try:
            allowed = self._allowed(source, target)
        except Exception:
            allowed = False
        if not allowed:
            self.finished.emit(target, ResolutionError.DENIED)
            return
        self._serial += 1
        self._pending = _Request(self._serial, source, target, time.monotonic() + timeout,
                                 scoped_check=scoped_check, scoped_browse=scoped_browse)
        self._timer.start()
        self._poll()

    def _poll(self) -> None:
        job = self._pending
        if job is None:
            return
        if time.monotonic() >= job.deadline:
            result = ResolutionError.TIMEOUT
        elif not job.started:
            # A burst can occupy both workers. Keep only the newest request waiting.
            if not self._slots.acquire(blocking=False):
                return
            job.started = True
            try:
                Thread(target=_execute, daemon=True, name="qonic-catalog",
                       args=(job, self._sources[job.source][1], self._slots)).start()
                return
            except RuntimeError:
                self._slots.release()
                result = ResolutionError.UNAVAILABLE
        elif not job.result.done():
            return
        else:
            try:
                result = self._validated(job, job.result.result())
            except Exception:
                result = ResolutionError.DENIED
        if self._pending is job and job.serial == self._serial:
            if time.monotonic() >= job.deadline:
                result = ResolutionError.TIMEOUT
            self.cancel()
            self.finished.emit(job.target, result)

    def _validated(self, job, result):
        if not self._allowed(job.source, job.target):
            return ResolutionError.DENIED
        if isinstance(result, ResolutionError):
            return result
        if isinstance(job.target, CatalogItem):
            if not isinstance(result, MediaCheck) or result.recording != job.target.recording:
                return ResolutionError.VERSION_MISMATCH
            if not result.media_type.startswith("audio/") or result.bytes_verified <= 0:
                return ResolutionError.INVALID_MEDIA
            return result
        allowed_kinds = self.policy(job.source).kinds if job.target.mode == "mixed" else {job.target.kind}
        issue = result.issue if isinstance(result, CatalogPage) else result
        if issue is not None:
            if (not isinstance(issue, CatalogIssue) or issue.kind not in allowed_kinds
                    or any(step.kind not in allowed_kinds for step in issue.earlier)
                    or job.target.parent or job.target.mode not in ("", "mixed")):
                return ResolutionError.INVALID_MEDIA
            if isinstance(result, CatalogIssue):
                return result
        if (not isinstance(result, CatalogPage) or not isinstance(result.items, tuple)
                or len(result.items) > (500 if result.complete and job.target.mode != "mixed" else job.target.page_size)
                or (result.total is not None and (type(result.total) is not int or result.total < 0))):
            return ResolutionError.INVALID_MEDIA
        if any(not isinstance(item, CatalogItem) or item.key.provider != job.source
               or item.key.kind not in allowed_kinds for item in result.items):
            return ResolutionError.DENIED
        return result
