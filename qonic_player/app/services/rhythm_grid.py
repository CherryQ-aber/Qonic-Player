from __future__ import annotations

import math

from qonic_player.domain.audio.rhythm import BeatTimeline


def build_provisional_beat_timeline(
    *,
    track_id: str,
    backend_id: str,
    average_tempo_bpm: float,
    detected_beat_times_seconds: tuple[float, ...],
    confidence: float,
    timeline_duration_seconds: float,
    analysis_duration_seconds: float = 0.0,
) -> BeatTimeline:
    """Build a temporary constant timeline for first-play acquisition only."""

    if average_tempo_bpm <= 0.0:
        raise ValueError("average_tempo_bpm must be positive")
    valid_detected: set[float] = set()
    for value in detected_beat_times_seconds:
        try:
            numeric = float(value)
        except (TypeError, ValueError):
            continue
        if math.isfinite(numeric) and numeric >= 0.0:
            valid_detected.add(numeric)
    detected = tuple(sorted(valid_detected))
    if len(detected) < 2:
        raise ValueError("at least two detected beat timestamps are required")
    interval = 60.0 / average_tempo_bpm
    first_beat = detected[0]
    duration = max(float(timeline_duration_seconds), detected[-1])
    count = max(2, int(math.floor((duration - first_beat) / interval)) + 1)
    beats = tuple(first_beat + index * interval for index in range(count))
    return BeatTimeline(
        track_id=track_id,
        backend_id=backend_id,
        beat_times_seconds=beats,
        average_tempo_bpm=average_tempo_bpm,
        confidence=confidence,
        timeline_duration_seconds=duration,
        provisional=True,
        analysis_duration_seconds=analysis_duration_seconds,
    )
