from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class AudioOutputDevice:
    """Qt-free descriptor for an available audio output route."""

    device_id: str
    display_name: str
    is_default: bool = False

    def __post_init__(self) -> None:
        if not self.device_id:
            raise ValueError("device_id must not be empty")
        if not self.display_name:
            raise ValueError("display_name must not be empty")
