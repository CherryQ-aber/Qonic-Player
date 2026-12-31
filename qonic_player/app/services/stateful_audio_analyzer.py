from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from functools import lru_cache
import logging
import math

import numpy as np

from qonic_player.domain.audio.analysis_frame import (
    ENERGY_FREQUENCY_REGIONS_HZ,
    TRANSIENT_FREQUENCY_REGIONS_HZ,
    V2_SPECTRUM_BAND_COUNT,
    AnalysisCapabilities,
    AnalysisEnergy,
    AnalysisFrame,
    AnalysisLevels,
    AnalysisMetadata,
    AnalysisSpectrum,
    AnalysisSpectrumDynamics,
    AnalysisStereo,
    AnalysisTransients,
)
from qonic_player.domain.audio.decoded_audio import DecodedAudioFrame
from qonic_player.domain.audio.visual_analysis import VisualAnalysisState


LOGGER = logging.getLogger("qonic_player.audio_analysis")
AnalysisFunction = Callable[[DecodedAudioFrame, float], VisualAnalysisState]
_MAX_ANALYSIS_SAMPLES = 4096
_TEMPORAL_HISTORY_LIMIT = 16
_MIN_ANALYSIS_HZ = 20.0
_MAX_ANALYSIS_HZ = 20_000.0
_PERCEPTUAL_BAND_EDGES_HZ = np.geomspace(
    _MIN_ANALYSIS_HZ,
    _MAX_ANALYSIS_HZ,
    V2_SPECTRUM_BAND_COUNT + 1,
)
_PERCEPTUAL_BAND_CENTERS_HZ = np.sqrt(
    _PERCEPTUAL_BAND_EDGES_HZ[:-1] * _PERCEPTUAL_BAND_EDGES_HZ[1:]
)
_MIN_DELTA_SECONDS = 0.001
_MAX_DELTA_SECONDS = 0.100
_DEFAULT_DELTA_SECONDS = 0.020
_FAST_ATTACK_SECONDS = 0.015
_FAST_RELEASE_SECONDS = 0.120
_SLOW_ATTACK_SECONDS = 0.250
_SLOW_RELEASE_SECONDS = 0.800
_REFERENCE_ATTACK_SECONDS = 0.350
_REFERENCE_RELEASE_SECONDS = 4.000
_PEAK_RELEASE_SECONDS = 1.500
_ABSOLUTE_NOISE_FLOOR = 1.0e-5
_REFERENCE_MINIMUM = 0.080
_REFERENCE_MAXIMUM = 1.250
_DYNAMIC_HEADROOM_DB = 12.0
_DYNAMIC_SOFT_KNEE = 0.12
_DYNAMIC_GAMMA = 0.85
_SPECTRUM_FAST_ATTACK_SECONDS = 0.015
_SPECTRUM_FAST_RELEASE_SECONDS = 0.120
_SPECTRUM_SLOW_ATTACK_SECONDS = 0.250
_SPECTRUM_SLOW_RELEASE_SECONDS = 0.800
_FLUX_REFERENCE_MINIMUM = 0.015
_FLUX_REFERENCE_MAXIMUM = 2.0
_FLUX_REFERENCE_ATTACK_SECONDS = 0.080
_FLUX_REFERENCE_RELEASE_SECONDS = 2.0
_TRANSIENT_ATTACK_SECONDS = 0.005
_TRANSIENT_RELEASE_SECONDS = 0.100


@dataclass(frozen=True, slots=True)
class AnalyzerTemporalState:
    """Inspectable immutable copy of the analyzer's source-local history."""

    source_generation: int | None = None
    frames_analyzed: int = 0
    previous_spectrum: tuple[float, ...] = ()
    previous_raw_spectrum: tuple[float, ...] = ()
    previous_energy: float = 0.0
    previous_timestamp_seconds: float | None = None
    delta_time_seconds: float = 0.0
    fast_envelope: float = 0.0
    slow_envelope: float = 0.0
    attack_envelope: float = 0.0
    release_envelope: float = 0.0
    spectral_flux: float = 0.0
    adaptive_reference_level: float = 0.0
    noise_floor: float = 0.0
    tracked_peak: float = 0.0
    fast_spectrum_mixed: tuple[float, ...] = ()
    fast_spectrum_left: tuple[float, ...] = ()
    fast_spectrum_right: tuple[float, ...] = ()
    slow_spectrum_mixed: tuple[float, ...] = ()
    slow_spectrum_left: tuple[float, ...] = ()
    slow_spectrum_right: tuple[float, ...] = ()
    flux_reference_level: float = 0.0
    low_transient: float = 0.0
    mid_transient: float = 0.0
    high_transient: float = 0.0
    peak_history: tuple[float, ...] = ()
    transient_history: tuple[float, ...] = ()
    rhythm_history: tuple[float, ...] = ()
    meter_generation: int | None = None
    meter_slow: AnalysisSpectrum = AnalysisSpectrum()


