from __future__ import annotations

import ctypes
from ctypes import wintypes
import logging
import os
from collections.abc import Callable

from PySide6.QtCore import QByteArray, QAbstractNativeEventFilter

LOGGER = logging.getLogger("qonic_player.desktop.media_keys")

_WM_APPCOMMAND = 0x0319
_COMMANDS = {
    11: "next",
    12: "previous",
    13: "stop",
    14: "toggle",
    46: "play",
    47: "pause",
}


def media_command_name(lparam: int) -> str:
    return _COMMANDS.get((int(lparam) >> 16) & 0x7FF, "")


class _Point(ctypes.Structure):
    _fields_ = [("x", wintypes.LONG), ("y", wintypes.LONG)]


class _Message(ctypes.Structure):
    _fields_ = [
        ("hwnd", wintypes.HWND),
        ("message", wintypes.UINT),
        ("wParam", wintypes.WPARAM),
        ("lParam", wintypes.LPARAM),
        ("time", wintypes.DWORD),
        ("pt", _Point),
    ]


class WindowsMediaKeyFilter(QAbstractNativeEventFilter):
    """Translate Windows WM_APPCOMMAND media keys into existing commands."""

    def __init__(self, commands: dict[str, Callable[[], None]]) -> None:
        super().__init__()
        self._commands = commands

    def nativeEventFilter(  # noqa: N802 - Qt API
        self, event_type: QByteArray | bytes, message: int
    ) -> tuple[bool, int]:
        if os.name != "nt" or "windows" not in bytes(event_type).decode(errors="ignore"):
            return False, 0
        try:
            msg = _Message.from_address(int(message))
        except (AttributeError, TypeError, ValueError, OSError):
            return False, 0
        if msg.message != _WM_APPCOMMAND:
            return False, 0
        command = self._commands.get(media_command_name(int(msg.lParam)))
        if command is None:
            return False, 0
        try:
            command()
        except Exception:
            LOGGER.exception("Windows media-key command failed")
            return False, 0
        return True, 1
