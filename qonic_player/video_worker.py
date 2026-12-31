"""Isolated, muted QML renderer for Windows."""
import json
import math
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QCoreApplication, QEvent, QObject, QSettings, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QImage
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

from qonic_player.bootstrap.application import create_catalog_view_model
from qonic_player.bootstrap.quick_controls_style import configure_quick_controls_style
from qonic_player.bootstrap import visual_shader_assets as assets
from qonic_player.playback.backends.qt_media_backend import QtMediaBackend
from qonic_player.app.services.rhythm_phase12.backend import configured_backend, ResolvedRhythmBackend
from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.presentation_state import AppPresentationState
from qonic_player.app.services.rhythm_analysis import InactiveRhythmAnalysisService
from qonic_player.app.services.desktop_window import DesktopRect
from qonic_player.app.viewmodels.desktop_view_model import DesktopViewModel
from qonic_player.app.viewmodels.library_view_model import LibraryViewModel
from qonic_player.app.viewmodels.player_view_model import PlayerViewModel
from qonic_player.app.viewmodels.presentation_view_model import PresentationViewModel
from qonic_player.app.viewmodels.settings_view_model import SettingsViewModel
from qonic_player.app.viewmodels.visual_analysis_view_model import VisualAnalysisViewModel
from qonic_player.app.viewmodels.rhythm_analysis_view_model import RhythmAnalysisViewModel
from qonic_player.integration.command_handler import QonicIntegrationCommandHandler
from qonic_player.integration.view_model import QonicEcosystemViewModel
from qonic_player.library.service import LibraryService
from qonic_player.settings.service import SettingsService

from qonic_player.runtime import layout

QML_ROOT = layout.qml


def report(percent, message):
    print("VIDEO " + json.dumps([percent, message]), flush=True)


def run(app, root, config, rhythm_backend):
    QStandardPaths.setTestModeEnabled(True)
    prefs = QSettings(str(root / "settings.ini"), QSettings.IniFormat)
    settings = SettingsService(prefs)
    settings.set_environment("awakening", "off")
    backend = QtMediaBackend()
    controller = PlaybackController(backend)
    service = LibraryService(root / "library.sqlite3", root / "artwork-cache")
    desktop = DesktopViewModel(settings)
    place_offscreen(app, desktop)
    backend._audio_output.setMuted(True)
    from qonic_player.app.services.audio_analysis import RealtimeAudioAnalysisService
    from qonic_player.app.services.session_resources import SessionResources
    live_analysis = RealtimeAudioAnalysisService(backend, controller)
    rhythm = InactiveRhythmAnalysisService()
    if rhythm_backend is not None:
        from qonic_player.app.services.rhythm_analysis import RhythmAnalysisService
        from qonic_player.app.services.rhythm_cache import RhythmAnalysisCache
        rhythm = RhythmAnalysisService(controller, rhythm_backend, RhythmAnalysisCache(root / "beats.sqlite3"))
    models = dict(
        playerViewModel=PlayerViewModel(controller, settings),
        presentationViewModel=PresentationViewModel(
            AppPresentationState(), reduced_motion_provider=lambda: False),
        libraryViewModel=LibraryViewModel(service, controller),
        settingsViewModel=SettingsViewModel(settings),
        ecosystemViewModel=QonicEcosystemViewModel(QonicIntegrationCommandHandler(controller)),
        desktopViewModel=desktop,
        visualAnalysisViewModel=VisualAnalysisViewModel(live_analysis),
        rhythmAnalysisViewModel=RhythmAnalysisViewModel(rhythm),
        externalCatalog=create_catalog_view_model(controller, backend, settings),
    )
    engine = QQmlApplicationEngine()
    if models["externalCatalog"].account:
        engine.addImageProvider("qonicaccount", models["externalCatalog"].account.images)
    SessionResources(engine, controller.online, models["libraryViewModel"], models["playerViewModel"],
                     models["externalCatalog"])
    if rhythm_backend is not None:
        rhythm.bind_online(controller.online)

    try:
        context = engine.rootContext()
        for name, model in models.items():
            context.setContextProperty(name, model)
        engine.addImportPath(str(QML_ROOT))
        for name, group in {
            "Shader": assets.SHADERS, "Environment": assets.ENVIRONMENT_SHADERS,
            "RecordOpening": assets.RECORD_OPENING_SHADERS,
            "LibraryGlass": assets.LIBRARY_SHADERS, "Nexus": assets.NEXUS_SHADERS,
            "Aether": assets.AETHER_SHADERS, "Rave": assets.RAVE_SHADERS,
            "Echo": assets.ECHO_CORE_SHADERS, "EchoDeep": assets.ECHO_DEEP_SHADERS,
            "EchoStudy": assets.ECHO_STUDY_SHADERS, "EchoWorld": assets.ECHO_WORLD_SHADERS,
            "EchoBeach": assets.ECHO_BEACH_SHADERS,
        }.items():
            key = "qonicShaderAssetsReady" if name == "Shader" else f"qonic{name}Ready"
            context.setContextProperty(key, assets.shader_assets_ready(QML_ROOT / "shaders", group))
        engine.load(QUrl.fromLocalFile(str(QML_ROOT / "App.qml")))
        if not engine.rootObjects():
            raise RuntimeError("无法加载播放器界面")
        return record(app, engine.rootObjects()[0], models, controller, service, backend, root, config)
    finally:
        for window in engine.rootObjects():
            window.hide()
            window.deleteLater()
        engine.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
        models["ecosystemViewModel"].close()
        for model in reversed(list(models.values())):
            if hasattr(model, "dispose"):
                model.dispose()
        if live_analysis:
            live_analysis.close()
        controller.close()
        service.close()


