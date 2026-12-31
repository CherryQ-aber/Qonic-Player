from __future__ import annotations

import logging
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from typing import Sequence

from PySide6.QtCore import QObject, QSettings, QStandardPaths, QTimer
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication

from qonic_player.bootstrap.quick_controls_style import configure_quick_controls_style
from qonic_player.bootstrap.visual_shader_assets import (
    AETHER_SHADERS, ECHO_BEACH_SHADERS, ECHO_CORE_SHADERS, ECHO_DEEP_SHADERS, ECHO_STUDY_SHADERS, ECHO_WORLD_SHADERS,
    ENVIRONMENT_SHADERS, LIBRARY_SHADERS, RAVE_SHADERS,
    NEXUS_SHADERS, RECORD_OPENING_SHADERS,
    shader_assets_ready,
)
from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.presentation_state import AppPresentationState
from qonic_player.app.services.system_motion import prefers_reduced_motion
from qonic_player.app.services.system_tray import SystemTrayService
from qonic_player.app.viewmodels.player_view_model import PlayerViewModel
from qonic_player.app.viewmodels.library_view_model import LibraryViewModel
from qonic_player.app.viewmodels.presentation_view_model import PresentationViewModel
from qonic_player.app.viewmodels.settings_view_model import SettingsViewModel
from qonic_player.app.viewmodels.visual_analysis_view_model import VisualAnalysisViewModel
from qonic_player.app.viewmodels.rhythm_analysis_view_model import RhythmAnalysisViewModel
from qonic_player.app.viewmodels.desktop_view_model import DesktopViewModel
from qonic_player.app.services.audio_analysis import RealtimeAudioAnalysisService
from qonic_player.app.services.rhythm_analysis import InactiveRhythmAnalysisService, RhythmAnalysisService
from qonic_player.app.services.rhythm_backend import LibrosaRhythmBackend
from qonic_player.app.services.rhythm_phase12.backend import ResolvedRhythmBackend
from qonic_player.app.services.rhythm_cache import RhythmAnalysisCache
from qonic_player.app.services.windows_media_keys import WindowsMediaKeyFilter
from qonic_player.errors.errors import QonicPlayerError
from qonic_player import __version__
from qonic_player.runtime import layout
from qonic_player.logging.setup import configure_logging
from qonic_player.library.service import LibraryService
from qonic_player.library.session import LibrarySessionCoordinator
from qonic_player.integration.command_handler import QonicIntegrationCommandHandler
from qonic_player.integration.view_model import QonicEcosystemViewModel
from qonic_player.integration.client import QonicIpcConnectionError
from qonic_player.integration.single_instance import (
    SingleInstanceGuard,
    activate_existing_instance,
)
from qonic_player.playback.backends.qt_media_backend import QtMediaBackend
from qonic_player.settings.service import SettingsService
from qonic_player.settings.rhythm_engine import RhythmStartupSelection, resolve_startup

LOGGER = logging.getLogger("qonic_player.bootstrap")


def create_catalog_view_model(controller=None, backend=None, settings=None):
    """Optional session binding. Constructing it never contacts a service."""
    from qonic_player.app.services.catalog_runtime import CatalogRuntime
    from qonic_player.app.viewmodels.catalog_view_model import CatalogViewModel

    runtime = CatalogRuntime()
    from qonic_player.app.services.online_playback import OnlinePlayback
    from qonic_player.app.viewmodels.music_sources import MusicSourceRegistry

    view = CatalogViewModel(runtime, "")
    if controller is not None:
        view.bind_online(OnlinePlayback(controller, backend, []), settings)
    view._music_sources = MusicSourceRegistry(view)
    return view


