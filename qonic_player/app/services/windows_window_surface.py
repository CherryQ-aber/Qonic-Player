"""Small Windows-native surface helpers for the shared frameless window."""

from __future__ import annotations

import ctypes
import math
import os
import struct
from ctypes import wintypes


# Full windows use DWM. Mini uses one per-style physical contour on the HWND.
DWMWA_NCRENDERING_POLICY = 2
DWMNCRP_USEWINDOWSTYLE = 0
DWMNCRP_DISABLED = 1
DWMNCRP_ENABLED = 2
DWMWA_BORDER_COLOR = 34
DWMWA_COLOR_DEFAULT = 0xFFFFFFFF
DWMWA_COLOR_NONE = 0xFFFFFFFE
DWMWA_WINDOW_CORNER_PREFERENCE = 33
DWMWCP_DO_NOT_ROUND = 1
DWMWCP_ROUND = 2


def window_corner_preference(*, maximized: bool) -> int:
    """Choose the native DWM preference for the current window state."""

    return DWMWCP_DO_NOT_ROUND if maximized else DWMWCP_ROUND


def apply_full_window_corner_preference(
    window_id: int,
    *,
    maximized: bool,
) -> bool:
    """Ask DWM for system-managed corners without changing Qt hit testing.

    The call is intentionally best-effort: older Windows releases and
    non-Windows test environments retain Qt's existing window behavior.
    """

    rounded = _apply_dwm_value(window_id, DWMWA_WINDOW_CORNER_PREFERENCE,
                               window_corner_preference(maximized=maximized))
    if rounded:
        # Keep a single system shadow outside the client rect. Maximize and
        # fullscreen restore the frameless Qt window's normal non-client policy.
        if maximized or not _enable_borderless_shadow(window_id):
            _restore_window_style(window_id)
    return rounded


def _apply_dwm_value(window_id: int, attribute: int, value: int) -> bool:
    if os.name != "nt" or not window_id:
        return False
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        preference = wintypes.DWORD(value)
        result = dwmapi.DwmSetWindowAttribute(
            wintypes.HWND(window_id), attribute,
            ctypes.byref(preference), ctypes.sizeof(preference),
        )
    except (AttributeError, OSError, TypeError, ValueError):
        return False
    return int(result) == 0


def _enable_borderless_shadow(window_id: int) -> bool:
    return (_apply_dwm_value(window_id, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
            and _apply_dwm_value(window_id, DWMWA_NCRENDERING_POLICY, DWMNCRP_ENABLED))


def _restore_window_style(window_id: int) -> None:
    _apply_dwm_value(window_id, DWMWA_BORDER_COLOR, DWMWA_COLOR_DEFAULT)
    _apply_dwm_value(window_id, DWMWA_NCRENDERING_POLICY, DWMNCRP_USEWINDOWSTYLE)


def set_mini_frame(window_id: int, *, floating: bool) -> bool:
    """Return whether DWM can draw a borderless, rounded floating shadow."""
    if not floating:
        _restore_window_style(window_id)
        return False

    # System rounding is a fallback only when the precise region could not be set.
    rounded = _apply_dwm_value(window_id, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_ROUND)
    if rounded and _enable_borderless_shadow(window_id):
        return True
    _apply_dwm_value(window_id, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DO_NOT_ROUND)
    _apply_dwm_value(window_id, DWMWA_NCRENDERING_POLICY, DWMNCRP_DISABLED)
    return False


def _mini_region_data(width: int, height: int, radius: int) -> bytes:
    """Build RGNDATA from mirrored pixel-centre spans, including both last edges."""
    # CreateRoundRectRgn can round opposite corners differently at fractional DPI.
    r = min(width // 2, height // 2, radius)
    inset = [round(r - math.sqrt(r * r - (r - y - .5) ** 2)) for y in range(r)]
    top = [(x, y, width - x, y + 1) for y, x in enumerate(inset)]
    rows = top.copy()
    if height > 2 * r:
        rows.append((0, r, width, height - r))
    rows.extend((x, height - end, right, height - start)
                for x, start, right, end in reversed(top))
    rects = b"".join(struct.pack("<4i", *rect) for rect in rows)
    # RGNDATAHEADER: size, RDH_RECTANGLES, count, bytes, physical bounds.
    return struct.pack("<4I4i", 32, 1, len(rows), len(rects), 0, 0, width, height) + rects



def apply_mini_region(window_id: int, radius: int) -> bool:
    """Clip one frameless HWND in physical pixels. Zero restores the full window."""
    if os.name != "nt" or not window_id:
        return False
    try:
        user = ctypes.WinDLL("user32", use_last_error=True)
        hwnd = wintypes.HWND(window_id)
        if radius <= 0:
            if not user.SetWindowRgn(hwnd, None, True):
                return False
            # DWM can keep treating the HWND as shaped after the region is
            # gone. Republish the unchanged Qt style so Full regains its shadow.
            gwl_style = -16
            style = user.GetWindowLongW(hwnd, gwl_style)
            if style:
                user.SetWindowLongW(hwnd, gwl_style, style)
            return True
        bounds = wintypes.RECT()
        if not user.GetWindowRect(hwnd, ctypes.byref(bounds)):
            return False
        width, height = bounds.right - bounds.left, bounds.bottom - bounds.top
        if min(width, height) <= 0:
            return False
        gdi = ctypes.WinDLL("gdi32", use_last_error=True)
        data = _mini_region_data(width, height, radius)
        gdi.ExtCreateRegion.restype = wintypes.HANDLE
        shape = gdi.ExtCreateRegion(None, len(data), data)
        if not shape:
            return False
        region = wintypes.HANDLE(shape)
        # Suppress the system's smaller outline and shadow before using our own.
        _apply_dwm_value(window_id, DWMWA_WINDOW_CORNER_PREFERENCE, DWMWCP_DO_NOT_ROUND)
        _apply_dwm_value(window_id, DWMWA_BORDER_COLOR, DWMWA_COLOR_NONE)
        _apply_dwm_value(window_id, DWMWA_NCRENDERING_POLICY, DWMNCRP_DISABLED)
        # SetWindowRgn transfers ownership to Windows on success only.
        if user.SetWindowRgn(hwnd, region, True):
            return True
        gdi.DeleteObject(region)
    except (AttributeError, OSError, TypeError, ValueError):
        return False
    return False
