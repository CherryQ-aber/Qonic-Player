from __future__ import annotations

from PySide6.QtCore import Property, QObject, Signal

from qonic_player.app.services.audio_analysis import AudioAnalysisService
from qonic_player.domain.audio.visual_analysis import VisualAnalysisState


class VisualAnalysisViewModel(QObject):
    """Read-only Qt projection shared by every future visual consumer."""

    stateChanged = Signal()

    def __init__(
        self,
        service: AudioAnalysisService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._state = service.state
        self._disposed = False
        service.add_listener(self._on_state_changed)

    @Property("QVariantList", notify=stateChanged)
    def spectrum(self) -> list[float]:
        return list(self._state.spectrum)

    @Property("QVariantList", notify=stateChanged)
    def leftSpectrum(self) -> list[float]:  # noqa: N802
        return list(self._state.left_spectrum)

    @Property("QVariantList", notify=stateChanged)
    def rightSpectrum(self) -> list[float]:  # noqa: N802
        return list(self._state.right_spectrum)

    @Property(float, notify=stateChanged)
    def lowFrequencyEnergy(self) -> float:  # noqa: N802
        return self._state.low_frequency_energy

    @Property(float, notify=stateChanged)
    def transientStrength(self) -> float:  # noqa: N802
        return self._state.transient_strength

    @Property(int, notify=stateChanged)
    def audioSourceGeneration(self) -> int:
        return self._state.source_generation

    @Property(float, notify=stateChanged)
    def overallLevel(self) -> float:  # noqa: N802
        return self._state.overall_level

    @Property(bool, notify=stateChanged)
    def analysisActive(self) -> bool:  # noqa: N802
        return self._state.analysis_active

    @Property(float, notify=stateChanged)
    def tempoBpm(self) -> float:  # noqa: N802
        return self._state.tempo_bpm or 0.0

    @Property(int, notify=stateChanged)
    def analysisVersion(self) -> int:  # noqa: N802
        return self._state.analysis_version

    @Property(int, notify=stateChanged)
    def analysisGeneration(self) -> int:  # noqa: N802
        return self._state.analysis_generation

    @Property("QVariantMap", notify=stateChanged)
    def analysisFrame(self) -> dict[str, object]:  # noqa: N802
        return self._state.frame.as_mapping()

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._service.remove_listener(self._on_state_changed)
        self._service.close()

    def _on_state_changed(self, state: VisualAnalysisState) -> None:
        if self._disposed or state == self._state:
            return
        self._state = state
        self.stateChanged.emit()
