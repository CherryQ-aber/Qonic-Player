"""Persistent rhythm-engine selection. No model imports or cache mutations."""
from __future__ import annotations

from dataclasses import dataclass, asdict
from importlib.util import find_spec
import json
import os
from pathlib import Path
from typing import Mapping

from qonic_player.runtime import layout


@dataclass(frozen=True)
class RhythmEngineConfig:
    engine: str = "phase12"
    interpreter: str = ""
    checkpoint: str = ""

    def encode(self) -> str:
        # A desktop update may move or replace the entire application.
        value = RhythmEngineConfig(self.engine) if layout.packaged else self
        return json.dumps(asdict(value), ensure_ascii=False)

    @classmethod
    def decode(cls, raw: str) -> RhythmEngineConfig:
        data = json.loads(raw)
        if not isinstance(data, dict) or set(data) != {"engine", "interpreter", "checkpoint"}:
            raise ValueError("Invalid rhythm configuration record")
        if any(not isinstance(value, str) for value in data.values()):
            raise ValueError("Invalid rhythm configuration field")
        if data["engine"] not in {"phase12", "librosa"}:
            raise ValueError("Unknown rhythm engine")
        return cls(**data)

    def validated(self) -> RhythmEngineConfig:
        if self.engine not in {"phase12", "librosa"}:
            raise ValueError("未知节奏分析引擎")
        if self.engine == "librosa":
            return self
        if layout.packaged:
            problem = layout.rhythm_problem()
            if problem:
                raise ValueError(problem)
            return RhythmEngineConfig("phase12", str(layout.engine / "python.exe"),
                                      str(layout.engine / "final0.ckpt"))
        interpreter = _file(self.interpreter, "Python 解释器")
        if os.name == "nt" and Path(interpreter).suffix.lower() != ".exe":
            raise ValueError("请选择独立环境中的 python.exe")
        checkpoint = _file(self.checkpoint, "Final0 模型")
        if interpreter == checkpoint:
            raise ValueError("Python 解释器和 Final0 模型不能是同一个文件")
        return RhythmEngineConfig("phase12", interpreter, checkpoint)


def _file(value: str, label: str) -> str:
    try:
        if not value.strip():
            raise ValueError(f"请选择 {label}")
        path = Path(value.strip().strip('"')).expanduser()
        if not path.is_absolute() or not path.is_file():
            raise ValueError(f"找不到{label}，请重新选择文件")
        return str(path.resolve(strict=True))
    except (OSError, RuntimeError) as error:
        raise ValueError(f"无法访问 {label}") from error


@dataclass(frozen=True)
class RhythmStartupSelection:
    config: RhythmEngineConfig
    active_engine: str
    warning: str = ""
    migrate: bool = False

    @property
    def text(self) -> str:
        if self.active_engine == "phase12":
            return "Beat This! / DBN（分析时校验依赖与模型）"
        if self.active_engine == "librosa":
            return "Librosa · 手动选择的兼容引擎"
        return "节奏分析未启用"


def resolve_startup(raw: str, environ: Mapping[str, str]) -> RhythmStartupSelection:
    """Saved choice wins; legacy env pair is a one-time migration source.

    Missing or broken beat-engine configuration NEVER implicitly selects Librosa.
    Keep playback and realtime spectrum usable in the inactive case.
    """
    if raw:
        try:
            config = RhythmEngineConfig.decode(raw)
        except (TypeError, ValueError, RecursionError):
            return RhythmStartupSelection(RhythmEngineConfig(), "inactive",
                                          "节奏引擎配置无效，请在设置中修复")
    else:
        config = RhythmEngineConfig(
            "phase12", environ.get("QONIC_RHYTHM_PYTHON", ""),
            environ.get("QONIC_RHYTHM_FINAL0", ""),
        )
    try:
        valid = config.validated()
    except ValueError as error:
        if layout.packaged:
            return RhythmStartupSelection(config, "inactive", str(error))
        if not raw and not config.interpreter and not config.checkpoint:
            return RhythmStartupSelection(config, "inactive", "尚未配置节奏分析")
        return RhythmStartupSelection(config, "inactive", f"Beat This! 未启用，{error}")
    if valid.engine == "librosa":
        # Keep scientific imports on the analysis worker even when checking an old environment.
        try:
            available = all(find_spec(name) is not None for name in ("librosa", "soundfile"))
        except (ImportError, OSError, ValueError):
            available = False
        if not available:
            return RhythmStartupSelection(valid, "inactive", "缺少 Librosa 或 SoundFile，请按 README 修复项目环境")
        return RhythmStartupSelection(valid, "librosa", "当前使用 Librosa 兼容分析")
    return RhythmStartupSelection(valid, "phase12", migrate=not raw and not layout.packaged)
