"""One optional resolver binding. Only the host may accept a result for playback."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from threading import Event
from time import monotonic
from typing import Protocol

from qonic_player.domain.media.provider import (
    Capability, ProviderRef, ResolutionError, ResolveReply, ResolveRequest, StreamLease,
)
from qonic_player.domain.media.request_budget import RequestBudget


class StreamResolver(Protocol):
    """Worker-side port. An adapter has no access to playback, queues or the library."""

    provider_id: str
    capabilities: frozenset[Capability]

    def resolve(self, request: ResolveRequest, cancelled: Event) -> ResolveReply: ...


# This playback path always attaches the decoded audio observer.
_REQUIRED = frozenset({Capability.STREAM, Capability.LIVE_PCM})


@dataclass(frozen=True, slots=True, eq=False)
class ResolutionTask:
    request: ResolveRequest
    _resolver: StreamResolver = field(repr=False)
    cancelled: Event = field(default_factory=Event, repr=False)
    submitted: float = field(default_factory=monotonic, repr=False)
    budget: RequestBudget = field(init=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self, "budget", RequestBudget(self.request.deadline_ms, self.cancelled))

    def run(self) -> ResolveReply:
        """Submit off the playback thread. Do not propagate raw adapter errors."""
        if self.cancelled.is_set():
            return ResolveReply(self.request, ResolutionError.CANCELLED)
        try:
            self.budget.queued(monotonic() - self.submitted)
            with self.budget.activate():
                return self._resolver.resolve(self.request, self.cancelled)
        except TimeoutError:
            error = ResolutionError.TIMEOUT
        except OSError:
            error = ResolutionError.NETWORK
        except Exception:
            error = ResolutionError.UNAVAILABLE
        return ResolveReply(self.request, error)


class ResolutionGate:
    """Owner-thread, fail-closed. No registry, discovery or implicit fallback."""

    def __init__(
        self, provider_id: str, allowed: frozenset[Capability],
        accepts_target: Callable[[ProviderRef], bool],
        accepts_lease: Callable[[StreamLease], bool],
    ) -> None:
        self._provider_id = provider_id
        self._allowed = frozenset(allowed)
        self._accepts_target = accepts_target
        self._accepts_lease = accepts_lease
        self._resolver: StreamResolver | None = None
        self._pending: ResolutionTask | None = None
        self._serial = 0

    def bind(self, resolver: StreamResolver | None) -> None:
        self.cancel()
        self._resolver = resolver

    def cancel(self, task: ResolutionTask | None = None) -> None:
        if self._pending is not None and (task is None or self._pending is task):
            self._pending.cancelled.set()
            self._pending = None

    def _admitted(self, target: ProviderRef) -> bool:
        adapter = self._resolver
        if (adapter is None or not isinstance(target, ProviderRef)
                or target.provider_id != self._provider_id or not _REQUIRED <= self._allowed):
            return False
        # An exception or an ambiguous policy result is never an affirmative grant.
        try:
            if adapter.provider_id != self._provider_id or not _REQUIRED <= adapter.capabilities:
                return False
            return self._accepts_target(target) is True
        except Exception:
            return False

    def begin(
        self, target: ProviderRef, generation: int | None, intent: int, deadline_ms: int,
    ) -> ResolutionTask | ResolutionError:
        self.cancel()
        if self._resolver is None:
            return ResolutionError.UNAVAILABLE
        if not self._admitted(target):
            return ResolutionError.DENIED
        self._serial += 1
        request = ResolveRequest(self._serial, target, generation, intent, deadline_ms)
        self._pending = ResolutionTask(request, self._resolver)
        return self._pending

    def take(
        self, task: ResolutionTask, reply: ResolveReply, generation: int | None,
        intent: int, now_ms: int,
    ) -> StreamLease | ResolutionError:
        """Consume once, immediately before source handoff, on the owner thread."""
        if task is not self._pending:
            return ResolutionError.STALE
        self._pending = None
        request = task.request
        if (task.cancelled.is_set() or not isinstance(reply, ResolveReply)
                or reply.request != request
                or (generation, intent) != (request.source_generation, request.intent_generation)):
            return ResolutionError.STALE
        if now_ms >= request.deadline_ms:
            return ResolutionError.TIMEOUT
        if not self._admitted(request.target):
            return ResolutionError.DENIED
        lease = reply.result
        if isinstance(lease, ResolutionError):
            return lease
        if (not isinstance(lease, StreamLease) or not isinstance(lease.url, str)
                or not isinstance(lease.source, ProviderRef)):
            return ResolutionError.INVALID_MEDIA
        if lease.source != request.target:
            return ResolutionError.VERSION_MISMATCH
        if now_ms >= lease.expires_ms:
            return ResolutionError.EXPIRED
        try:
            if not lease.url or self._accepts_lease(lease) is not True:
                return ResolutionError.DENIED
        except Exception:
            return ResolutionError.DENIED
        return lease
