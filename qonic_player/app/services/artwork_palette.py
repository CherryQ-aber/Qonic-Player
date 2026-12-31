from __future__ import annotations

import colorsys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage


@dataclass(frozen=True, slots=True)
class ArtworkPresentation:
    artwork_path: str = ""
    background_color: str = "#10151c"
    surface_color: str = "#202833"
    accent_color: str = "#78a9d4"
    text_color: str = "#f4f7fb"
    ambient_top_color: str = "#1b1b1d"
    ambient_middle_color: str = "#161618"
    ambient_bottom_color: str = "#101012"
    # Spatial samples shared by the sleeve environment and glass. NW, NE, SW, SE.
    corners: tuple[str, ...] = ()

    @property
    def luminance(self) -> float:
        """Mean relative luminance of the four regions, independent of accent highlights."""
        if len(self.corners) != 4:
            return 0.0

        def linear(value: float) -> float:
            return value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4

        total = 0.0
        for sample in self.corners:
            r, g, b, _ = QColor(sample).getRgbF()
            total += 0.2126 * linear(r) + 0.7152 * linear(g) + 0.0722 * linear(b)
        return total / 4


def resolve_artwork_presentation(artwork_path: str) -> ArtworkPresentation:
    """Build a restrained dark palette from a cached artwork image."""

    path = Path(artwork_path).expanduser().resolve(strict=False) if artwork_path else None
    if path is None or not path.is_file():
        return ArtworkPresentation()

    image = QImage(str(path))
    if image.isNull():
        # A path is not presentation-ready artwork until Qt can decode it.
        # Returning an empty path keeps the QML fallback visible.
        return ArtworkPresentation()
    return presentation_from_image(image, str(path))


def presentation_from_image(image: QImage, location: str) -> ArtworkPresentation:
    """One palette authority for decoded local and session images."""
    if image.isNull():
        return ArtworkPresentation()
    sample = image.scaled(
        32,
        32,
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.SmoothTransformation,
    ).convertToFormat(QImage.Format.Format_RGBA8888)
    colors: list[tuple[float, float, float]] = []
    accent_candidates: list[tuple[float, tuple[float, float, float]]] = []
    corners = [[] for _ in range(4)]
    for y in range(sample.height()):
        for x in range(sample.width()):
            color = sample.pixelColor(x, y)
            if color.alpha() < 64:
                continue
            rgb = (color.redF(), color.greenF(), color.blueF())
            colors.append(rgb)
            quadrant = int(x * 2 >= sample.width()) + 2 * int(y * 2 >= sample.height())
            corners[quadrant].append(rgb)
            hue, saturation, value = colorsys.rgb_to_hsv(*rgb)
            del hue
            luminance = 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]
            score = saturation * 1.5 + value * 0.35 - abs(luminance - 0.55) * 0.45
            accent_candidates.append((score, rgb))

    if not colors:
        return ArtworkPresentation(artwork_path=location)

    average = tuple(sum(color[index] for color in colors) / len(colors) for index in range(3))
    _, accent_rgb = max(accent_candidates, key=lambda item: item[0])
    accent_h, accent_s, accent_v = colorsys.rgb_to_hsv(*accent_rgb)
    accent = colorsys.hsv_to_rgb(
        accent_h,
        max(0.42, min(0.82, accent_s)),
        max(0.60, min(0.82, accent_v)),
    )
    background = _blend(average, (0.035, 0.055, 0.08), 0.72)
    surface = _blend(average, (0.08, 0.11, 0.15), 0.56)
    ambient_top, ambient_middle, ambient_bottom = _ambient_colors(colors)
    # A monochrome cover has no meaningful hue. Do not invent blue/red by
    # imposing a minimum saturation on a near-gray artwork sample.
    accent_hex = "#a4a4a6" if ambient_top == "#1b1b1d" else _hex_color(accent)
    return ArtworkPresentation(
        artwork_path=location,
        ambient_top_color=ambient_top,
        ambient_middle_color=ambient_middle,
        ambient_bottom_color=ambient_bottom,
        background_color=_hex_color(background),
        surface_color=_hex_color(surface),
        accent_color=accent_hex,
        corners=tuple(
            _hex_color(tuple(sum(channel) / len(part) for channel in zip(*part)) if part else average)
            for part in corners
        ),
    )


def _ambient_colors(colors: list[tuple[float, float, float]]) -> tuple[str, str, str]:
    """Select a supported chromatic hue; never average white/gray into the scene."""
    buckets: list[list[tuple[float, float, float]]] = [[] for _ in range(12)]
    for rgb in colors:
        hue, sat, value = colorsys.rgb_to_hsv(*rgb)
        if sat >= 0.22 and value >= 0.18:
            buckets[int(hue * 12) % 12].append((hue, sat, value))
    # Circular neighboring bins prevent a red hue split at the 0/1 seam.
    groups = [buckets[(i - 1) % 12] + buckets[i] + buckets[(i + 1) % 12] for i in range(12)]
    best = max(groups, key=len)
    if len(best) < max(4, len(colors) * 0.025):
        return "#1b1b1d", "#161618", "#101012"
    import math
    x = sum(math.cos(h * math.tau) * s for h, s, _ in best)
    y = sum(math.sin(h * math.tau) * s for h, s, _ in best)
    hue = math.atan2(y, x) / math.tau % 1.0
    sat = max(0.48, min(0.82, sum(s for _, s, _ in best) / len(best)))
    return (
        _hex_color(colorsys.hsv_to_rgb(hue, sat, 0.27)),
        _hex_color(colorsys.hsv_to_rgb(hue, sat * 0.8, 0.16)),
        "#0d1015",
    )


def _blend(
    source: tuple[float, float, float],
    target: tuple[float, float, float],
    target_weight: float,
) -> tuple[float, float, float]:
    return tuple(
        source[index] * (1.0 - target_weight) + target[index] * target_weight
        for index in range(3)
    )


def _hex_color(rgb: tuple[float, float, float]) -> str:
    color = QColor.fromRgbF(*(max(0.0, min(1.0, channel)) for channel in rgb))
    return color.name(QColor.NameFormat.HexRgb)