def place_offscreen(app, desktop):
    left = min(screen.geometry().left() for screen in app.screens()) - 5000
    desktop._screen_rects = lambda: (DesktopRect(left, 0, 2400, 1400, "export"),)
    sync = desktop.syncFullWindowSurface

    def place(window):
        if not window.isVisible():
            window.setFlags(Qt.Tool | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus
                            | Qt.WindowTransparentForInput)
        sync(window)

    desktop.syncFullWindowSurface = place


def check_cancel(root):
    if (root / "cancel").exists():
        raise InterruptedError("已取消")


def wait_for(root, predicate, timeout, reason):
    deadline = time.monotonic() + timeout
    while not predicate():
        check_cancel(root)
        if time.monotonic() > deadline:
            raise RuntimeError(reason)
        QApplication.processEvents()
        time.sleep(.008)


def record(app, window, models, controller, library, backend, root, config):
    def safe():
        if not backend._audio_output.isMuted() or any(
            window.geometry().intersects(screen.geometry()) for screen in app.screens()
        ):
            raise RuntimeError("未能隔离播放器窗口或静音，已停止")

    wait_for(root, window.isVisible, 8, "后台窗口启动失败")
    safe()
    ratio = window.devicePixelRatio()
    window.resize(round(1920 / ratio), round(1080 / ratio))
    path = Path(config["song"])
    track, art = library.read_metadata_async(path).result(timeout=20)
    stat = path.stat()
    library.repository.add_individual_tracks([(track, art, stat.st_size, stat.st_mtime_ns)])
    if not controller.play_from_collection([track], track.track_id):
        raise RuntimeError("歌曲无法播放")
    wait_for(root, lambda: backend.get_position() > 0, 12, "无法解码音频")
    duration = backend.get_duration() or track.duration_ms
    if duration <= 0:
        raise RuntimeError("无法读取歌曲时长")
    controller.pause()
    settings = models["settingsViewModel"]
    settings.setVisualPreset(config["theme"])
    if config["theme"] not in ("echo", "rave"):
        settings.setEnvironment("kind", config["scene"])
    settings.setLyricScale(config["scale"])
    stage = window.findChild(QObject, "stagePresentation")
    if stage.property("immersive") != bool(config["immersive"]):
        stage.toggle()
    report(1, "正在加载主题和节拍…")
    ready = time.monotonic() + 4
    rhythm = models["rhythmAnalysisViewModel"]
    wait_for(root, lambda: time.monotonic() >= ready and (
        rhythm.available or rhythm.cacheStatus == "failed" or not config["beats"]
    ), max(100, duration / 1000), "节拍分析超时")
    has_beats = rhythm.available
    controller.seek(0)
    wait_for(root, lambda: backend.get_position() < 100, 5, "无法返回歌曲开头")
    safe()
    if settings.visualPreset != config["theme"] or stage.property("immersive") != bool(config["immersive"]):
        raise RuntimeError("选定主题或显示模式不可用")
    if config["theme"] not in ("echo", "rave") and settings.environment["kind"] != config["scene"]:
        raise RuntimeError("未能应用所选背景")
    seconds = min(config["seconds"] or duration / 1000, duration / 1000)
    folder = Path(config["folder"])
    name = f"{path.stem[:100]} - {config['theme']} - {datetime.now():%Y%m%d-%H%M%S}.mp4"
    target = folder / name
    with tempfile.TemporaryDirectory(prefix=".qonic-", dir=folder) as scratch:
        temp = Path(scratch) / "video.mp4"
        duplicates, longest = encode(root, config, temp, seconds, window, controller, backend, safe)
        check_cancel(root)
        # Windows rename fails if the destination has been created in the meantime.
        publish(temp, target)
    note = "" if has_beats else " · 未获得节拍分析"
    burst = f"（最长连续补 {longest} 帧）" if duplicates else ""
    return f"已保存 {name} · 重复帧 {duplicates}{burst}{note}"


