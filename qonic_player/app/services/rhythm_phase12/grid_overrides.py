"""Read and write only explicit manual overrides, separate from automatic grid evidence."""
import json
from pathlib import Path

MANUAL_DEFAULTS = {"manual": 0, "gridLock": 0, "gridBpm": 0, "gridBar": 0,
                   "gridMeter": 0, "manualPhase": 0}
MANUAL_BOUNDS = {"manual": (0,1), "gridLock": (0,1), "gridBpm": (30000,300000),
                 "gridBar": (-7,7), "gridMeter": (0,7), "manualPhase": (-500,500)}


def initial_manual(grid):
    bpm = grid.diagnostics["base_tempo"] if grid else None
    if bpm is None and grid:
        bpm = next((s["resolved_bpm"] for s in grid.tempo_segments if "resolved_bpm" in s), None)
    return {**MANUAL_DEFAULTS, "gridBpm": round(bpm*1000) if bpm else 120000}


def read_overrides(path: Path, track, grid):
    defaults = initial_manual(grid)
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return defaults
    if record.get("schema_version") != 1 or record.get("source_audio_sha256") != track["sha256"]:
        raise ValueError("人工校准文件与音频身份不一致")
    values = record.get("manual_overrides", {})
    for key,(lo,hi) in MANUAL_BOUNDS.items():
        value = values.get(key, defaults[key])
        if type(value) is not int or not lo <= value <= hi or (key == "gridMeter" and value == 1):
            raise ValueError(f"无效的人工参数：{key}")
        defaults[key] = value
    return defaults


def save_overrides(path, track, settings):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    payload = {"schema_version": 1, "source_audio_sha256": track["sha256"],
               "manual_overrides": {key: settings[key] for key in MANUAL_BOUNDS}}
    temporary.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temporary.replace(path)
