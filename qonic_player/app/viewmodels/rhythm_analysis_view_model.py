from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PySide6.QtCore import Property, QObject, Qt, QUrl, Signal, Slot

from qonic_player.app.services.rhythm_analysis import (
    InactiveRhythmAnalysisService,
    RhythmAnalysisService,
)
from qonic_player.domain.audio.rhythm import RhythmPlaybackState


class RhythmAnalysisViewModel(QObject):
    """QML bridge for rhythm facts, source calibration and read-only export."""

    stateChanged = Signal()
    exportChanged = Signal()
    _exportFinished = Signal(int, str)

    def __init__(
        self,
        service: RhythmAnalysisService | InactiveRhythmAnalysisService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._state = service.state
        self._disposed = False
        self._export_feedback = ""
        self._export_busy = False
        self._exports = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rhythm-export")
        self._exportFinished.connect(self._finish_export, Qt.ConnectionType.QueuedConnection)
        service.add_listener(self._on_state_changed)

    @Property(bool, notify=stateChanged)
    def motionV1Enabled(self) -> bool:
        return self._state.backend_id.startswith("beat-this-1.1.0-final0-dbn-resolver-")

    @Property(float, notify=stateChanged)
    def visualPositionSeconds(self) -> float:
        return self._state.visual_position_seconds

    @Property(float, notify=stateChanged)
    def motionV1Scale(self) -> float:
        return self._state.motion_v1_scale

    @Property(bool, notify=stateChanged)
    def available(self) -> bool:
        return self._state.available

    @Property(bool, notify=stateChanged)
    def active(self) -> bool:
        return self._state.active

    @Property(float, notify=stateChanged)
    def tempoBpm(self) -> float:  # noqa: N802
        return self._state.average_tempo_bpm

    @Property(float, notify=stateChanged)
    def beatInterval(self) -> float:  # noqa: N802
        """Compatibility name consumed by MusicCore geometry."""

        return self._state.stable_beat_interval_seconds

    @Property(float, notify=stateChanged)
    def stableBeatInterval(self) -> float:  # noqa: N802
        return self._state.stable_beat_interval_seconds

    @Property(float, notify=stateChanged)
    def stableTempoBpm(self) -> float:  # noqa: N802
        return self._state.stable_tempo_bpm

    @Property(float, notify=stateChanged)
    def localBeatInterval(self) -> float:  # noqa: N802
        return self._state.local_beat_interval_seconds

    @Property(float, notify=stateChanged)
    def localTempoBpm(self) -> float:  # noqa: N802
        return self._state.local_tempo_bpm

    @Property(float, notify=stateChanged)
    def averageTempoBpm(self) -> float:  # noqa: N802
        return self._state.average_tempo_bpm

    @Property(str, notify=stateChanged)
    def tempoDiagnosticStatus(self) -> str:  # noqa: N802
        return self._service.tempo_diagnostic.status

    @Property(str, notify=stateChanged)
    def detectedTempoText(self) -> str:  # noqa: N802
        diagnostic = self._service.tempo_diagnostic
        if diagnostic.status == "analyzing":
            return "分析中…"
        if diagnostic.status == "stable":
            return f"{diagnostic.tempo_bpm:.2f} BPM"
        if diagnostic.status == "variable":
            return f"{diagnostic.minimum_bpm:.2f}–{diagnostic.maximum_bpm:.2f} BPM"
        return "未检测"

    @Property(str, notify=stateChanged)
    def detectedTempoAverageText(self) -> str:  # noqa: N802
        diagnostic = self._service.tempo_diagnostic
        return (
            f"{diagnostic.average_bpm:.2f} BPM"
            if diagnostic.status == "variable"
            else "—"
        )

    @Property(str, notify=stateChanged)
    def detectedTempoStabilityText(self) -> str:  # noqa: N802
        return {
            "stable": "稳定",
            "variable": "波动",
        }.get(self._service.tempo_diagnostic.status, "—")

    @Property(int, notify=stateChanged)
    def beatIndex(self) -> int:  # noqa: N802
        return self._state.beat_index

    @Property(float, notify=stateChanged)
    def phase(self) -> float:
        return self._state.current_beat_phase

    @Property(float, notify=stateChanged)
    def beatPhase(self) -> float:  # noqa: N802
        return self._state.current_beat_phase

    @Property(bool, notify=stateChanged)
    def rhythmActive(self) -> bool:  # noqa: N802
        return self._state.active

    @Property(float, notify=stateChanged)
    def phaseOriginSeconds(self) -> float:  # noqa: N802
        return self._state.phase_origin_seconds

    @Property(float, notify=stateChanged)
    def rhythmActiveFromSeconds(self) -> float:  # noqa: N802
        return self._state.rhythm_active_from_seconds

    @Property(float, notify=stateChanged)
    def timeToNextBeat(self) -> float:  # noqa: N802
        return self._state.time_to_next_beat_seconds

    @Property(float, notify=stateChanged)
    def confidence(self) -> float:
        return self._state.confidence

    @Property(bool, notify=stateChanged)
    def provisional(self) -> bool:
        return self._state.provisional

    @Property(str, notify=stateChanged)
    def backendId(self) -> str:  # noqa: N802
        return self._state.backend_id

    @Property(str, notify=stateChanged)
    def cacheStatus(self) -> str:  # noqa: N802
        return self._state.cache_status

    @Property(int, notify=stateChanged)
    def sourceGeneration(self) -> int:  # noqa: N802
        return self._state.source_generation

    @Property(int, notify=stateChanged)
    def visualSeekGeneration(self) -> int:
        return self._state.visual_seek_generation

    @Property(int, notify=stateChanged)
    def visualProjectionGeneration(self) -> int:
        return self._state.visual_projection_generation

    @Property(bool, notify=stateChanged)
    def visualCalibrationAvailable(self) -> bool:
        return self._state.visual_calibration_available

    @Property(float, notify=stateChanged)
    def visualRate(self) -> float:
        return self._state.visual_rate

    @Property(int, notify=stateChanged)
    def visualParity(self) -> int:
        return self._state.visual_parity

    @Property(int, notify=stateChanged)
    def beatPhaseOffsetMs(self) -> int:
        return self._state.beat_phase_offset_ms

    @Property(int, notify=stateChanged)
    def avSyncOffsetMs(self) -> int:
        return self._state.av_sync_offset_ms

    @Slot(float, int, int, int, int, result=bool)
    def setVisualCalibration(self, rate, parity, phase_ms, av_ms, source_generation):
        setter = getattr(self._service, "set_visual_calibration", None)
        return bool(not self._disposed and setter is not None and
                    setter(rate, parity, phase_ms, av_ms, source_generation))

    @Property(str, notify=stateChanged)
    def trackId(self) -> str:  # noqa: N802
        return self._state.track_id

    @Property(int, notify=stateChanged)
    def analysisVersion(self) -> int:  # noqa: N802
        return self._state.analysis_version

    @property
    def update_busy(self):
        return self._export_busy or getattr(self._service, "update_busy", False)

    @Property(bool, notify=exportChanged)
    def canExportAnalysis(self):
        return (not self._disposed and not self._export_busy
                and getattr(self._service, "can_export", False))

    @Property(str, notify=exportChanged)
    def exportFeedback(self):
        return self._export_feedback

    @Slot("QVariant", int, result=bool)
    def exportAnalysis(self, file_url, source_generation):
        if not self.canExportAnalysis:
            return False
        snapshot = self._service.analysis_snapshot(source_generation)
        if snapshot is None:
            self._export_feedback = "歌曲已切换，请重新选择导出位置"
            self.exportChanged.emit()
            return False
        url = file_url if isinstance(file_url, QUrl) else QUrl(str(file_url))
        target = Path(url.toLocalFile() if url.isLocalFile() else str(file_url))
        self._export_busy = True
        self._export_feedback = "正在导出…"
        self.exportChanged.emit()

        def export():
            try:
                message = snapshot.write(target)
            except FileExistsError:
                message = "文件已存在，请使用新文件名"
            except (OSError, ValueError, TypeError, KeyError):
                message = "导出失败，请检查文件名和保存位置"
            if not self._disposed:
                self._exportFinished.emit(source_generation, message)

        self._exports.submit(export)
        return True

    @Slot(int, str)
    def _finish_export(self, generation, message):
        if self._disposed:
            return
        self._export_busy = False
        self._export_feedback = message if self.sourceGeneration == generation else ""
        self.exportChanged.emit()

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._exports.shutdown(wait=False, cancel_futures=True)
        self._service.remove_listener(self._on_state_changed)
        self._service.close()

    def _on_state_changed(self, state: RhythmPlaybackState) -> None:
        if self._disposed or state == self._state:
            return
        old = self._state
        self._state = state
        if old.source_generation != state.source_generation:
            self._export_feedback = ""
        if old.source_generation != state.source_generation or old.cache_status != state.cache_status:
            self.exportChanged.emit()
        self.stateChanged.emit()
