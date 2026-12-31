from __future__ import annotations

from dataclasses import dataclass, field, replace
import math

from qonic_player.domain.audio.analysis_frame import (
    ANALYSIS_CONTRACT_VERSION,
    AnalysisCapabilities,
    AnalysisFrame,
    AnalysisMetadata,
    AnalysisSpectrum,
    normalized_unit,
)


CANONICAL_SPECTRUM_BAND_COUNT = 32
ANALYSIS_VERSION = ANALYSIS_CONTRACT_VERSION


def _normalized_value(value: object) -> float:
    return normalized_unit(value)


def _normalized_tempo(value: object) -> float | None:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return None
    return numeric if math.isfinite(numeric) and numeric > 0.0 else None


def project_legacy_spectrum(
    values: tuple[float, ...],
    *,
    band_count: int = CANONICAL_SPECTRUM_BAND_COUNT,
) -> tuple[float, ...]:
    """Deterministically resample one v2 spectrum for legacy QML consumers."""

    normalized = tuple(_normalized_value(value) for value in values)
    if not normalized or band_count <= 0:
        return ()
    if len(normalized) == band_count:
        return normalized
    if band_count == 1:
        return (max(normalized),)
    if len(normalized) == 1:
        return normalized * band_count
    scale = (len(normalized) - 1) / (band_count - 1)
    projected: list[float] = []
    for index in range(band_count):
        position = index * scale
        lower = int(math.floor(position))
        upper = min(len(normalized) - 1, lower + 1)
        fraction = position - lower
        projected.append(
            normalized[lower] * (1.0 - fraction) + normalized[upper] * fraction
        )
    return tuple(projected)


@dataclass(frozen=True, slots=True)
class VisualAnalysisState:
    spectrum: tuple[float, ...] = ()
    left_spectrum: tuple[float, ...] = ()
    right_spectrum: tuple[float, ...] = ()
    low_frequency_energy: float = 0.0
    transient_strength: float = 0.0
    overall_level: float = 0.0
    analysis_active: bool = False
    tempo_bpm: float | None = None
    frame: AnalysisFrame = field(default_factory=AnalysisFrame)

    def __post_init__(self) -> None:
        """Freeze the only boundary that may publish visual-analysis values.

        QML consumers deliberately receive a finite 0..1 projection.  A bad
        decoder/analyzer frame must degrade to neutral data here instead of
        forcing every future visual component to repeat defensive clamping.
        """

        frame_spectrum = self.frame.spectrum
        mixed_spectrum = tuple(_normalized_value(value) for value in self.spectrum)
        if not mixed_spectrum:
            mixed_spectrum = project_legacy_spectrum(frame_spectrum.mixed)
        left_spectrum = tuple(
            _normalized_value(value) for value in self.left_spectrum
        )
        if not left_spectrum:
            left_spectrum = project_legacy_spectrum(frame_spectrum.left)
        right_spectrum = tuple(
            _normalized_value(value) for value in self.right_spectrum
        )
        if not right_spectrum:
            right_spectrum = project_legacy_spectrum(frame_spectrum.right)
        object.__setattr__(self, "spectrum", mixed_spectrum)
        object.__setattr__(
            self,
            "left_spectrum",
            left_spectrum if left_spectrum else mixed_spectrum,
        )
        object.__setattr__(
            self,
            "right_spectrum",
            right_spectrum if right_spectrum else mixed_spectrum,
        )
        object.__setattr__(
            self, "low_frequency_energy", _normalized_value(self.low_frequency_energy)
        )
        object.__setattr__(
            self, "transient_strength", _normalized_value(self.transient_strength)
        )
        overall_level = _normalized_value(self.overall_level)
        if self.analysis_active and self.frame.levels.available:
            overall_level = self.frame.levels.rms
        object.__setattr__(self, "overall_level", overall_level)
        object.__setattr__(self, "analysis_active", bool(self.analysis_active))
        object.__setattr__(self, "tempo_bpm", _normalized_tempo(self.tempo_bpm))
        capabilities = self.frame.capabilities
        if self.analysis_active:
            capabilities = replace(
                capabilities,
                spectrum=capabilities.spectrum or bool(mixed_spectrum),
                legacy_dynamics=True,
            )
        authoritative_spectrum = frame_spectrum
        if not authoritative_spectrum.mixed and mixed_spectrum:
            authoritative_spectrum = AnalysisSpectrum(
                mixed=mixed_spectrum,
                left=left_spectrum if left_spectrum else mixed_spectrum,
                right=right_spectrum if right_spectrum else mixed_spectrum,
            )
        object.__setattr__(
            self,
            "frame",
            replace(
                self.frame,
                spectrum=authoritative_spectrum,
                capabilities=capabilities,
            ),
        )

    @property
    def analysis_version(self) -> int:
        return self.frame.metadata.analysis_version

    @property
    def analysis_generation(self) -> int:
        return self.frame.metadata.generation

    @property
    def source_generation(self) -> int:
        return self.frame.metadata.source_generation

    @classmethod
    def neutral(
        cls,
        *,
        analysis_generation: int = 0,
        source_generation: int | None = None,
    ) -> "VisualAnalysisState":
        return cls(
            frame=AnalysisFrame(
                capabilities=AnalysisCapabilities(),
                metadata=AnalysisMetadata(
                    generation=analysis_generation,
                    source_generation=source_generation or 0,
                ),
            )
        )
