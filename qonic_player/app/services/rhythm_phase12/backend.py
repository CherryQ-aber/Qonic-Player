"""Cancellable Final0/DBN resolver."""
from __future__ import annotations

from contextlib import contextmanager
import json
import logging
import math
import os
from pathlib import Path
import subprocess
import tempfile
import time

from qonic_player.runtime import worker
from qonic_player.domain.audio.rhythm import BeatTimeline
from qonic_player.app.services.rhythm_backend import RhythmAnalysisError
from .beat_grid_resolver import VERSION, WINDOW, prefer_slower_triplet
from .beat_timeline import MODEL_SHA, validate_times


@contextmanager
def _sidecar_directory():
    folder = tempfile.TemporaryDirectory(prefix="qonic-rhythm-")
    try:
        yield folder.name
    finally:
        # On Windows the venv launcher can exit just before its child releases
        # the inherited log handle. Only retry that sharing violation, off GUI.
        for delay in (0.01, 0.02, 0.04, 0.08, None):
            try:
                folder.cleanup()
                break
            except PermissionError as error:
                if getattr(error, "winerror", None) != 32 or delay is None:
                    raise
                time.sleep(delay)


class ResolvedRhythmBackend:
    backend_id = "beat-this-1.1.0-final0-dbn-resolver-" + VERSION
    verify_cache_in_worker = True

    def __init__(self, interpreter, checkpoint):
        self.interpreter = Path(interpreter).resolve()
        self.checkpoint = Path(checkpoint).resolve()

    def analyze(self, track, cancel_event=None):
        started = time.monotonic()
        audio = Path(track.file_path).resolve()
        if not all(p.is_file() for p in (audio, self.interpreter, self.checkpoint)):
            raise RhythmAnalysisError("Missing audio, sidecar interpreter or checkpoint")
        identity = audio.stat()
        if cancel_event is not None and cancel_event.is_set():
            raise RhythmAnalysisError("Rhythm analysis cancelled")
        with _sidecar_directory() as tmp:
            output = Path(tmp) / "grid.json"
            with (Path(tmp) / "sidecar.log").open("wb") as stream:
                child = subprocess.Popen(
                    [str(self.interpreter), "-I", "-B", str(worker(__file__, "sidecar")),
                     str(audio), str(self.checkpoint), str(output)],
                    stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                try:
                    while child.poll() is None:
                        if cancel_event is not None and cancel_event.wait(.1):
                            raise RhythmAnalysisError("Rhythm analysis cancelled")
                        if cancel_event is None:
                            time.sleep(.1)
                        if time.monotonic() - started > 600:
                            raise RhythmAnalysisError("Rhythm analysis timed out")
                finally:
                    if child.poll() is None:
                        child.kill()
                    child.wait()
            if child.returncode != 0 or not output.is_file():
                with (Path(tmp) / "sidecar.log").open("rb") as stream:
                    stream.seek(max(0, stream.seek(0, os.SEEK_END) - 4096))
                    detail = stream.read().decode("utf-8", errors="replace").strip()
                raise RhythmAnalysisError(f"Isolated Beat This!/DBN analysis failed (exit {child.returncode}): {detail}")
            payload = json.loads(output.read_text(encoding="utf-8"))
        current = audio.stat()
        if (identity.st_size, identity.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
            raise RhythmAnalysisError("Audio changed during analysis")
        if cancel_event is not None and cancel_event.is_set():
            raise RhythmAnalysisError("Rhythm analysis cancelled")
        payload["source_file_size"] = identity.st_size
        payload["source_modified_ns"] = identity.st_mtime_ns
        return timeline_from_payload(track.track_id, payload, time.monotonic() - started)


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Expected finite JSON number")
    return value


def timeline_from_payload(track_id, payload, elapsed=0.0):
    if (payload["schema_version"] != 1 or payload["resolver_version"] != VERSION or payload["source_model"] != "final0"
            or payload["source_postprocessor"] != "dbn"
            or payload["checkpoint_sha256"] != MODEL_SHA["final0"]):
        raise ValueError("Unexpected rhythm analysis identity")
    digest = payload["source_audio_sha256"]
    if not isinstance(digest, str) or len(digest) != 64 or any(ch not in '0123456789abcdef' for ch in digest):
        raise ValueError("Invalid audio SHA-256")
    duration = _number(payload["audio_duration_seconds"])
    if not math.isfinite(duration) or duration <= 0:
        raise ValueError("Invalid duration")
    raw = validate_times(payload["raw_beats_seconds"], duration)
    down = validate_times(payload["raw_downbeats_seconds"], duration)
    if len(raw) < 2 or not set(down).issubset(raw):
        raise ValueError("Invalid raw downbeats")
    beats = validate_times([p["timestamp_seconds"] for p in payload["resolved_beats"]], duration)
    bars = validate_times(payload["resolved_downbeats"], duration)
    if len(beats) < 2 or not set(bars).issubset(beats):
        raise ValueError("Invalid resolved timeline")
    regions = payload["reliability_regions"]
    if not isinstance(regions, list) or len(regions) != math.ceil(duration / WINDOW):
        raise ValueError("Invalid reliability region count")
    for i, r in enumerate(regions):
        if (not math.isclose(_number(r["start_seconds"]), i * WINDOW, abs_tol=1e-6)
                or not math.isclose(_number(r["end_seconds"]), min(duration, (i + 1) * WINDOW), abs_tol=1e-6)):
            raise ValueError("Invalid reliability region boundaries")
        for name in ("tempo_reliability", "beat_phase_reliability"):
            if not 0 <= _number(r[name]) <= 1:
                raise ValueError("Invalid reliability")
    # Recompute only stale fixed grids affected by the triplet tie-break.
    if payload.get("grid_type") == "fixed" and prefer_slower_triplet(payload.get("tempo_candidates", ())):
        raise ValueError("Stale triple-tempo grid")
    base_tempo = payload["diagnostics"].get("base_tempo")
    if base_tempo is not None and _number(base_tempo) < 0:
        raise ValueError("Invalid base tempo")
    return BeatTimeline(track_id=track_id, backend_id=ResolvedRhythmBackend.backend_id,
                        beat_times_seconds=beats,
                        average_tempo_bpm=float(base_tempo or 0),
                        confidence=min(float(r["beat_phase_reliability"]) for r in regions),
                        timeline_duration_seconds=duration, analysis_duration_seconds=elapsed,
                        phase_origin_seconds=beats[0], rhythm_active_from_seconds=0.0,
                        resolved_grid=payload)


def configured_backend():
    interpreter = os.environ.get("QONIC_RHYTHM_PYTHON")
    checkpoint = os.environ.get("QONIC_RHYTHM_FINAL0")
    if interpreter and checkpoint:
        return ResolvedRhythmBackend(interpreter, checkpoint)
    if interpreter or checkpoint:
        logging.getLogger(__name__).warning("Beat analysis disabled: both sidecar settings are required")
    return None
