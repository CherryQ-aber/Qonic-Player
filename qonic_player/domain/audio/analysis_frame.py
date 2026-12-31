from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import Any


ANALYSIS_CONTRACT_VERSION = 2
V2_SPECTRUM_BAND_COUNT = 48
ENERGY_FREQUENCY_REGIONS_HZ = (
    ("sub", 20.0, 70.0),
    ("bass", 70.0, 250.0),
    ("mid", 250.0, 4_000.0),
    ("high", 4_000.0, 20_000.0),
)
TRANSIENT_FREQUENCY_REGIONS_HZ = (
    ("low", 20.0, 250.0),
    ("mid", 250.0, 4_000.0),
    ("high", 4_000.0, 20_000.0),
)


def normalized_unit(value: object) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    if not math.isfinite(numeric):
        return 0.0
    return max(0.0, min(1.0, numeric))


def _normalized_non_negative(value: object) -> float:
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    return max(0.0, numeric) if math.isfinite(numeric) else 0.0


def _normalized_identity(value: object) -> int:
    try:
        numeric = int(value)
    except (TypeError, ValueError, OverflowError):
        return 0
    return max(0, numeric)


@dataclass(frozen=True, slots=True)
class AnalysisSpectrum:
    mixed: tuple[float, ...] = ()
    left: tuple[float, ...] = ()
    right: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        mixed = tuple(normalized_unit(value) for value in self.mixed)
        left = tuple(normalized_unit(value) for value in self.left)
        right = tuple(normalized_unit(value) for value in self.right)
        object.__setattr__(self, "mixed", mixed)
        object.__setattr__(self, "left", left if left else mixed)
        object.__setattr__(self, "right", right if right else mixed)


@dataclass(frozen=True, slots=True)
class AnalysisSpectrumDynamics:
    """Time-based per-band dynamics derived from the v2 instantaneous spectrum."""

    fast: AnalysisSpectrum = field(default_factory=AnalysisSpectrum)
    slow: AnalysisSpectrum = field(default_factory=AnalysisSpectrum)
    available: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "available", bool(self.available))


@dataclass(frozen=True, slots=True)
class AnalysisLevels:
    """Authoritative v2 level and temporal-dynamics snapshot."""

    rms: float = 0.0
    peak: float = 0.0
    fast: float = 0.0
    slow: float = 0.0
    available: bool = False

    def __post_init__(self) -> None:
        for name in ("rms", "peak", "fast", "slow"):
            object.__setattr__(self, name, normalized_unit(getattr(self, name)))
        object.__setattr__(self, "available", bool(self.available))


@dataclass(frozen=True, slots=True)
class AnalysisEnergy:
    """Reserved independent energy fields; legacy bass ratio is not reused."""

    sub: float = 0.0
    bass: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    available: bool = False

    def __post_init__(self) -> None:
        for name in ("sub", "bass", "mid", "high"):
            object.__setattr__(self, name, normalized_unit(getattr(self, name)))
        object.__setattr__(self, "available", bool(self.available))


@dataclass(frozen=True, slots=True)
class AnalysisTransients:
    """Reserved band-transient fields; legacy positive RMS delta stays separate."""

    low: float = 0.0
    mid: float = 0.0
    high: float = 0.0
    available: bool = False

    def __post_init__(self) -> None:
        for name in ("low", "mid", "high"):
            object.__setattr__(self, name, normalized_unit(getattr(self, name)))
        object.__setattr__(self, "available", bool(self.available))


@dataclass(frozen=True, slots=True)
class AnalysisStereo:
    width: float = 0.0
    balance: float = 0.0
    available: bool = False

    def __post_init__(self) -> None:
        object.__setattr__(self, "width", normalized_unit(self.width))
        try:
            balance = float(self.balance)
        except (TypeError, ValueError):
            balance = 0.0
        if not math.isfinite(balance):
            balance = 0.0
        object.__setattr__(self, "balance", max(-1.0, min(1.0, balance)))
        object.__setattr__(self, "available", bool(self.available))


@dataclass(frozen=True, slots=True)
class AnalysisCapabilities:
    spectrum: bool = False
    legacy_dynamics: bool = False
    levels: bool = False
    dynamics: bool = False
    energy: bool = False
    transients: bool = False
    stereo: bool = False
    rhythm: bool = False

    def __post_init__(self) -> None:
        for name in (
            "spectrum",
            "legacy_dynamics",
            "levels",
            "dynamics",
            "energy",
            "transients",
            "stereo",
            "rhythm",
        ):
            object.__setattr__(self, name, bool(getattr(self, name)))


