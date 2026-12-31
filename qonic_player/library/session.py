from __future__ import annotations

from dataclasses import dataclass

from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.library.repository import LibraryRepository
from qonic_player.playback.events import (
    PlaybackErrorOccurred,
    PlaybackEvent,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
)


def _can_restore(key):
    # Audius access and versioned provider queue entries expire with the session.
    return (isinstance(key, str) and not key.startswith(("provider:audius:", "provider:netease:"))
            and not (key.startswith("provider:") and key.count(":") >= 3))


@dataclass(frozen=True, slots=True)
class _PendingRestore:
    track_id: str
    generation: int
    position_ms: int
    provisional_history: tuple[str, ...]


class LibrarySessionCoordinator:
    """Restore/save Queue identity and position without ever restoring autoplay."""

    def __init__(
        self,
        repository: LibraryRepository,
        controller: PlaybackController,
    ) -> None:
        self._repository = repository
        self._controller = controller
        self._pending_restore: _PendingRestore | None = None
        self._last_recorded_generation: int | None = None
        self._controller.add_listener(self._on_playback_event)

    def restore(self) -> int:
        self._pending_restore = None
        state = self._repository.load_session()
        raw_ids = state.get("queue_track_ids", [])
        if not isinstance(raw_ids, list):
            return 0
        # Match the queue's first-occurrence policy before computing the restored index.
        ids = list(dict.fromkeys(key for key in raw_ids if _can_restore(key)))
        by_id = self._repository.tracks_by_ids(ids)
        records = [by_id[key] for key in ids if key in by_id]
        if not records:
            return 0
        self._controller.add_tracks(record.track for record in records)
        target = state.get("current_track_id")
        index = next((i for i, record in enumerate(records) if record.track.track_id == target), None)
        # add_tracks already requested the first item, even if it was rejected.
        # Select before restoring history so a synchronous first confirmation
        # cannot insert a fictitious previous song on each restart.
        if index is not None and index > 0:
            self._controller.select_queue_index(index)
        raw_history = state.get("queue_history", [])
        self._controller.restore_queue_options(
            repeat_mode=str(state.get("repeat_mode", "off")),
            shuffle_enabled=bool(state.get("shuffle_enabled", False)),
            playback_mode=(
                str(state["playback_mode"])
                if isinstance(state.get("playback_mode"), str)
                else None
            ),
            history=(item for item in raw_history if _can_restore(item))
            if isinstance(raw_history, list)
            else (),
        )
        if index is not None:
            raw_position = state.get("position_ms", 0)
            position = (
                int(raw_position)
                if type(raw_position) in (int, float) and 0 <= raw_position <= 2**63 - 1
                else 0
            )
            current = self._controller.current_track
            pending = self._controller.pending_source_generation
            generation = self._controller.current_source_generation
            if pending is not None:
                self._pending_restore = _PendingRestore(
                    records[index].track.track_id, pending, position,
                    (*self._controller.queue_snapshot.history, current.track_id) if current else (),
                )
            elif current and current.track_id == target and generation is not None:
                self._apply_position(generation, position)
        return len(records)

    def save(self) -> None:
        snapshot = self._controller.queue_snapshot
        current = self._controller.current_track
        if current and not _can_restore(current.track_id):
            # Keep the last confirmed local position when an external session is active.
            return
        self._repository.save_session(
            {
                "queue_track_ids": [track.track_id for track in snapshot.tracks if _can_restore(track.track_id)],
                "current_track_id": current.track_id if current is not None else "",
                "position_ms": self._controller.position_ms,
                "queue_history": [key for key in snapshot.history if _can_restore(key)],
                "playback_mode": self._controller.playback_mode.value,
                "repeat_mode": snapshot.repeat_mode.value,
                "shuffle_enabled": snapshot.shuffle_enabled,
            }
        )

    def close(self) -> None:
        self._pending_restore = None
        self._controller.remove_listener(self._on_playback_event)

    def _on_playback_event(self, event: PlaybackEvent) -> None:
        if isinstance(event, PlaybackStateChanged):
            if event.current_state is not PlaybackState.PLAYING:
                return
            generation = self._controller.current_source_generation
            current = self._controller.current_track
            if (
                generation is not None
                and generation != self._last_recorded_generation
                and current is not None
                and _can_restore(current.track_id)
                and self._repository.record_played(current.track_id)
            ):
                self._last_recorded_generation = generation
            return
        pending = self._pending_restore
        if not pending or not isinstance(event, (PlaybackTrackLoaded, PlaybackErrorOccurred)):
            return
        if event.source_generation < pending.generation:
            return
        self._pending_restore = None
        if (
            not isinstance(event, PlaybackTrackLoaded)
            or event.source_generation != pending.generation
            or event.track.track_id != pending.track_id
        ):
            return
        if pending.provisional_history:
            # Mixed timing: the first item loaded synchronously, the saved one
            # only just confirmed. Undo only the exact automatic hop, preserving
            # any user navigation or changes to playback mode in the meantime.
            snapshot = self._controller.queue_snapshot
            if snapshot.history == pending.provisional_history:
                self._controller.restore_queue_options(
                    repeat_mode=snapshot.repeat_mode.value,
                    shuffle_enabled=snapshot.shuffle_enabled,
                    playback_mode=self._controller.playback_mode.value,
                    history=snapshot.history[:-1],
                )
        self._apply_position(pending.generation, pending.position_ms)

    def _apply_position(self, generation: int, position: int) -> None:
        if position > 0:
            self._controller.seek(
                position,
                expected_source_generation=generation,
            )
