from __future__ import annotations

import logging
import math
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from PySide6.QtCore import QBuffer, QIODevice, QUrl, qVersion
from PySide6.QtMultimedia import QAudioDevice, QAudioOutput, QMediaDevices, QMediaPlayer

try:
    from PySide6.QtMultimedia import QAudioBufferOutput
except ImportError:  # pragma: no cover - compatibility fallback for broken runtimes.
    QAudioBufferOutput = None  # type: ignore[assignment,misc]

from qonic_player.domain.audio.decoded_audio import DecodedAudioFrame
from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.domain.media.track import Track
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.errors.errors import (
    BackendError,
    MediaLoadError,
    MissingMediaError,
    PlaybackError,
    SeekError,
    UnsupportedMediaError,
)
from qonic_player.playback.backends import windows_output_snapshot
from qonic_player.playback.events import (
    AudioOutputDevicesChanged,
    PlaybackDurationChanged,
    PlaybackErrorOccurred,
    PlaybackEventDispatcher,
    PlaybackEventListener,
    PlaybackFinished,
    PlaybackPositionChanged,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
)
from qonic_player.playback.interfaces.playback_backend import IPlaybackBackend
from qonic_player.playback.interfaces.decoded_audio_observation import (
    DecodedAudioFrameListener,
)
from qonic_player.playback.output_devices import AudioOutputDeviceRegistry

LOGGER = logging.getLogger("qonic_player.playback.qt_media")


