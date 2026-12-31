"""Audio-domain value objects."""

from qonic_player.domain.audio.analysis_frame import (
    ANALYSIS_CONTRACT_VERSION,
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
from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.domain.audio.rhythm import (
    RHYTHM_ANALYSIS_VERSION,
    BeatTimeline,
    RhythmPlaybackState,
)
from qonic_player.domain.audio.visual_analysis import (
    CANONICAL_SPECTRUM_BAND_COUNT,
    VisualAnalysisState,
    project_legacy_spectrum,
)

__all__ = [
    "ANALYSIS_CONTRACT_VERSION",
    "ENERGY_FREQUENCY_REGIONS_HZ",
    "TRANSIENT_FREQUENCY_REGIONS_HZ",
    "V2_SPECTRUM_BAND_COUNT",
    "AnalysisCapabilities",
    "AnalysisEnergy",
    "AnalysisFrame",
    "AnalysisLevels",
    "AnalysisMetadata",
    "AnalysisSpectrum",
    "AnalysisSpectrumDynamics",
    "AnalysisStereo",
    "AnalysisTransients",
    "AudioOutputDevice",
    "BeatTimeline",
    "CANONICAL_SPECTRUM_BAND_COUNT",
    "DecodedAudioFrame",
    "RHYTHM_ANALYSIS_VERSION",
    "RhythmPlaybackState",
    "VisualAnalysisState",
    "project_legacy_spectrum",
]
