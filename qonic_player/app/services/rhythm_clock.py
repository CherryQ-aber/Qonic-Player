from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass
import math
from statistics import median

from qonic_player.domain.audio.rhythm import BeatTimeline


@dataclass(frozen=True, slots=True)
class RhythmClockProjection:
    beat_index: int = -1
    phase: float = 0.0
    time_to_next_beat_seconds: float = 0.0
    local_beat_interval_seconds: float = 0.0
    local_tempo_bpm: float = 0.0
    stable_beat_interval_seconds: float = 0.0
    stable_tempo_bpm: float = 0.0


class RhythmClock:
    """Projects a confirmed playback position onto explicit beat timestamps."""

    def project(
        self,
        timeline: BeatTimeline | None,
        position_seconds: float,
    ) -> RhythmClockProjection:
        if timeline is None or not timeline.available:
            return RhythmClockProjection()
        try:
            position = float(position_seconds)
        except (TypeError, ValueError):
            position = 0.0
        if not math.isfinite(position):
            position = 0.0
        position = max(0.0, position)
        return self.project_markers(timeline.beat_times_seconds, position)

    def project_markers(self, beats: tuple[float, ...], position: float) -> RhythmClockProjection:
        """Project an already validated visual timeline, including signed offset time."""
        if len(beats) < 2 or not math.isfinite(position):
            return RhythmClockProjection()
        insertion = bisect_right(beats, position)

        if insertion == 0:
            interval = beats[1] - beats[0]
            stable_interval = _stable_interval(beats, 0)
            return RhythmClockProjection(
                beat_index=-1,
                phase=0.0,
                time_to_next_beat_seconds=beats[0] - position,
                local_beat_interval_seconds=interval,
                local_tempo_bpm=60.0 / interval,
                stable_beat_interval_seconds=stable_interval,
                stable_tempo_bpm=60.0 / stable_interval,
            )

        index = insertion - 1
        if index >= len(beats) - 1:
            interval = beats[-1] - beats[-2]
            stable_interval = _stable_interval(beats, len(beats) - 1)
            return RhythmClockProjection(
                beat_index=len(beats) - 1,
                phase=0.0 if math.isclose(position, beats[-1], abs_tol=1.0e-9) else 1.0,
                local_beat_interval_seconds=interval,
                local_tempo_bpm=60.0 / interval,
                stable_beat_interval_seconds=stable_interval,
                stable_tempo_bpm=60.0 / stable_interval,
            )

        current = beats[index]
        following = beats[index + 1]
        interval = following - current
        stable_interval = _stable_interval(beats, index)
        phase = min(1.0, max(0.0, (position - current) / interval))
        return RhythmClockProjection(
            beat_index=index,
            phase=phase,
            time_to_next_beat_seconds=max(0.0, following - position),
            local_beat_interval_seconds=interval,
            local_tempo_bpm=60.0 / interval,
            stable_beat_interval_seconds=stable_interval,
            stable_tempo_bpm=60.0 / stable_interval,
        )


def _stable_interval(beats: tuple[float, ...], current_marker_index: int) -> float:
    """Causal robust slope using only markers known at the current beat."""

    marker_count = min(11, current_marker_index + 1)
    start = current_marker_index + 1 - marker_count
    local = beats[start : current_marker_index + 1]
    slopes = [
        (local[right] - local[left]) / (right - left)
        for left in range(len(local))
        for right in range(left + 2, len(local))
        if local[right] > local[left]
    ]
    if not slopes:
        if current_marker_index > 0:
            return beats[current_marker_index] - beats[current_marker_index - 1]
        return beats[1] - beats[0]
    return median(slopes)
