from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DesktopRect:
    x: int
    y: int
    width: int
    height: int
    name: str = ""


def safe_window_rect(
    requested: DesktopRect,
    screens: tuple[DesktopRect, ...],
    *,
    minimum_width: int,
    minimum_height: int,
) -> DesktopRect:
    """Clamp persisted geometry onto a currently available desktop."""

    if not screens:
        return requested
    screen = next((item for item in screens if item.name == requested.name), None)
    if screen is None:
        screen = max(screens, key=lambda item: _intersection_area(requested, item))
    visible_area = _intersection_area(requested, screen)
    width = min(max(minimum_width, requested.width), screen.width)
    height = min(max(minimum_height, requested.height), screen.height)
    if visible_area == 0:
        return DesktopRect(
            screen.x + (screen.width - width) // 2,
            screen.y + (screen.height - height) // 2,
            width,
            height,
            screen.name,
        )
    x = min(max(requested.x, screen.x), screen.x + screen.width - width)
    y = min(max(requested.y, screen.y), screen.y + screen.height - height)
    return DesktopRect(x, y, width, height, screen.name)


def initial_window_rect(
    screens: tuple[DesktopRect, ...],
    *,
    width: int,
    height: int,
    minimum_width: int,
    minimum_height: int,
) -> DesktopRect:
    """Return a centered, usable first-launch placement on the primary screen."""

    if not screens:
        return DesktopRect(0, 0, max(minimum_width, width), max(minimum_height, height))
    screen = screens[0]
    bounded_width = min(max(minimum_width, width), screen.width)
    bounded_height = min(max(minimum_height, height), screen.height)
    return DesktopRect(
        screen.x + (screen.width - bounded_width) // 2,
        screen.y + (screen.height - bounded_height) // 2,
        bounded_width,
        bounded_height,
        screen.name,
    )


def _intersection_area(first: DesktopRect, second: DesktopRect) -> int:
    width = max(
        0,
        min(first.x + first.width, second.x + second.width)
        - max(first.x, second.x),
    )
    height = max(
        0,
        min(first.y + first.height, second.y + second.height)
        - max(first.y, second.y),
    )
    return width * height