@dataclass(frozen=True, slots=True)
class AnalysisMetadata:
    generation: int = 0
    source_generation: int = 0
    frame_index: int = 0
    timestamp_seconds: float = 0.0
    analysis_version: int = field(default=ANALYSIS_CONTRACT_VERSION, init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "generation", _normalized_identity(self.generation))
        object.__setattr__(
            self, "source_generation", _normalized_identity(self.source_generation)
        )
        object.__setattr__(self, "frame_index", _normalized_identity(self.frame_index))
        object.__setattr__(
            self,
            "timestamp_seconds",
            _normalized_non_negative(self.timestamp_seconds),
        )


@dataclass(frozen=True, slots=True)
class AnalysisFrame:
    """Immutable Audio Analysis v2 snapshot shared by all visual consumers."""

    spectrum: AnalysisSpectrum = field(default_factory=AnalysisSpectrum)
    spectrum_dynamics: AnalysisSpectrumDynamics = field(
        default_factory=AnalysisSpectrumDynamics
    )
    levels: AnalysisLevels = field(default_factory=AnalysisLevels)
    energy: AnalysisEnergy = field(default_factory=AnalysisEnergy)
    transients: AnalysisTransients = field(default_factory=AnalysisTransients)
    stereo: AnalysisStereo = field(default_factory=AnalysisStereo)
    capabilities: AnalysisCapabilities = field(default_factory=AnalysisCapabilities)
    metadata: AnalysisMetadata = field(default_factory=AnalysisMetadata)
    # Optional presentation-only fixed-reference meter; empty on legacy/neutral frames.
    meter_spectrum: AnalysisSpectrum = field(default_factory=AnalysisSpectrum)
    meter_slow_spectrum: AnalysisSpectrum = field(default_factory=AnalysisSpectrum)
    # Optional instantaneous linear spectrum for the osu scene only; no adaptive envelope.
    osu_linear_spectrum: tuple[float, ...] = ()
    osu_channel_peaks: tuple[float, ...] = ()

    def __post_init__(self) -> None:
        object.__setattr__(self, "osu_linear_spectrum", tuple(normalized_unit(v) for v in self.osu_linear_spectrum))
        object.__setattr__(self, "osu_channel_peaks", tuple(normalized_unit(v) for v in self.osu_channel_peaks))

    def as_mapping(self) -> dict[str, Any]:
        """Return a QML-safe value snapshot without exposing mutable state."""

        return {
            "spectrum": {
                "mixed": list(self.spectrum.mixed),
                "left": list(self.spectrum.left),
                "right": list(self.spectrum.right),
            },
            "osuLinearSpectrum": list(self.osu_linear_spectrum),
            "osuChannelPeaks": list(self.osu_channel_peaks),
            "meterSpectrum": {
                "mixed": list(self.meter_spectrum.mixed),
                "left": list(self.meter_spectrum.left),
                "right": list(self.meter_spectrum.right),
            },
            "meterSlowSpectrum": {
                "mixed": list(self.meter_slow_spectrum.mixed),
                "left": list(self.meter_slow_spectrum.left),
                "right": list(self.meter_slow_spectrum.right),
            },
            "spectrumDynamics": {
                "fast": {
                    "mixed": list(self.spectrum_dynamics.fast.mixed),
                    "left": list(self.spectrum_dynamics.fast.left),
                    "right": list(self.spectrum_dynamics.fast.right),
                },
                "slow": {
                    "mixed": list(self.spectrum_dynamics.slow.mixed),
                    "left": list(self.spectrum_dynamics.slow.left),
                    "right": list(self.spectrum_dynamics.slow.right),
                },
                "available": self.spectrum_dynamics.available,
            },
            "levels": {
                "rms": self.levels.rms,
                "peak": self.levels.peak,
                "fast": self.levels.fast,
                "slow": self.levels.slow,
                "available": self.levels.available,
            },
            "energy": {
                "sub": self.energy.sub,
                "bass": self.energy.bass,
                "mid": self.energy.mid,
                "high": self.energy.high,
                "available": self.energy.available,
            },
            "transients": {
                "low": self.transients.low,
                "mid": self.transients.mid,
                "high": self.transients.high,
                "available": self.transients.available,
            },
            "stereo": {
                "width": self.stereo.width,
                "balance": self.stereo.balance,
                "available": self.stereo.available,
            },
            "capabilities": {
                "spectrum": self.capabilities.spectrum,
                "legacyDynamics": self.capabilities.legacy_dynamics,
                "levels": self.capabilities.levels,
                "dynamics": self.capabilities.dynamics,
                "energy": self.capabilities.energy,
                "transients": self.capabilities.transients,
                "stereo": self.capabilities.stereo,
                "rhythm": self.capabilities.rhythm,
            },
            "metadata": {
                "analysisVersion": self.metadata.analysis_version,
                "generation": self.metadata.generation,
                "sourceGeneration": self.metadata.source_generation,
                "frameIndex": self.metadata.frame_index,
                "timestampSeconds": self.metadata.timestamp_seconds,
            },
        }
