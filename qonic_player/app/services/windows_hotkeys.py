"""Opt-in Windows hotkeys attached to the Qt event thread. No keyboard hook."""
from __future__ import annotations

import ctypes
from ctypes import wintypes
import itertools
import logging

from PySide6.QtCore import QAbstractNativeEventFilter, Qt, QTimer
from PySide6.QtGui import QKeySequence

LOGGER = logging.getLogger(__name__)
_HOTKEY = 0x0312
_NO_REPEAT = 0x4000
_IDENTIFIERS = itertools.count(0x6400)
_VK = {
    Qt.Key_Space: 0x20, Qt.Key_PageUp: 0x21, Qt.Key_PageDown: 0x22,
    Qt.Key_End: 0x23, Qt.Key_Home: 0x24, Qt.Key_Left: 0x25,
    Qt.Key_Up: 0x26, Qt.Key_Right: 0x27, Qt.Key_Down: 0x28,
}
_MODIFIERS = ((Qt.AltModifier, 1), (Qt.ControlModifier, 2), (Qt.ShiftModifier, 4))


def windows_combination(text: str) -> tuple[int, int] | None:
    """Only unambiguous portable keys. Avoid typing, Windows and debugger shortcuts."""
    if not isinstance(text, str) or not text or len(text) >= 48:
        return None
    seq = QKeySequence.fromString(text, QKeySequence.PortableText)
    if seq.count() != 1 or seq.toString(QKeySequence.PortableText) != text:
        return None
    key, mods = seq[0].key(), seq[0].keyboardModifiers()
    if mods.value & ~(Qt.ControlModifier | Qt.AltModifier | Qt.ShiftModifier).value:
        return None
    mask = sum(flag for mod, flag in _MODIFIERS if mod & mods)
    if not mask & 3 or key == Qt.Key_F12 or text in ("Alt+F4", "Alt+Space"):
        return None
    if Qt.Key_A <= key <= Qt.Key_Z or Qt.Key_0 <= key <= Qt.Key_9:
        return mask, key.value
    if Qt.Key_F1 <= key <= Qt.Key_F24:
        return mask, 0x70 + key.value - Qt.Key_F1.value
    if key in _VK:
        return mask, _VK[key]
    return None


class WindowsHotkeys(QAbstractNativeEventFilter):
    """Register only specific chords and accept only messages owned by this instance."""

    def __init__(self, application, pressed):
        super().__init__()
        self._app = application
        self._pressed = pressed
        self._active = {}
        self._api = ctypes.WinDLL("user32", use_last_error=True)
        self._api.RegisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int, wintypes.UINT, wintypes.UINT)
        self._api.RegisterHotKey.restype = wintypes.BOOL
        self._api.UnregisterHotKey.argtypes = (wintypes.HWND, ctypes.c_int)
        self._api.UnregisterHotKey.restype = wintypes.BOOL
        self._app.installNativeEventFilter(self)

    def reserve(self, text):
        combo = windows_combination(text)
        if self._app is None or not combo:
            return False
        if text in self._active:
            return True
        identifier = next(_IDENTIFIERS)
        mods, vk = combo
        if identifier > 0xBFFF or not self._api.RegisterHotKey(None, identifier, mods | _NO_REPEAT, vk):
            return False
        self._active[text] = (identifier, mods | (vk << 16))
        return True

    def release(self, text):
        entry = self._active.pop(text, None)
        if entry and not self._api.UnregisterHotKey(None, entry[0]):
            LOGGER.warning("Windows could not release a global shortcut")

    def close(self):
        if self._app is None:
            return
        for text in tuple(self._active):
            self.release(text)
        self._app.removeNativeEventFilter(self)
        self._app = self._pressed = None

    def nativeEventFilter(self, event_type, message):  # noqa: N802 - Qt API
        # Qt 6.12 also dispatches thread messages as generic MSG. A PySide
        # void pointer can have zero length even when its address is valid.
        if not self._active or bytes(event_type) not in (b"windows_dispatcher_MSG", b"windows_generic_MSG"):
            return False, 0
        if message is None or not int(message):
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message != _HOTKEY or msg.hWnd:
            return False, 0
        signature = (int(msg.wParam), int(msg.lParam))
        for text, pair in self._active.items():
            if pair == signature:
                # Leave the native event filter before touching playback or opening dialogs.
                QTimer.singleShot(0, lambda: self._deliver(text, signature))
                return True, 0
        return False, 0

    def _deliver(self, text, signature):
        if self._pressed and self._active.get(text) == signature:
            self._pressed(text)
