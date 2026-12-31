from __future__ import annotations

import logging
import os
from pathlib import Path

from PySide6.QtCore import QDir, QEvent, QTimer, Property, QObject, QProcess, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices, QGuiApplication, QWindow

from qonic_player.app.services.desktop_window import (
    DesktopRect,
    initial_window_rect,
    safe_window_rect,
)
from qonic_player.app.services.windows_window_surface import (
    apply_full_window_corner_preference,
    apply_mini_region,
    set_mini_frame,
)
from qonic_player.app.services.system_tray import SystemTrayService
from qonic_player.settings.preferences import CloseBehavior
from qonic_player.settings.schema import (
    MINI_WINDOW_RADII,
    MINI_WINDOW_SIZES,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    WINDOW_HEIGHT,
    WINDOW_WIDTH,
)
from qonic_player.settings.service import SettingsService

LOGGER = logging.getLogger("qonic_player.desktop")


class DesktopViewModel(QObject):
    """Own Windows-facing window behavior without entering playback ownership."""

    fullscreenChanged = Signal()
    pointerActivity = Signal(float, float, bool)
    interactionChanged = Signal(bool)
    miniPlayerChanged = Signal()
    feedbackChanged = Signal()

    def __init__(
        self,
        settings: SettingsService,
        system_tray: SystemTrayService | None = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._system_tray = system_tray
        # Startup always enters the full application shell. Only the last valid
        # Full normal rectangle may cross process boundaries; Mini and
        # maximized state remain session-only.
        self._fullscreen = False
        self._mini_player = False
        self._mini_size = MINI_WINDOW_SIZES[self._settings.mini_player_style]
        self._mini_radius = 0
        self._mini_clip = None
        self._mini_native_frame = False
        self._feedback = ""
        self._normal_rect: DesktopRect | None = None
        self._mini_rect: DesktopRect | None = None
        self._full_window_maximized = False

    @Property(bool, notify=fullscreenChanged)
    def fullscreen(self) -> bool:
        return self._fullscreen and not self._mini_player

    @Slot("QVariant")
    def toggleFullscreen(self, window: object) -> None:
        if not isinstance(window, QWindow) or self._mini_player:
            return
        if not self._fullscreen:
            self._capture_normal_geometry(window)
            self._full_window_maximized = window.visibility() is QWindow.Visibility.Maximized
            self._fullscreen = True
            window.showFullScreen()
        else:
            # Suspend capture through Qt intermediate move and resize signals.
            window.showNormal()
            if self._normal_rect:
                rect = safe_window_rect(
                    self._normal_rect, self._screen_rects(),
                    minimum_width=MIN_WINDOW_WIDTH, minimum_height=MIN_WINDOW_HEIGHT,
                )
                window.setGeometry(rect.x, rect.y, rect.width, rect.height)
                self._normal_rect = rect
            self._fullscreen = False
            if self._full_window_maximized:
                # Windows posts a late WindowNoState after leaving fullscreen.
                # Let Qt drain it before maximizing the restored rectangle.
                if isinstance(window, QObject):
                    QTimer.singleShot(65, window, lambda: self._restore_maximized(window))
                else:
                    window.showMaximized()
        self.fullscreenChanged.emit()
        self.syncFullWindowSurface(window)

    def _restore_maximized(self, window: QWindow) -> None:
        if (not self._fullscreen and not self._mini_player and self._full_window_maximized
                and window.visibility() is QWindow.Visibility.Windowed):
            window.showMaximized()

    def eventFilter(self, watched, event):
        # Observe before Quick grabs, without consuming media or text input.
        kind = event.type()
        if self._mini_player and kind in (QEvent.Resize, QEvent.DevicePixelRatioChange):
            # SetWindowRgn posts window-position events. Let Qt finish the
            # transition first, including any monitor-scale or restore change.
            QTimer.singleShot(0, watched, lambda: self._sync_mini_clip(watched))
        if kind in (QEvent.MouseMove, QEvent.MouseButtonPress, QEvent.MouseButtonRelease,
                    QEvent.Wheel, QEvent.DragEnter, QEvent.DragMove):
            pos = event.position()
            self.pointerActivity.emit(pos.x(), pos.y(), kind != QEvent.MouseMove)
        if kind in (QEvent.MouseButtonPress, QEvent.DragEnter, QEvent.TouchBegin):
            self.interactionChanged.emit(True)
        elif kind in (QEvent.MouseButtonRelease, QEvent.Drop, QEvent.DragLeave,
                      QEvent.WindowDeactivate, QEvent.TouchEnd, QEvent.TouchCancel):
            self.interactionChanged.emit(False)
        if kind in (QEvent.Leave, QEvent.WindowDeactivate):
            self.pointerActivity.emit(-1, -1, False)
        return False

    @Property(bool, notify=miniPlayerChanged)
    def miniPlayer(self) -> bool:  # noqa: N802
        return self._mini_player

    @Property(int, notify=miniPlayerChanged)
    def miniWindowWidth(self) -> int:  # noqa: N802
        return self._mini_size[0]

    @Property(int, notify=miniPlayerChanged)
    def miniWindowHeight(self) -> int:  # noqa: N802
        return self._mini_size[1]

    @Property(str, notify=feedbackChanged)
    def feedback(self) -> str:
        return self._feedback

    @Slot("QVariant")
    def restoreWindow(self, window: object) -> None:  # noqa: N802
        if not isinstance(window, QWindow):
            return
        screens = self._screen_rects()
        if self._settings.has_window_placement:
            placement = safe_window_rect(
                DesktopRect(
                    self._settings.window_x,
                    self._settings.window_y,
                    self._settings.window_width,
                    self._settings.window_height,
                    self._settings.window_screen,
                ),
                screens,
                minimum_width=MIN_WINDOW_WIDTH,
                minimum_height=MIN_WINDOW_HEIGHT,
            )
        else:
            placement = initial_window_rect(
                screens,
                width=int(WINDOW_WIDTH.default),
                height=int(WINDOW_HEIGHT.default),
                minimum_width=MIN_WINDOW_WIDTH,
                minimum_height=MIN_WINDOW_HEIGHT,
            )
        self._normal_rect = placement
        self._full_window_maximized = False
        # showNormal() also shows a hidden native window. The QML shell owns
        # first presentation, after both placement and the entrance are ready.
        if window.visibility() != QWindow.Visibility.Hidden:
            window.showNormal()
        window.setGeometry(
            placement.x,
            placement.y,
            placement.width,
            placement.height,
        )
        self.syncFullWindowSurface(window)

    @Slot("QVariant", result=bool)
    def attachWindow(self, window: object) -> bool:  # noqa: N802
        if not isinstance(window, QWindow):
            return False
        window.installEventFilter(self)
        if self._system_tray is None:
            return False
        return self._system_tray.attach_window(
            window, lambda: self.activateWindow(window)
        )

    @Slot("QVariant", result=bool)
    def handleCloseRequest(self, window: object) -> bool:  # noqa: N802
        """Return True when QML must reject the native close event."""

        if not isinstance(window, QWindow):
            return False
        self.saveWindow(window)
        if self._system_tray is not None and getattr(
            self._system_tray, "exit_requested", False
        ):
            return False
        if self._mini_player:
            # Floating Player close returns to the shared full shell. It must
            # never inherit the main-window exit/tray policy accidentally.
            restored = self.toggleMiniPlayer(window)
            if restored:
                self.activateWindow(window)
            return restored
        if self._settings.close_behavior is CloseBehavior.EXIT_APPLICATION:
            return False
        if (
            self._system_tray is not None
            and self._system_tray.hide_to_tray(window)
        ):
            self._set_feedback("Qonic Player 正在系统托盘中运行")
            return True
        window.showMinimized()
        self._set_feedback("系统托盘不可用，已安全最小化窗口")
        return True

    @Slot("QVariant")
    def saveWindow(self, window: object) -> None:  # noqa: N802
        if not isinstance(window, QWindow):
            return
        screen = window.screen()
        maximized = window.visibility() is QWindow.Visibility.Maximized
        if not self._mini_player:
            if not self._fullscreen:
                self._full_window_maximized = maximized
            self._capture_normal_geometry(window)
        else:
            self._capture_mini_geometry(window)
        normal = self._normal_rect or DesktopRect(
            window.x(),
            window.y(),
            self._settings.window_width,
            self._settings.window_height,
            screen.name() if screen is not None else "",
        )
        self._persist_window_state(normal)

    @Slot("QVariant", result=bool)
    def toggleMiniPlayer(self, window: object) -> bool:  # noqa: N802
        if not isinstance(window, QWindow):
            return False
        entering_mini = not self._mini_player
        if entering_mini:
            if not self._fullscreen:
                self._full_window_maximized = window.visibility() is QWindow.Visibility.Maximized
            self._capture_normal_geometry(window)
            normal = self._normal_rect
            if normal is None:
                return False
            window.showNormal()
            geometry = window.geometry()
            style = self._settings.mini_player_style
            self._mini_size = MINI_WINDOW_SIZES[style]
            self._mini_radius = MINI_WINDOW_RADII[style]
            mini = safe_window_rect(
                DesktopRect(
                    geometry.x(),
                    geometry.y(),
                    self.miniWindowWidth,
                    self.miniWindowHeight,
                    window.screen().name() if window.screen() is not None else "",
                ),
                self._screen_rects(),
                minimum_width=self.miniWindowWidth,
                minimum_height=self.miniWindowHeight,
            )
            self._mini_player = True
            self.miniPlayerChanged.emit()
            self.fullscreenChanged.emit()
            window.setGeometry(mini.x, mini.y, mini.width, mini.height)
            self._capture_mini_geometry(window)
            self.syncFullWindowSurface(window)
        else:
            self._capture_mini_geometry(window)
            if self._mini_clip:
                apply_mini_region(int(window.winId()), 0)
                self._mini_clip = None
            self._mini_native_frame = False
            set_mini_frame(int(getattr(window, "winId", lambda: 0)()), floating=False)
            placement = safe_window_rect(
                self._normal_rect
                or DesktopRect(
                    window.x(),
                    window.y(),
                    self._settings.window_width,
                    self._settings.window_height,
                    "",
                ),
                self._screen_rects(),
                minimum_width=MIN_WINDOW_WIDTH,
                minimum_height=MIN_WINDOW_HEIGHT,
            )
            # Restore the Full rectangle before leaving Mini mode so an
            # intermediate Mini resize cannot become a normal-window record.
            window.setGeometry(
                placement.x,
                placement.y,
                placement.width,
                placement.height,
            )
            self._mini_player = False
            self.miniPlayerChanged.emit()
            self.fullscreenChanged.emit()
            if self._fullscreen:
                window.showFullScreen()
            elif self._full_window_maximized:
                window.showMaximized()
            self.syncFullWindowSurface(window)
        normal = self._normal_rect
        if normal is not None:
            self._persist_window_state(normal)
        return True

    @Slot(str, result=bool)
    def showInExplorer(self, raw_path: str) -> bool:  # noqa: N802
        if not raw_path or not raw_path.strip():
            return False
        path = Path(raw_path).expanduser().resolve(strict=False)
        existing_file = path.is_file()
        existing_folder = path.is_dir()
        target = path if existing_folder else path.parent
        if not target.exists():
            self._set_feedback("无法打开文件位置：文件夹不存在")
            return False
        if os.name == "nt":
            native_path = QDir.toNativeSeparators(str(path))
            native_target = QDir.toNativeSeparators(str(target))
            arguments = ["/select,", native_path] if existing_file else [native_target]
            result = QProcess.startDetached("explorer.exe", arguments)
            started = result[0] if isinstance(result, tuple) else bool(result)
        else:
            started = QDesktopServices.openUrl(QUrl.fromLocalFile(str(target)))
        if not started:
            feedback = "无法打开文件位置"
        elif existing_file:
            feedback = "已在资源管理器中定位文件"
        elif existing_folder:
            feedback = "已打开文件夹"
        else:
            feedback = "文件不存在，已打开所在文件夹"
        self._set_feedback(feedback)
        return bool(started)

    @Slot("QVariant", result=bool)
    def activateWindow(self, window: object) -> bool:  # noqa: N802
        if not isinstance(window, QWindow):
            return False
        if self.fullscreen:
            if window.visibility() is QWindow.Visibility.Minimized:
                window.showNormal()
            window.showFullScreen()
        elif window.visibility() is QWindow.Visibility.Minimized:
            if not self._mini_player and self._full_window_maximized:
                window.showMaximized()
            else:
                window.showNormal()
        else:
            window.show()
        window.raise_()
        window.requestActivate()
        return True

    @Slot()
    def clearFeedback(self) -> None:  # noqa: N802
        self._set_feedback("")

    def _sync_mini_clip(self, window: QWindow) -> None:
        if (not self._mini_player or not isinstance(window, QObject)
                or window.visibility() != QWindow.Visibility.Windowed
                or QGuiApplication.platformName() != "windows"):
            return
        scale = window.devicePixelRatio()
        shape = (int(window.winId()), window.width(), window.height(), scale)
        if shape == self._mini_clip:
            return
        if apply_mini_region(shape[0], round(self._mini_radius * scale)):
            self._mini_clip = shape
            self._mini_native_frame = False
            return
        if self._mini_clip:
            apply_mini_region(shape[0], 0)
            self._mini_clip = None
        self._mini_native_frame = set_mini_frame(shape[0], floating=True)

    @Slot("QVariant")
    def syncFullWindowSurface(self, window: object) -> None:  # noqa: N802
        """Use one native outline, including when entering Mini from fullscreen."""

        if not isinstance(window, QWindow):
            return
        window_id = getattr(window, "winId", lambda: 0)()
        if self._mini_player:
            self._sync_mini_clip(window)
            if self._mini_clip or self._mini_native_frame:
                return
        apply_full_window_corner_preference(
            int(window_id or 0),
            maximized=self.fullscreen or window.visibility() is QWindow.Visibility.Maximized,
        )

    @Slot("QVariant")
    def trackNormalWindowGeometry(self, window: object) -> None:  # noqa: N802
        """Keep the last normal geometry while the user resizes or moves it."""

        if not isinstance(window, QWindow) or self._mini_player:
            return
        self._capture_normal_geometry(window)

    @staticmethod
    def _screen_rects() -> tuple[DesktopRect, ...]:
        primary = QGuiApplication.primaryScreen()
        qt_screens = list(QGuiApplication.screens())
        if primary is not None:
            qt_screens = [primary] + [screen for screen in qt_screens if screen != primary]
        screens: list[DesktopRect] = []
        for screen in qt_screens:
            geometry = screen.availableGeometry()
            screens.append(
                DesktopRect(
                    geometry.x(),
                    geometry.y(),
                    geometry.width(),
                    geometry.height(),
                    screen.name(),
                )
            )
        return tuple(screens)

    def _set_feedback(self, value: str) -> None:
        if value == self._feedback:
            # A repeated successful transient action must refresh the one
            # existing toast instead of silently leaving its old timeout.
            if value:
                self.feedbackChanged.emit()
            return
        self._feedback = value
        self.feedbackChanged.emit()

    def _capture_normal_geometry(self, window: QWindow) -> None:
        if self._fullscreen or window.visibility() in {
            QWindow.Visibility.FullScreen,
            QWindow.Visibility.Hidden,
            QWindow.Visibility.Maximized,
            QWindow.Visibility.Minimized,
        }:
            return
        geometry = window.geometry()
        screen = window.screen()
        self._normal_rect = DesktopRect(
            geometry.x(),
            geometry.y(),
            max(MIN_WINDOW_WIDTH, geometry.width()),
            max(MIN_WINDOW_HEIGHT, geometry.height()),
            screen.name() if screen is not None else "",
        )

    def _capture_mini_geometry(self, window: QWindow) -> None:
        geometry = window.geometry()
        screen = window.screen()
        self._mini_rect = DesktopRect(
            geometry.x(),
            geometry.y(),
            max(self.miniWindowWidth, geometry.width()),
            max(self.miniWindowHeight, geometry.height()),
            screen.name() if screen is not None else "",
        )

    def _persist_window_state(self, normal: DesktopRect) -> None:
        mini = self._mini_rect
        self._settings.save_window_state(
            x=normal.x,
            y=normal.y,
            width=normal.width,
            height=normal.height,
            screen_name=normal.name,
            maximized=self._full_window_maximized,
            mini_player=self._mini_player,
            mini_x=mini.x if mini is not None else None,
            mini_y=mini.y if mini is not None else None,
            mini_width=mini.width if mini is not None else None,
            mini_height=mini.height if mini is not None else None,
        )
