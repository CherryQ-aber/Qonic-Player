from __future__ import annotations

from collections.abc import Sequence
import math
from pathlib import Path
import threading
import time
from typing import Protocol

import numpy as np

from qonic_player.domain.audio.rhythm import BeatTimeline
from qonic_player.domain.media.track import Track
from qonic_player.app.services.rhythm_grid import build_provisional_beat_timeline


class RhythmAnalysisError(RuntimeError):
    """A track could not produce a usable backend-neutral beat timeline."""


class RhythmBackend(Protocol):
    @property
    def backend_id(self) -> str: ...

    def analyze(
        self,
        track: Track,
        cancel_event: threading.Event | None = None,
    ) -> BeatTimeline: ...

    def analyze_provisional(self, track: Track) -> BeatTimeline: ...


class LibrosaRhythmBackend:
    """Ellis-style dynamic-programming tracker behind the rhythm contract.

    Imports stay lazy so startup and playback do not pay the scientific-stack
    import cost. Analysis is always called by the owning background service.
    """

    # Keep the cache schema at v4, but invalidate older detector rows whose
    # first marker was still limited to the coarse Librosa frame timestamp.
    backend_id = "librosa-ellis-dp-beat-timeline-v4.1"
    _SAMPLE_RATE = 22_050
    _HOP_LENGTH = 512

    def analyze(
        self,
        track: Track,
        cancel_event: threading.Event | None = None,
    ) -> BeatTimeline:
        _raise_if_cancelled(cancel_event)
        path = Path(track.file_path)
        if not path.is_file():
            raise RhythmAnalysisError(f"Rhythm source does not exist: {path}")

        started_at = time.monotonic()
        try:
            import librosa

            samples, sample_rate = librosa.load(
                path,
                sr=self._SAMPLE_RATE,
                mono=True,
                dtype=np.float32,
            )
            _raise_if_cancelled(cancel_event)
            if samples.size < sample_rate:
                raise RhythmAnalysisError("Rhythm source is shorter than one second")
            onset_envelope = librosa.onset.onset_strength(
                y=samples,
                sr=sample_rate,
                hop_length=self._HOP_LENGTH,
            )
            _raise_if_cancelled(cancel_event)
            tempo, beat_frames = librosa.beat.beat_track(
                onset_envelope=onset_envelope,
                sr=sample_rate,
                hop_length=self._HOP_LENGTH,
                units="frames",
                sparse=True,
                trim=False,
            )
            _raise_if_cancelled(cancel_event)
            beat_times = librosa.frames_to_time(
                beat_frames,
                sr=sample_rate,
                hop_length=self._HOP_LENGTH,
            )
            onset_frames = librosa.onset.onset_detect(
                onset_envelope=onset_envelope,
                sr=sample_rate,
                hop_length=self._HOP_LENGTH,
                units="frames",
                sparse=True,
            )
            onset_times = librosa.frames_to_time(
                onset_frames,
                sr=sample_rate,
                hop_length=self._HOP_LENGTH,
            )
        except RhythmAnalysisError:
            raise
        except Exception as error:
            raise RhythmAnalysisError(str(error)) from error

        tempo_bpm = _first_finite_positive(tempo)
        beats = tuple(float(value) for value in np.asarray(beat_times).reshape(-1))
        if len(beats) < 2:
            raise RhythmAnalysisError("No usable beat timeline was detected")
        beats, phase_origin, active_from = _select_active_timeline(
            beats,
            onset_times=tuple(float(value) for value in np.asarray(onset_times).reshape(-1)),
            samples=np.asarray(samples, dtype=np.float64),
            sample_rate=sample_rate,
            hop_length=self._HOP_LENGTH,
        )
        if len(beats) < 2:
            raise RhythmAnalysisError("No usable active beat timeline was detected")
        confidence = _timeline_confidence(
            beats,
            onset_envelope=np.asarray(onset_envelope, dtype=np.float64),
            sample_rate=sample_rate,
            hop_length=self._HOP_LENGTH,
            duration_seconds=samples.size / sample_rate,
        )
        # Detector timestamps are the final authority. Average tempo remains
        # descriptive and never rebuilds or reanchors this timeline.
        return BeatTimeline(
            track_id=track.track_id,
            backend_id=self.backend_id,
            beat_times_seconds=beats,
            average_tempo_bpm=tempo_bpm,
            confidence=confidence,
            timeline_duration_seconds=samples.size / sample_rate,
            analysis_duration_seconds=time.monotonic() - started_at,
            phase_origin_seconds=phase_origin,
            rhythm_active_from_seconds=active_from,
        )

    def analyze_provisional(self, track: Track) -> BeatTimeline:
        """Acquire a small constant-tempo grid without invoking librosa/Numba."""

        path = Path(track.file_path)
        if not path.is_file():
            raise RhythmAnalysisError(f"Rhythm source does not exist: {path}")
        started_at = time.monotonic()
        try:
            import soundfile as sf

            with sf.SoundFile(path) as source:
                sample_rate = int(source.samplerate)
                if sample_rate <= 0:
                    raise RhythmAnalysisError("Invalid provisional sample rate")
                total_duration = len(source) / sample_rate
                read_frames = min(len(source), round(sample_rate * 12.0))
                samples = source.read(
                    frames=read_frames,
                    dtype="float32",
                    always_2d=True,
                )
        except RhythmAnalysisError:
            raise
        except Exception as error:
            raise RhythmAnalysisError(f"Fast rhythm acquisition failed: {error}") from error

        if samples.shape[0] < sample_rate:
            raise RhythmAnalysisError("Rhythm source is shorter than one second")
        mono = np.mean(samples, axis=1, dtype=np.float64)
        tempo_bpm, detected, confidence = _fast_rhythm_evidence(mono, sample_rate)
        return build_provisional_beat_timeline(
            track_id=track.track_id,
            backend_id=self.backend_id,
            average_tempo_bpm=tempo_bpm,
            detected_beat_times_seconds=detected,
            confidence=confidence,
            timeline_duration_seconds=max(total_duration, track.duration_ms / 1000.0),
            analysis_duration_seconds=time.monotonic() - started_at,
        )


