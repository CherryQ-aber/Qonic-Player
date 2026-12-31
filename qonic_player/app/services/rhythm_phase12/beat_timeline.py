"""Read-only access to beat timestamps in source-audio seconds."""
from bisect import bisect_left, bisect_right
from dataclasses import dataclass
import json
import math
from pathlib import Path

SOURCES = (("final0", "dbn"), ("final0", "minimal"), ("small0", "dbn"), ("small0", "minimal"))
MODEL_SHA = {
    "final0": "8c328b45f59d8dd3dff219253ff6a8d6482be57d0133a29140e2febbf8eb8331",
    "small0": "6074be2c4d490c5f6101fcc374a1ec72ae93456e23bb6019783b849f5dc7d47b",
}


@dataclass(frozen=True)
class Bracket:
    previous: float | None
    following: float | None
    index: int

    @property
    def interval(self):
        if self.previous is not None and self.following is not None:
            return self.following - self.previous
        return None


@dataclass(frozen=True)
class BeatTimeline:
    beats: tuple[float, ...]
    downbeats: tuple[float, ...]

    def at(self, seconds: float) -> Bracket:
        i = bisect_right(self.beats, seconds)
        return Bracket(self.beats[i - 1] if i else None,
                       self.beats[i] if i < len(self.beats) else None, i - 1)

    def between(self, start: float, end: float) -> range:
        return range(bisect_left(self.beats, start), bisect_right(self.beats, end))


EMPTY = BeatTimeline((), ())


def validate_times(values, duration):
    if not isinstance(values, list):
        raise ValueError("节拍字段必须是秒值数组")
    if any(type(x) not in (int, float) or not math.isfinite(x) or not 0 <= x <= duration for x in values):
        raise ValueError("节拍时间戳含非数值或超出音频时长")
    if any(left >= right for left, right in zip(values, values[1:])):
        raise ValueError("节拍时间戳必须严格递增")
    return tuple(float(value) for value in values)


def read_timeline(root: Path, track: dict, model: str, method: str) -> BeatTimeline:
    path = root / method / model / (track["id"] + ".json")
    row = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(row, dict):
        raise ValueError("节拍文件必须为 JSON 对象")
    expected = {
        "track_id": track["id"], "model": model, "postprocessor": method,
        "source_sha256": track["sha256"], "source_filename": track["filename"],
        "checkpoint_sha256": MODEL_SHA[model], "model_version": "1.1.0", "frame_rate_hz": 50,
    }
    for key, value in expected.items():
        if row.get(key) != value:
            raise ValueError(f"{key} 与节拍数据源不一致")
    duration = row.get("audio_duration_seconds")
    if (type(duration) not in (int, float) or not math.isfinite(duration) or
            abs(duration - track["duration"]) > 1e-6):
        raise ValueError("节拍数据的时长与音频身份记录不一致")
    timeline = BeatTimeline(validate_times(row.get("beats_seconds"), duration),
                            validate_times(row.get("downbeats_seconds"), duration))
    if not set(timeline.downbeats).issubset(timeline.beats):
        raise ValueError("downbeat 必须对应原始 beat")
    return timeline
