"""Qt Quick defaults set before the application creates any windows."""

from __future__ import annotations

from collections.abc import MutableMapping
import os
import sys

from PySide6.QtCore import qVersion
from PySide6.QtQuickControls2 import QQuickStyle


# Qonic owns the visual implementation of its controls. The Windows-native
# style does not support the background/contentItem customisation used by the
# QML surfaces, so the style is selected once before QGuiApplication exists.
QONIC_QUICK_CONTROLS_STYLE = "Basic"


def _configure_glyph_cache(env: MutableMapping[str, str], platform: str, qt_version: str) -> None:
    # Qt 6.12 D3D11 can resize and copy a large glyph texture for a single
    # new title or lyric character. Allocate a bounded page for large fonts.
    # These Qt switches are private. Leave other backends and overrides alone.
    if (platform != "win32" or not qt_version.startswith("6.12.")
            or env.get("QT_QUICK_BACKEND", "").lower() not in ("", "rhi")
            or env.get("QSG_RHI_BACKEND", "").lower() not in ("", "d3d11")):
        return
    size = "QSG_DISTANCEFIELD_MAX_TEXTURE_SIZE"
    full = "QSG_PREFER_FULLSIZE_GLYPHCACHE_TEXTURES"
    if size not in env and full not in env:
        # Smaller pages lost glyphs on revisiting a large mixed CJK library.
        env[size] = "8192"
        env[full] = "1"


def configure_quick_controls_style() -> None:
    """Select Qonic's non-native Controls style before creating QGuiApplication."""

    _configure_glyph_cache(os.environ, sys.platform, qVersion())
    QQuickStyle.setStyle(QONIC_QUICK_CONTROLS_STYLE)
