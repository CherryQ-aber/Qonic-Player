"""Small Windows Shell binding for a single Qt top-level window (UI thread only)."""
from __future__ import annotations

import ctypes as ct
from ctypes import wintypes as win
import logging
import os
from uuid import UUID

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

LOGGER = logging.getLogger(__name__)
APP_ID = "CherryQStudio.QonicPlayer"
WM_COMMAND = 0x0111
THEME_MESSAGES = (0x001A, 0x031A)  # WM_SETTINGCHANGE, WM_THEMECHANGED
WM_DWMSENDICONICTHUMBNAIL = 0x0323
THBN_CLICKED = 0x1800
BUTTON_BASE = 0x5100


def set_app_id(app_id: str = APP_ID) -> None:
    if os.name == "nt":
        try:
            hr = ct.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ct.c_wchar_p(app_id))
            if hr < 0:
                LOGGER.warning("Windows application identity unavailable (%#x)", hr)
        except (AttributeError, OSError):
            LOGGER.warning("Windows application identity unavailable", exc_info=True)


class _Button(ct.Structure):
    # THUMBBUTTON, ShObjIdl_core.h (pack 8, pointer-sized HICON).
    _fields_ = [("mask", win.DWORD), ("id", win.UINT), ("bitmap", win.UINT),
                ("icon", win.HICON), ("tip", win.WCHAR * 260), ("flags", win.DWORD)]


def _light_taskbar() -> bool:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return bool(winreg.QueryValueEx(key, "SystemUsesLightTheme")[0])
    except OSError:
        return False


def _button_image(kind: str, size: int, *, light: bool = False) -> QImage:
    paths = {
        "previous": "M5 5H8V19H5ZM19 5L8 12L19 19Z",
        "next": "M16 5H19V19H16ZM5 5L16 12L5 19Z",
        "play": "M6 4Q6 2 8 3L21 11Q22.5 12 21 13L8 21Q6 22 6 20Z",
        "pause": "M5 4H10V20H5ZM14 4H19V20H14Z",
        "heart": "M12 20.4C10.4 19.3 3 14.3 3 8.9C3 4.1 8.8 2.8 12 6.9C15.2 2.8 21 4.1 21 8.9C21 14.3 13.6 19.3 12 20.4Z",
    }
    path = paths["heart" if kind == "liked" else kind]
    ink, accent, liked = ("#202935", "#006c58", "#bf2047") if light else ("#f4f8ff", "#70e6ca", "#ff7489")
    color = liked if kind == "liked" else accent if kind in ("play", "pause") else ink
    fill = "none" if kind == "heart" else color
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24">
        <path d="{path}" stroke="{color}" stroke-width="1.4" fill="{fill}"/></svg>"""
    image = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    image.fill(Qt.transparent)
    with QPainter(image) as painter:
        QSvgRenderer(svg.encode()).render(painter)
    return image


class Shell:
    """ITaskbarList3 and DWM. Qt owns COM initialization on the Windows GUI thread."""

    def __init__(self, hwnd: int):
        self.hwnd = win.HWND(hwnd)
        self.created = ct.windll.user32.RegisterWindowMessageW("TaskbarButtonCreated")
        self.dwm = ct.windll.dwmapi
        self.proc = None
        self.ptr = ct.c_void_p()
        clsid = UUID("56fdf344-fd6d-11d0-958a-006097c9a090").bytes_le
        iid = UUID("ea1afb91-9e28-4b86-90e9-9e9f8a5eefaf").bytes_le
        hr = ct.windll.ole32.CoCreateInstance(clsid, None, 1, iid, ct.byref(self.ptr))
        if hr < 0:
            raise OSError(hr, "ITaskbarList3 unavailable")
        try:
            if self._call(3, ()) < 0:  # ITaskbarList::HrInit
                raise OSError("Taskbar initialization failed")
            self._custom_preview(True)
        except Exception:
            self.close()
            raise

    def listen(self, handler):
        # Qt does not forward every synchronously sent WM_COMMAND to app filters.
        # Attach only to our top-level HWND, and let Qt handle all unrelated messages.
        controls = ct.WinDLL("comctl32")
        args = (win.HWND, win.UINT, win.WPARAM, win.LPARAM)
        callback = ct.WINFUNCTYPE(win.LPARAM, *args, ct.c_size_t, ct.c_size_t)
        default = controls.DefSubclassProc
        default.argtypes = args
        default.restype = win.LPARAM

        @callback
        def proc(hwnd, message, wp, lp, subclass_id, data):
            if message in (WM_COMMAND, WM_DWMSENDICONICTHUMBNAIL, self.created) or message in THEME_MESSAGES:
                try:
                    if handler(message, wp, lp):
                        return 0
                except Exception:
                    LOGGER.warning("Taskbar message failed", exc_info=True)
            return default(hwnd, message, wp, lp)

        if not controls.SetWindowSubclass(self.hwnd, proc, 1, 0):
            raise OSError("Cannot attach taskbar commands")
        self.proc = proc

    def _call(self, index, types, *args):
        table = ct.cast(self.ptr, ct.POINTER(ct.POINTER(ct.c_void_p))).contents
        method = ct.WINFUNCTYPE(ct.c_long, ct.c_void_p, *types)(table[index])
        return method(self.ptr, *args)

    def _custom_preview(self, enabled):
        flag = win.BOOL(enabled)
        for attr in (7, 10):  # FORCE_ICONIC_REPRESENTATION, HAS_ICONIC_BITMAP
            self.dwm.DwmSetWindowAttribute(self.hwnd, attr, ct.byref(flag), ct.sizeof(flag))

    def buttons(self, states, *, update):
        array = (_Button * len(states))()
        light = _light_taskbar()
        size = max(16, ct.windll.user32.GetSystemMetrics(49))  # SM_CXSMICON
        try:
            for index, (kind, tip, enabled) in enumerate(states):
                button = array[index]
                button.mask = 0x2 | 0x4 | 0x8  # icon, tooltip, flags
                button.id = BUTTON_BASE + index
                button.tip = tip
                button.flags = 0 if enabled else 1
                button.icon = _button_image(kind, size, light=light).toHICON()
            # ITaskbarList3::ThumbBarAddButtons / ThumbBarUpdateButtons
            return self._call(16 if update else 15, (win.HWND, win.UINT, ct.POINTER(_Button)),
                              self.hwnd, len(array), array) >= 0
        finally:
            for button in array:
                if button.icon:
                    ct.windll.user32.DestroyIcon(win.HICON(button.icon))

    def invalidate(self):
        self.dwm.DwmInvalidateIconicBitmaps(self.hwnd)

    def thumbnail(self, image: QImage, limit: int) -> bool:
        side = min(limit, 512)
        if side < 1 or image.isNull():
            return False
        extent = min(image.width(), image.height())
        crop = image.copy((image.width() - extent) // 2, (image.height() - extent) // 2, extent, extent)
        square = crop.scaled(side, side, Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        bitmap = win.HBITMAP(square.convertToFormat(QImage.Format_ARGB32_Premultiplied).toHBITMAP())
        try:
            return self.dwm.DwmSetIconicThumbnail(self.hwnd, bitmap, 0) >= 0
        finally:
            ct.windll.gdi32.DeleteObject(bitmap)

    def close(self):
        if self.ptr:
            if self.proc:
                ct.windll.comctl32.RemoveWindowSubclass(self.hwnd, self.proc, 1)
                self.proc = None
            self._custom_preview(False)
            self._call(2, ())  # IUnknown::Release
            self.ptr = ct.c_void_p()