def publish(temp, target):
    if target.exists():
        raise FileExistsError(target.name)
    temp.rename(target)


def encode(root, config, temp, seconds, window, controller, backend, safe):
    ffmpeg = config["ffmpeg"]
    flags = subprocess.CREATE_NO_WINDOW
    try:
        probe = subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=s=1920x1080",
                                "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-"],
                               creationflags=flags, timeout=12)
        hardware = probe.returncode == 0
    except subprocess.TimeoutExpired:
        hardware = False
    codec = (["h264_nvenc", "-preset", "p5", "-rc", "constqp", "-qp", "16"]
             if hardware else ["libx264", "-preset", "veryfast", "-crf", "17"])
    args = [ffmpeg, "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "bgra",
            "-s", "1920x1080", "-r", "60", "-i", "-", "-i", config["song"],
            "-map", "0:v", "-map", "1:a:0", "-map_metadata", "-1", "-t", str(seconds),
            "-c:v", *codec, "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "320k",
            "-movflags", "+faststart", str(temp)]
    frames = queue.Queue(16)
    proc = subprocess.Popen(args, stdin=subprocess.PIPE, creationflags=flags)

    def write():
        with proc.stdin:
            while (image := frames.get()) is not None:
                proc.stdin.write(image.constBits())

    thread = threading.Thread(target=write, daemon=True)
    thread.start()
    try:
        total = math.ceil(seconds * 60)
        controller.play()
        start = time.perf_counter()
        index = repeated = longest = 0
        while index < total:
            delay = start + index / 60 - time.perf_counter()
            if delay > .005:
                time.sleep(delay - .004)
            QApplication.processEvents()
            safe()
            if index % 10 == 0:
                check_cancel(root)
            if proc.poll() is not None or not thread.is_alive():
                raise RuntimeError("编码器中断，请检查磁盘空间和 FFmpeg")
            image = window.grabWindow().convertToFormat(QImage.Format_ARGB32)
            if (image.width(), image.height()) != (1920, 1080):
                raise RuntimeError("显示缩放变化，无法保持 1080p")
            # Preserve the audio timeline even when the GPU misses a deadline.
            last = min(total - 1, max(index, int((time.perf_counter() - start) * 60 - .6)))
            repeated += last - index
            longest = max(longest, last - index)
            while index <= last:
                if index % 60 == 0:
                    check_cancel(root)
                    if abs(backend.get_position() - index * 1000 / 60) > 1000:
                        raise RuntimeError("播放发生中断，无法保持同步")
                    report(2 + int(96 * index / total), f"录制中　{index // 60} / {math.ceil(seconds)} 秒")
                frames.put(image, timeout=3)
                index += 1
        report(99, "正在写入视频文件…")
        frames.put(None, timeout=3)
        thread.join(6)
        if thread.is_alive() or proc.wait(timeout=60) or not temp.stat().st_size:
            raise RuntimeError("视频编码失败，请检查磁盘空间")
        return repeated, longest
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        if thread.is_alive() and not frames.full():
            frames.put_nowait(None)


def main():
    job = Path(sys.argv[1])
    config = json.loads(job.read_text(encoding="utf-8"))
    if layout.packaged:
        layout.configure()
    if problem := layout.video_problem():
        raise RuntimeError(problem)
    config["ffmpeg"] = str(layout.ffmpeg)
    os.environ.pop("QT_QUICK_BACKEND", None)
    os.environ.update(QT_QPA_PLATFORM="windows", QSG_RHI_BACKEND="d3d11",
                      QSG_RENDER_LOOP="basic", QSG_NO_VSYNC="1")
    configure_quick_controls_style()
    app = QApplication([])
    app.setQuitOnLastWindowClosed(False)
    if layout.packaged:
        beats = None if layout.rhythm_problem() else ResolvedRhythmBackend(
            layout.engine / "python.exe", layout.engine / "final0.ckpt")
    else:
        beats = configured_backend()
        python = Path(os.getenv("QONIC_VIDEO_PYTHON", ""))
        model = Path(os.getenv("QONIC_VIDEO_FINAL0", ""))
        if not beats and python.is_file() and model.is_file():
            beats = ResolvedRhythmBackend(python, model)
    config["beats"] = bool(beats)
    message = run(app, job.parent, config, beats)
    report(100, message)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        traceback.print_exc()
        report(0, f"失败 · {str(error) or type(error).__name__}")
        sys.exit(1)
