from __future__ import annotations

import logging
from collections.abc import Callable

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QIcon, QPainter, QPixmap, QWindow
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

LOGGER = logging.getLogger("qonic_player.desktop.tray")


def create_qonic_icon() -> QIcon:
    """Create the code-native Qonic mark used by the app and system tray."""

    # Same 24-unit path as the title bar's Glyph.brand, inset on a dark tile.
    renderer = QSvgRenderer(b'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 -3 30 30">
        <rect x="-3" y="-3" width="30" height="30" rx="7" fill="#142132"/>
        <path d="M19 15A9 9 0 1 0 15 20 M9 13L12 10L21 21 M5 12L9 8"
              fill="none" stroke="#70e6ca" stroke-width="2.8"
              stroke-linecap="round" stroke-linejoin="round"/>
    </svg>''')
    icon = QIcon()
    for size in (16, 20, 24, 32, 40, 48, 64, 96, 128, 256):
        pixmap = QPixmap(size, size)
        pixmap.fill(Qt.GlobalColor.transparent)
        with QPainter(pixmap) as painter:
            renderer.render(painter)
        icon.addPixmap(pixmap)
    return icon


class SystemTrayService(QObject):
    """Own one desktop tray icon; never owns playback or application state."""

    def __init__(
        self,
        quit_application: Callable[[], None],
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._quit_application = quit_application
        self.exit_guard: Callable[[], bool] | None = None
        self._window: QWindow | None = None
        self._restore_window: Callable[[], object] | None = None
        self._exit_requested = False
        self._icon = create_qonic_icon()
        self._tray_icon: QSystemTrayIcon | None = None
        self._menu: QMenu | None = None
        if not QSystemTrayIcon.isSystemTrayAvailable():
            LOGGER.warning(
                "System tray is unavailable; close-to-tray will fall back to minimize"
            )
            return

        menu = QMenu()
        restore_action = QAction("显示 Qonic Player", menu)
        restore_action.triggered.connect(self.restore)
        menu.addAction(restore_action)
        menu.addSeparator()
        exit_action = QAction("退出 Qonic Player", menu)
        exit_action.triggered.connect(self.exit_application)
        menu.addAction(exit_action)

        tray_icon = QSystemTrayIcon(self._icon, self)
        tray_icon.setToolTip("Qonic Player")
        tray_icon.setContextMenu(menu)
        tray_icon.activated.connect(self._on_activated)
        tray_icon.show()
        self._menu = menu
        self._tray_icon = tray_icon

    @property
    def icon(self) -> QIcon:
        return self._icon

    @property
    def available(self) -> bool:
        return self._tray_icon is not None

    @property
    def exit_requested(self) -> bool:
        return self._exit_requested

    def attach_window(
        self,
        window: QWindow,
        restore_window: Callable[[], object],
    ) -> bool:
        if not isinstance(window, QWindow):
            return False
        self._window = window
        self._restore_window = restore_window
        return True

    def hide_to_tray(self, window: QWindow) -> bool:
        if self._tray_icon is None or not isinstance(window, QWindow):
            return False
        if self._window is not window:
            self._window = window
        window.hide()
        self._tray_icon.show()
        return True

    def restore(self) -> bool:
        if self._window is None:
            return False
        if self._restore_window is not None:
            return bool(self._restore_window())
        self._window.show()
        self._window.raise_()
        self._window.requestActivate()
        return True

    def exit_application(self) -> None:
        """Exit directly so the main-window close policy cannot loop."""

        if self.exit_guard and self.exit_guard():
            return
        self._exit_requested = True
        if self._tray_icon is not None:
            self._tray_icon.hide()
        self._quit_application()

    def close(self) -> None:
        if self._tray_icon is not None:
            self._tray_icon.hide()
            self._tray_icon.deleteLater()
            self._tray_icon = None
        if self._menu is not None:
            self._menu.deleteLater()
            self._menu = None
        self._window = None
        self._restore_window = None

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in {
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        }:
            self.restore()
