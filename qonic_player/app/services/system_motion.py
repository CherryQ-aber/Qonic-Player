from __future__ import annotations

import ctypes
import logging
import sys
from ctypes import wintypes

LOGGER = logging.getLogger("qonic_player.presentation.motion")

SPI_GETCLIENTAREAANIMATION = 0x1042


def prefers_reduced_motion() -> bool:
    """Return the Windows client-area animation preference when available."""

    if sys.platform != "win32":
        return False
    animations_enabled = wintypes.BOOL()
    try:
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        query = user32.SystemParametersInfoW
        query.argtypes = [
            wintypes.UINT,
            wintypes.UINT,
            wintypes.LPVOID,
            wintypes.UINT,
        ]
        query.restype = wintypes.BOOL
        succeeded = query(
            SPI_GETCLIENTAREAANIMATION,
            0,
            ctypes.byref(animations_enabled),
            0,
        )
    except (AttributeError, OSError):
        LOGGER.warning("Could not read the Windows animation preference", exc_info=True)
        return False
    if not succeeded:
        LOGGER.warning(
            "Windows animation preference query failed with error %s",
            ctypes.get_last_error(),
        )
        return False
    return not bool(animations_enabled.value)
