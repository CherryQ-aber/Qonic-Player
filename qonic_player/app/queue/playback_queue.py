from __future__ import annotations

import logging
import random
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import Enum

from qonic_player.domain.media.track import Track
from qonic_player.errors.errors import QueueError

LOGGER = logging.getLogger("qonic_player.queue")


class RepeatMode(str, Enum):
    OFF = "off"
    ALL = "all"
    ONE = "one"


class PlaybackMode(str, Enum):
    SEQUENTIAL = "sequential"
    LIST_LOOP = "list_loop"
    SINGLE_LOOP = "single_loop"
    SHUFFLE = "shuffle"


@dataclass(frozen=True, slots=True)
class QueueSnapshot:
    tracks: tuple[Track, ...] = ()
    current_index: int | None = None
    history: tuple[str, ...] = ()
    repeat_mode: RepeatMode = RepeatMode.OFF
    shuffle_enabled: bool = False
    forced_next_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if (
            self.current_index is not None
            and not 0 <= self.current_index < len(self.tracks)
        ):
            raise ValueError("current_index must reference an existing queue item")

    @property
    def current_track(self) -> Track | None:
        if self.current_index is None:
            return None
        return self.tracks[self.current_index]


QueueListener = Callable[[QueueSnapshot], None]


class PlaybackQueue:
    """Ordered in-memory queue with immutable observable snapshots."""

    def __init__(self) -> None:
        self._tracks: list[Track] = []
        self._current_index: int | None = None
        self._listeners: list[QueueListener] = []
        self._history: list[str] = []
        self._playback_mode = PlaybackMode.SEQUENTIAL
        self._shuffle_order: list[str] = []
        self._shuffle_cursor: int | None = None
        self._forced_next_ids: list[str] = []
        self._shuffle_resume_cursor: int | None = None
        self._previous_target: str | None = None
        self._closed = False

    @property
    def snapshot(self) -> QueueSnapshot:
        return QueueSnapshot(
            tuple(self._tracks),
            self._current_index,
            tuple(self._history),
            self.repeat_mode,
            self.shuffle_enabled,
            tuple(self._forced_next_ids),
        )

    @property
    def playback_mode(self) -> PlaybackMode:
        return self._playback_mode

    @property
    def repeat_mode(self) -> RepeatMode:
        if self._playback_mode is PlaybackMode.SINGLE_LOOP:
            return RepeatMode.ONE
        if self._playback_mode in {PlaybackMode.LIST_LOOP, PlaybackMode.SHUFFLE}:
            return RepeatMode.ALL
        return RepeatMode.OFF

    @property
    def shuffle_enabled(self) -> bool:
        return self._playback_mode is PlaybackMode.SHUFFLE

    def add_listener(self, listener: QueueListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: QueueListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def add_tracks(self, tracks: Iterable[Track]) -> tuple[Track, ...]:
        known_ids = {track.track_id for track in self._tracks}
        added: list[Track] = []
        for track in tracks:
            if track.track_id in known_ids:
                continue
            known_ids.add(track.track_id)
            self._tracks.append(track)
            added.append(track)
        if added:
            self._refresh_shuffle_order()
            self._emit()
        return tuple(added)

    def replace_with_context(self, tracks: Iterable[Track], current_track_id: str) -> bool:
        """Start a collection as a fresh session queue without mutating it."""

        unique: list[Track] = []
        known_ids: set[str] = set()
        for track in tracks:
            if track.track_id not in known_ids:
                unique.append(track)
                known_ids.add(track.track_id)
        current_index = next(
            (index for index, track in enumerate(unique) if track.track_id == current_track_id),
            None,
        )
        if current_index is None:
            raise QueueError("播放集合中不存在目标歌曲")
        changed = tuple(unique) != tuple(self._tracks) or self._current_index != current_index
        self._tracks = unique
        self._current_index = current_index
        self._history.clear()
        self._previous_target = None
        self._forced_next_ids.clear()
        self._shuffle_resume_cursor = None
        self._refresh_shuffle_order(anchor_id=current_track_id)
        if changed:
            self._emit()
        return changed

    def insert_next(self, track: Track) -> bool:
        """Insert after the current item while retaining all later ordering."""

        if any(item.track_id == track.track_id for item in self._tracks):
            return False
        index = 0 if self._current_index is None else self._current_index + 1
        self._tracks.insert(index, track)
        # Repeated Play Next commands intentionally keep the physical insertion
        # behavior (latest command is immediately after the current track).
        # Shuffle consults this priority list before its stable session order.
        self._forced_next_ids.insert(0, track.track_id)
        if self.shuffle_enabled and self._shuffle_resume_cursor is None:
            if self._shuffle_cursor is None:
                self._sync_shuffle_cursor()
            self._shuffle_resume_cursor = self._shuffle_cursor
        self._refresh_shuffle_order()
        self._emit()
        return True

    def clear(self) -> bool:
        if not self._tracks:
            return False
        self._tracks.clear()
        self._current_index = None
        self._history.clear()
        self._previous_target = None
        self._shuffle_order.clear()
        self._shuffle_cursor = None
        self._forced_next_ids.clear()
        self._shuffle_resume_cursor = None
        self._emit()
        return True

    def track_at(self, index: int) -> Track:
        if not 0 <= index < len(self._tracks):
            raise QueueError(f"队列索引超出范围：{index}")
        return self._tracks[index]

    def discard_session(self, ids: set[str]) -> None:
        """Forget private items in one notification, retaining unrelated ordering."""
        current = self.snapshot.current_track
        retained = [track for track in self._tracks if track.track_id not in ids]
        if len(retained) == len(self._tracks):
            return
        self._tracks = retained
        self._current_index = next((i for i, t in enumerate(retained) if t == current), None)
        self._history = [key for key in self._history if key not in ids]
        self._forced_next_ids = [key for key in self._forced_next_ids if key not in ids]
        self._shuffle_resume_cursor = None
        self._shuffle_order = [key for key in self._shuffle_order if key not in ids]
        self._sync_shuffle_cursor()
        self._emit()

    def remove_at(self, index: int) -> Track:
        track = self.track_at(index)
        self._tracks.pop(index)
        if self._current_index == index:
            self._current_index = None
        elif self._current_index is not None and index < self._current_index:
            self._current_index -= 1
        self._history = [track_id for track_id in self._history if track_id != track.track_id]
        self._forced_next_ids = [
            track_id for track_id in self._forced_next_ids if track_id != track.track_id
        ]
        self._refresh_shuffle_order()
        self._emit()
        return track

    def move(self, source_index: int, target_index: int) -> bool:
        self.track_at(source_index)
        self.track_at(target_index)
        if source_index == target_index:
            return False
        current_track = self.snapshot.current_track
        track = self._tracks.pop(source_index)
        self._tracks.insert(target_index, track)
        if current_track is not None:
            self._current_index = next(
                index
                for index, queued_track in enumerate(self._tracks)
                if queued_track.track_id == current_track.track_id
            )
        self._refresh_shuffle_order()
        self._emit()
        return True

    def previous_track(self) -> Track | None:
        if self.shuffle_enabled:
            while self._history:
                previous_id = self._history[-1]
                track = self._track_by_id(previous_id)
                if track is not None:
                    return track
                self._history.pop()
            return None
        if self._current_index is None or self._current_index == 0:
            return None
        return self._tracks[self._current_index - 1]

    def next_track(self) -> Track | None:
        if self._current_index is None:
            return None
        forced_next = self._forced_next_track()
        if forced_next is not None:
            return forced_next
        if self.shuffle_enabled:
            if self._shuffle_cursor is None:
                self._sync_shuffle_cursor()
            session_cursor = (
                self._shuffle_resume_cursor
                if self._shuffle_resume_cursor is not None
                else self._shuffle_cursor
            )
            next_cursor = (session_cursor or 0) + 1
            if next_cursor >= len(self._shuffle_order):
                next_cursor = 0 if self.repeat_mode is RepeatMode.ALL else -1
            return self._track_by_id(self._shuffle_order[next_cursor]) if next_cursor >= 0 else None
        next_index = self._current_index + 1
        if next_index >= len(self._tracks):
            next_index = 0 if self.repeat_mode is RepeatMode.ALL else -1
        return self._tracks[next_index] if next_index >= 0 else None

    def next_untried(self, attempted: set[str]) -> Track | None:
        """Look past refused entries without committing a fictitious play."""
        if self._current_index is None or self.repeat_mode is RepeatMode.ONE:
            return None
        for key in self._forced_next_ids:
            if key not in attempted and (forced := self._track_by_id(key)):
                return forced
        if self.shuffle_enabled:
            cursor = self._shuffle_resume_cursor
            if cursor is None:
                cursor = self._shuffle_cursor or 0
            ids = self._shuffle_order[cursor + 1:] + self._shuffle_order[:cursor]
            return next((self._track_by_id(key) for key in ids if key not in attempted), None)
        candidates = self._tracks[self._current_index + 1:]
        if self.repeat_mode is RepeatMode.ALL:
            candidates += self._tracks[:self._current_index]
        return next((t for t in candidates if t.track_id not in attempted), None)

    def fill_metadata(self, rows: dict[str, Track]) -> None:
        """Patch still-present slots in place. Never undo a move, removal or insertion."""
        changed = False
        for i, track in enumerate(self._tracks):
            if i == self._current_index or track.file_path:
                continue
            new = rows.get(track.track_id)
            if new and not new.file_path and new.track_id == track.track_id and track != new:
                self._tracks[i] = new
                changed = True
        if changed:
            self._emit()

    def confirm_current_track(self, track: Track, *, loaded: bool = False) -> bool:
        index = next(
            (
                candidate
                for candidate, queued_track in enumerate(self._tracks)
                if queued_track.track_id == track.track_id
            ),
            None,
        )
        if index is None:
            return False
        # Only a confirmed backend load can switch to a relocated or grouped
        # source. Publish the new snapshot and selection in one notification.
        if loaded and self._tracks[index] != track:
            self._tracks[index] = track
            if index == self._current_index:
                self._emit()
                return True
        if index == self._current_index:
            return False
        previous = self.snapshot.current_track
        was_forced_next = track.track_id in self._forced_next_ids
        if was_forced_next:
            self._forced_next_ids = [
                track_id for track_id in self._forced_next_ids if track_id != track.track_id
            ]
        elif self._forced_next_ids:
            # A direct jump is a newer explicit navigation command.  It
            # supersedes any not-yet-consumed Play Next request.
            self._forced_next_ids.clear()
            self._shuffle_resume_cursor = None
        if self._previous_target == track.track_id and self._history and self._history[-1] == track.track_id:
            self._history.pop()
        elif previous is not None:
            self._history.append(previous.track_id)
        self._previous_target = None
        self._current_index = index
        if self.shuffle_enabled and was_forced_next:
            # Continue the shuffled session from the track that issued the
            # command, rather than treating the forced track as a reshuffle.
            pass
        else:
            self._sync_shuffle_cursor()
            self._shuffle_resume_cursor = None
        self._emit()
        return True

    def update_track_snapshot(self, track: Track) -> bool:
        """Replace immutable metadata while preserving order/current identity."""

        index = next(
            (
                candidate
                for candidate, queued_track in enumerate(self._tracks)
                if queued_track.track_id == track.track_id
            ),
            None,
        )
        if index is None or self._tracks[index] == track:
            return False
        if self._tracks[index].file_path != track.file_path:
            raise QueueError("不能通过 metadata 更新改变播放源路径")
        self._tracks[index] = track
        self._emit()
        return True

    def set_repeat_mode(self, mode: RepeatMode | str) -> bool:
        normalized = RepeatMode(mode)
        target = {
            RepeatMode.OFF: PlaybackMode.SEQUENTIAL,
            RepeatMode.ALL: PlaybackMode.LIST_LOOP,
            RepeatMode.ONE: PlaybackMode.SINGLE_LOOP,
        }[normalized]
        return self.set_playback_mode(target)

    def set_shuffle_enabled(self, enabled: bool, *, seed: int | None = None) -> bool:
        target = PlaybackMode.SHUFFLE if bool(enabled) else PlaybackMode.SEQUENTIAL
        return self.set_playback_mode(target, seed=seed)

    def set_playback_mode(
        self,
        mode: PlaybackMode | str,
        *,
        seed: int | None = None,
    ) -> bool:
        normalized = PlaybackMode(mode)
        if normalized is self._playback_mode:
            return False
        was_shuffle = self.shuffle_enabled
        self._playback_mode = normalized
        self._previous_target = None
        if self.shuffle_enabled:
            self._refresh_shuffle_order(seed=seed)
        elif was_shuffle:
            self._shuffle_order.clear()
            self._shuffle_cursor = None
            self._shuffle_resume_cursor = None
        self._emit()
        return True

    def restore_history(self, history: Iterable[str]) -> None:
        valid_ids = {track.track_id for track in self._tracks}
        restored = [track_id for track_id in history if track_id in valid_ids]
        if restored == self._history:
            return
        self._history = restored
        self._previous_target = None
        self._emit()

    def commit_previous_navigation(self) -> None:
        # Resolve may fail or be cancelled. Consume history only when the
        # requested position becomes the confirmed backend selection.
        self._previous_target = self._history[-1] if self.shuffle_enabled and self._history else None

    def cancel_previous_navigation(self) -> None:
        self._previous_target = None

    def _track_by_id(self, track_id: str) -> Track | None:
        return next((track for track in self._tracks if track.track_id == track_id), None)

    def _forced_next_track(self) -> Track | None:
        while self._forced_next_ids:
            track = self._track_by_id(self._forced_next_ids[0])
            if track is not None:
                return track
            self._forced_next_ids.pop(0)
        return None

    def _refresh_shuffle_order(
        self, *, anchor_id: str | None = None, seed: int | None = None
    ) -> None:
        if not self.shuffle_enabled:
            return
        current_id = anchor_id or (self.snapshot.current_track.track_id if self.snapshot.current_track else "")
        ids = [track.track_id for track in self._tracks]
        present = set(ids)
        retained = [track_id for track_id in self._shuffle_order if track_id in present]
        prior = set(retained)
        additions = [track_id for track_id in ids if track_id not in prior]
        random.Random(seed).shuffle(additions)
        order = retained + additions
        if current_id and current_id in order:
            order.remove(current_id)
            order.insert(0, current_id)
        self._shuffle_order = order
        self._sync_shuffle_cursor()

    def _sync_shuffle_cursor(self) -> None:
        current = self.snapshot.current_track
        self._shuffle_cursor = (
            self._shuffle_order.index(current.track_id)
            if current is not None and current.track_id in self._shuffle_order
            else None
        )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._listeners.clear()

    def _emit(self) -> None:
        if self._closed:
            return
        snapshot = self.snapshot
        for listener in tuple(self._listeners):
            try:
                listener(snapshot)
            except Exception:
                LOGGER.exception("Playback queue listener failed")
