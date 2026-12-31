from __future__ import annotations

from dataclasses import dataclass
import math

from qonic_player.domain.audio.rhythm import BeatTimeline


LOCAL_WINDOW_INTERVALS = 11
MINIMUM_USABLE_INTERVALS = 4
ROBUST_LOWER_PERCENTILE = 0.05
ROBUST_UPPER_PERCENTILE = 0.95
MINIMUM_STABLE_SPREAD_BPM = 0.60
RELATIVE_STABLE_SPREAD = 0.005


@dataclass(frozen=True, slots=True)
class RhythmTempoDiagnostic:
    """Read-only tempo summary derived exclusively from authoritative markers."""

    status: str = "unavailable"
    tempo_bpm: float = 0.0
    minimum_bpm: float = 0.0
    maximum_bpm: float = 0.0
    average_bpm: float = 0.0

    @classmethod
    def analyzing(cls) -> RhythmTempoDiagnostic:
        return cls(status="analyzing")


def derive_tempo_diagnostic(timeline: BeatTimeline | None) -> RhythmTempoDiagnostic:
    """Project marker tempo without rebuilding or moving the BeatTimeline.

    Local estimates use the elapsed time across eleven adjacent marker
    intervals. The
    displayed range uses the 5th–95th percentiles. A robust spread no larger
    than max(0.60 BPM, 0.5% of the median tempo) is presented as stable so
    ordinary detector frame quantization does not create a false range.
    """

    if timeline is None:
        return RhythmTempoDiagnostic()
    intervals = tuple(
        right - left
        for left, right in zip(
            timeline.beat_times_seconds,
            timeline.beat_times_seconds[1:],
        )
        if math.isfinite(right - left) and right > left
    )
    if len(intervals) < MINIMUM_USABLE_INTERVALS:
        return RhythmTempoDiagnostic()

    if len(intervals) < LOCAL_WINDOW_INTERVALS:
        interval_windows = (intervals,)
    else:
        interval_windows = tuple(
            intervals[start : start + LOCAL_WINDOW_INTERVALS]
            for start in range(len(intervals) - LOCAL_WINDOW_INTERVALS + 1)
        )
    local_tempos = tuple(
        60.0 * len(window) / elapsed
        for window in interval_windows
        if (elapsed := sum(window)) > 0.0
    )
    if not local_tempos:
        return RhythmTempoDiagnostic()

    ordered = tuple(sorted(local_tempos))
    total_elapsed = sum(intervals)
    center = 60.0 * len(intervals) / total_elapsed
    lower = _percentile(ordered, ROBUST_LOWER_PERCENTILE)
    upper = _percentile(ordered, ROBUST_UPPER_PERCENTILE)
    stable_limit = max(MINIMUM_STABLE_SPREAD_BPM, center * RELATIVE_STABLE_SPREAD)
    if upper - lower <= stable_limit:
        return RhythmTempoDiagnostic(
            status="stable",
            tempo_bpm=center,
            minimum_bpm=center,
            maximum_bpm=center,
            average_bpm=center,
        )
    return RhythmTempoDiagnostic(
        status="variable",
        tempo_bpm=center,
        minimum_bpm=lower,
        maximum_bpm=upper,
        average_bpm=center,
    )


def _percentile(ordered_values: tuple[float, ...], percentile: float) -> float:
    if len(ordered_values) == 1:
        return ordered_values[0]
    position = min(1.0, max(0.0, percentile)) * (len(ordered_values) - 1)
    lower_index = int(math.floor(position))
    upper_index = int(math.ceil(position))
    if lower_index == upper_index:
        return ordered_values[lower_index]
    fraction = position - lower_index
    return (
        ordered_values[lower_index] * (1.0 - fraction)
        + ordered_values[upper_index] * fraction
    )
