from __future__ import annotations

from dataclasses import dataclass, field
import math
from statistics import median


RHYTHM_ANALYSIS_VERSION = 4


def _finite_non_negative(value: object) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, numeric) if math.isfinite(numeric) else 0.0


def _unit(value: object) -> float:
    return min(1.0, _finite_non_negative(value))


@dataclass(frozen=True, slots=True)
class BeatTimeline:
    """Immutable backend timeline; each timestamp is runtime authority."""

    track_id: str
    backend_id: str
    beat_times_seconds: tuple[float, ...]
    average_tempo_bpm: float
    confidence: float
    timeline_duration_seconds: float = 0.0
    provisional: bool = False
    analysis_duration_seconds: float = 0.0
    analysis_version: int = RHYTHM_ANALYSIS_VERSION
    phase_origin_seconds: float | None = None
    rhythm_active_from_seconds: float | None = None
    resolved_grid: dict | None = None
    # Runtime-only proof of source identity; never serialized in the cache.
    verified_source: tuple | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        track_id = self.track_id.strip()
        backend_id = self.backend_id.strip()
        if not track_id:
            raise ValueError("track_id must not be empty")
        if not backend_id:
            raise ValueError("backend_id must not be empty")

        valid_beats: set[float] = set()
        for value in self.beat_times_seconds:
            try:
                numeric = float(value)
            except (TypeError, ValueError):
                continue
            if math.isfinite(numeric) and numeric >= 0.0:
                valid_beats.add(numeric)
        beats = tuple(sorted(valid_beats))
        intervals = tuple(
            right - left for left, right in zip(beats, beats[1:]) if right > left
        )
        average_tempo = _finite_non_negative(self.average_tempo_bpm)
        if average_tempo <= 0.0 and intervals:
            average_tempo = 60.0 / median(intervals)

        object.__setattr__(self, "track_id", track_id)
        object.__setattr__(self, "backend_id", backend_id)
        object.__setattr__(self, "beat_times_seconds", beats)
        object.__setattr__(self, "average_tempo_bpm", average_tempo)
        object.__setattr__(self, "confidence", _unit(self.confidence))
        object.__setattr__(
            self,
            "timeline_duration_seconds",
            max(_finite_non_negative(self.timeline_duration_seconds), beats[-1] if beats else 0.0),
        )
        object.__setattr__(self, "provisional", bool(self.provisional))
        object.__setattr__(
            self,
            "analysis_duration_seconds",
            _finite_non_negative(self.analysis_duration_seconds),
        )
        object.__setattr__(self, "analysis_version", max(1, int(self.analysis_version)))
        default_origin = beats[0] if beats else 0.0
        phase_origin = (
            default_origin
            if self.phase_origin_seconds is None
            else _finite_non_negative(self.phase_origin_seconds)
        )
        active_from = (
            phase_origin
            if self.rhythm_active_from_seconds is None
            else _finite_non_negative(self.rhythm_active_from_seconds)
        )
        object.__setattr__(self, "phase_origin_seconds", phase_origin)
        object.__setattr__(self, "rhythm_active_from_seconds", active_from)

    @property
    def available(self) -> bool:
        return len(self.beat_times_seconds) >= 2


@dataclass(frozen=True, slots=True)
class RhythmPlaybackState:
    """Playback-position projection containing rhythm facts only."""

    track_id: str = ""
    source_generation: int = 0
    available: bool = False
    active: bool = False
    beat_count: int = 0
    beat_index: int = -1
    current_beat_phase: float = 0.0
    time_to_next_beat_seconds: float = 0.0
    local_beat_interval_seconds: float = 0.0
    local_tempo_bpm: float = 0.0
    stable_beat_interval_seconds: float = 0.0
    stable_tempo_bpm: float = 0.0
    average_tempo_bpm: float = 0.0
    phase_origin_seconds: float = 0.0
    rhythm_active_from_seconds: float = 0.0
    confidence: float = 0.0
    provisional: bool = False
    backend_id: str = ""
    cache_status: str = "none"
    motion_v1_scale: float = 1.0
    visual_seek_generation: int = 0
    visual_projection_generation: int = 0
    visual_calibration_available: bool = False
    visual_rate: float = 1.0
    visual_parity: int = 0
    beat_phase_offset_ms: int = 0
    av_sync_offset_ms: int = 0
    analysis_version: int = RHYTHM_ANALYSIS_VERSION
    # Read-only presentation anchor; never used to compute beat events.
    visual_position_seconds: float = 0.0

    def __post_init__(self) -> None:
        object.__setattr__(self, "source_generation", max(0, int(self.source_generation)))
        object.__setattr__(self, "available", bool(self.available))
        object.__setattr__(self, "active", bool(self.active))
        object.__setattr__(self, "beat_count", max(0, int(self.beat_count)))
        object.__setattr__(self, "beat_index", max(-1, int(self.beat_index)))
        object.__setattr__(self, "current_beat_phase", _unit(self.current_beat_phase))
        object.__setattr__(
            self,
            "time_to_next_beat_seconds",
            _finite_non_negative(self.time_to_next_beat_seconds),
        )
        object.__setattr__(
            self,
            "local_beat_interval_seconds",
            _finite_non_negative(self.local_beat_interval_seconds),
        )
        object.__setattr__(self, "local_tempo_bpm", _finite_non_negative(self.local_tempo_bpm))
        object.__setattr__(
            self,
            "stable_beat_interval_seconds",
            _finite_non_negative(self.stable_beat_interval_seconds),
        )
        object.__setattr__(
            self,
            "stable_tempo_bpm",
            _finite_non_negative(self.stable_tempo_bpm),
        )
        object.__setattr__(
            self,
            "average_tempo_bpm",
            _finite_non_negative(self.average_tempo_bpm),
        )
        object.__setattr__(
            self,
            "phase_origin_seconds",
            _finite_non_negative(self.phase_origin_seconds),
        )
        object.__setattr__(
            self,
            "rhythm_active_from_seconds",
            _finite_non_negative(self.rhythm_active_from_seconds),
        )
        object.__setattr__(self, "confidence", _unit(self.confidence))
        object.__setattr__(self, "provisional", bool(self.provisional))
        object.__setattr__(self, "analysis_version", max(1, int(self.analysis_version)))
