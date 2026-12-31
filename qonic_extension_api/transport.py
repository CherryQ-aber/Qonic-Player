"""Immutable v1 transport observations. No recording, account or player objects."""
from __future__ import annotations

from dataclasses import dataclass


_ACTIONS = frozenset({
    "play", "adopt", "tick", "pause", "buffer", "seek", "device", "rate", "gap",
    "stop", "halt", "finish", "error",
})


@dataclass(frozen=True, slots=True)
class Transport:
    """A point in one source generation, together with evidence since the last point.

    A halt marks the end of motion only. Only a subsequent finish confirms a
    verified natural end. An explicit stop or error cannot confirm an end.
    """

    action: str
    monotonic_ms: int
    utc_ms: int
    utc_offset_minutes: int
    generation: int
    position_ms: int
    duration_ms: int
    rate_milli: int = 1000
    sequence: int = 0
    decoded: bool = False
    decoded_us: int = 0
    version: int = 1
    onset_delay_ms: int = 0

    def __post_init__(self):
        if type(self.action) is not str or self.action not in _ACTIONS:
            raise ValueError("Unknown transport action")
        if type(self.version) is not int or self.version != 1:
            raise ValueError("Unsupported transport version")
        if any(type(n) is not int or not 0 <= n < 2**63 for n in (
            self.monotonic_ms, self.generation, self.position_ms, self.duration_ms,
            self.rate_milli, self.sequence, self.decoded_us, self.onset_delay_ms,
        )):
            raise ValueError("Invalid transport number")
        if not self.generation or not 1 <= self.rate_milli <= 32_000:
            raise ValueError("Invalid transport generation or rate")
        if type(self.decoded) is not bool or (self.decoded_us and not self.decoded):
            raise ValueError("Invalid decoder evidence")
        if type(self.utc_offset_minutes) is not int or not -840 <= self.utc_offset_minutes <= 840:
            raise ValueError("Invalid local offset")
        if type(self.utc_ms) is not int or not all(
                -62_135_596_800_000 <= t <= 253_402_300_799_999
                for t in (self.utc_ms, self.utc_ms + self.utc_offset_minutes * 60_000)):
            raise ValueError("Invalid timestamp")
