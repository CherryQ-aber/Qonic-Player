from __future__ import annotations

from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.services.local_media_importer import LocalMediaImporter
from qonic_player.domain.media.track import Track
from qonic_player.errors.errors import QueueError
from qonic_player.integration.protocol import IpcCommand, IpcRequest, IpcResponse


class QonicIntegrationCommandHandler:
    """Translate validated IPC intent into existing application commands."""

    MAX_QUEUE_PATHS = 500

    def __init__(
        self,
        controller: PlaybackController,
        *,
        media_importer: LocalMediaImporter | None = None,
        metadata_changed: Callable[[str], bool] | None = None,
        activate_player: Callable[[], bool] | None = None,
    ) -> None:
        self._controller = controller
        self._media_importer = media_importer or LocalMediaImporter()
        self._metadata_changed = metadata_changed
        self._activate_player = activate_player
        self.desktop_request: Callable[[IpcRequest], bool] | None = None

    def handle(self, request: IpcRequest) -> IpcResponse:
        try:
            result = self._dispatch(request)
        except (QueueError, ValueError, TypeError) as error:
            return IpcResponse.failure(request.request_id, "INVALID_MEDIA", str(error))
        except Exception as error:
            return IpcResponse.failure(request.request_id, "COMMAND_FAILED", str(error))
        return IpcResponse.success(request.request_id, result)

    def _dispatch(self, request: IpcRequest) -> dict[str, Any]:
        if request.command is IpcCommand.DESKTOP_REQUEST:
            return {"activated": bool(self.desktop_request and self.desktop_request(request))}

        if request.command is IpcCommand.ACTIVATE_PLAYER:
            accepted = bool(self._activate_player and self._activate_player())
            return {"activated": accepted}

        if request.command is IpcCommand.PLAY_IN_QONIC_PLAYER:
            track = self._media_importer.create_track(
                self._required_path(request.payload.get("path"))
            )
            self._controller.add_tracks((track,))
            index = self._queue_index(track.track_id)
            self._controller.play_queue_index(index)
            return {"track": self._track_payload(track), "queueIndex": index}

        if request.command is IpcCommand.QUEUE_IN_QONIC_PLAYER:
            tracks = tuple(self._tracks_from_payload(request.payload.get("paths")))
            added = self._controller.add_tracks(tracks)
            return {
                "requestedCount": len(tracks),
                "addedCount": len(added),
                "trackIds": [track.track_id for track in added],
            }

        if request.command is IpcCommand.GET_NOW_PLAYING:
            track = self._controller.current_track
            return {
                "track": self._track_payload(track) if track is not None and track.file_path else None,
                "positionMs": self._controller.position_ms,
                "durationMs": self._controller.duration_ms,
            }

        if request.command is IpcCommand.GET_PLAYBACK_STATE:
            snapshot = self._controller.queue_snapshot
            return {
                "state": self._controller.state.value,
                "hasTrack": self._controller.current_track is not None,
                "currentTrackId": (
                    self._controller.current_track.track_id
                    if self._controller.current_track is not None
                    else ""
                ),
                "queueCount": len(snapshot.tracks),
                "currentQueueIndex": snapshot.current_index,
                "canGoPrevious": self._controller.can_go_previous,
                "canGoNext": self._controller.can_go_next,
            }

        if request.command is IpcCommand.METADATA_CHANGED:
            path = self._required_path(request.payload.get("path"))
            accepted = bool(self._metadata_changed and self._metadata_changed(path))
            return {"accepted": accepted, "path": path}

        raise ValueError(f"unsupported Player command: {request.command.value}")

    def _tracks_from_payload(self, value: object) -> Iterable[Track]:
        if not isinstance(value, list) or not value:
            raise ValueError("paths must be a non-empty array")
        if len(value) > self.MAX_QUEUE_PATHS:
            raise ValueError(f"paths may contain at most {self.MAX_QUEUE_PATHS} items")
        # Validate the entire request before mutating Queue state.
        return tuple(
            self._media_importer.create_track(self._required_path(path))
            for path in value
        )

    def _queue_index(self, track_id: str) -> int:
        return next(
            index
            for index, track in enumerate(self._controller.queue_snapshot.tracks)
            if track.track_id == track_id
        )

    @staticmethod
    def _required_path(value: object) -> str:
        if not isinstance(value, str) or not value.strip():
            raise ValueError("path must be a non-empty string")
        return str(Path(value).expanduser().resolve(strict=False))

    @staticmethod
    def _track_payload(track: Track) -> dict[str, object]:
        return {
            "trackId": track.track_id,
            "filePath": track.file_path,
            "title": track.title,
            "artist": track.artist,
            "album": track.album,
            "durationMs": track.duration_ms,
        }