@dataclass(frozen=True, slots=True)
class _FrameMeasurements:
    frame_duration_seconds: float
    rms: float
    peak: float
    mixed_band_amplitudes: np.ndarray
    left_band_amplitudes: np.ndarray
    right_band_amplitudes: np.ndarray
    energy_region_amplitudes: tuple[float, float, float, float]
    stereo_balance: float
    stereo_width: float
    stereo_available: bool
    low_frequency_energy: float
    osu_linear_spectrum: tuple[float, ...] = ()
    osu_channel_peaks: tuple[float, ...] = ()


class StatefulAudioAnalyzer:
    """Single-worker authority for v2 perceptual spectrum and dynamics."""

    def __init__(
        self,
        analysis_function: AnalysisFunction | None = None,
        *,
        source_generation: int | None = None,
    ) -> None:
        self._analysis_function = analysis_function or analyze_decoded_audio_frame
        self._uses_v2_pipeline = self._analysis_function is analyze_decoded_audio_frame
        self._state = AnalyzerTemporalState(source_generation=source_generation)

    @property
    def temporal_state(self) -> AnalyzerTemporalState:
        return self._state

    def reset(self, *, source_generation: int | None = None) -> None:
        self._state = AnalyzerTemporalState(source_generation=source_generation)

    def analyze(
        self,
        frame: DecodedAudioFrame,
        *,
        analysis_generation: int,
        timestamp_seconds: float,
    ) -> VisualAnalysisState:
        if self._state.source_generation != frame.source_generation:
            self.reset(source_generation=frame.source_generation)
        if not self._uses_v2_pipeline:
            return self._analyze_compatible_custom_function(
                frame,
                analysis_generation=analysis_generation,
                timestamp_seconds=timestamp_seconds,
            )

        measurements = _measure_frame(frame)
        if measurements is None:
            return VisualAnalysisState.neutral(
                analysis_generation=analysis_generation,
                source_generation=frame.source_generation,
            )

        frame_index = self._state.frames_analyzed + 1
        delta_time = _analysis_delta_seconds(
            timestamp_seconds,
            previous_timestamp_seconds=self._state.previous_timestamp_seconds,
            initial_frame_duration_seconds=measurements.frame_duration_seconds,
        )
        fast = _follow_normalized_envelope(
            self._state.fast_envelope,
            measurements.rms,
            delta_time,
            attack_seconds=_FAST_ATTACK_SECONDS,
            release_seconds=_FAST_RELEASE_SECONDS,
        )
        slow = _follow_normalized_envelope(
            self._state.slow_envelope,
            measurements.rms,
            delta_time,
            attack_seconds=_SLOW_ATTACK_SECONDS,
            release_seconds=_SLOW_RELEASE_SECONDS,
        )
        reference_target = _adaptive_reference_target(measurements)
        if self._state.frames_analyzed == 0:
            adaptive_reference = reference_target
        else:
            adaptive_reference = _follow_bounded_envelope(
                self._state.adaptive_reference_level,
                reference_target,
                delta_time,
                attack_seconds=_REFERENCE_ATTACK_SECONDS,
                release_seconds=_REFERENCE_RELEASE_SECONDS,
                lower_bound=_REFERENCE_MINIMUM,
                upper_bound=_REFERENCE_MAXIMUM,
            )
        noise_target = max(
            _ABSOLUTE_NOISE_FLOOR,
            min(measurements.rms * 0.0025, adaptive_reference * 0.0015),
        )
        if self._state.frames_analyzed == 0:
            noise_floor = noise_target
        else:
            noise_floor = _follow_normalized_envelope(
                self._state.noise_floor,
                noise_target,
                delta_time,
                attack_seconds=2.0,
                release_seconds=0.5,
            )

        v2_mixed = _map_visual_amplitudes(
            measurements.mixed_band_amplitudes,
            reference_level=adaptive_reference,
            noise_floor=noise_floor,
        )
        v2_left = _map_visual_amplitudes(
            measurements.left_band_amplitudes,
            reference_level=adaptive_reference,
            noise_floor=noise_floor,
        )
        v2_right = _map_visual_amplitudes(
            measurements.right_band_amplitudes,
            reference_level=adaptive_reference,
            noise_floor=noise_floor,
        )
        fast_mixed = _follow_spectrum_envelope(
            self._state.fast_spectrum_mixed,
            v2_mixed,
            delta_time,
            attack_seconds=_SPECTRUM_FAST_ATTACK_SECONDS,
            release_seconds=_SPECTRUM_FAST_RELEASE_SECONDS,
        )
        fast_left = _follow_spectrum_envelope(
            self._state.fast_spectrum_left,
            v2_left,
            delta_time,
            attack_seconds=_SPECTRUM_FAST_ATTACK_SECONDS,
            release_seconds=_SPECTRUM_FAST_RELEASE_SECONDS,
        )
        fast_right = _follow_spectrum_envelope(
            self._state.fast_spectrum_right,
            v2_right,
            delta_time,
            attack_seconds=_SPECTRUM_FAST_ATTACK_SECONDS,
            release_seconds=_SPECTRUM_FAST_RELEASE_SECONDS,
        )
        slow_mixed = _follow_spectrum_envelope(
            self._state.slow_spectrum_mixed,
            v2_mixed,
            delta_time,
            attack_seconds=_SPECTRUM_SLOW_ATTACK_SECONDS,
            release_seconds=_SPECTRUM_SLOW_RELEASE_SECONDS,
        )
        slow_left = _follow_spectrum_envelope(
            self._state.slow_spectrum_left,
            v2_left,
            delta_time,
            attack_seconds=_SPECTRUM_SLOW_ATTACK_SECONDS,
            release_seconds=_SPECTRUM_SLOW_RELEASE_SECONDS,
        )
        slow_right = _follow_spectrum_envelope(
            self._state.slow_spectrum_right,
            v2_right,
            delta_time,
            attack_seconds=_SPECTRUM_SLOW_ATTACK_SECONDS,
            release_seconds=_SPECTRUM_SLOW_RELEASE_SECONDS,
        )
        semantic_reference = max(1.0, adaptive_reference)
        sub_energy, bass_energy, mid_energy, high_energy = (
            _map_semantic_amplitude(value, reference_level=semantic_reference)
            for value in measurements.energy_region_amplitudes
        )
        raw_spectrum = tuple(float(value) for value in measurements.mixed_band_amplitudes)
        raw_flux_regions = _positive_spectral_flux_by_region(
            raw_spectrum,
            self._state.previous_raw_spectrum,
        )
        flux_target = max(_FLUX_REFERENCE_MINIMUM, *raw_flux_regions)
        if self._state.frames_analyzed == 0:
            flux_reference = min(_FLUX_REFERENCE_MAXIMUM, flux_target)
        else:
            flux_reference = _follow_bounded_envelope(
                self._state.flux_reference_level,
                flux_target,
                delta_time,
                attack_seconds=_FLUX_REFERENCE_ATTACK_SECONDS,
                release_seconds=_FLUX_REFERENCE_RELEASE_SECONDS,
                lower_bound=_FLUX_REFERENCE_MINIMUM,
                upper_bound=_FLUX_REFERENCE_MAXIMUM,
            )
        transient_targets = tuple(
            _map_transient_flux(value, reference_level=flux_reference)
            for value in raw_flux_regions
        )
        low_transient = _follow_normalized_envelope(
            self._state.low_transient,
            transient_targets[0],
            delta_time,
            attack_seconds=_TRANSIENT_ATTACK_SECONDS,
            release_seconds=_TRANSIENT_RELEASE_SECONDS,
        )
        mid_transient = _follow_normalized_envelope(
            self._state.mid_transient,
            transient_targets[1],
            delta_time,
            attack_seconds=_TRANSIENT_ATTACK_SECONDS,
            release_seconds=_TRANSIENT_RELEASE_SECONDS,
        )
        high_transient = _follow_normalized_envelope(
            self._state.high_transient,
            transient_targets[2],
            delta_time,
            attack_seconds=_TRANSIENT_ATTACK_SECONDS,
            release_seconds=_TRANSIENT_RELEASE_SECONDS,
        )
        transient_strength = float(
            np.clip(
                (measurements.rms - max(0.0, self._state.previous_energy)) * 4.0,
                0.0,
                1.0,
            )
        )
        tracked_peak = max(
            measurements.peak,
            self._state.tracked_peak
            * math.exp(-delta_time / max(_PEAK_RELEASE_SECONDS, _MIN_DELTA_SECONDS)),
        )
        meter = AnalysisSpectrum(
            mixed=map_meter_amplitudes(measurements.mixed_band_amplitudes),
            left=map_meter_amplitudes(measurements.left_band_amplitudes),
            right=map_meter_amplitudes(measurements.right_band_amplitudes),
        )
        # Presentation-only slow layer on the SAME fixed-reference scale.
        # Prime from current data at source/analysis generation boundaries.
        prior_meter = self._state.meter_slow
        if self._state.meter_generation != analysis_generation or not prior_meter.mixed:
            meter_slow = meter
        else:
            def follow(previous, target):
                return _follow_spectrum_envelope(
                    previous, target, delta_time,
                    attack_seconds=_SPECTRUM_SLOW_ATTACK_SECONDS,
                    release_seconds=_SPECTRUM_SLOW_RELEASE_SECONDS,
                )
            meter_slow = AnalysisSpectrum(
                mixed=follow(prior_meter.mixed, meter.mixed),
                left=follow(prior_meter.left, meter.left),
                right=follow(prior_meter.right, meter.right),
            )
        analysis_frame = AnalysisFrame(
            spectrum=AnalysisSpectrum(mixed=v2_mixed, left=v2_left, right=v2_right),
            meter_spectrum=meter,
            meter_slow_spectrum=meter_slow,
            osu_linear_spectrum=measurements.osu_linear_spectrum,
            osu_channel_peaks=measurements.osu_channel_peaks,
            spectrum_dynamics=AnalysisSpectrumDynamics(
                fast=AnalysisSpectrum(
                    mixed=fast_mixed,
                    left=fast_left,
                    right=fast_right,
                ),
                slow=AnalysisSpectrum(
                    mixed=slow_mixed,
                    left=slow_left,
                    right=slow_right,
                ),
                available=True,
            ),
            levels=AnalysisLevels(
                rms=measurements.rms,
                peak=measurements.peak,
                fast=fast,
                slow=slow,
                available=True,
            ),
            energy=AnalysisEnergy(
                sub=sub_energy,
                bass=bass_energy,
                mid=mid_energy,
                high=high_energy,
                available=True,
            ),
            transients=AnalysisTransients(
                low=low_transient,
                mid=mid_transient,
                high=high_transient,
                available=True,
            ),
            stereo=AnalysisStereo(
                balance=measurements.stereo_balance,
                width=measurements.stereo_width,
                available=measurements.stereo_available,
            ),
            capabilities=AnalysisCapabilities(
                spectrum=True,
                legacy_dynamics=True,
                levels=True,
                dynamics=True,
                energy=True,
                transients=True,
                stereo=measurements.stereo_available,
            ),
            metadata=AnalysisMetadata(
                generation=analysis_generation,
                source_generation=frame.source_generation,
                frame_index=frame_index,
                timestamp_seconds=timestamp_seconds,
            ),
        )
        result = VisualAnalysisState(
            low_frequency_energy=measurements.low_frequency_energy,
            transient_strength=transient_strength,
            analysis_active=True,
            frame=analysis_frame,
        )
        self._state = AnalyzerTemporalState(
            source_generation=frame.source_generation,
            frames_analyzed=frame_index,
            previous_spectrum=v2_mixed,
            previous_raw_spectrum=raw_spectrum,
            previous_energy=measurements.rms,
            previous_timestamp_seconds=timestamp_seconds,
            delta_time_seconds=delta_time,
            fast_envelope=fast,
            slow_envelope=slow,
            attack_envelope=fast,
            release_envelope=slow,
            adaptive_reference_level=adaptive_reference,
            noise_floor=noise_floor,
            tracked_peak=tracked_peak,
            fast_spectrum_mixed=fast_mixed,
            fast_spectrum_left=fast_left,
            fast_spectrum_right=fast_right,
            slow_spectrum_mixed=slow_mixed,
            slow_spectrum_left=slow_left,
            slow_spectrum_right=slow_right,
            meter_generation=analysis_generation,
            meter_slow=meter_slow,
            flux_reference_level=flux_reference,
            spectral_flux=max(low_transient, mid_transient, high_transient),
            low_transient=low_transient,
            mid_transient=mid_transient,
            high_transient=high_transient,
            peak_history=_append_bounded(
                self._state.peak_history, measurements.peak
            ),
            transient_history=_append_bounded(
                self._state.transient_history, transient_strength
            ),
        )
        return result

    def _analyze_compatible_custom_function(
        self,
        frame: DecodedAudioFrame,
        *,
        analysis_generation: int,
        timestamp_seconds: float,
    ) -> VisualAnalysisState:
        """Preserve deterministic service test hooks without a second DSP path."""

        frame_index = self._state.frames_analyzed + 1
        result = self._analysis_function(frame, self._state.previous_energy)
        result = replace(
            result,
            frame=AnalysisFrame(
                spectrum=AnalysisSpectrum(
                    mixed=result.spectrum,
                    left=result.left_spectrum,
                    right=result.right_spectrum,
                ),
                capabilities=AnalysisCapabilities(
                    spectrum=result.analysis_active and bool(result.spectrum),
                    legacy_dynamics=result.analysis_active,
                ),
                metadata=AnalysisMetadata(
                    generation=analysis_generation,
                    source_generation=frame.source_generation,
                    frame_index=frame_index,
                    timestamp_seconds=timestamp_seconds,
                ),
            ),
        )
        self._state = AnalyzerTemporalState(
            source_generation=frame.source_generation,
            frames_analyzed=frame_index,
            previous_spectrum=result.spectrum,
            previous_energy=result.overall_level,
            previous_timestamp_seconds=timestamp_seconds,
            peak_history=_append_bounded(
                self._state.peak_history, result.overall_level
            ),
            transient_history=_append_bounded(
                self._state.transient_history, result.transient_strength
            ),
        )
        return result


