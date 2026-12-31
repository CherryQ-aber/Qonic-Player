from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeAlias

from qonic_player.domain.media.track import Track
from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.errors.errors import PlaybackError

LOGGER = logging.getLogger("qonic_player.playback")


@dataclass(frozen=True, slots=True)
class PlaybackCommand:
    """Intent before a backend call. A command is not a confirmed state change."""

    action: str
    source_generation: int | None
    track: Track | None = None
    position_ms: int | None = None


@dataclass(frozen=True, slots=True)
class PlaybackStateChanged:
    previous_state: PlaybackState
    current_state: PlaybackState

    def __post_init__(self) -> None:
        if self.previous_state is self.current_state:
            raise ValueError("PlaybackStateChanged requires an observable state change")


@dataclass(frozen=True, slots=True)
class PlaybackPositionChanged:
    position_ms: int

    def __post_init__(self) -> None:
        if self.position_ms < 0:
            raise ValueError("position_ms must not be negative")


@dataclass(frozen=True, slots=True)
class PlaybackDurationChanged:
    duration_ms: int

    def __post_init__(self) -> None:
        if self.duration_ms < 0:
            raise ValueError("duration_ms must not be negative")


@dataclass(frozen=True, slots=True)
class PlaybackTrackLoaded:
    track: Track
    source_generation: int

    def __post_init__(self) -> None:
        if self.source_generation < 1:
            raise ValueError("source_generation must be greater than zero")


@dataclass(frozen=True, slots=True)
class PlaybackTrackMetadataChanged:
    """Presentation metadata changed without changing playback source ownership."""

    track: Track


@dataclass(frozen=True, slots=True)
class PlaybackFinished:
    """A specific source generation reached its normal end."""

    source_generation: int

    def __post_init__(self) -> None:
        if self.source_generation < 1:
            raise ValueError("source_generation must be greater than zero")


@dataclass(frozen=True, slots=True)
class PlaybackErrorOccurred:
    error: PlaybackError
    source_generation: int

    def __post_init__(self) -> None:
        if self.source_generation < 1:
            raise ValueError("source_generation must be greater than zero")


@dataclass(frozen=True, slots=True)
class PlaybackErrorDismissed:
    """The user-facing attempted-source error was dismissed without state changes."""

    source_generation: int

    def __post_init__(self) -> None:
        if self.source_generation < 1:
            raise ValueError("source_generation must be greater than zero")


@dataclass(frozen=True, slots=True)
class AudioOutputDevicesChanged:
    devices: tuple[AudioOutputDevice, ...]
    current_device: AudioOutputDevice | None

    def __post_init__(self) -> None:
        if self.current_device is not None and self.current_device not in self.devices:
            raise ValueError("current_device must belong to devices")


PlaybackEvent: TypeAlias = (
    PlaybackStateChanged
    | PlaybackPositionChanged
    | PlaybackDurationChanged
    | PlaybackTrackLoaded
    | PlaybackTrackMetadataChanged
    | PlaybackFinished
    | PlaybackErrorOccurred
    | PlaybackErrorDismissed
    | AudioOutputDevicesChanged
)
PlaybackEventListener: TypeAlias = Callable[[PlaybackEvent], None]


class PlaybackEventDispatcher:
    """Small local observer helper shared by backend and controller layers."""

    def __init__(self) -> None:
        self._listeners: list[PlaybackEventListener] = []

    def add_listener(self, listener: PlaybackEventListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: PlaybackEventListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def clear(self) -> None:
        self._listeners.clear()

    def emit(self, event: PlaybackEvent | PlaybackCommand) -> None:
        for listener in tuple(self._listeners):
            try:
                listener(event)
            except Exception:
                LOGGER.exception(
                    "Playback event listener failed for %s",
                    type(event).__name__,
                )
