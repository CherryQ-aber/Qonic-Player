"""Read-only export of a verified, generation-bound analysis snapshot."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import hashlib
import json
import os
from pathlib import Path
import tempfile
from threading import Event

from qonic_player.app.services.rhythm_phase12.motion_adapter import VisualCalibration
from qonic_player.app.services.rhythm_phase12.source_identity import delivery_matches
from qonic_player.app.services.rhythm_tempo_diagnostics import RhythmTempoDiagnostic
from qonic_player.domain.audio.rhythm import BeatTimeline, RhythmPlaybackState
from qonic_player.domain.media.track import Track


@dataclass(frozen=True)
class AnalysisSnapshot:
    track: Track
    timeline: BeatTimeline
    state: RhythmPlaybackState
    diagnostic: RhythmTempoDiagnostic
    calibration: VisualCalibration | None
    cancelled: Event

    def current(self):
        return (not self.cancelled.is_set()
                and delivery_matches(self.track.file_path, self.timeline.verified_source))

    def document(self):
        # Explicit fields only: never serialize paths, runtime verification tokens,
        # private identifiers or arbitrary sidecar/engine diagnostics.
        track, timeline = self.track, self.timeline
        source = {key: getattr(track, key) for key in (
            "format_name", "codec", "duration_ms", "sample_rate_hz", "bit_depth",
            "bitrate_bps", "channels") if getattr(track, key)}
        source["file_size_bytes"] = Path(track.file_path).stat().st_size
        engine = dict(backend_id=timeline.backend_id, analysis_version=timeline.analysis_version)
        result = dict(
            average_tempo_bpm=timeline.average_tempo_bpm,
            beat_times_seconds=timeline.beat_times_seconds,
            phase_origin_seconds=timeline.phase_origin_seconds,
            rhythm_active_from_seconds=timeline.rhythm_active_from_seconds,
            duration_seconds=timeline.timeline_duration_seconds,
            tempo_diagnostic={k: v for k, v in asdict(self.diagnostic).items() if v},
        )
        output = dict(schema_version=1, song=dict(title=track.title, artist=track.artist),
                      source=source, engine=engine, status=self.state.cache_status, analysis=result)
        grid = timeline.resolved_grid
        if grid:
            source["sha256"] = grid["source_audio_sha256"]
            for key in ("source_model", "source_postprocessor", "checkpoint_sha256", "resolver_version"):
                engine[key] = grid[key]
            result["raw_beats_seconds"] = grid["raw_beats_seconds"]
            result["raw_downbeats_seconds"] = grid["raw_downbeats_seconds"]
            result["resolved_downbeats_seconds"] = grid["resolved_downbeats"]
            if grid.get("grid_type") in ("fixed", "segmented", "adaptive"):
                result["grid_type"] = grid["grid_type"]
            result["reliability_regions"] = [
                {k: r[k] for k in ("start_seconds", "end_seconds", "beat_phase_reliability",
                                    "tempo_reliability")} for r in grid["reliability_regions"]]
            result["resolver_diagnostics"] = {
                k: v for k, v in grid["diagnostics"].items()
                if k in ("raw_beats", "raw_downbeats", "grid_beats", "inferred", "uncertain",
                         "rejected_observations", "base_tempo", "metrical_ambiguity")
                and isinstance(v, (int, float, bool))}
        else:
            with Path(track.file_path).open("rb") as audio:
                source["sha256"] = hashlib.file_digest(audio, "sha256").hexdigest()
            result["timeline_confidence"] = timeline.confidence
        if self.calibration is not None:
            output["visual_calibration"] = asdict(self.calibration)
            if self.state.stable_tempo_bpm > 0:
                output["visual_calibration"]["stable_tempo_bpm"] = self.state.stable_tempo_bpm
        return output

    def write(self, target: Path):
        """Publish complete JSON exclusively, checking the source again at publication."""
        if not target.is_absolute() or target.suffix.lower() != ".json" or ":" in target.name:
            return "请选择本地 JSON 文件"
        if target.exists():
            return "文件已存在，请使用新文件名"
        if not self.current():
            return "音源已变化，请重新加载歌曲"
        stream = tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=target.parent,
                                             delete=False)
        temporary = Path(stream.name)
        try:
            with stream:
                json.dump(self.document(), stream, ensure_ascii=False, allow_nan=False, indent=2)
            if not self.current():
                return "音源已变化，导出已取消"
            if os.name == "nt":
                # Windows rename fails if the chosen name appeared since selection.
                temporary.rename(target)
                temporary = None
            else:
                os.link(temporary, target)
            return "分析结果已导出"
        finally:
            if temporary is not None:
                temporary.unlink(missing_ok=True)