def _append_bounded(values: tuple[float, ...], value: float) -> tuple[float, ...]:
    return (*values[-(_TEMPORAL_HISTORY_LIMIT - 1) :], float(value))


def analyze_decoded_audio_frame(
    frame: DecodedAudioFrame,
    previous_overall_level: float = 0.0,
) -> VisualAnalysisState:
    """Deterministic single-frame compatibility entry using the v2 authority."""

    analyzer = StatefulAudioAnalyzer(source_generation=frame.source_generation)
    if previous_overall_level > 0.0:
        analyzer._state = replace(  # noqa: SLF001 - same-module compatibility seed
            analyzer._state,
            previous_energy=float(previous_overall_level),
        )
    result = analyzer.analyze(
        frame,
        analysis_generation=0,
        timestamp_seconds=_DEFAULT_DELTA_SECONDS,
    )
    return result if result.analysis_active else VisualAnalysisState()


def _measure_frame(frame: DecodedAudioFrame) -> _FrameMeasurements | None:
    channel_samples = _decode_channel_samples(frame)
    if channel_samples is None or channel_samples.size == 0:
        return None
    if channel_samples.shape[0] > _MAX_ANALYSIS_SAMPLES:
        channel_samples = channel_samples[-_MAX_ANALYSIS_SAMPLES:, :]
    channel_samples = np.nan_to_num(
        channel_samples, nan=0.0, posinf=0.0, neginf=0.0
    )
    channel_samples = np.clip(channel_samples, -1.0, 1.0)
    rms = float(np.sqrt(np.mean(np.square(channel_samples, dtype=np.float64))))
    peak = float(np.max(np.abs(channel_samples)))
    frame_duration = channel_samples.shape[0] / frame.sample_rate_hz
    stereo_balance, stereo_width, stereo_available = _stereo_metrics(channel_samples)
    zero_bands = np.zeros(V2_SPECTRUM_BAND_COUNT, dtype=np.float64)
    if channel_samples.shape[0] < 8:
        return _FrameMeasurements(
            frame_duration,
            rms,
            peak,
            zero_bands,
            zero_bands,
            zero_bands,
            (0.0, 0.0, 0.0, 0.0),
            stereo_balance,
            stereo_width,
            stereo_available,
            0.0,
        )

    window = np.hanning(channel_samples.shape[0])[:, np.newaxis]
    window_scale = 2.0 / max(float(np.sum(window)), np.finfo(np.float64).eps)
    # One matrix rFFT covers every observed channel for this processed frame.
    channel_amplitudes = np.abs(
        np.fft.rfft(channel_samples * window, axis=0)
    ) * window_scale
    channel_power = np.square(channel_amplitudes, dtype=np.float64)
    frequencies_hz = np.fft.rfftfreq(
        channel_samples.shape[0], d=1.0 / frame.sample_rate_hz
    )
    mixed_power = np.mean(channel_power, axis=1)
    if channel_samples.shape[1] == 1:
        left_power = mixed_power
        right_power = mixed_power
    elif channel_samples.shape[1] == 2:
        left_power = channel_power[:, 0]
        right_power = channel_power[:, 1]
    else:
        left_power = mixed_power
        right_power = mixed_power

    mixed_bands = _project_perceptual_amplitudes(
        mixed_power, frequencies_hz, frame.sample_rate_hz
    )
    left_bands = _project_perceptual_amplitudes(
        left_power, frequencies_hz, frame.sample_rate_hz
    )
    right_bands = _project_perceptual_amplitudes(
        right_power, frequencies_hz, frame.sample_rate_hz
    )
    energy_region_amplitudes = _aggregate_frequency_region_amplitudes(
        mixed_power,
        frequencies_hz,
        frame.sample_rate_hz,
        ENERGY_FREQUENCY_REGIONS_HZ,
    )
    audible_mask = frequencies_hz >= _MIN_ANALYSIS_HZ
    total_power = float(np.sum(mixed_power[audible_mask]))
    low_mask = audible_mask & (frequencies_hz < 300.0)
    low_power = float(np.sum(mixed_power[low_mask]))
    low_frequency_energy = low_power / total_power if total_power > 0.0 else 0.0
    return _FrameMeasurements(
        frame_duration,
        rms,
        peak,
        mixed_bands,
        left_bands,
        right_bands,
        energy_region_amplitudes,
        stereo_balance,
        stereo_width,
        stereo_available,
        low_frequency_energy,
        _osu_linear_projection(mixed_power, channel_samples.shape[0], window),
        _osu_channel_peaks(channel_samples),
    )