def _start_rhythm(
    controller: PlaybackController, data_root: Path, selection: RhythmStartupSelection,
) -> tuple[RhythmAnalysisService | InactiveRhythmAnalysisService, RhythmStartupSelection]:
    if selection.active_engine == "phase12":
        backend = ResolvedRhythmBackend(selection.config.interpreter, selection.config.checkpoint)
        cache_name = "rhythm-phase12.sqlite3"
    elif selection.active_engine == "librosa":
        backend = LibrosaRhythmBackend()
        cache_name = "rhythm-cache.sqlite3"
    else:
        return InactiveRhythmAnalysisService(), selection

    try:
        cache = RhythmAnalysisCache(data_root / cache_name)
    except (OSError, sqlite3.Error):
        # The cache can hold user calibration. Never remove it or switch engines.
        LOGGER.warning("Cannot open %s. Rhythm analysis disabled for this session", cache_name,
                       exc_info=True)
        return InactiveRhythmAnalysisService(), RhythmStartupSelection(
            selection.config, "inactive", "无法打开节奏缓存，请检查文件和访问权限后重启",
        )
    return RhythmAnalysisService(controller, backend, cache), selection


def _close_components(
    view_model: PlayerViewModel | None,
    controller: PlaybackController | None,
    presentation_view_model: PresentationViewModel | None = None,
    library_view_model: LibraryViewModel | None = None,
    session_coordinator: LibrarySessionCoordinator | None = None,
    ecosystem_view_model: QonicEcosystemViewModel | None = None,
    settings_view_model: SettingsViewModel | None = None,
    rhythm_analysis_view_model: RhythmAnalysisViewModel | None = None,
    visual_analysis_view_model: VisualAnalysisViewModel | None = None,
    system_tray: SystemTrayService | None = None,
) -> None:
    """Close adapters/services before the controller closes its owned backend."""

    if system_tray is not None:
        system_tray.close()
    if ecosystem_view_model is not None:
        ecosystem_view_model.close()
    if session_coordinator is not None:
        try:
            session_coordinator.save()
        except (sqlite3.Error, OSError):
            # A failed session write must not short-circuit worker/backend teardown.
            LOGGER.exception("未能保存播放会话，将保留上次成功保存的记录")
        session_coordinator.close()
    if library_view_model is not None:
        library_view_model.dispose()
    if rhythm_analysis_view_model is not None:
        rhythm_analysis_view_model.dispose()
    if visual_analysis_view_model is not None:
        visual_analysis_view_model.dispose()
    if presentation_view_model is not None:
        presentation_view_model.dispose()
    if settings_view_model is not None:
        settings_view_model.dispose()
    if view_model is not None:
        view_model.dispose()
    if controller is not None:
        controller.close()


