from __future__ import annotations

from abc import ABC, abstractmethod

from qonic_player.domain.media.track import Track
from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.playback.events import PlaybackEventListener


class IPlaybackBackend(ABC):
    """Application-facing contract implemented by every playback engine."""

    @abstractmethod
    def add_listener(self, listener: PlaybackEventListener) -> None: ...

    @abstractmethod
    def remove_listener(self, listener: PlaybackEventListener) -> None: ...

    @abstractmethod
    def load(self, track: Track, source_generation: int | None = None) -> None:
        """Load a source and bind its lifecycle events to one generation."""

    @abstractmethod
    def play(self) -> None: ...

    @abstractmethod
    def pause(self) -> None: ...

    @abstractmethod
    def stop(self) -> None: ...

    @abstractmethod
    def seek(self, position_ms: int) -> None: ...

    @abstractmethod
    def set_volume(self, value: float) -> None: ...

    @abstractmethod
    def get_volume(self) -> float: ...

    @abstractmethod
    def get_output_devices(self) -> tuple[AudioOutputDevice, ...]: ...

    @abstractmethod
    def get_current_output_device(self) -> AudioOutputDevice | None: ...

    @abstractmethod
    def select_output_device(self, device_id: str) -> None: ...

    @abstractmethod
    def get_position(self) -> int: ...

    @abstractmethod
    def get_duration(self) -> int: ...

    @abstractmethod
    def get_state(self) -> PlaybackState: ...

    @abstractmethod
    def close(self) -> None:
        """Release backend-owned resources; repeated calls must be safe."""