def _osu_linear_projection(power: np.ndarray, sample_count: int, window: np.ndarray) -> tuple[float, ...]:
    """Pool existing Hann rFFT power into 256 linear FFT512-width bins.

    This is a fixed-amplitude projection, not a second FFT or an exact BASS
    FFT512 time window. Exclude DC and correct Hann equivalent noise bandwidth.
    """
    indices = np.floor(np.arange(power.size) * (512.0 / sample_count) + 0.5).astype(np.intp)
    valid = (indices < 256) & (np.arange(power.size) > 0)
    pooled = np.bincount(indices[valid], weights=power[valid], minlength=256)
    enbw = sample_count * float(np.sum(window * window)) / max(float(np.sum(window)) ** 2, 1e-20)
    return tuple(np.clip(np.sqrt(np.maximum(pooled, 0.0) / max(1.0, enbw)), 0.0, 1.0))


def _osu_channel_peaks(samples: np.ndarray) -> tuple[float, float]:
    peaks = np.max(np.abs(samples), axis=0)
    if peaks.size == 2:
        return float(peaks[0]), float(peaks[1])
    peak = float(np.max(peaks))
    return peak, peak


def _decode_channel_samples(frame: DecodedAudioFrame) -> np.ndarray | None:
    if frame.sample_rate_hz <= 0 or frame.channel_count <= 0 or not frame.pcm:
        return None
    data_types: dict[str, tuple[np.dtype[object], float, float]] = {
        "UInt8": (np.dtype(np.uint8), 128.0, 128.0),
        "Int16": (np.dtype("<i2"), 0.0, 32768.0),
        "Int32": (np.dtype("<i4"), 0.0, 2147483648.0),
        "Float": (np.dtype("<f4"), 0.0, 1.0),
    }
    specification = data_types.get(frame.sample_format)
    if specification is None:
        LOGGER.debug("Unsupported decoded sample format: %s", frame.sample_format)
        return None
    dtype, offset, divisor = specification
    try:
        raw = np.frombuffer(frame.pcm, dtype=dtype)
    except (TypeError, ValueError):
        return None
    usable = raw.size - (raw.size % frame.channel_count)
    if usable <= 0:
        return None
    normalized = (raw[:usable].astype(np.float32) - offset) / divisor
    return normalized.reshape(-1, frame.channel_count)