def _raise_if_cancelled(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise RhythmAnalysisError("Rhythm analysis cancelled")


def _first_finite_positive(value: object) -> float:
    values = np.asarray(value).reshape(-1)
    for item in values:
        numeric = float(item)
        if math.isfinite(numeric) and numeric > 0.0:
            return numeric
    return 0.0


def _timeline_confidence(
    beat_times: Sequence[float],
    *,
    onset_envelope: np.ndarray,
    sample_rate: int,
    hop_length: int,
    duration_seconds: float,
) -> float:
    intervals = np.diff(np.asarray(beat_times, dtype=np.float64))
    if intervals.size == 0:
        return 0.0
    median_interval = max(1.0e-6, float(np.median(intervals)))
    regularity = math.exp(-3.0 * float(np.median(np.abs(intervals - median_interval))) / median_interval)
    frames = np.clip(
        np.rint(np.asarray(beat_times) * sample_rate / hop_length).astype(np.int64),
        0,
        max(0, onset_envelope.size - 1),
    )
    peak = float(np.percentile(onset_envelope, 90.0)) if onset_envelope.size else 0.0
    alignment = (
        min(1.0, float(np.mean(onset_envelope[frames])) / max(1.0e-9, peak))
        if frames.size and peak > 0.0
        else 0.0
    )
    expected_beats = duration_seconds / median_interval
    coverage = min(1.0, len(beat_times) / max(2.0, expected_beats * 0.65))
    return max(0.0, min(1.0, 0.50 * regularity + 0.30 * alignment + 0.20 * coverage))


def _select_active_timeline(
    beat_times: tuple[float, ...],
    *,
    onset_times: tuple[float, ...],
    samples: np.ndarray,
    sample_rate: int,
    hop_length: int,
) -> tuple[tuple[float, ...], float, float]:
    """Reject trim=False lead-in guesses while retaining evidence-backed early beats."""

    beats = tuple(value for value in beat_times if math.isfinite(value) and value >= 0.0)
    if len(beats) < 2:
        return beats, beats[0] if beats else 0.0, beats[0] if beats else 0.0
    onsets = np.asarray(onset_times, dtype=np.float64)
    tolerance = max(0.040, 2.5 * hop_length / sample_rate)
    opening_frames = min(samples.size, max(1, round(sample_rate * tolerance)))
    global_peak = float(np.max(np.abs(samples))) if samples.size else 0.0
    opening_has_signal = (
        global_peak > 1.0e-8
        and float(np.max(np.abs(samples[:opening_frames]))) >= global_peak * 0.12
    )

    def has_onset(marker: float) -> bool:
        return bool(onsets.size and float(np.min(np.abs(onsets - marker))) <= tolerance)

    selected_index: int | None = None
    selected_has_evidence = False
    for index, marker in enumerate(beats):
        candidate_has_evidence = has_onset(marker) or (
            marker <= tolerance and opening_has_signal
        )
        if not candidate_has_evidence:
            continue
        lookahead = beats[index : min(len(beats), index + 5)]
        required = min(3, len(lookahead))
        support = sum(has_onset(value) for value in lookahead)
        if marker <= tolerance and opening_has_signal:
            support += 1
        if support >= required:
            selected_index = index
            selected_has_evidence = True
            break

    if selected_index is None:
        selected_index = 0
    active_beats = beats[selected_index:]
    origin = active_beats[0]
    if selected_has_evidence and len(active_beats) > 1:
        refined_origin = _refine_onset_timestamp(
            origin,
            samples=samples,
            sample_rate=sample_rate,
            search_radius_seconds=tolerance,
            opening_has_signal=opening_has_signal,
        )
        if refined_origin < active_beats[1] - 1.0e-6:
            origin = refined_origin
            active_beats = (origin, *active_beats[1:])
    return active_beats, origin, origin


def _refine_onset_timestamp(
    marker: float,
    *,
    samples: np.ndarray,
    sample_rate: int,
    search_radius_seconds: float,
    opening_has_signal: bool,
) -> float:
    """Locally refine one evidence-backed marker without moving its timeline peers."""

    if marker <= 1.0 / sample_rate and opening_has_signal:
        return 0.0
    frame = max(8, round(sample_rate * 0.003))
    hop = max(1, round(sample_rate * 0.0005))
    lookback = max(1, round(sample_rate * 0.004))
    start = max(
        0,
        round((marker - search_radius_seconds) * sample_rate) - frame - lookback,
    )
    stop = min(
        samples.size,
        round((marker + search_radius_seconds) * sample_rate) + frame,
    )
    local = np.asarray(samples[start:stop], dtype=np.float64)
    if local.size < frame + lookback:
        return marker

    squared = np.square(local, dtype=np.float64)
    cumulative = np.concatenate((np.zeros(1), np.cumsum(squared)))
    ends = np.arange(frame, local.size + 1, hop, dtype=np.int64)
    rms = np.sqrt(
        np.maximum(0.0, cumulative[ends] - cumulative[ends - frame]) / frame
    )
    lag = max(1, round(lookback / hop))
    previous = np.concatenate((np.zeros(lag), rms[:-lag]))
    rise = np.maximum(rms - previous, 0.0)
    candidate_times = (start + ends - frame // 2) / sample_rate
    in_range = (
        (candidate_times >= max(0.0, marker - search_radius_seconds))
        & (candidate_times <= marker + search_radius_seconds)
    )
    indices = np.flatnonzero(in_range)
    if indices.size == 0:
        return marker
    best_index = int(indices[int(np.argmax(rise[indices]))])
    local_peak = float(np.max(rms[indices]))
    best_rise = float(rise[best_index])
    if not math.isfinite(best_rise) or best_rise < max(1.0e-8, local_peak * 0.08):
        return marker
    refined = float(candidate_times[best_index])
    if abs(refined - marker) > search_radius_seconds:
        return marker
    return max(0.0, refined)


def _fast_rhythm_evidence(
    samples: np.ndarray,
    sample_rate: int,
) -> tuple[float, tuple[float, ...], float]:
    """Small NumPy onset/autocorrelation path for first-play provisional rhythm."""

    hop = max(1, round(sample_rate * 0.010))
    frame = max(hop * 2, round(sample_rate * 0.025))
    squared = np.square(samples, dtype=np.float64)
    cumulative = np.concatenate((np.zeros(1), np.cumsum(squared)))
    starts = np.arange(0, max(1, samples.size - frame + 1), hop, dtype=np.int64)
    energy = np.sqrt(
        np.maximum(0.0, cumulative[starts + frame] - cumulative[starts]) / frame
    )
    envelope = np.maximum(np.diff(np.log1p(80.0 * energy), prepend=0.0), 0.0)
    envelope -= float(np.median(envelope))
    envelope = np.maximum(envelope, 0.0)
    if envelope.size < 100 or float(np.max(envelope)) <= 1.0e-8:
        raise RhythmAnalysisError("Fast rhythm acquisition found no onset evidence")
    envelope /= max(1.0e-9, float(np.linalg.norm(envelope)))
    correlation = np.correlate(envelope, envelope, mode="full")[envelope.size - 1 :]
    hop_seconds = hop / sample_rate
    minimum_lag = max(1, round((60.0 / 200.0) / hop_seconds))
    maximum_lag = min(correlation.size - 1, round((60.0 / 60.0) / hop_seconds))
    if maximum_lag <= minimum_lag:
        raise RhythmAnalysisError("Fast rhythm acquisition has insufficient evidence")
    candidate = correlation[minimum_lag : maximum_lag + 1].copy()
    candidate *= np.linspace(1.02, 0.98, candidate.size)
    lag = minimum_lag + int(np.argmax(candidate))
    interval = lag * hop_seconds
    tempo_bpm = 60.0 / interval
    phase_scores = np.asarray(
        [float(np.sum(envelope[phase::lag])) for phase in range(lag)],
        dtype=np.float64,
    )
    phase = int(np.argmax(phase_scores))
    offset = (phase * hop + frame * 0.5) / sample_rate
    observed_duration = samples.size / sample_rate
    detected = tuple(
        offset + index * interval
        for index in range(max(2, int((observed_duration - offset) / interval) + 1))
        if offset + index * interval <= observed_duration
    )
    periodicity = min(
        1.0,
        float(correlation[lag]) / max(1.0e-9, float(correlation[0])) * 2.0,
    )
    phase_concentration = min(
        1.0,
        float(phase_scores[phase]) / max(1.0e-9, float(np.sum(phase_scores))) * lag,
    )
    confidence = max(0.18, min(0.82, 0.62 * periodicity + 0.38 * phase_concentration))
    return tempo_bpm, detected, confidence
