from __future__ import annotations

from qonic_player.domain.media.track import Track
from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.errors.errors import PlaybackError
from qonic_player.playback.events import (
    PlaybackDurationChanged,
    PlaybackEventDispatcher,
    PlaybackEventListener,
    PlaybackPositionChanged,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
)
from qonic_player.playback.interfaces.playback_backend import IPlaybackBackend


class NullPlaybackBackend(IPlaybackBackend):
    """In-memory backend used only to verify architecture and state flow."""

    def __init__(self) -> None:
        self._track: Track | None = None
        self._state = PlaybackState.STOPPED
        self._volume = 0.8
        self._output_devices = (
            AudioOutputDevice("null-default", "Null Audio Output", True),
        )
        self._current_output_device = self._output_devices[0]
        self._position_ms = 0
        self._source_generation = 0
        self._events = PlaybackEventDispatcher()
        self._closed = False

    def add_listener(self, listener: PlaybackEventListener) -> None:
        self._events.add_listener(listener)

    def remove_listener(self, listener: PlaybackEventListener) -> None:
        self._events.remove_listener(listener)

    def load(self, track: Track, source_generation: int | None = None) -> None:
        source_generation = self._accept_source_generation(source_generation)
        previous_duration = self.get_duration()
        previous_position = self._position_ms
        previous_state = self._state
        self._track = track
        self._position_ms = 0
        self._state = PlaybackState.STOPPED
        self._events.emit(PlaybackTrackLoaded(track, source_generation))
        if track.duration_ms != previous_duration:
            self._events.emit(PlaybackDurationChanged(track.duration_ms))
        if previous_state is not self._state:
            self._events.emit(PlaybackStateChanged(previous_state, self._state))
        if previous_position != self._position_ms:
            self._events.emit(PlaybackPositionChanged(self._position_ms))

    def play(self) -> None:
        if self._track is None:
            raise PlaybackError("No track has been loaded")
        self._change_state(PlaybackState.PLAYING)

    def pause(self) -> None:
        if self._state is PlaybackState.PLAYING:
            self._change_state(PlaybackState.PAUSED)

    def stop(self) -> None:
        previous_position = self._position_ms
        self._position_ms = 0
        self._change_state(PlaybackState.STOPPED)
        if previous_position != self._position_ms:
            self._events.emit(PlaybackPositionChanged(self._position_ms))

    def seek(self, position_ms: int) -> None:
        if position_ms < 0:
            raise PlaybackError("Playback position must not be negative")
        new_position = min(position_ms, self.get_duration())
        if new_position == self._position_ms:
            return
        self._position_ms = new_position
        self._events.emit(PlaybackPositionChanged(self._position_ms))

    def set_volume(self, value: float) -> None:
        if not 0.0 <= value <= 1.0:
            raise PlaybackError("Volume must be between 0.0 and 1.0")
        self._volume = float(value)

    def get_volume(self) -> float:
        return self._volume

    def get_output_devices(self) -> tuple[AudioOutputDevice, ...]:
        return self._output_devices

    def get_current_output_device(self) -> AudioOutputDevice | None:
        return self._current_output_device

    def select_output_device(self, device_id: str) -> None:
        device = next(
            (device for device in self._output_devices if device.device_id == device_id),
            None,
        )
        if device is None:
            raise PlaybackError(f"Unknown audio output device: {device_id}")
        self._current_output_device = device

    def get_position(self) -> int:
        return self._position_ms

    def get_duration(self) -> int:
        return self._track.duration_ms if self._track else 0

    def get_state(self) -> PlaybackState:
        return self._state

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._events.clear()

    def _change_state(self, new_state: PlaybackState) -> None:
        if new_state is self._state:
            return
        previous_state = self._state
        self._state = new_state
        self._events.emit(PlaybackStateChanged(previous_state, new_state))

    def _accept_source_generation(self, requested: int | None) -> int:
        source_generation = self._source_generation + 1 if requested is None else requested
        if source_generation <= self._source_generation:
            raise PlaybackError("source_generation must increase for every load")
        self._source_generation = source_generation
        return source_generation