def _project_perceptual_amplitudes(
    power: np.ndarray,
    frequencies_hz: np.ndarray,
    sample_rate_hz: int,
) -> np.ndarray:
    """Project FFT power through normalized overlapping perceptual filters."""

    bands = np.zeros(V2_SPECTRUM_BAND_COUNT, dtype=np.float64)
    if power.size == 0 or frequencies_hz.size != power.size:
        return bands
    filters = _perceptual_filter_bank(sample_rate_hz, frequencies_hz.size)
    if filters.shape[1] != power.size:
        return bands
    projected_power = filters @ np.maximum(power, 0.0)
    return np.sqrt(np.maximum(projected_power, 0.0))


@lru_cache(maxsize=24)
def _perceptual_filter_bank(sample_rate_hz: int, frequency_bin_count: int) -> np.ndarray:
    """Return normalized log triangular filters with resolution-safe coverage."""

    if sample_rate_hz <= 0 or frequency_bin_count < 2:
        return np.zeros((V2_SPECTRUM_BAND_COUNT, max(0, frequency_bin_count)))
    sample_count = max(2, (frequency_bin_count - 1) * 2)
    frequencies = np.fft.rfftfreq(sample_count, d=1.0 / sample_rate_hz)
    nyquist_hz = sample_rate_hz / 2.0
    filters = np.zeros((V2_SPECTRUM_BAND_COUNT, frequencies.size), dtype=np.float64)
    centers = _PERCEPTUAL_BAND_CENTERS_HZ
    for index, center_hz in enumerate(centers):
        if center_hz >= nyquist_hz:
            continue
        lower_hz = _MIN_ANALYSIS_HZ if index == 0 else float(centers[index - 1])
        upper_hz = (
            min(_MAX_ANALYSIS_HZ, nyquist_hz)
            if index == len(centers) - 1
            else min(float(centers[index + 1]), nyquist_hz)
        )
        if upper_hz <= lower_hz:
            continue
        rising = (frequencies - lower_hz) / max(center_hz - lower_hz, 1e-9)
        falling = (upper_hz - frequencies) / max(upper_hz - center_hz, 1e-9)
        weights = np.maximum(0.0, np.minimum(rising, falling))
        weights[(frequencies < _MIN_ANALYSIS_HZ) | (frequencies > nyquist_hz)] = 0.0
        weight_sum = float(np.sum(weights))
        if weight_sum <= np.finfo(np.float64).eps:
            valid = np.flatnonzero(
                (frequencies >= _MIN_ANALYSIS_HZ) & (frequencies <= nyquist_hz)
            )
            if valid.size == 0:
                continue
            nearest = int(valid[np.argmin(np.abs(frequencies[valid] - center_hz))])
            weights[nearest] = 1.0
            weight_sum = 1.0
        filters[index] = weights / weight_sum
    filters.setflags(write=False)
    return filters


