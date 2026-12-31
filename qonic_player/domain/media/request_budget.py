"""Monotonic request deadlines and bounded, anonymous per-playback counters."""
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event, Lock
from time import monotonic

from .provider import ResolutionError

current_budget = ContextVar("provider_request_budget", default=None)
_STAGES = frozenset({
    "queue", "catalog", "identity", "delivery", "connect", "headers", "read",
    "first_range", "later_range", "verify", "renew", "review", "parse", "retry_wait", "cache_wait",
})
_OUTCOMES = frozenset(error.value for error in ResolutionError) | {"ok"}
# Only anonymous checks can cross the worker boundary, never a receipt or identifier.
SOURCE_CHECKS = frozenset({
    "source_identity", "source_binding", "source_recording", "source_quality", "source_level",
    "source_missing", "source_generation", "source_review", "source_direct", "source_proof",
    "source_file", "source_size",
})


class _Totals:
    def __init__(self):
        self.lock = Lock()
        self.elapsed = Counter()
        self.active = {}
        self.counts = Counter()
        self.labels = {}
        self.last_timeout = None


class RequestBudget:
    """One deadline, including retries. Only aggregate metrics survive handoff."""

    def __init__(self, deadline_ms, cancelled=None, *, _totals=None, _detached=False):
        self.deadline_ms = deadline_ms
        self.cancelled = Event() if cancelled is None else cancelled
        self._totals = _totals or _Totals()
        self._detached = _detached

    @property
    def detached(self):
        return self._detached

    def child(self, seconds, cancelled=None, *, detached=False):
        """Only an accepted cache may outlive the resolver's cancellation and deadline."""
        deadline = int((monotonic() + seconds) * 1000)
        if detached:
            if cancelled is None:
                raise ValueError("Independent operations require their own cancellation token")
        else:
            deadline = min(deadline, self.deadline_ms)
        return RequestBudget(deadline, self.cancelled if cancelled is None else cancelled,
                             _totals=self._totals, _detached=detached or self.detached)

    @contextmanager
    def activate(self):
        token = current_budget.set(self)
        try:
            yield self
        finally:
            current_budget.reset(token)

    def remaining(self):
        return max(0., self.deadline_ms / 1000 - monotonic())

    @property
    def expired(self):
        return self.remaining() == 0

    def is_set(self):
        return self.cancelled.is_set()

    def set(self):
        self.cancelled.set()

    def wait(self, timeout=None):
        remaining = self.remaining()
        return self.cancelled.wait(remaining if timeout is None else min(remaining, timeout))

    @property
    def stage_name(self):
        with self._totals.lock:
            return next(reversed(self._totals.active), "")

    def timeout_fields(self, stage):
        """Keep the enclosing operation as well as the innermost transport wait."""
        with self._totals.lock:
            return self._timeout_fields(stage)

    def _timeout_fields(self, stage):
        scope = next((key for key in reversed(self._totals.active)
                      if key not in ("connect", "headers", "read", "retry_wait")), stage)
        return {"timeout_stage": stage, "timeout_scope": scope}

    @contextmanager
    def stage(self, name):
        if name not in _STAGES:
            raise ValueError("Unknown request phase")
        # A phase can contain transport timings. Never count a nested copy twice.
        totals = self._totals
        with totals.lock:
            first = name not in totals.active
            if first:
                totals.active[name] = monotonic()
        try:
            yield
        finally:
            if first:
                with totals.lock:
                    totals.elapsed[name] += monotonic() - totals.active.pop(name)

    def request(self):
        with self._totals.lock:
            self._totals.counts["requests"] += 1

    def queued(self, seconds):
        with self._totals.lock:
            self._totals.elapsed["queue"] += max(0., seconds)

    def retry(self, delay_seconds):
        if self.is_set() or self.remaining() <= delay_seconds:
            return False
        with self.stage("retry_wait"):
            if self.wait(delay_seconds) or self.expired:
                return False
        with self._totals.lock:
            self._totals.counts["retries"] += 1
        return True

    def timeout(self, stage, *, since=None):
        if stage in _STAGES:
            with self._totals.lock:
                # Preserve the more specific transport phase if it already
                # diagnosed this failure before returning through the adapter.
                if since is not None and self._totals.last_timeout is not None and self._totals.last_timeout >= since:
                    return
                self._totals.last_timeout = monotonic()
                self._totals.labels.update(self._timeout_fields(stage))

    def review_gate(self, check):
        if check in SOURCE_CHECKS:
            with self._totals.lock:
                self._totals.labels["review_gate"] = check

    def renewal(self, outcome):
        if not isinstance(outcome, str) or outcome not in _OUTCOMES:
            outcome = ResolutionError.UNAVAILABLE.value
        with self._totals.lock:
            self._totals.counts["renewals"] += 1
            self._totals.labels["renewal_result"] = str(outcome)

    def snapshot(self):
        """Include the live interval if the owner timed out before the worker returned."""
        totals = self._totals
        with totals.lock:
            elapsed = totals.elapsed.copy()
            now = monotonic()
            for name, start in totals.active.items():
                elapsed[name] += now - start
            return {**totals.counts, **totals.labels,
                    **{name + "_ms": round(sec * 1000, 2) for name, sec in elapsed.items()}}