class QtMediaBackend(IPlaybackBackend):
    """Qt Multimedia adapter with per-source player lifecycle isolation."""

    def __init__(self) -> None:
        self._events = PlaybackEventDispatcher()
        self._player: QMediaPlayer | None = None
        self._source_device: QIODevice | None = None
        self.prepared_online = None
        self.decoded_generation = None
        self.lifecycle_ms = {}
        self._audio_output: QAudioOutput | None = QAudioOutput()
        self._audio_buffer_output: Any | None = None
        self._audio_buffer_callback: Callable[[object], None] | None = None
        self._decoded_audio_listeners: list[DecodedAudioFrameListener] = []
        self._media_devices: QMediaDevices | None = QMediaDevices()
        self._output_snapshot = None
        self._output_device_registry = AudioOutputDeviceRegistry()
        self._qt_output_devices: dict[str, QAudioDevice] = {}
        self._connections: list[tuple[object, Callable[..., None]]] = []

        self._track: Track | None = None
        self._source_generation = 0
        self._state = PlaybackState.STOPPED
        self._position_ms = 0
        self._duration_ms = 0
        self._volume = 0.8
        self._media_status = QMediaPlayer.MediaStatus.NoMedia
        self._error_published_for_source = False
        self._active_error = False
        self._finished_emitted = False
        self._buffering_progress_observed = False
        self._pending_seek_target_ms: int | None = None
        self._loading_seek: int | None = None
        self._stop_waiting_for_state = False
        self._deferred_stop_position: int | None = None
        self._closed = False

        self._audio_output.setVolume(self._volume)
        self._media_devices.audioOutputsChanged.connect(self._on_audio_outputs_changed)
        self._refresh_output_devices(emit_event=False)

    def add_listener(self, listener: PlaybackEventListener) -> None:
        self._events.add_listener(listener)

    def remove_listener(self, listener: PlaybackEventListener) -> None:
        self._events.remove_listener(listener)

    def add_decoded_audio_listener(self, listener: DecodedAudioFrameListener) -> None:
        """Observe decoded PCM without exposing QMediaPlayer to composition/QML."""

        if listener not in self._decoded_audio_listeners:
            self._decoded_audio_listeners.append(listener)

    def remove_decoded_audio_listener(self, listener: DecodedAudioFrameListener) -> None:
        if listener in self._decoded_audio_listeners:
            self._decoded_audio_listeners.remove(listener)

    @property
    def decoded_audio_observation_supported(self) -> bool:
        return QAudioBufferOutput is not None

    @property
    def decoded_audio_output_attached(self) -> bool:
        return self._audio_buffer_output is not None

    def _source_url(self, track: Track) -> QUrl:
        """Validate local media before retiring the confirmed source."""
        raw_path = track.file_path.strip()
        if not raw_path:
            raise MissingMediaError("The track does not have a media file path")

        media_path = Path(raw_path).expanduser().resolve(strict=False)
        if not media_path.is_file():
            raise MissingMediaError(
                f"The media file does not exist: {media_path}",
                context={"path": str(media_path)},
            )
        return QUrl.fromLocalFile(str(media_path))

    def _prepare_source(self, track: Track) -> QUrl | QIODevice:
        if self.prepared_online and not track.file_path and self.prepared_online[0] == track.track_id:
            if isinstance(self.prepared_online[1], QIODevice):
                return self.prepared_online[1]
            device = QBuffer()
            device.setData(self.prepared_online[1])
            if not device.open(QIODevice.ReadOnly):
                raise PlaybackError("Cannot open validated media")
            return device
        return self._source_url(track)

    def load(self, track: Track, source_generation: int | None = None) -> None:
        source = self._prepare_source(track)
        if isinstance(source, QIODevice) and (
            not source.isReadable() or source.isSequential() or source.parent() is not None
        ):
            raise PlaybackError("Expected an owned, readable, seekable media device")
        source_generation = self._accept_source_generation(source_generation)
        self._retire_player()
        self._reset_source_observables()
        self._source_generation = source_generation
        self._track = track
        LOGGER.info("Loading track %s generation %s", track.track_id, source_generation)

        player = QMediaPlayer()
        player.setAudioOutput(self._require_audio_output())
        self._player = player
        self._connect_signals(player, source_generation)
        self._attach_audio_buffer_output(player, source_generation)
        started = time.monotonic()
        if isinstance(source, QIODevice):
            self._source_device = source
            player.setSourceDevice(source)
        else:
            player.setSource(source)
        self._report_wait("setSourceDevice" if self._source_device is not None else "setSource", started)
        self._events.emit(PlaybackTrackLoaded(track, source_generation))

    def play(self) -> None:
        if self._track is None:
            raise PlaybackError("No track has been loaded")
        player = self._require_player()
        if self._media_status is QMediaPlayer.MediaStatus.EndOfMedia:
            self._finished_emitted = False
        player.play()

    def pause(self) -> None:
        self._require_player().pause()

    def stop(self) -> None:
        player = self._require_player()
        self._loading_seek = None
        self._stop_waiting_for_state = (
            self._position_ms != 0 and self._state is not PlaybackState.STOPPED
        )
        self._deferred_stop_position = None
        started = time.monotonic()
        player.stop()
        self._report_wait("stop", started)

    def _report_wait(self, action, started):
        elapsed = time.monotonic() - started
        self.lifecycle_ms[action] = max(self.lifecycle_ms.get(action, 0), round(elapsed * 1000, 2))
        if elapsed >= .100:
            LOGGER.warning("Qt %s took %.0f ms (device=%s)", action, elapsed * 1000,
                           self._source_device is not None)

    def seek(self, position_ms: int) -> None:
        if position_ms < 0:
            raise SeekError("Playback position must not be negative")
        player = self._require_player()
        cache = getattr(self._source_device, "cache", None)
        if cache:
            cache.prioritize(position_ms)
        # Source confirmation precedes Qt duration/seekability for a local file.
        # Keep only the latest request on this player until LoadedMedia.
        if player.mediaStatus() == QMediaPlayer.MediaStatus.LoadingMedia:
            self._loading_seek = int(position_ms)
            return
        self._loading_seek = None
        target_ms = min(int(position_ms), self._duration_ms)
        if target_ms < self._duration_ms:
            self._finished_emitted = False
        self._buffering_progress_observed = False
        self._pending_seek_target_ms = target_ms
        player.setPosition(target_ms)

    def set_volume(self, value: float) -> None:
        try:
            numeric_value = float(value)
        except (TypeError, ValueError) as error:
            raise PlaybackError("Volume must be between 0.0 and 1.0") from error
        if not math.isfinite(numeric_value) or not 0.0 <= numeric_value <= 1.0:
            raise PlaybackError("Volume must be between 0.0 and 1.0")
        audio_output = self._require_audio_output()
        self._volume = numeric_value
        audio_output.setVolume(self._volume)

    def get_volume(self) -> float:
        return self._volume

    def get_output_devices(self) -> tuple[AudioOutputDevice, ...]:
        return self._output_device_registry.devices

    def get_current_output_device(self) -> AudioOutputDevice | None:
        return self._output_device_registry.current_device

    def select_output_device(self, device_id: str) -> None:
        changed = self._output_device_registry.select(device_id)
        if not changed:
            return
        qt_device = self._qt_output_devices[device_id]
        self._require_audio_output().setDevice(qt_device)
        LOGGER.info("Audio output device selected: %s", device_id)
        self._publish_output_devices()

    def get_position(self) -> int:
        return self._position_ms

    def get_duration(self) -> int:
        return self._duration_ms

    def get_playback_rate(self) -> float:
        """Read the active source's media clock without exporting the Qt player."""
        return self._player.playbackRate() if self._player is not None else 1.0

    def get_state(self) -> PlaybackState:
        return self._state

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._events.clear()
        self._retire_player()
        self._decoded_audio_listeners.clear()

        audio_output = self._audio_output
        media_devices = self._media_devices
        if media_devices is not None:
            try:
                media_devices.audioOutputsChanged.disconnect(
                    self._on_audio_outputs_changed
                )
            except (RuntimeError, TypeError):
                LOGGER.debug("Audio output signal was already disconnected", exc_info=True)
            media_devices.deleteLater()
        if audio_output is not None:
            audio_output.deleteLater()
        self._media_devices = None
        self._audio_output = None
        self._track = None

    def _on_audio_outputs_changed(self) -> None:
        if self._closed:
            return
        # Windows can notify on unrelated stream starts. Only elide a redundant
        # enumeration after the last native observation agreed with Qt.
        observed = None
        if sys.platform == "win32" and qVersion() == "6.12.1" and not self._active_error:
            observed = windows_output_snapshot.snapshot()
        if self._closed or (observed is not None and observed == self._output_snapshot):
            return
        self._output_snapshot = None
        self._refresh_output_devices(emit_event=True)
        if observed is not None:
            default, endpoints = observed
            names = {key: device.description() for key, device in self._qt_output_devices.items()}
            if (any(item.is_default and item.device_id == default for item in self.get_output_devices())
                    and names == {key: values[0] for key, values in endpoints.items()}):
                self._output_snapshot = observed

    def _refresh_output_devices(self, *, emit_event: bool) -> None:
        qt_devices = tuple(QMediaDevices.audioOutputs())
        default_qt_device = QMediaDevices.defaultAudioOutput()
        default_id = (
            self._device_id(default_qt_device)
            if not default_qt_device.isNull()
            else None
        )
        self._qt_output_devices = {
            self._device_id(device): device
            for device in qt_devices
            if not device.isNull()
        }
        descriptors = tuple(
            AudioOutputDevice(
                device_id=device_id,
                display_name=device.description() or "Unnamed Audio Output",
                is_default=device_id == default_id,
            )
            for device_id, device in self._qt_output_devices.items()
        )
        previous_current_id = (
            self._output_device_registry.current_device.device_id
            if self._output_device_registry.current_device is not None
            else None
        )
        changed = self._output_device_registry.refresh(descriptors, default_id)
        current = self._output_device_registry.current_device
        current_id = current.device_id if current is not None else None
        if current_id != previous_current_id:
            audio_output = self._require_audio_output()
            qt_device = self._qt_output_devices.get(current_id or "")
            audio_output.setDevice(qt_device if qt_device is not None else QAudioDevice())
            if previous_current_id is not None:
                LOGGER.warning(
                    "Selected audio output disappeared; fallback=%s",
                    current_id or "<none>",
                )
        if changed:
            LOGGER.info("Audio outputs refreshed: %s device(s)", len(descriptors))
            if emit_event:
                self._publish_output_devices()

    def _publish_output_devices(self) -> None:
        self._events.emit(
            AudioOutputDevicesChanged(
                self.get_output_devices(),
                self.get_current_output_device(),
            )
        )

    @staticmethod
    def _device_id(device: QAudioDevice) -> str:
        return bytes(device.id()).hex()

    def _connect_signals(self, player: QMediaPlayer, source_generation: int) -> None:
        connections: list[tuple[object, Callable[..., None]]] = [
            (
                player.playbackStateChanged,
                lambda qt_state: self._on_playback_state_changed(
                    player, source_generation, qt_state
                ),
            ),
            (
                player.mediaStatusChanged,
                lambda status: self._on_media_status_changed(
                    player, source_generation, status
                ),
            ),
            (
                player.positionChanged,
                lambda position_ms: self._on_position_changed(
                    player, source_generation, position_ms
                ),
            ),
            (
                player.durationChanged,
                lambda duration_ms: self._on_duration_changed(
                    player, source_generation, duration_ms
                ),
            ),
            (
                player.errorOccurred,
                lambda error, error_string: self._on_error_occurred(
                    player, source_generation, error, error_string
                ),
            ),
        ]
        for signal, callback in connections:
            signal.connect(callback)  # type: ignore[union-attr]
        self._connections = connections

    def _disconnect_signals(self) -> None:
        for signal, callback in self._connections:
            try:
                signal.disconnect(callback)  # type: ignore[union-attr]
            except (RuntimeError, TypeError):
                LOGGER.debug("Qt signal was already disconnected", exc_info=True)
        self._connections.clear()

    def _attach_audio_buffer_output(
        self, player: QMediaPlayer, source_generation: int
    ) -> None:
        if QAudioBufferOutput is None:
            LOGGER.warning(
                "QAudioBufferOutput is unavailable; visual analysis remains inactive"
            )
            return
        audio_buffer_output = QAudioBufferOutput()
        callback = lambda audio_buffer: self._on_audio_buffer_received(
            player, source_generation, audio_buffer
        )
        audio_buffer_output.audioBufferReceived.connect(callback)
        player.setAudioBufferOutput(audio_buffer_output)
        self._audio_buffer_output = audio_buffer_output
        self._audio_buffer_callback = callback

    def _disconnect_audio_buffer_output(self, player: QMediaPlayer) -> None:
        audio_buffer_output = self._audio_buffer_output
        callback = self._audio_buffer_callback
        self._audio_buffer_output = None
        self._audio_buffer_callback = None
        if audio_buffer_output is None:
            return
        if callback is not None:
            try:
                audio_buffer_output.audioBufferReceived.disconnect(callback)
            except (RuntimeError, TypeError):
                LOGGER.debug("Audio buffer signal was already disconnected", exc_info=True)
        player.setAudioBufferOutput(None)
        audio_buffer_output.deleteLater()

    def _on_audio_buffer_received(
        self,
        player: QMediaPlayer,
        source_generation: int,
        audio_buffer: object,
    ) -> None:
        if not self._is_active_source(player, source_generation):
            return
        try:
            is_valid = getattr(audio_buffer, "isValid", lambda: False)()
            if not is_valid:
                return
            audio_format = audio_buffer.format()
            sample_rate_hz = int(audio_format.sampleRate())
            channel_count = int(audio_format.channelCount())
            sample_format = getattr(audio_format.sampleFormat(), "name", "Unknown")
            pcm = bytes(audio_buffer.data())
        except (AttributeError, RuntimeError, TypeError, ValueError):
            LOGGER.debug("Ignoring unreadable decoded audio buffer", exc_info=True)
            return
        if sample_rate_hz <= 0 or channel_count <= 0 or not pcm:
            return
        self.decoded_generation = source_generation
        frame = DecodedAudioFrame(
            pcm=pcm,
            sample_rate_hz=sample_rate_hz,
            channel_count=channel_count,
            sample_format=sample_format,
            source_generation=source_generation,
        )
        for listener in tuple(self._decoded_audio_listeners):
            try:
                listener(frame)
            except (RuntimeError, TypeError, ValueError):
                LOGGER.exception("Decoded-audio observer failed")

    def stop_streaming(self, cache):
        if getattr(self._source_device, "cache", None) is not cache:
            return False
        # stop() alone can wait for a blocked FFmpeg read on a subsequent Qt event.
        self._retire_player()
        self._reset_source_observables()
        return True

    def revoke_online(self, key, reason="denied"):
        if self._source_device is None or not self._track or self._track.track_id != key:
            return
        self._active_error = True
        self._retire_player()
        if reason == "source_unavailable":
            self._reset_source_observables()
            return
        error = (QMediaPlayer.Error.NetworkError if reason in ("network", "timeout", "unavailable", "service_unavailable")
                 else QMediaPlayer.Error.AccessDeniedError)
        if ":private:" in key:
            self._track = Track(key, "", "账号会话已结束" if reason == "auth_required" else "在线音源已停止", "")
        self._publish_error(error, "Online access ended: " + str(reason), self._source_generation)
        self._publish_state(PlaybackState.ERROR)

    def _retire_player(self) -> None:
        player = self._player
        if player is None:
            return
        self._disconnect_signals()
        self._disconnect_audio_buffer_output(player)
        self._player = None
        started = time.monotonic()
        # Wake cancellable device readers before FFmpeg joins its decoding threads.
        abort = getattr(self._source_device, "abort", None)
        if callable(abort):
            try:
                abort()
            except (RuntimeError, OSError):
                LOGGER.warning("Device abort failed during retirement")
        player.stop()
        self._report_wait("retireStop", started)
        clearing = time.monotonic()
        player.setSource(QUrl())
        self._report_wait("clearSource", clearing)
        if self._source_device is not None:
            self._source_device.close()
            self._source_device = None
        player.setAudioOutput(None)
        player.deleteLater()
        self._report_wait("retire", started)

    def _reset_source_observables(self) -> None:
        self._error_published_for_source = False
        self._active_error = False
        self._finished_emitted = False
        self._buffering_progress_observed = False
        self._pending_seek_target_ms = None
        self._loading_seek = None
        self._media_status = QMediaPlayer.MediaStatus.NoMedia
        self._stop_waiting_for_state = False
        self._deferred_stop_position = None

        if self._state is not PlaybackState.STOPPED:
            self._publish_state(PlaybackState.STOPPED)
        if self._position_ms != 0:
            self._position_ms = 0
            self._events.emit(PlaybackPositionChanged(0))
        if self._duration_ms != 0:
            self._duration_ms = 0
            self._events.emit(PlaybackDurationChanged(0))

    def _on_playback_state_changed(
        self,
        player: QMediaPlayer,
        source_generation: int,
        _qt_state: QMediaPlayer.PlaybackState,
    ) -> None:
        if not self._is_active_source(player, source_generation):
            return
        self._publish_state(self._mapped_state(player))

    def _on_media_status_changed(
        self,
        player: QMediaPlayer,
        source_generation: int,
        status: QMediaPlayer.MediaStatus,
    ) -> None:
        if not self._is_active_source(player, source_generation):
            return
        self._media_status = status
        if status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._loading_seek = None
        if status == QMediaPlayer.MediaStatus.LoadedMedia and self._loading_seek is not None:
            target, self._loading_seek = self._loading_seek, None
            if self._duration_ms > 0 and player.isSeekable():
                self.seek(target)
        if status in (
            QMediaPlayer.MediaStatus.StalledMedia,
            QMediaPlayer.MediaStatus.BufferingMedia,
        ):
            self._buffering_progress_observed = False

        if status is QMediaPlayer.MediaStatus.InvalidMedia:
            if hasattr(self._source_device, "fail"):
                self._source_device.fail()
            error = player.error()
            if error is QMediaPlayer.Error.NoError:
                self._publish_error(
                    QMediaPlayer.Error.FormatError,
                    "Qt reported invalid media without an error detail",
                    source_generation,
                )
            else:
                self._publish_error(error, player.errorString(), source_generation)
            self._active_error = True
            self._publish_state(PlaybackState.ERROR)
            return

        if status is QMediaPlayer.MediaStatus.EndOfMedia:
            cache = getattr(self._source_device, "cache", None)
            if cache and not cache.verified:
                # The lease timer handles failed or pending final checks off the Qt stack.
                cache.finish()
                return
            self._publish_state(self._mapped_state(player))
            if not self._finished_emitted:
                self._finished_emitted = True
                self._events.emit(PlaybackFinished(source_generation))
            return

        self._publish_state(self._mapped_state(player))

    def complete_verified_end(self, cache):
        if (getattr(self._source_device, "cache", None) is cache and self._player
                and self._media_status == QMediaPlayer.MediaStatus.EndOfMedia
                and not self._finished_emitted and cache.verified):
            self._on_media_status_changed(self._player, self._source_generation, self._media_status)

    def _on_position_changed(
        self,
        player: QMediaPlayer,
        source_generation: int,
        position_ms: int,
    ) -> None:
        if not self._is_active_source(player, source_generation):
            return
        normalized = max(0, int(position_ms))
        if normalized == self._position_ms:
            return
        previous_position = self._position_ms
        self._position_ms = normalized
        seek_target = self._pending_seek_target_ms
        is_seek_confirmation = (
            seek_target is not None and abs(normalized - seek_target) <= 500
        )
        if is_seek_confirmation:
            self._pending_seek_target_ms = None
        elif (
            normalized > previous_position
            and player.playbackState() is QMediaPlayer.PlaybackState.PlayingState
            and self._media_status
            in (
                QMediaPlayer.MediaStatus.StalledMedia,
                QMediaPlayer.MediaStatus.BufferingMedia,
            )
        ):
            # Qt can leave MediaStatus at BufferingMedia after a seek/rapid
            # transport sequence even while decoded position is advancing.
            # Actual post-seek progression is positive evidence that the
            # pipeline is flowing; it is not a timeout-based state guess.
            self._buffering_progress_observed = True
            self._publish_state(self._mapped_state(player))
        if self._stop_waiting_for_state and normalized == 0:
            self._deferred_stop_position = normalized
            return
        self._events.emit(PlaybackPositionChanged(normalized))

    def _on_duration_changed(
        self,
        player: QMediaPlayer,
        source_generation: int,
        duration_ms: int,
    ) -> None:
        if not self._is_active_source(player, source_generation):
            return
        normalized = max(0, int(duration_ms))
        if normalized == self._duration_ms:
            return
        self._duration_ms = normalized
        self._events.emit(PlaybackDurationChanged(normalized))

    def _on_error_occurred(
        self,
        player: QMediaPlayer,
        source_generation: int,
        error: QMediaPlayer.Error,
        error_string: str,
    ) -> None:
        if (
            not self._is_active_source(player, source_generation)
            or error is QMediaPlayer.Error.NoError
        ):
            return
        if hasattr(self._source_device, "fail"):
            self._source_device.fail()
        self._publish_error(error, error_string, source_generation)
        self._active_error = True
        self._publish_state(PlaybackState.ERROR)

    def _mapped_state(self, player: QMediaPlayer) -> PlaybackState:
        return self._map_qt_state(
            player.playbackState(),
            self._media_status,
            active_error=self._active_error,
            buffering_progress_observed=self._buffering_progress_observed,
        )

    @staticmethod
    def _map_qt_state(
        qt_state: QMediaPlayer.PlaybackState,
        media_status: QMediaPlayer.MediaStatus,
        *,
        active_error: bool = False,
        buffering_progress_observed: bool = False,
    ) -> PlaybackState:
        """Map transport truth before transient media-pipeline status.

        A paused Qt transport is a completed Pause acknowledgement even while
        the decoder still reports BufferingMedia.  BUFFERING is reserved for an
        actually playing Qt transport whose media pipeline is stalled/filling.
        """

        if active_error or media_status is QMediaPlayer.MediaStatus.InvalidMedia:
            return PlaybackState.ERROR
        if qt_state is QMediaPlayer.PlaybackState.PausedState:
            return PlaybackState.PAUSED
        if media_status is QMediaPlayer.MediaStatus.LoadingMedia:
            return PlaybackState.LOADING
        if qt_state is QMediaPlayer.PlaybackState.PlayingState:
            if media_status in (
                QMediaPlayer.MediaStatus.StalledMedia,
                QMediaPlayer.MediaStatus.BufferingMedia,
            ):
                return (
                    PlaybackState.PLAYING
                    if buffering_progress_observed
                    else PlaybackState.BUFFERING
                )
            return PlaybackState.PLAYING
        return PlaybackState.STOPPED

    def _publish_state(self, state: PlaybackState) -> None:
        if state is self._state:
            return
        previous_state = self._state
        self._state = state
        self._events.emit(PlaybackStateChanged(previous_state, state))
        if self._stop_waiting_for_state and state is PlaybackState.STOPPED:
            self._stop_waiting_for_state = False
            if self._deferred_stop_position is not None:
                position_ms = self._deferred_stop_position
                self._deferred_stop_position = None
                self._events.emit(PlaybackPositionChanged(position_ms))

    def _publish_error(
        self,
        error: QMediaPlayer.Error,
        error_string: str,
        source_generation: int,
    ) -> None:
        if self._error_published_for_source:
            return
        self._error_published_for_source = True
        message = {
            QMediaPlayer.Error.ResourceError: "The media resource could not be read",
            QMediaPlayer.Error.FormatError: "The media format is unsupported or invalid",
            QMediaPlayer.Error.NetworkError: "The network media resource is unavailable",
            QMediaPlayer.Error.AccessDeniedError: "Access to the media resource was denied",
        }.get(error, "The media could not be played")
        LOGGER.error(
            "Qt Multimedia error %s for track %s generation %s: %s",
            error.name,
            self._track.track_id if self._track is not None else "<none>",
            source_generation,
            error_string or "<no detail>",
        )
        translated_error = {
            QMediaPlayer.Error.ResourceError: MediaLoadError(
                message,
                code="PLAYBACK_MEDIA_RESOURCE_FAILURE",
                context={"source_generation": source_generation},
            ),
            QMediaPlayer.Error.FormatError: UnsupportedMediaError(
                message,
                context={"source_generation": source_generation},
            ),
            QMediaPlayer.Error.NetworkError: MediaLoadError(
                message,
                code="PLAYBACK_MEDIA_NETWORK_UNAVAILABLE",
                recoverable=True,
                context={"source_generation": source_generation},
            ),
            QMediaPlayer.Error.AccessDeniedError: MediaLoadError(
                message,
                code="PLAYBACK_MEDIA_ACCESS_DENIED",
                context={"source_generation": source_generation},
            ),
        }.get(
            error,
            BackendError(
                message,
                context={"source_generation": source_generation},
            ),
        )
        self._events.emit(PlaybackErrorOccurred(translated_error, source_generation))

    def _is_active_source(
        self, player: QMediaPlayer, source_generation: int
    ) -> bool:
        return (
            not self._closed
            and player is self._player
            and source_generation == self._source_generation
        )

    def _accept_source_generation(self, requested: int | None) -> int:
        source_generation = self._source_generation + 1 if requested is None else requested
        if source_generation <= self._source_generation:
            raise PlaybackError("source_generation must increase for every load")
        return source_generation

    def _require_player(self) -> QMediaPlayer:
        if self._closed or self._player is None:
            raise BackendError("The playback backend is closed")
        return self._player

    def _require_audio_output(self) -> QAudioOutput:
        if self._closed or self._audio_output is None:
            raise BackendError("The playback backend is closed")
        return self._audio_output
