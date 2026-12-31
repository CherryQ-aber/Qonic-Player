"""Project source beats without mutating source timestamps."""
from dataclasses import dataclass

from .beat_timeline import BeatTimeline


@dataclass(frozen=True)
class Projection:
    timeline: BeatTimeline
    inferred: frozenset[float]


def shift_source(raw: BeatTimeline, shift_ms: int) -> BeatTimeline:
    shift = shift_ms / 1000
    return BeatTimeline(tuple(p + shift for p in raw.beats), tuple(p + shift for p in raw.downbeats))


def project(aligned: BeatTimeline, rate: float, parity: int = 0) -> Projection:
    if rate == 0.5:
        beats = aligned.beats[parity::2]
    elif rate == 1:
        return Projection(aligned, frozenset())
    elif rate == 2:
        extra = frozenset((a + b) / 2 for a, b in zip(aligned.beats, aligned.beats[1:]))
        beats = tuple(sorted((*aligned.beats, *extra)))
        return Projection(BeatTimeline(beats, aligned.downbeats), extra)
    else:
        raise ValueError("Unsupported visual rate")
    selected = set(beats)
    return Projection(BeatTimeline(beats, tuple(t for t in aligned.downbeats if t in selected)),
                      frozenset())


def visual_position(playback_seconds: float, av_ms: int) -> float:
    return playback_seconds - av_ms / 1000


def half_phase_offset(raw, position: float, current_ms: int, direction: int) -> int | None:
    at = raw.at(position - current_ms / 1000)
    period = at.interval
    if period is None and len(raw.beats) >= 2:
        pair = raw.beats[:2] if at.previous is None else raw.beats[-2:]
        period = pair[1] - pair[0]
    if period is None:
        return None
    return max(-500, min(500, round(current_ms + direction * period * 500)))