def _analysis_delta_seconds(
    timestamp_seconds: float,
    *,
    previous_timestamp_seconds: float | None,
    initial_frame_duration_seconds: float,
) -> float:
    if previous_timestamp_seconds is None:
        candidate = initial_frame_duration_seconds
    else:
        candidate = timestamp_seconds - previous_timestamp_seconds
    if not math.isfinite(candidate) or candidate <= 0.0:
        candidate = initial_frame_duration_seconds or _DEFAULT_DELTA_SECONDS
    return max(_MIN_DELTA_SECONDS, min(_MAX_DELTA_SECONDS, candidate))


def _follow_normalized_envelope(
    current: float,
    target: float,
    delta_time_seconds: float,
    *,
    attack_seconds: float,
    release_seconds: float,
) -> float:
    return _follow_bounded_envelope(
        current,
        target,
        delta_time_seconds,
        attack_seconds=attack_seconds,
        release_seconds=release_seconds,
        lower_bound=0.0,
        upper_bound=1.0,
    )


def _follow_bounded_envelope(
    current: float,
    target: float,
    delta_time_seconds: float,
    *,
    attack_seconds: float,
    release_seconds: float,
    lower_bound: float,
    upper_bound: float,
) -> float:
    """Follow one value without imposing normalized-unit semantics."""

    if upper_bound < lower_bound:
        raise ValueError("upper_bound must be greater than or equal to lower_bound")
    current = max(lower_bound, min(upper_bound, float(current)))
    target = max(lower_bound, min(upper_bound, float(target)))
    time_constant = attack_seconds if target >= current else release_seconds
    coefficient = 1.0 - math.exp(
        -delta_time_seconds / max(time_constant, _MIN_DELTA_SECONDS)
    )
    followed = current + (target - current) * coefficient
    return max(lower_bound, min(upper_bound, followed))


