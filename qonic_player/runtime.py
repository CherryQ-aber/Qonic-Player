"""Paths shared by the desktop, its renderer and its two analysis workers."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
import os
import shutil
import sys


@dataclass(frozen=True)
class Layout:
    resources: Path
    packaged: bool

    @property
    def home(self):
        return self.resources.parent if self.packaged else self.resources

    @property
    def qml(self):
        return self.resources / "qml"

    @property
    def qt(self):
        return self.home / "player/packages/PySide6"

    @property
    def engine(self):
        return self.home / "engine"

    @property
    def profile(self):
        # A stable, version-independent location distinct from source runs.
        base = Path(os.environ["LOCALAPPDATA"])
        if not base.is_absolute():
            raise OSError("LOCALAPPDATA is unavailable")
        profile = (base / "CherryQ Studio/Qonic Player Desktop").resolve()
        if profile.is_relative_to(self.home) or self.home.is_relative_to(profile):
            raise OSError("Application and user data directories overlap")
        return profile

    def configure(self):
        """Run before importing Qt. The native entry already enforces isolated Python."""
        if not self.packaged:
            return
        if not sys.flags.isolated or not sys.flags.no_site or not sys.dont_write_bytecode:
            raise RuntimeError("Embedded runtime is not isolated")
        for key in tuple(os.environ):
            if key.upper().startswith(("QONIC_", "PYTHON", "QT_", "QTWEBENGINE", "QML", "QSG_", "QQUICK",
                                       "VIRTUAL_ENV", "CONDA_", "NUMBA_", "TORCH_", "FFMPEG_")):
                os.environ.pop(key)
        windows = Path(os.environ["SystemRoot"])
        cache = self.profile / "cache"
        # Keep writable data out of DLL and Python search paths.
        os.chdir(self.home)
        os.environ.update(
            PATH=os.pathsep.join(map(str, (self.qt, self.home / "player", self.home / "media",
                                           windows / "System32", windows))),
            QT_PLUGIN_PATH=str(self.qt / "plugins"),
            QML_IMPORT_PATH=str(self.qt / "qml"),
            QTWEBENGINEPROCESS_PATH=str(self.qt / "QtWebEngineProcess.exe"),
            QTWEBENGINE_RESOURCES_PATH=str(self.qt / "resources"),
            QTWEBENGINE_LOCALES_PATH=str(self.qt / "translations/qtwebengine_locales"),
            QML_DISK_CACHE_PATH=str(cache / "qml"),
            QT_SHADER_CACHE_PATH=str(cache / "shaders"),
            NUMBA_CACHE_DIR=str(cache / "numba"),
            TORCH_HOME=str(cache / "torch"),
        )

    @property
    def video_python(self):
        if self.packaged:
            return self.home / "player/python.exe"
        if getattr(sys, "frozen", False):
            return None
        python = Path(sys.executable)
        return python.with_name("python.exe") if python.name.lower() == "pythonw.exe" else python

    @property
    def ffmpeg(self):
        if self.packaged:
            return self.home / "media/ffmpeg.exe"
        value = os.environ.get("QONIC_VIDEO_FFMPEG") or shutil.which("ffmpeg")
        return Path(value) if value and Path(value).is_absolute() else None

    def video_problem(self):
        if (not self.video_python or not self.video_python.is_file() or
                self.packaged and not (self.resources / "qonic_player/video_worker.pyc").is_file()):
            return "视频工作进程缺失，请检查播放器运行组件。"
        if not self.ffmpeg or not self.ffmpeg.is_file():
            return "缺少 FFmpeg 视频组件，请检查播放器文件。"
        return ""

    def video_command(self, job):
        flags = ["-I"] if self.packaged else []
        return str(self.video_python), [*flags, "-B", "-u", "-X", "utf8", "-m",
                                        "qonic_player.video_worker", str(job)]

    def rhythm_problem(self):
        from qonic_player.app.services.rhythm_phase12.beat_timeline import MODEL_SHA

        try:
            for name in ("python.exe", "python314.dll", "python314._pth", "python314.zip",
                         "packages/torch/lib/torch_cpu.dll",
                         "packages/beat_this/inference.py", "packages/madmom/features/downbeats.py"):
                if not (self.engine / name).is_file():
                    return "节奏分析组件不完整，请重新解压完整程序。播放和实时频谱仍可用。"
            with (self.engine / "final0.ckpt").open("rb") as model:
                if file_digest(model, "sha256").hexdigest() != MODEL_SHA["final0"]:
                    return "Final0 模型校验失败，已停用节奏分析。请重新解压完整程序。"
        except OSError:
            return "无法读取 Final0 模型，已停用节奏分析。请检查完整程序。"
        return ""


# The distribution uses adjacent, sourceless modules in app/. Never infer the
# channel from mutable user settings, PATH, cwd or an optional component's presence.
_module = Path(__file__).resolve()
layout = Layout(_module.parent.parent, _module.name == "runtime.pyc")


def worker(module_file: str, name: str) -> Path:
    return Path(module_file).with_name(name + Path(module_file).suffix)