def run_application(argv: Sequence[str] | None = None, *, update_start=None,
                    desktop_request=None) -> int:
    arguments = list(argv if argv is not None else sys.argv)
    bootstrap_check = "--bootstrap-check" in arguments
    isolated = bootstrap_check
    private_flags = ("--bootstrap-check",)
    # A directory is only an offer. Content still has to match the reviewed offline catalog.
    source_flags = tuple(arg for arg in arguments if arg.startswith("--extension-source="))
    extension_sources = tuple(Path(arg.partition("=")[2]) for arg in source_flags)
    qt_arguments = [arg for arg in arguments if arg not in private_flags and arg not in source_flags]

    configure_logging()
    if isolated:
        QStandardPaths.setTestModeEnabled(True)
    configure_quick_controls_style()
    if os.name == "nt" and not isolated:
        from qonic_player.app.services.windows_taskbar_native import APP_ID, set_app_id
        set_app_id(APP_ID + (".Desktop" if layout.packaged else ""))
    app = QApplication(qt_arguments)
    app.setOrganizationName("CherryQ Studio")
    app.setOrganizationDomain("qonic.local")
    if layout.packaged:
        app.setApplicationName("Qonic Player Desktop")
        app.setApplicationDisplayName("Qonic Player")
        app.setApplicationVersion(__version__)
    else:
        app.setApplicationName("Qonic Player")

    controller: PlaybackController | None = None
    view_model: PlayerViewModel | None = None
    presentation_view_model: PresentationViewModel | None = None
    library_view_model: LibraryViewModel | None = None
    external_catalog = None
    session_coordinator: LibrarySessionCoordinator | None = None
    ecosystem_view_model: QonicEcosystemViewModel | None = None
    desktop_view_model: DesktopViewModel | None = None
    settings_view_model: SettingsViewModel | None = None
    visual_analysis_view_model: VisualAnalysisViewModel | None = None
    rhythm_analysis_view_model: RhythmAnalysisViewModel | None = None
    system_tray: SystemTrayService | None = None
    media_key_filter: WindowsMediaKeyFilter | None = None
    taskbar = None
    hotkeys = None
    resources = None
    updates = video_export = None
    shutdown_complete = False
    root_window: object | None = None
    activation_pending = False
    instance_guard: SingleInstanceGuard | None = None
    check_directory = None

    def shutdown() -> None:
        nonlocal shutdown_complete
        if shutdown_complete:
            return
        shutdown_complete = True
        if updates is not None:
            updates.close()
        if hotkeys is not None:
            hotkeys.close()
        if taskbar is not None:
            taskbar.close()
        if external_catalog is not None:
            external_catalog.dispose()
        _close_components(
            view_model,
            controller,
            presentation_view_model,
            library_view_model,
            session_coordinator,
            ecosystem_view_model,
            settings_view_model,
            rhythm_analysis_view_model,
            visual_analysis_view_model,
            system_tray,
        )

    try:
        ipc_names = {}
        if isolated:
            # Qt test mode alone still uses the desktop registry and IPC names on Windows.
            check_directory = tempfile.TemporaryDirectory(prefix="qonic-bootstrap-")
            data_root = Path(check_directory.name)
            ipc_names = dict(player_server_name=f"{data_root.name}-player",
                             audio_server_name=f"{data_root.name}-audio")
        elif layout.packaged:
            from hashlib import sha256
            data_root = layout.profile
            name = sha256(str(data_root).casefold().encode()).hexdigest()[:16]
            ipc_names = dict(player_server_name=f"qonic-desktop-{name}-player")
        else:
            data_root = Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
        instance_guard = SingleInstanceGuard(data_root / "qonic-player.lock")
        if not instance_guard.try_acquire():
            if bootstrap_check:
                raise QonicPlayerError("无法取得启动检查的临时锁")
            try:
                response = (activate_existing_instance(10000 if desktop_request else 2500,
                                                       server_name=ipc_names["player_server_name"],
                                                       request=desktop_request)
                            if ipc_names else activate_existing_instance())
            except QonicIpcConnectionError as error:
                raise QonicPlayerError(
                    "Qonic Player 已在运行，但无法完成已有窗口接管"
                ) from error
            if desktop_request and not response.result.get("activated"):
                from ctypes import windll
                windll.user32.MessageBoxW(None, "正在运行的播放器无法接收本次请求，请稍后重试。", "Qonic Player", 0x40)
                return 0
            return 0 if response.ok and response.result.get("activated") else 1
        if desktop_request and desktop_request.payload["action"] == "exit-prompt":
            return 0

        if isolated or layout.packaged:
            store = QSettings(str(data_root / "settings.ini"), QSettings.IniFormat)
        else:
            store = QSettings()
        settings = SettingsService(store)
        settings_view_model = SettingsViewModel(settings)
        backend = QtMediaBackend()
        controller = PlaybackController(backend)
        audio_analysis_service = RealtimeAudioAnalysisService(backend, controller)
        visual_analysis_view_model = VisualAnalysisViewModel(audio_analysis_service)
        rhythm_service, selection = _start_rhythm(
            controller, data_root, resolve_startup(settings.rhythm_engine_config,
                                                   os.environ)
        )
        settings_view_model.initialize_rhythm_selection(selection)
        if selection.migrate and not isolated:
            if not settings.save_rhythm_engine_config(selection.config):
                LOGGER.warning("Beat analysis enabled, but migration was not persisted")
        LOGGER.info("Rhythm engine selection: %s", selection.active_engine)
        if selection.warning:
            LOGGER.warning("%s", selection.warning)
        rhythm_analysis_view_model = RhythmAnalysisViewModel(rhythm_service)
        presentation_view_model = PresentationViewModel(
            AppPresentationState(),
            reduced_motion_provider=prefers_reduced_motion,
        )
        presentation_view_model.extensions.configure(data_root, sources=extension_sources)
        library_service = LibraryService(
            data_root / "library.sqlite3",
            data_root / "artwork-cache",
        )
        from qonic_player.library.safety import resolve
        from qonic_player.app.services.local_media_importer import LocalMediaImporter
        controller.source_resolver = lambda track: resolve(library_service.repository, track)
        importer = LocalMediaImporter(library_service.repository.identify)
        session_coordinator = LibrarySessionCoordinator(
            library_service.repository,
            controller,
        )
        library_view_model = LibraryViewModel(
            library_service,
            controller,
            double_click_policy_provider=lambda: settings.double_click_policy,
        )
        view_model = PlayerViewModel(
            controller,
            settings,
            media_importer=importer,
            queue_artwork_resolver=library_service.resolve_track_artwork,
        )

        settings_view_model.bind_song_appearance(library_service.repository, controller, library_view_model)
        library_view_model.linkedCoverChanged.connect(view_model.refresh_linked_covers)

        def request_window_activation() -> bool:
            nonlocal activation_pending
            if desktop_view_model is None:
                return False
            if root_window is None:
                activation_pending = True
                return True
            QTimer.singleShot(
                0,
                lambda: desktop_view_model.activateWindow(root_window),
            )
            return True

        commands = QonicIntegrationCommandHandler(
            controller,
            media_importer=importer,
            metadata_changed=library_view_model.handle_external_metadata_changed,
            activate_player=request_window_activation,
        )
        ecosystem_view_model = QonicEcosystemViewModel(commands, **ipc_names)

        if not bootstrap_check:
            system_tray = SystemTrayService(app.quit)
            app.setWindowIcon(system_tray.icon)
        desktop_view_model = DesktopViewModel(settings, system_tray)
        media_key_filter = WindowsMediaKeyFilter(
            {
                "play": view_model.play,
                "pause": view_model.pause,
                "stop": view_model.stop,
                "toggle": view_model.togglePlayback,
                "previous": view_model.previous,
                "next": view_model.next,
            }
        )
        app.installNativeEventFilter(media_key_filter)
        session_coordinator.restore()
        app.aboutToQuit.connect(shutdown)

        engine = QQmlApplicationEngine()
        # Dispose bindings after scene shutdown, while their context models
        # still exist, even if a graphics callback retains a Python wrapper.
        app.aboutToQuit.connect(engine.deleteLater)
        engine.warnings.connect(
            lambda warnings: [LOGGER.error("QML: %s", warning.toString()) for warning in warnings]
        )
        engine.rootContext().setContextProperty("playerViewModel", view_model)
        engine.rootContext().setContextProperty(
            "presentationViewModel", presentation_view_model
        )
        engine.rootContext().setContextProperty("libraryViewModel", library_view_model)
        try:
            from qonic_player.app.services.session_resources import SessionResources
            external_catalog = create_catalog_view_model(controller, backend, settings)
            if external_catalog:
                resources = SessionResources(engine, controller.online, library_view_model, view_model, external_catalog)
                external_catalog.musicSources.configure(engine, data_root, resources.covers.thumbnails)
                if isinstance(rhythm_service, RhythmAnalysisService):
                    rhythm_service.bind_online(controller.online)
        except Exception:
            LOGGER.warning("Optional catalog unavailable. Local library remains active.")
        from qonic_player.app.services.local_covers import LocalCovers
        local_covers = LocalCovers(data_root / "artwork-cache", resources.covers.thumbnails if resources else None)
        engine.addImageProvider("localcovers", local_covers)
        engine.rootContext().setContextProperty("localCovers", local_covers)
        engine.rootContext().setContextProperty("externalCatalog", external_catalog)
        engine.rootContext().setContextProperty(
            "ecosystemViewModel", ecosystem_view_model
        )
        engine.rootContext().setContextProperty("desktopViewModel", desktop_view_model)
        engine.rootContext().setContextProperty("settingsViewModel", settings_view_model)
        engine.rootContext().setContextProperty(
            "visualAnalysisViewModel", visual_analysis_view_model
        )
        engine.rootContext().setContextProperty(
            "rhythmAnalysisViewModel", rhythm_analysis_view_model
        )
        qml_path = layout.qml / "App.qml"
        shader_ready = shader_assets_ready(qml_path.parent / "shaders")
        engine.rootContext().setContextProperty("qonicShaderAssetsReady", shader_ready)
        engine.rootContext().setContextProperty("qonicLibraryGlassReady",
                                                shader_assets_ready(qml_path.parent / "shaders", LIBRARY_SHADERS))
        engine.rootContext().setContextProperty("qonicNexusReady",
                                                shader_assets_ready(qml_path.parent / "shaders", NEXUS_SHADERS))
        engine.rootContext().setContextProperty("qonicAetherReady",
                                                shader_assets_ready(qml_path.parent / "shaders", AETHER_SHADERS))
        engine.rootContext().setContextProperty("qonicRaveReady",
                                                shader_assets_ready(qml_path.parent / "shaders", RAVE_SHADERS))
        engine.rootContext().setContextProperty("qonicEchoReady",
                                                shader_assets_ready(qml_path.parent / "shaders", ECHO_CORE_SHADERS))
        engine.rootContext().setContextProperty("qonicEchoDeepReady",
                                                shader_assets_ready(qml_path.parent / "shaders", ECHO_DEEP_SHADERS))
        engine.rootContext().setContextProperty("qonicEchoStudyReady",
                                                shader_assets_ready(qml_path.parent / "shaders", ECHO_STUDY_SHADERS))
        engine.rootContext().setContextProperty("qonicEchoWorldReady",
                                                shader_assets_ready(qml_path.parent / "shaders", ECHO_WORLD_SHADERS))
        engine.rootContext().setContextProperty("qonicEchoBeachReady",
                                                shader_assets_ready(qml_path.parent / "shaders", ECHO_BEACH_SHADERS))
        environment_ready = shader_assets_ready(qml_path.parent / "shaders", ENVIRONMENT_SHADERS)
        engine.rootContext().setContextProperty("qonicEnvironmentReady", environment_ready)
        engine.rootContext().setContextProperty("qonicRecordOpeningReady",
                                                shader_assets_ready(qml_path.parent / "shaders", RECORD_OPENING_SHADERS))
        LOGGER.info("Environment shader ready: %s", environment_ready)
        LOGGER.info("Visual shader packages ready: %s", shader_ready)
        if sys.platform == "win32":
            from qonic_player.video_export import VideoExport
            video_export = VideoExport(controller, engine, settings=settings)
            engine.rootContext().setContextProperty("qonicVideoExport", video_export)
            app.aboutToQuit.connect(video_export.shutdown)
        from qonic_player.app.viewmodels.updates import UpdateViewModel, blocked_task
        from qonic_player.updates.trust import SOURCE

        def update_blocker():
            if root_window is None or root_window.property("startupActive"):
                return "请等待播放器完成启动。"
            return blocked_task(video_export, library_view_model, rhythm_analysis_view_model,
                                presentation_view_model.extensions, external_catalog)

        def checkpoint():
            desktop_view_model.saveWindow(root_window)
            session_coordinator.save()
            if not settings.flush():
                raise OSError("Settings unavailable")

        client = None
        if (update_start and SOURCE and not isolated
                and not os.environ.get("QONIC_SKIP_THIRD_PARTY")):
            from qonic_player.updates.client import Client
            client = Client(update_start[0], SOURCE)
        updates = UpdateViewModel(store, client, update_blocker, checkpoint, lambda: app.exit(0))
        engine.rootContext().setContextProperty("qonicUpdates", updates)
        engine.load(qml_path)
        if not engine.rootObjects():
            raise QonicPlayerError(f"QML root component could not be loaded: {qml_path}")
        root_window = engine.rootObjects()[0]
        presentation_view_model.extensions.bind_player(
            controller, backend, library_view_model, settings_view_model, root_window)
        if external_catalog:
            presentation_view_model.extensions.bind_music(external_catalog.musicSources)
        presentation_view_model.extensions.start()
        if app.platformName() == "windows" and not isolated:
            from qonic_player.app.services.windows_hotkeys import WindowsHotkeys
            keys = settings_view_model.shortcuts.globalKeys
            try:
                hotkeys = WindowsHotkeys(app, keys.pressed)
                keys.attach(hotkeys)
            except (OSError, AttributeError, RuntimeError):
                LOGGER.warning("Windows global shortcuts unavailable", exc_info=True)
        if system_tray is not None:
            root_window.setIcon(system_tray.icon)
            if app.platformName() == "windows" and not isolated:
                try:
                    from qonic_player.app.services.windows_taskbar import WindowsTaskbar
                    taskbar = WindowsTaskbar(root_window, view_model, library_view_model,
                                             resources.covers if resources is not None else None)
                except Exception:
                    LOGGER.warning("Windows taskbar controls unavailable", exc_info=True)

            def guard_tray_exit() -> bool:
                if not library_view_model.playlistDrafts:
                    return False
                root_window.confirmOrderExit()
                return True

            system_tray.exit_guard = guard_tray_exit
        if layout.packaged and not isolated:
            from qonic_player.integration.desktop import DesktopInbox
            inbox = DesktopInbox(app, layout.home, commands, desktop_view_model,
                                 presentation_view_model.extensions, updates, update_blocker, checkpoint, root_window)
            commands.desktop_request = inbox.receive
            if desktop_request:
                inbox.receive(desktop_request)
        if not ecosystem_view_model.start():
            raise QonicPlayerError("无法启动 Qonic Player 本地集成入口")
        if activation_pending:
            QTimer.singleShot(
                0,
                lambda: desktop_view_model.activateWindow(root_window),
            )

        # Used by automated startup validation; normal launches remain interactive.
        if bootstrap_check:
            QTimer.singleShot(0, lambda: app.exit(0))

        if update_start:
            paths, tx, token = update_start
            result = ""
            if tx:
                # Signal only after library/session restore, QML creation, host restore and event dispatch.
                def confirm_start():
                    from qonic_player.updates.transaction import startup_complete
                    if shutdown_complete:
                        return
                    if presentation_view_model.extensions.operation == "restore" or root_window.property("firstFramePending"):
                        QTimer.singleShot(300, confirm_start)
                        return
                    try:
                        startup_complete(paths, tx, token)
                    except (ValueError, OSError):
                        LOGGER.warning("Cannot acknowledge update. Retaining both versions.")
                QTimer.singleShot(900, confirm_start)
                result = "新版播放器已启动。"
            elif paths.journal.exists():
                try:
                    from qonic_player.updates.transaction import journal
                    status = journal(paths)
                    if status.get("state") == "installed" and status.get("reason") == "registration":
                        result = "播放器已更新，但系统安装记录未刷新。请退出后运行同版本安装程序修复。"
                    elif status.get("state") == "restored":
                        result = "新版本未能启动，已恢复上一版。"
                    elif status.get("state") == "stopped":
                        result = "上次更新未完成，原版可继续使用。"
                except (ValueError, OSError):
                    pass
            updates.start(result)
        LOGGER.info("Qonic Player application initialized")
        return app.exec()
    except Exception:
        LOGGER.exception("Qonic Player failed to start")
        return 1
    finally:
        if media_key_filter is not None:
            app.removeNativeEventFilter(media_key_filter)
        shutdown()
        if instance_guard is not None:
            instance_guard.release()
        if check_directory is not None:
            check_directory.cleanup()


def main(argv: Sequence[str] | None = None) -> int:
    return run_application(argv)