def _follow_spectrum_envelope(
    current: tuple[float, ...],
    target: tuple[float, ...],
    delta_time_seconds: float,
    *,
    attack_seconds: float,
    release_seconds: float,
) -> tuple[float, ...]:
    target_values = np.asarray(target, dtype=np.float64)
    if target_values.size == 0:
        return ()
    current_values = np.asarray(current, dtype=np.float64)
    if current_values.shape != target_values.shape:
        current_values = np.zeros_like(target_values)
    attack_coefficient = 1.0 - math.exp(
        -delta_time_seconds / max(attack_seconds, _MIN_DELTA_SECONDS)
    )
    release_coefficient = 1.0 - math.exp(
        -delta_time_seconds / max(release_seconds, _MIN_DELTA_SECONDS)
    )
    coefficients = np.where(
        target_values >= current_values,
        attack_coefficient,
        release_coefficient,
    )
    followed = current_values + (target_values - current_values) * coefficients
    return tuple(float(value) for value in np.clip(followed, 0.0, 1.0))


def _adaptive_reference_target(measurements: _FrameMeasurements) -> float:
    target = max(
        _REFERENCE_MINIMUM,
        measurements.rms * 1.60,
        measurements.peak * 0.90,
    )
    return min(_REFERENCE_MAXIMUM, target)


def _aggregate_frequency_region_amplitudes(
    power: np.ndarray,
    frequencies_hz: np.ndarray,
    sample_rate_hz: int,
    regions_hz: tuple[tuple[str, float, float], ...],
) -> tuple[float, ...]:
    """Aggregate raw FFT power into semantic amplitudes before visual mapping."""

    nyquist_hz = max(0.0, sample_rate_hz / 2.0)
    amplitudes: list[float] = []
    for _name, lower_hz, upper_hz in regions_hz:
        effective_upper = min(upper_hz, nyquist_hz, _MAX_ANALYSIS_HZ)
        if lower_hz >= effective_upper:
            amplitudes.append(0.0)
            continue
        if effective_upper >= nyquist_hz:
            mask = (frequencies_hz >= lower_hz) & (
                frequencies_hz <= effective_upper
            )
        else:
            mask = (frequencies_hz >= lower_hz) & (
                frequencies_hz < effective_upper
            )
        amplitudes.append(math.sqrt(max(0.0, float(np.sum(power[mask])))))
    return tuple(amplitudes)


def _map_semantic_amplitude(
    amplitude: float,
    *,
    reference_level: float,
) -> float:
    """Map a raw semantic amplitude against one shared full-scale reference."""

    safe_amplitude = max(0.0, float(amplitude))
    safe_reference = max(_REFERENCE_MINIMUM, float(reference_level))
    ratio = safe_amplitude / safe_reference
    mapped = ratio / (1.0 + 0.35 * ratio)
    return max(0.0, min(1.0, mapped))


