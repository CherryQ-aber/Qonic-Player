from __future__ import annotations

import logging
import math
from collections.abc import Callable, Iterable

from qonic_player.app.queue.playback_queue import (
    PlaybackMode,
    PlaybackQueue,
    QueueListener,
    QueueSnapshot,
    RepeatMode,
)
from qonic_player.domain.media.track import Track
from qonic_player.domain.audio.output_device import AudioOutputDevice
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.domain.playback.error_ownership import PlaybackErrorOwnership
from qonic_player.errors.errors import AudioOutputError, PlaybackError, QueueError
from qonic_player.playback.events import (
    AudioOutputDevicesChanged,
    PlaybackCommand,
    PlaybackDurationChanged,
    PlaybackErrorDismissed,
    PlaybackErrorOccurred,
    PlaybackEvent,
    PlaybackEventDispatcher,
    PlaybackEventListener,
    PlaybackFinished,
    PlaybackPositionChanged,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
    PlaybackTrackMetadataChanged,
)
from qonic_player.playback.interfaces.playback_backend import IPlaybackBackend

LOGGER = logging.getLogger("qonic_player.playback.controller")
SeekAcceptedListener = Callable[[int, int], None]


class PlaybackController:
    """Coordinates playback commands without knowing the concrete backend."""

    def __init__(
        self,
        backend: IPlaybackBackend,
        queue: PlaybackQueue | None = None,
    ) -> None:
        self._backend = backend
        self._queue = queue or PlaybackQueue()
        self._current_track: Track | None = None
        self._requested_track_id: str | None = None
        self._track_metadata_overrides: dict[str, Track] = {}
        self._requested_source_generation: int | None = None
        self._requested_source_path: str | None = None
        self._current_source_generation: int | None = None
        self._next_source_generation = 0
        self._play_after_load_track_id: str | None = None
        self._state = backend.get_state()
        self._desired_playing: bool | None = (
            True
            if self._state
            in {PlaybackState.PLAYING, PlaybackState.BUFFERING}
            else None
        )
        self._play_command_in_flight = False
        self._pause_command_in_flight = False
        self._transport_intent_generation = 0
        self._seek_generation = 0
        self._accepted_seek_target_ms: int | None = None
        self._position_ms = backend.get_position()
        self._duration_ms = backend.get_duration()
        self.source_resolver = None
        self.online = None
        self._online_context = None
        self._last_error: PlaybackError | None = None
        self._last_error_source_generation: int | None = None
        self._last_error_ownership: PlaybackErrorOwnership | None = None
        self._last_error_track_id: str | None = None
        self._output_devices = backend.get_output_devices()
        self._current_output_device = backend.get_current_output_device()
        self._events = PlaybackEventDispatcher()
        self.commands = PlaybackEventDispatcher()
        self._seek_accepted_listeners: list[SeekAcceptedListener] = []
        self._closed = False
        self._backend.add_listener(self._on_backend_event)

    @property
    def current_track(self) -> Track | None:
        return self._current_track

    @property
    def state(self) -> PlaybackState:
        return self._state

    @property
    def position_ms(self) -> int:
        return self._position_ms

    @property
    def duration_ms(self) -> int:
        return self._duration_ms

    @property
    def last_error(self) -> PlaybackError | None:
        return self._last_error

    @property
    def last_error_source_generation(self) -> int | None:
        return self._last_error_source_generation

    @property
    def last_error_ownership(self) -> PlaybackErrorOwnership | None:
        return self._last_error_ownership

    @property
    def last_error_track_id(self) -> str | None:
        return self._last_error_track_id

    @property
    def can_dismiss_error(self) -> bool:
        return (
            self._last_error is not None
            and self._last_error_ownership is PlaybackErrorOwnership.ATTEMPTED_SOURCE
        )

    @property
    def current_source_generation(self) -> int | None:
        return self._current_source_generation

    @property
    def pending_source_generation(self) -> int | None:
        """Generation awaiting backend confirmation, if any."""
        return self._requested_source_generation

    @property
    def can_seek(self) -> bool:
        error_blocks_current_source = (
            self._last_error is not None
            and self._last_error_ownership
            is not PlaybackErrorOwnership.ATTEMPTED_SOURCE
        )
        return (
            self._current_source_generation is not None
            and self._requested_source_generation is None
            and self._current_source_generation != getattr(self.online, "retired_generation", None)
            and getattr(self.online, "seekable", True)
            and not error_blocks_current_source
            and self._state is not PlaybackState.ERROR
        )

    @property
    def output_devices(self) -> tuple[AudioOutputDevice, ...]:
        return self._output_devices

    @property
    def current_output_device(self) -> AudioOutputDevice | None:
        return self._current_output_device

    @property
    def queue_snapshot(self) -> QueueSnapshot:
        return self._queue.snapshot

    @property
    def can_go_previous(self) -> bool:
        return self._queue.previous_track() is not None

    @property
    def can_go_next(self) -> bool:
        return self._queue.next_track() is not None

    @property
    def repeat_mode(self) -> RepeatMode:
        return self._queue.snapshot.repeat_mode

    @property
    def shuffle_enabled(self) -> bool:
        return self._queue.snapshot.shuffle_enabled

    @property
    def playback_mode(self) -> PlaybackMode:
        return self._queue.playback_mode

    @property
    def desired_playing(self) -> bool:
        return self._desired_playing is True

    @property
    def transport_intent_generation(self) -> int:
        return self._transport_intent_generation

    @property
    def seek_generation(self) -> int:
        return self._seek_generation

    @property
    def accepted_seek_target_ms(self) -> int | None:
        """Target for the latest accepted seek, available to temporal listeners."""
        return self._accepted_seek_target_ms

    def transport_diagnostic_snapshot(self) -> dict[str, object]:
        """Return low-cost transport facts for opt-in runtime diagnostics."""

        return {
            "track_id": self._current_track.track_id if self._current_track else "",
            "source_generation": self._current_source_generation,
            "transport_intent_generation": self._transport_intent_generation,
            "desired_playing": self._desired_playing,
            "qonic_playback_state": self._state.value,
            "seek_generation": self._seek_generation,
            "play_command_in_flight": self._play_command_in_flight,
            "pause_command_in_flight": self._pause_command_in_flight,
        }

    def add_listener(self, listener: PlaybackEventListener) -> None:
        self._events.add_listener(listener)

    def remove_listener(self, listener: PlaybackEventListener) -> None:
        self._events.remove_listener(listener)

    def add_seek_listener(self, listener: SeekAcceptedListener) -> None:
        """Observe accepted temporal discontinuities without confirming position."""

        if listener not in self._seek_accepted_listeners:
            self._seek_accepted_listeners.append(listener)

    def remove_seek_listener(self, listener: SeekAcceptedListener) -> None:
        if listener in self._seek_accepted_listeners:
            self._seek_accepted_listeners.remove(listener)

    def add_queue_listener(self, listener: QueueListener) -> None:
        self._queue.add_listener(listener)

    def remove_queue_listener(self, listener: QueueListener) -> None:
        self._queue.remove_listener(listener)

    def load(self, track: Track) -> None:
        self._play_after_load_track_id = None
        self._request_track(track)

    def _request_track(
        self,
        track: Track,
        *,
        play_after_load: bool | None = None,
        resolved: Track | PlaybackError | None = None,
    ) -> None:
        if self.online and resolved is None:
            if self.online.handles(track):
                self.online.request(track, play_after_load)
                return
            self.online.cancel()
        previous_playback_intent = self._desired_playing
        source_generation = self._next_source_generation + 1
        self._next_source_generation = source_generation
        self._requested_track_id = track.track_id
        self._requested_source_generation = source_generation
        self.commands.emit(PlaybackCommand("load", source_generation, track))
        self._play_after_load_track_id = track.track_id if play_after_load else None
        self._set_desired_playing(
            play_after_load,
            user_initiated=play_after_load is True,
        )
        self._play_command_in_flight = False
        self._pause_command_in_flight = False
        try:
            if isinstance(resolved, PlaybackError):
                raise resolved
            if self.source_resolver:
                track = resolved or self.source_resolver(track)
            self._requested_source_path = track.file_path
            self._backend.load(track, source_generation)
        except PlaybackError as error:
            # A synchronous command rejection has no Backend event to drive the
            # normal error presentation path. Publish it against the attempted
            # generation without promoting that generation to current ownership.
            if self._requested_source_generation == source_generation:
                self._queue.cancel_previous_navigation()
                self._requested_track_id = None
                self._requested_source_generation = None
                self._requested_source_path = None
                self._play_after_load_track_id = None
                # The Backend rejected this source before accepting ownership.
                # Preserve the still-current source's transport intent. Natural
                # finish has already cleared that intent before arriving here.
                self._desired_playing = previous_playback_intent
                self._last_error = error
                self._last_error_source_generation = source_generation
                self._last_error_ownership = PlaybackErrorOwnership.ATTEMPTED_SOURCE
                self._last_error_track_id = track.track_id
                self._events.emit(PlaybackErrorOccurred(error, source_generation))
            return
        except Exception:
            self._requested_track_id = None
            self._requested_source_generation = None
            self._requested_source_path = None
            self._play_after_load_track_id = None
            self._desired_playing = None
            self._play_command_in_flight = False
            self._pause_command_in_flight = False
            raise

    def add_tracks(self, tracks: Iterable[Track]) -> tuple[Track, ...]:
        added = self._queue.add_tracks(tracks)
        if (
            self._current_track is None
            and self._requested_track_id is None
            and added
            and not (self.online and self.online.handles(added[0]))
        ):
            self.load(added[0])
        return added

    def play_from_collection(self, tracks: Iterable[Track], track_id: str, *, play_all=False) -> bool:
        """Replace only the session Queue with a collection playback context."""

        materialized = tuple(tracks)
        selected = next((item for item in materialized if item.track_id == track_id), None)
        if self.online:
            if selected and self.online.handles(selected):
                if play_all:
                    return self.online.request(selected, True, materialized, skipped=())
                return self.online.request(selected, True, materialized)
            self.online.cancel()
        resolved = None
        if self.source_resolver and selected:
            try:
                resolved = self.source_resolver(selected)
            except PlaybackError as error:
                self._request_track(selected, play_after_load=True, resolved=error)
                return False
        self._queue.replace_with_context(materialized, track_id)
        track = next(item for item in materialized if item.track_id == track_id)
        if self._requested_track_id == track_id:
            self._play_after_load_track_id = track_id
            self._set_desired_playing(True, user_initiated=True)
            return True
        if self._current_track is not None and self._current_track.track_id == track_id:
            self._queue.confirm_current_track(track)
            self.play()
            return True
        self._request_track(track, play_after_load=True, resolved=resolved)
        return True

    def refresh_playlist_rows(self, rows):
        self._queue.fill_metadata(rows)

    def next_untried(self, attempted):
        return self._queue.next_untried(attempted)

    def upcoming_track(self):
        return None if self._queue.repeat_mode is RepeatMode.ONE else self._queue.next_track()

    def withdraw_online(self, key):
        """End only the confirmed source. Keep a different pending selection intact."""
        if self._current_track and self._current_track.track_id == key:
            self._set_desired_playing(False, user_initiated=False)
            self._play_command_in_flight = self._pause_command_in_flight = False
            self.commands.emit(PlaybackCommand("stop", self._current_source_generation))
            self._backend.revoke_online(key, "source_unavailable")

    def commit_online(self, track, autoplay, context):
        # Publish the new context only after this load is confirmed by the backend.
        self._online_context = context
        try:
            self._request_track(track, play_after_load=autoplay, resolved=track)
        finally:
            self._online_context = None

    def play_next(self, track: Track) -> bool:
        inserted = self._queue.insert_next(track)
        if self._current_track is None and self._requested_track_id is None:
            self._request_track(track, play_after_load=True)
        return inserted

    def clear_queue(self) -> bool:
        if self.online:
            self.online.cancel()
        return self._queue.clear()

    def set_repeat_mode(self, mode: RepeatMode | str) -> bool:
        return self._queue.set_repeat_mode(mode)

    def set_shuffle_enabled(self, enabled: bool, *, seed: int | None = None) -> bool:
        return self._queue.set_shuffle_enabled(enabled, seed=seed)

    def set_playback_mode(self, mode: PlaybackMode | str) -> bool:
        return self._queue.set_playback_mode(mode)

    def restore_queue_options(
        self,
        *,
        repeat_mode: str,
        shuffle_enabled: bool,
        history: Iterable[str],
        playback_mode: str | None = None,
    ) -> None:
        try:
            if playback_mode:
                restored_mode = PlaybackMode(playback_mode)
            elif shuffle_enabled:
                restored_mode = PlaybackMode.SHUFFLE
            elif RepeatMode(repeat_mode) is RepeatMode.ONE:
                restored_mode = PlaybackMode.SINGLE_LOOP
            elif RepeatMode(repeat_mode) is RepeatMode.ALL:
                restored_mode = PlaybackMode.LIST_LOOP
            else:
                restored_mode = PlaybackMode.SEQUENTIAL
        except ValueError:
            restored_mode = PlaybackMode.SEQUENTIAL
        self._queue.set_playback_mode(restored_mode)
        self._queue.restore_history(history)

    def refresh_track_metadata(self, track: Track) -> bool:
        """Refresh Queue/current presentation without issuing Backend commands."""

        snapshot = self._queue.snapshot
        queued = next(
            (item for item in snapshot.tracks if item.track_id == track.track_id),
            None,
        )
        current_matches = (
            self._current_track is not None
            and self._current_track.track_id == track.track_id
        )
        if queued is None and not current_matches:
            return False
        previous_path = (
            queued.file_path
            if queued is not None
            else self._current_track.file_path  # type: ignore[union-attr]
        )
        if previous_path != track.file_path:
            raise QueueError("不能通过 metadata 更新改变播放源路径")
        self._track_metadata_overrides[track.track_id] = track
        queue_changed = self._queue.update_track_snapshot(track)
        current_changed = current_matches and self._current_track != track
        if current_changed:
            self._current_track = track
        if queue_changed or current_changed:
            self._events.emit(PlaybackTrackMetadataChanged(track))
            return True
        return False

    def select_queue_index(self, index: int) -> None:
        if self.online:
            self.online.cancel()
        track = self._queue.track_at(index)
        if self._requested_track_id == track.track_id:
            return
        if (
            self._current_track is not None
            and self._current_track.track_id == track.track_id
        ):
            self._queue.confirm_current_track(track)
            return
        self.load(track)

    def play_queue_index(self, index: int) -> None:
        # Clicking the same position as an abandoned Back is a new selection.
        self._queue.cancel_previous_navigation()
        if self.online:
            self.online.cancel()
        track = self._queue.track_at(index)
        if self._requested_track_id == track.track_id:
            self._play_after_load_track_id = track.track_id
            self._set_desired_playing(True, user_initiated=True)
            return
        if (
            self._current_track is not None
            and self._current_track.track_id == track.track_id
        ):
            self._queue.confirm_current_track(track)
            self.play()
            return
        self._request_track(track, play_after_load=True)

    def discard_session(self, ids: set[str]) -> None:
        """Called after revocation. Keep generation and error ownership intact."""
        self._queue.discard_session(ids)
        for key in ids:
            self._track_metadata_overrides.pop(key, None)
        if self._current_track and self._current_track.track_id in ids:
            self._current_track = Track(self._current_track.track_id, "", "账号会话已结束", "")
            self._events.emit(PlaybackTrackMetadataChanged(self._current_track))

    def remove_queue_index(self, index: int) -> Track:
        if self.online:
            self.online.cancel()
        track = self._queue.track_at(index)
        if self._requested_track_id == track.track_id:
            raise QueueError("正在加载的歌曲暂时不能从队列移除")
        removed = self._queue.remove_at(index)
        if removed.track_id == self._last_error_track_id:
            self.dismiss_error()
        return removed

    def move_queue_item(self, source_index: int, target_index: int) -> bool:
        return self._queue.move(source_index, target_index)

    def dismiss_error(self) -> bool:
        if not self.can_dismiss_error or self._last_error_source_generation is None:
            return False
        source_generation = self._last_error_source_generation
        self._last_error = None
        self._last_error_source_generation = None
        self._last_error_ownership = None
        self._last_error_track_id = None
        self._events.emit(PlaybackErrorDismissed(source_generation))
        return True

    def previous(self) -> None:
        if self.online:
            self.online.cancel()
        previous = self._queue.previous_track()
        if previous is not None:
            self._queue.commit_previous_navigation()
        self._navigate_to(previous)

    def next(self) -> None:
        self._queue.cancel_previous_navigation()
        if self.online:
            self.online.cancel()
        self._navigate_to(self._queue.next_track())

    def play(self) -> None:
        if self.online:
            # A quality change snapshots transport intent at handoff, including a late resume.
            if (self.online.pending or getattr(self.online, "loading_slot", "")) and not getattr(self.online, "switch_from", None):
                self.online.cancel()
            if not self._current_track and self._queue.snapshot.tracks:
                self.play_queue_index(0)
                return
            if self._current_track and self.online.handles(self._current_track) and not self.online.active:
                self.online.request(self._current_track, True)
                return
        self._set_desired_playing(True, user_initiated=True)
        if self._requested_track_id is not None:
            self._play_after_load_track_id = self._requested_track_id
            return
        self._reconcile_transport_intent()

    def pause(self) -> None:
        if (self.online and (self.online.pending or getattr(self.online, "loading_slot", ""))
                and not getattr(self.online, "switch_from", None)):
            self.online.cancel()
        self._set_desired_playing(False, user_initiated=True)
        self._play_after_load_track_id = None
        self._reconcile_transport_intent()

    def stop(self) -> None:
        self.commands.emit(PlaybackCommand("stop", self._current_source_generation))
        if self.online:
            self.online.cancel()
        should_stop_backend = (
            self._state is not PlaybackState.STOPPED
            or self._play_command_in_flight
            or self._pause_command_in_flight
        )
        self._set_desired_playing(False, user_initiated=True)
        self._play_after_load_track_id = None
        self._play_command_in_flight = False
        self._pause_command_in_flight = False
        if should_stop_backend:
            if self.online and getattr(self.online, "stream", None) and self.online.stop_streaming():
                return
            self._backend.stop()

    def toggle_playback(self) -> None:
        if self._desired_playing is True or (
            self._desired_playing is None
            and self._state
            in {
                PlaybackState.PLAYING,
                PlaybackState.BUFFERING,
                PlaybackState.LOADING,
            }
        ):
            self.pause()
        else:
            self.play()

    def seek(
        self,
        position_ms: int,
        *,
        expected_source_generation: int | None = None,
    ) -> bool:
        source_generation = (
            self._current_source_generation
            if expected_source_generation is None
            else expected_source_generation
        )
        if (
            source_generation is None
            or not self.can_seek
            or source_generation != self._current_source_generation
        ):
            return False
        self.commands.emit(PlaybackCommand("seek", source_generation, position_ms=position_ms))
        self._backend.seek(position_ms)
        # Qt can accept a restore seek before durationChanged. A zero
        # duration here is unknown, not a confirmed seek to the beginning.
        self._accepted_seek_target_ms = (
            min(position_ms, self._duration_ms) if self._duration_ms > 0 else position_ms
        )
        self._seek_generation += 1
        for listener in tuple(self._seek_accepted_listeners):
            try:
                listener(source_generation, self._seek_generation)
            except Exception:
                LOGGER.exception("Seek temporal-observation listener failed")
        return True

    def set_volume(self, value: float) -> float:
        try:
            numeric_value = float(value)
        except (TypeError, ValueError) as error:
            raise AudioOutputError(
                "Volume must be a finite number",
                code="AUDIO_OUTPUT_VOLUME_INVALID",
            ) from error
        if not math.isfinite(numeric_value):
            raise AudioOutputError(
                "Volume must be a finite number",
                code="AUDIO_OUTPUT_VOLUME_INVALID",
            )
        normalized = max(0.0, min(1.0, numeric_value))
        self._backend.set_volume(normalized)
        return normalized

    def get_volume(self) -> float:
        return self._backend.get_volume()

    def select_output_device(self, device_id: str) -> None:
        self._backend.select_output_device(device_id)

    def _navigate_to(self, track: Track | None) -> None:
        if track is None or self._requested_track_id == track.track_id:
            return
        continue_playback = self._desired_playing is True
        self._request_track(track, play_after_load=continue_playback)

    def _issue_play_command(self) -> None:
        if self._play_command_in_flight:
            return
        self._play_command_in_flight = True
        try:
            self._backend.play()
        except Exception:
            # A synchronous backend rejection must not permanently suppress a
            # later user retry while the observed playback state is unchanged.
            self._play_command_in_flight = False
            raise

    def _issue_pause_command(self) -> None:
        if (
            self._pause_command_in_flight
            or self._state in {PlaybackState.PAUSED, PlaybackState.STOPPED}
        ):
            return
        self._pause_command_in_flight = True
        try:
            self._backend.pause()
        except Exception:
            self._pause_command_in_flight = False
            raise

    def _reconcile_transport_intent(self, *, observed_transition: bool = False) -> None:
        if self._desired_playing is None or self._requested_track_id is not None:
            return

        if self._desired_playing:
            if self._state in {PlaybackState.PLAYING, PlaybackState.BUFFERING}:
                # BUFFERING now means the Qt transport is actually PlayingState;
                # the media pipeline may still be filling, but Play is acknowledged.
                if observed_transition:
                    self._play_command_in_flight = False
                    self._pause_command_in_flight = False
                return
            if self._state is PlaybackState.STOPPED and observed_transition:
                # Qt reports StoppedState immediately before PlaybackFinished
                # at natural end.  Let the finished event advance the Queue;
                # an explicit Play call in STOPPED still reaches this method
                # with observed_transition=False and issues the command.
                self._play_command_in_flight = False
                self._pause_command_in_flight = False
                return
            if self._state in {PlaybackState.PAUSED, PlaybackState.STOPPED}:
                self._pause_command_in_flight = False
                self._issue_play_command()
            elif self._state is PlaybackState.LOADING:
                self._pause_command_in_flight = False
                self._issue_play_command()
            return

        if self._state in {PlaybackState.PAUSED, PlaybackState.STOPPED}:
            if observed_transition:
                self._pause_command_in_flight = False
                self._play_command_in_flight = False
            return
        if self._state in {
            PlaybackState.PLAYING,
            PlaybackState.BUFFERING,
            PlaybackState.LOADING,
        }:
            self._play_command_in_flight = False
            self._issue_pause_command()

    def _set_desired_playing(
        self,
        desired_playing: bool | None,
        *,
        user_initiated: bool,
    ) -> None:
        if user_initiated and desired_playing != self._desired_playing:
            self._transport_intent_generation += 1
        self._desired_playing = desired_playing

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        if self.online:
            self.online.close()
        self._backend.remove_listener(self._on_backend_event)
        self._events.clear()
        self.commands.clear()
        self._seek_accepted_listeners.clear()
        self._queue.close()
        self._backend.close()

    def _on_backend_event(self, event: PlaybackEvent) -> None:
        if self._closed:
            return
        if isinstance(event, PlaybackFinished):
            if (
                self._requested_source_generation is not None
                or event.source_generation != self._current_source_generation
            ):
                LOGGER.debug(
                    "Ignoring stale finished event for generation %s", event.source_generation
                )
                return
            if self.online and (self.online.pending or getattr(self.online, "loading_slot", "")):
                # Only the replacement of this ending recording has become obsolete.
                switching = getattr(self.online, "switch_from", None)
                if switching is not None and switching is self.online.active:
                    self.online.cancel()
                if self.online.pending or getattr(self.online, "loading_slot", ""):
                    self._desired_playing = False
                    self._events.emit(event)
                    return
            # Preserve the causal event order for observers before a synchronous
            # backend can confirm the next track during progression.
            self._queue.cancel_previous_navigation()
            self._events.emit(event)
            if self.repeat_mode is RepeatMode.ONE and self._current_track is not None:
                self._request_track(self._current_track, play_after_load=True)
                return
            self._desired_playing = False
            self._play_command_in_flight = False
            self._pause_command_in_flight = False
            next_track = self._queue.next_track()
            if next_track is not None:
                if self.online and self.online.handles(next_track) and hasattr(self.online, "continue_queue"):
                    self.online.continue_queue(next_track)
                else:
                    self._request_track(next_track, play_after_load=True)
            return
        if isinstance(event, PlaybackStateChanged):
            self._state = event.current_state
            if event.current_state in {
                PlaybackState.PLAYING,
                PlaybackState.BUFFERING,
            }:
                self._play_command_in_flight = False
            elif event.current_state in {
                PlaybackState.PAUSED,
                PlaybackState.STOPPED,
            }:
                self._pause_command_in_flight = False
        elif isinstance(event, PlaybackPositionChanged):
            self._position_ms = event.position_ms
        elif isinstance(event, PlaybackDurationChanged):
            self._duration_ms = event.duration_ms
        elif isinstance(event, PlaybackTrackLoaded):
            if (
                self._requested_track_id is None
                or self._requested_source_generation is None
                or event.track.track_id != self._requested_track_id
                or event.track.file_path != self._requested_source_path
                or event.source_generation != self._requested_source_generation
            ):
                LOGGER.debug(
                    "Ignoring stale track confirmation for %s generation %s",
                    event.track.track_id,
                    event.source_generation,
                )
                return
            should_play = self._play_after_load_track_id == event.track.track_id
            self._requested_track_id = None
            self._requested_source_generation = None
            self._requested_source_path = None
            self._play_after_load_track_id = None
            # A metadata read for the original path may finish during a source switch.
            override = self._track_metadata_overrides.get(event.track.track_id)
            if override and override.file_path != event.track.file_path:
                self._track_metadata_overrides.pop(event.track.track_id)
                override = None
            confirmed_track = override or event.track
            self._current_track = confirmed_track
            self._current_source_generation = event.source_generation
            self._last_error = None
            self._last_error_source_generation = None
            self._last_error_ownership = None
            self._last_error_track_id = None
            if self._online_context is not None:
                context, self._online_context = self._online_context, None
                self._queue.replace_with_context(context, confirmed_track.track_id)
            self._queue.confirm_current_track(confirmed_track, loaded=True)
            LOGGER.info(
                "Track confirmed: %s generation %s",
                event.track.track_id,
                event.source_generation,
            )
            if should_play:
                self._set_desired_playing(True, user_initiated=False)
                self._issue_play_command()
        elif isinstance(event, PlaybackErrorOccurred):
            if (self.online and self._requested_source_generation is None
                    and self._current_track is not None and hasattr(self.online, "recover_decode")
                    and self.online.recover_decode(event)):
                return
            if event.source_generation == self._requested_source_generation:
                self._queue.cancel_previous_navigation()
                requested_track_id = self._requested_track_id
                self._requested_track_id = None
                self._requested_source_generation = None
                self._requested_source_path = None
                self._play_after_load_track_id = None
                self._desired_playing = False
                self._play_command_in_flight = False
                self._pause_command_in_flight = False
                self._last_error = event.error
                self._last_error_source_generation = event.source_generation
                self._last_error_ownership = PlaybackErrorOwnership.REQUESTED_SOURCE
                self._last_error_track_id = requested_track_id
            elif event.source_generation == self._current_source_generation:
                self._desired_playing = False
                self._play_command_in_flight = False
                self._pause_command_in_flight = False
                self._last_error = event.error
                self._last_error_source_generation = event.source_generation
                self._last_error_ownership = PlaybackErrorOwnership.CONFIRMED_SOURCE
                self._last_error_track_id = (
                    self._current_track.track_id if self._current_track is not None else None
                )
            else:
                LOGGER.debug(
                    "Ignoring stale playback error for generation %s",
                    event.source_generation,
                )
                return
        elif isinstance(event, AudioOutputDevicesChanged):
            self._output_devices = event.devices
            self._current_output_device = event.current_device
        if isinstance(event, PlaybackTrackLoaded):
            event = PlaybackTrackLoaded(
                self._current_track or event.track,
                event.source_generation,
            )
        self._events.emit(event)
        if isinstance(event, PlaybackStateChanged):
            self._reconcile_transport_intent(observed_transition=True)