def _positive_spectral_flux_by_region(
    current_raw_spectrum: tuple[float, ...],
    previous_raw_spectrum: tuple[float, ...],
) -> tuple[float, float, float]:
    """Return pre-visual positive spectral change for low/mid/high regions.

    A source-local first frame is a transient priming frame.  It establishes
    the previous raw spectrum but must not reinterpret the whole sustained
    signal as an onset after Source/Seek/Pause lifecycle resets.
    """

    current = np.asarray(current_raw_spectrum, dtype=np.float64)
    if current.size != V2_SPECTRUM_BAND_COUNT:
        return (0.0, 0.0, 0.0)
    previous = np.asarray(previous_raw_spectrum, dtype=np.float64)
    if previous.shape != current.shape:
        return (0.0, 0.0, 0.0)
    positive_change = np.maximum(current - previous, 0.0)
    results: list[float] = []
    for _name, lower_hz, upper_hz in TRANSIENT_FREQUENCY_REGIONS_HZ:
        mask = (_PERCEPTUAL_BAND_CENTERS_HZ >= lower_hz) & (
            _PERCEPTUAL_BAND_CENTERS_HZ < upper_hz
        )
        results.append(
            math.sqrt(max(0.0, float(np.sum(np.square(positive_change[mask])))))
        )
    return (results[0], results[1], results[2])


def _map_transient_flux(value: float, *, reference_level: float) -> float:
    safe_value = max(0.0, float(value))
    safe_reference = max(_FLUX_REFERENCE_MINIMUM, float(reference_level))
    mapped = 1.0 - math.exp(-2.6 * safe_value / safe_reference)
    return max(0.0, min(1.0, mapped))


def _stereo_metrics(channel_samples: np.ndarray) -> tuple[float, float, bool]:
    """Measure genuine stereo balance and Mid/Side width from raw PCM."""

    if channel_samples.ndim != 2 or channel_samples.shape[1] != 2:
        return (0.0, 0.0, False)
    left = channel_samples[:, 0].astype(np.float64, copy=False)
    right = channel_samples[:, 1].astype(np.float64, copy=False)
    left_rms = math.sqrt(max(0.0, float(np.mean(np.square(left)))))
    right_rms = math.sqrt(max(0.0, float(np.mean(np.square(right)))))
    level_sum = left_rms + right_rms
    balance = (right_rms - left_rms) / level_sum if level_sum > 1.0e-12 else 0.0
    mid = (left + right) / math.sqrt(2.0)
    side = (left - right) / math.sqrt(2.0)
    mid_power = max(0.0, float(np.mean(np.square(mid))))
    side_power = max(0.0, float(np.mean(np.square(side))))
    spatial_power = mid_power + side_power
    width = side_power / spatial_power if spatial_power > 1.0e-12 else 0.0
    return (
        max(-1.0, min(1.0, balance)),
        max(0.0, min(1.0, width)),
        True,
    )


def _map_visual_amplitudes(
    amplitudes: np.ndarray | tuple[float, ...],
    *,
    reference_level: float,
    noise_floor: float,
) -> tuple[float, ...]:
    """Map amplitudes through a shared dB range with headroom and soft knee."""

    values = np.asarray(amplitudes, dtype=np.float64)
    if values.size == 0:
        return ()
    values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)
    values = np.maximum(values, 0.0)
    safe_floor = max(_ABSOLUTE_NOISE_FLOOR, float(noise_floor))
    safe_reference = max(safe_floor * 2.0, float(reference_level))
    floor_db = 20.0 * math.log10(_ABSOLUTE_NOISE_FLOOR)
    reference_db = 20.0 * math.log10(safe_reference)
    scale_db = max(6.0, reference_db - floor_db) + _DYNAMIC_HEADROOM_DB
    mapped: list[float] = []
    for amplitude in values:
        if amplitude <= _ABSOLUTE_NOISE_FLOOR:
            mapped.append(0.0)
            continue
        denoised = max(
            _ABSOLUTE_NOISE_FLOOR,
            float(amplitude) - safe_floor * 0.18,
        )
        level_db = 20.0 * math.log10(denoised)
        normalized = max(0.0, (level_db - floor_db) / scale_db)
        compressed = normalized / (1.0 + _DYNAMIC_SOFT_KNEE * normalized)
        mapped.append(max(0.0, min(1.0, compressed**_DYNAMIC_GAMMA)))
    return tuple(mapped)


def map_meter_amplitudes(
    amplitudes: np.ndarray | tuple[float, ...],
) -> tuple[float, ...]:
    """Fixed -60..0 dB amplitude display range, shared by every channel.

    Uses the existing perceptual filter output before adaptive display gain.
    This is a visual transfer of measured amplitudes, not calibrated SPL,
    per-band RMS power, LUFS, or a change to v2's semantic authorities.
    """
    values = np.asarray(amplitudes, dtype=np.float64)
    values = np.nan_to_num(values, nan=0.0, posinf=0.0, neginf=0.0)
    db = 20.0 * np.log10(np.maximum(values, 1.0e-12))
    return tuple(float(x) for x in np.clip((db + 60.0) / 60.0, 0.0, 1.0))
