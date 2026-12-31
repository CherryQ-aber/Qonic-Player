from __future__ import annotations

import math
import sqlite3
from concurrent.futures import ThreadPoolExecutor
import logging
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot

from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.queue.playback_queue import QueueSnapshot
from qonic_player.app.queue.playback_queue import PlaybackMode, RepeatMode
from qonic_player.app.services.local_media_importer import LocalMediaImporter
from qonic_player.domain.media.track import Track
from qonic_player.domain.playback.error_ownership import PlaybackErrorOwnership
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.errors.errors import PlaybackError, QueueError, SettingsError
from qonic_player.playback.events import (
    PlaybackDurationChanged,
    PlaybackErrorDismissed,
    AudioOutputDevicesChanged,
    PlaybackErrorOccurred,
    PlaybackEvent,
    PlaybackFinished,
    PlaybackPositionChanged,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
    PlaybackTrackMetadataChanged,
)
from qonic_player.settings.service import SettingsService

LOGGER = logging.getLogger("qonic_player.presentation")


class PlayerViewModel(QObject):
    """Small Qt adapter exposing application state and commands to QML."""

    playbackStateChanged = Signal()
    preparingPlaybackChanged = Signal()
    trackChanged = Signal()
    positionChanged = Signal()
    durationChanged = Signal()
    progressChanged = Signal()
    seekInteractionChanged = Signal()
    playbackFinished = Signal()
    playbackErrorOccurred = Signal()
    playbackErrorDismissed = Signal()
    errorPresentationChanged = Signal()
    volumeChanged = Signal()
    playbackOptionsChanged = Signal()
    audioOutputChanged = Signal()
    queueChanged = Signal()
    queueFilterChanged = Signal()
    queueCoverReady = Signal(str, str, str)
    queuePreviewRequested = Signal(object)
    sessionArtworkChanged = Signal()
    queuePlaybackChanged = Signal()
    importFeedbackChanged = Signal()
    audioOutputFeedbackChanged = Signal()
    songDetailsChanged = Signal()

    def __init__(
        self,
        controller: PlaybackController,
        settings: SettingsService,
        media_importer: LocalMediaImporter | None = None,
        parent: QObject | None = None,
        *,
        queue_artwork_resolver: Callable[[Track], str] | None = None,
    ) -> None:
        super().__init__(parent)
        self._session_covers = {}
        self._page_covers = {}
        self._controller = controller
        self._settings = settings
        self._media_importer = media_importer or LocalMediaImporter()
        self._queue_artwork_resolver = queue_artwork_resolver
        self._queue_artwork_cache = {}
        self._cover_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qonic-queue-cover")
        self._cover_requests = {}
        self._cover_timer = QTimer(self)
        self._cover_timer.setInterval(30)
        self._cover_timer.timeout.connect(self._poll_queue_covers)
        self._import_feedback = ""
        self._audio_output_feedback = ""
        current_output = self._controller.current_output_device
        self._last_output_device_id = (
            current_output.device_id if current_output is not None else ""
        )
        self._queue_search_query = ""
        self._queue_structure = self._controller.queue_snapshot.tracks
        from .projected_rows import ProjectedRows
        self._queue_rows = ProjectedRows(self, self._queue_row)
        self._queue_rows.reset(range(len(self._queue_structure)))
        self._queue_window = 0, 0
        self._queue_anchors = {}
        self._is_seeking = False
        self._seek_preview_position_ms = 0
        self._seek_source_generation: int | None = None
        self._disposed = False
        self._was_preparing = self.preparingPlayback
        self._controller.add_listener(self._on_playback_event)
        self._controller.add_queue_listener(self._on_queue_changed)
        self._controller.set_volume(settings.volume)
        if settings.volume > 0:
            try:
                self._settings.last_nonzero_volume = settings.volume
            except SettingsError:
                LOGGER.warning("Could not queue last non-zero volume persistence", exc_info=True)
        self._restore_output_device()

    @Property(str, notify=trackChanged)
    def trackTitle(self) -> str:  # noqa: N802 - QML property convention
        track = self._controller.current_track
        return self._localized_track_title(track.title) if track else ""

    @Property(str, notify=trackChanged)
    def artist(self) -> str:
        track = self._controller.current_track
        return self._localized_artist(track.artist) if track else ""

    @Property(str, notify=trackChanged)
    def album(self) -> str:
        track = self._controller.current_track
        return (track.album or "未知专辑") if track else ""

    @Property(bool, notify=trackChanged)
    def hasTrack(self) -> bool:  # noqa: N802 - QML property convention
        return self._controller.current_track is not None

    @Property(str, notify=trackChanged)
    def currentTrackId(self) -> str:  # noqa: N802
        track = self._controller.current_track
        return track.track_id if track is not None else ""

    def _metadata_links(self, track):
        online = self._controller.online
        item = online.item_for(track.track_id) if not track.file_path and hasattr(online, "item_for") else None
        credits = getattr(item, "credits", ()) or getattr(item, "artist_links", ())
        if getattr(track, "source_item", None):
            # The account-specific queue links cannot navigate an extension catalog.
            return dict(artistLinks=[], hasAlbum=False,
                        sourceUnavailable=not online or not online.source_available(track))
        return dict(artistLinks=[name for _, name in credits],
                    sourceUnavailable=not track.file_path and track.track_id.startswith("provider:")
                    and (not online or not online.source_available(track)),
                    hasAlbum=bool(getattr(item, "album_key", None) and item.album and item.album == track.album))

    @Property("QVariantMap", notify=songDetailsChanged)
    def currentTrackDetails(self) -> dict[str, object]:  # noqa: N802
        track = self._controller.current_track
        if track is None:
            return {}
        ref = track.track_id.split(":") if not track.file_path else []
        online = len(ref) == 4 and ref[0] == "provider"
        version = ref[3] if online else ""
        if getattr(track, "source_item", None):
            version = track.source_item.version
        if online and ref[2] in ("private", "playlist") and self._controller.online:
            source = self._controller.online.sources.get(ref[1])
            item = source[0].items.get(track.track_id) if source else None
            version = item.recording.recording_version if item else ""
        return {
            "onlineSource": self._source_label(ref[1]) if online else "",
            "recordingVersion": version,
            "extensionSource": bool(getattr(track, "source_item", None)),
            **self._metadata_links(track),
            "title": "" if track.title == "Unknown Title" else track.title,
            "artist": "" if track.artist == "Unknown Artist" else track.artist,
            "album": track.album,
            "albumArtist": track.album_artist,
            "genre": track.genre,
            "year": track.year,
            "trackNumber": track.track_number,
            "discNumber": track.disc_number,
            "durationMs": self._controller.duration_ms or track.duration_ms,
            "format": track.format_name,
            "codec": track.codec,
            "sampleRateHz": track.sample_rate_hz,
            "bitDepth": track.bit_depth,
            "bitrateBps": track.bitrate_bps,
            "channels": track.channels,
            "fileSizeBytes": track.file_size_bytes,
            "filePath": track.file_path,
        }

    @Property("QVariantMap", notify=sessionArtworkChanged)
    def sessionArtwork(self):
        return self._page_covers | self._session_covers

    @Property("QVariantList", notify=queueChanged)
    def queueItems(self) -> list[dict[str, object]]:  # noqa: N802
        return self._queue_items()

    @Property("QVariantList", notify=queueFilterChanged)
    def filteredQueueItems(self) -> list[dict[str, object]]:  # noqa: N802
        return self._queue_items(self._queue_search_query, lazy=True)

    @Property(int, notify=queueFilterChanged)
    def filteredQueueCount(self) -> int:  # noqa: N802
        return len(self._queue_rows.positions)

    @Property(bool, notify=queueChanged)
    def queueHasSourceActions(self):
        online = self._controller.online
        if not online or not online.playlists:
            return False
        return any(not t.file_path and t.track_id.startswith("provider:" + online.playlists.source_id + ":")
                   for t in self._queue_structure)

    def _source_label(self, key):
        online = self._controller.online
        entry = online.sources.get(key) if online else None
        return getattr(entry[0].provider, "label", key) if entry else key

    @Property(str, notify=queueFilterChanged)
    def queueSearchQuery(self) -> str:  # noqa: N802
        return self._queue_search_query

    @Property(QObject, constant=True)
    def queueRows(self):
        return self._queue_rows

    def _matching(self, query):
        text = query.strip().casefold()
        if not text:
            return range(len(self._queue_structure))
        return tuple(i for i, t in enumerate(self._queue_structure)
                     if text in f"{self._localized_track_title(t.title)} {self._localized_artist(t.artist)}".casefold())

    def _queue_row(self, index, *, lazy=True):
        track = self._queue_structure[index]
        if track.file_path:
            image = (self._queue_artwork_cache.get((track.track_id, track.file_path), (None, ""))[1]
                     if lazy else self._queue_artwork_url(track))
        else:
            image = self._session_covers.get(track.track_id, self._page_covers.get(track.track_id, ""))
        return dict(index=index, trackId=track.track_id, title=self._localized_track_title(track.title),
                    artist=self._localized_artist(track.artist), album=track.album or "未知专辑",
                    **self._metadata_links(track),
                    durationMs=track.duration_ms, filePath=track.file_path, artworkUrl=image,
                    canMoveUp=index > 0, canMoveDown=index + 1 < len(self._queue_structure))

    def _queue_items(self, query: str = "", *, lazy: bool = False) -> list[dict[str, object]]:
        return [self._queue_row(i, lazy=lazy) for i in self._matching(query)]

    @Slot(str, int, float)
    def rememberQueuePosition(self, surface, first, fraction):
        positions = self._queue_rows.positions
        if 0 <= first < len(positions):
            track = self._queue_structure[positions[first]]
            self._queue_anchors[surface] = self._queue_search_query, track.track_id, fraction

    @Slot(str, result=float)
    def queuePosition(self, surface):
        saved = self._queue_anchors.get(surface)
        if saved and saved[0] == self._queue_search_query:
            for row, pos in enumerate(self._queue_rows.positions):
                if self._queue_structure[pos].track_id == saved[1]:
                    return row + saved[2]
        return 0.

    @Slot(int, int)
    def showQueueWindow(self, first, count):
        self._queue_window = first, count
        host = self._controller.online
        if not getattr(host, "playlists", None):
            return
        from ..services.session_resources import cover_window
        positions = cover_window(self._queue_rows.positions, first, count)
        keys = [self._queue_structure[i].track_id for i in positions if not self._queue_structure[i].file_path]
        host.playlists.watch_queue(keys)
        self.queuePreviewRequested.emit(tuple(it for key in keys if (it := host.item_for(key))))

    @Property(int, notify=queueChanged)
    def queueCount(self) -> int:  # noqa: N802
        return len(self._controller.queue_snapshot.tracks)

    @Property(int, notify=queuePlaybackChanged)
    def currentQueueIndex(self) -> int:  # noqa: N802
        index = self._controller.queue_snapshot.current_index
        return -1 if index is None else index

    @Property(bool, notify=queuePlaybackChanged)
    def canGoPrevious(self) -> bool:  # noqa: N802
        return self._controller.can_go_previous

    @Property(bool, notify=queuePlaybackChanged)
    def canGoNext(self) -> bool:  # noqa: N802
        return self._controller.can_go_next

    @Property(str, notify=importFeedbackChanged)
    def importFeedback(self) -> str:  # noqa: N802
        return self._import_feedback

    @Slot()
    def clearImportFeedback(self) -> None:  # noqa: N802
        self._set_import_feedback("")

    @Property(str, notify=playbackStateChanged)
    def playbackState(self) -> str:  # noqa: N802 - QML property convention
        return {
            "stopped": "已停止",
            "loading": "正在加载",
            "playing": "正在播放",
            "paused": "已暂停",
            "buffering": "正在缓冲",
            "error": "播放错误",
        }[self._controller.state.value]

    @Property(bool, notify=preparingPlaybackChanged)
    def preparingPlayback(self) -> bool:  # noqa: N802
        """Keep ambient motion during a handoff without declaring music active."""
        controller = self._controller
        if controller.current_track is None:
            return False
        if controller.state in (PlaybackState.LOADING, PlaybackState.BUFFERING):
            return controller.desired_playing
        return controller.state is PlaybackState.STOPPED and bool(
            getattr(controller.online, "pending_autoplay", False)
        )

    def refresh_preparing_playback(self) -> None:
        # During an outstanding load, Play/Pause can change the intent without
        # a new backend state. Ignore unrelated online progress notifications.
        if self._disposed:
            return
        preparing = self.preparingPlayback
        if preparing != self._was_preparing:
            self._was_preparing = preparing
            self.preparingPlaybackChanged.emit()

    @Property(str, notify=playbackStateChanged)
    def currentTrackStatus(self) -> str:  # noqa: N802
        return {
            "playing": "正在播放",
            "paused": "已暂停",
            "buffering": "正在缓冲",
        }.get(self._controller.state.value, "当前歌曲")

    @Property(int, notify=positionChanged)
    def positionMs(self) -> int:  # noqa: N802 - QML property convention
        return self._controller.position_ms

    @Property(int, notify=durationChanged)
    def durationMs(self) -> int:  # noqa: N802 - QML property convention
        return self._controller.duration_ms

    @Property(int, notify=progressChanged)
    def progressPositionMs(self) -> int:  # noqa: N802 - QML property convention
        """Presentation value: preview while dragging, confirmed position otherwise."""
        if self._is_seeking:
            return self._seek_preview_position_ms
        return self._controller.position_ms

    @Property(int, notify=progressChanged)
    def seekPreviewPositionMs(self) -> int:  # noqa: N802
        return self._seek_preview_position_ms

    @Property(bool, notify=seekInteractionChanged)
    def isSeeking(self) -> bool:  # noqa: N802
        return self._is_seeking

    @Property(bool, notify=progressChanged)
    def canSeek(self) -> bool:  # noqa: N802
        return self._controller.can_seek and self._controller.duration_ms > 0

    @Property(str, notify=errorPresentationChanged)
    def lastError(self) -> str:  # noqa: N802 - QML property convention
        return self.lastErrorMessage

    @Property(str, notify=errorPresentationChanged)
    def lastErrorCode(self) -> str:  # noqa: N802
        error = self._controller.last_error
        return error.code if error else ""

    @Property(str, notify=errorPresentationChanged)
    def lastErrorMessage(self) -> str:  # noqa: N802
        error = self._controller.last_error
        if error is None:
            return ""
        if error.code == "PLAYBACK_MEDIA_NOT_FOUND":
            path = error.context.get("path")
            return f"找不到媒体文件：{path}" if path else "找不到媒体文件"
        if error.code == "PLAYBACK_UNSUPPORTED_MEDIA":
            return "无法播放此音频格式"
        if error.code == "AUDIO_OUTPUT_DEVICE_UNAVAILABLE":
            return "所选音频输出设备当前不可用"
        return f"播放失败：{error.message}"

    @Property(int, notify=errorPresentationChanged)
    def lastErrorSourceGeneration(self) -> int:  # noqa: N802
        generation = self._controller.last_error_source_generation
        return -1 if generation is None else generation

    @Property(str, notify=errorPresentationChanged)
    def lastErrorOwnership(self) -> str:  # noqa: N802
        ownership = self._controller.last_error_ownership
        return ownership.value if ownership is not None else ""

    @Property(str, notify=errorPresentationChanged)
    def lastErrorTrackId(self) -> str:  # noqa: N802
        return self._controller.last_error_track_id or ""

    @Property(bool, notify=errorPresentationChanged)
    def hasPlaybackError(self) -> bool:  # noqa: N802
        return self._controller.last_error is not None

    @Property(bool, notify=errorPresentationChanged)
    def canDismissPlaybackError(self) -> bool:  # noqa: N802
        return self._controller.can_dismiss_error

    @Property(float, notify=volumeChanged)
    def volume(self) -> float:
        return self._controller.get_volume()

    @volume.setter
    def volume(self, value: float) -> None:
        previous = self._controller.get_volume()
        try:
            normalized = self._controller.set_volume(value)
        except (TypeError, ValueError, PlaybackError):
            return
        if abs(normalized - previous) < 0.0001:
            return
        try:
            self._settings.volume = normalized
            if normalized > 0:
                self._settings.last_nonzero_volume = normalized
        except SettingsError:
            LOGGER.warning("Could not queue volume persistence", exc_info=True)
        self.volumeChanged.emit()

    @Property(bool, notify=volumeChanged)
    def muted(self) -> bool:
        return self._controller.get_volume() <= 0.0001

    @Property(str, notify=playbackOptionsChanged)
    def repeatMode(self) -> str:  # noqa: N802
        return self._controller.repeat_mode.value

    @Property(bool, notify=playbackOptionsChanged)
    def shuffleEnabled(self) -> bool:  # noqa: N802
        return self._controller.shuffle_enabled

    @Property(str, notify=playbackOptionsChanged)
    def playbackMode(self) -> str:  # noqa: N802
        return self._controller.playback_mode.value

    @Property(str, notify=playbackOptionsChanged)
    def playbackModeLabel(self) -> str:  # noqa: N802
        return {
            PlaybackMode.SEQUENTIAL: "顺序播放",
            PlaybackMode.LIST_LOOP: "列表循环",
            PlaybackMode.SINGLE_LOOP: "单曲循环",
            PlaybackMode.SHUFFLE: "随机播放",
        }[self._controller.playback_mode]

    @Property("QVariantList", notify=audioOutputChanged)
    def outputDevices(self) -> list[dict[str, object]]:  # noqa: N802
        name_counts: dict[str, int] = {}
        for device in self._controller.output_devices:
            name_counts[device.display_name] = name_counts.get(device.display_name, 0) + 1
        seen_names: dict[str, int] = {}
        return [
            {
                "deviceId": device.device_id,
                "displayName": self._display_output_device_name(
                    device.display_name,
                    name_counts,
                    seen_names,
                ),
                "isDefault": device.is_default,
            }
            for device in self._controller.output_devices
        ]

    @Property(str, notify=audioOutputChanged)
    def currentOutputDeviceId(self) -> str:  # noqa: N802
        device = self._controller.current_output_device
        return device.device_id if device is not None else ""

    @Property(int, notify=audioOutputChanged)
    def currentOutputDeviceIndex(self) -> int:  # noqa: N802
        current_id = self.currentOutputDeviceId
        return next(
            (
                index
                for index, device in enumerate(self._controller.output_devices)
                if device.device_id == current_id
            ),
            -1,
        )

    @Property(bool, notify=audioOutputChanged)
    def hasOutputDevices(self) -> bool:  # noqa: N802
        return bool(self._controller.output_devices)

    @Property(str, notify=audioOutputFeedbackChanged)
    def audioOutputFeedback(self) -> str:  # noqa: N802
        return self._audio_output_feedback

    @Slot()
    def clearAudioOutputFeedback(self) -> None:  # noqa: N802
        self._set_audio_output_feedback("")

    @Property(int, constant=True)
    def windowWidth(self) -> int:  # noqa: N802 - QML property convention
        return self._settings.window_width

    @Property(int, constant=True)
    def windowHeight(self) -> int:  # noqa: N802 - QML property convention
        return self._settings.window_height

    @Slot()
    def play(self) -> None:
        self._controller.play()
        self.refresh_preparing_playback()

    @Slot()
    def togglePlayback(self) -> None:  # noqa: N802
        if self._controller.current_track is None:
            return
        self._controller.toggle_playback()
        self.refresh_preparing_playback()

    @Slot()
    def pause(self) -> None:
        self._controller.pause()
        self.refresh_preparing_playback()

    @Slot()
    def stop(self) -> None:
        self._controller.stop()
        self.refresh_preparing_playback()

    @Slot()
    def previous(self) -> None:
        self._controller.previous()

    @Slot()
    def next(self) -> None:
        self._controller.next()

    @Slot()
    def toggleMute(self) -> None:  # noqa: N802
        if self.muted:
            self.volume = self._settings.last_nonzero_volume
        else:
            self.volume = 0.0

    @Slot(str, result=bool)
    def setRepeatMode(self, mode: str) -> bool:  # noqa: N802
        try:
            return self._controller.set_repeat_mode(mode)
        except ValueError:
            return False

    @Slot(result=bool)
    def toggleShuffle(self) -> bool:  # noqa: N802
        return self._controller.set_shuffle_enabled(
            not self._controller.shuffle_enabled
        )

    @Slot(str, result=bool)
    def setPlaybackMode(self, mode: str) -> bool:  # noqa: N802
        try:
            return self._controller.set_playback_mode(mode)
        except ValueError:
            return False

    @Slot(result=bool)
    def cyclePlaybackMode(self) -> bool:  # noqa: N802
        modes = (
            PlaybackMode.SEQUENTIAL,
            PlaybackMode.LIST_LOOP,
            PlaybackMode.SINGLE_LOOP,
            PlaybackMode.SHUFFLE,
        )
        current_index = modes.index(self._controller.playback_mode)
        return self.setPlaybackMode(modes[(current_index + 1) % len(modes)].value)

    @Slot(result=bool)
    def clearQueue(self) -> bool:  # noqa: N802
        changed = self._controller.clear_queue()
        if changed:
            self._set_import_feedback("已清空播放队列")
        return changed

    @Slot(str, result=bool)
    def selectOutputDevice(self, device_id: str) -> bool:  # noqa: N802
        try:
            self._controller.select_output_device(device_id)
            self._settings.output_device_id = device_id
        except PlaybackError:
            return False
        return True

    @Slot()
    def beginSeek(self) -> None:  # noqa: N802
        source_generation = self._controller.current_source_generation
        if self._is_seeking or not self.canSeek or source_generation is None:
            return
        self._is_seeking = True
        self._seek_source_generation = source_generation
        self._seek_preview_position_ms = self._clamp_seek_target(
            self._controller.position_ms
        )
        self.seekInteractionChanged.emit()
        self.progressChanged.emit()

    @Slot(float)
    def previewSeek(self, position_ms: float) -> None:  # noqa: N802
        if not self._is_seeking:
            return
        target = self._normalize_seek_target(position_ms)
        if target is None or target == self._seek_preview_position_ms:
            return
        self._seek_preview_position_ms = target
        self.progressChanged.emit()

    @Slot(float)
    def commitSeek(self, position_ms: float) -> None:  # noqa: N802
        if not self._is_seeking:
            return
        target = self._normalize_seek_target(position_ms)
        source_generation = self._seek_source_generation
        self._is_seeking = False
        self._seek_source_generation = None
        self.seekInteractionChanged.emit()
        self.progressChanged.emit()
        if target is not None and source_generation is not None:
            self._controller.seek(
                target,
                expected_source_generation=source_generation,
            )

    @Slot("QVariantList", result=int)
    def importFiles(self, file_urls: list[object]) -> int:  # noqa: N802
        tracks = []
        rejected = 0
        for value in file_urls:
            try:
                tracks.append(self._media_importer.create_track(self._local_path(value)))
            except QueueError:
                rejected += 1

        added = self._controller.add_tracks(tracks)
        duplicate_count = len(tracks) - len(added)
        if not file_urls:
            feedback = ""
        elif added:
            feedback = f"已添加 {len(added)} 个音频文件"
            skipped = rejected + duplicate_count
            if skipped:
                feedback += f"；已跳过 {skipped} 项"
        else:
            feedback = "没有可添加的新音频文件"
        self._set_import_feedback(feedback)
        return len(added)

    @Slot(int)
    def selectQueueIndex(self, index: int) -> None:  # noqa: N802
        try:
            self._controller.select_queue_index(index)
        except QueueError as error:
            self._set_import_feedback(str(error))

    @Slot()
    def playFirstQueueResult(self):
        if self._queue_rows.positions:
            self.playQueueIndex(self._queue_rows.positions[0])

    @Slot(int)
    def playQueueIndex(self, index: int) -> None:  # noqa: N802
        try:
            self._controller.play_queue_index(index)
        except QueueError as error:
            self._set_import_feedback(str(error))

    @Slot(int, result=bool)
    def removeQueueIndex(self, index: int) -> bool:  # noqa: N802
        try:
            removed = self._controller.remove_queue_index(index)
        except QueueError as error:
            self._set_import_feedback(str(error))
            return False
        self._set_import_feedback(
            f"已从队列移除《{self._localized_track_title(removed.title)}》；源文件未删除"
        )
        return True

    @Slot(int, int, result=bool)
    def moveQueueItem(self, source_index: int, target_index: int) -> bool:  # noqa: N802
        try:
            return self._controller.move_queue_item(source_index, target_index)
        except QueueError as error:
            self._set_import_feedback(str(error))
            return False

    @Slot(str)
    def setQueueSearchQuery(self, query: str) -> None:  # noqa: N802
        normalized = query.strip()
        if normalized == self._queue_search_query:
            return
        self._queue_search_query = normalized
        self._queue_rows.reset(self._matching(normalized))
        self.showQueueWindow(0, self._queue_window[1])
        self.queueFilterChanged.emit()

    @Slot(result=bool)
    def dismissPlaybackError(self) -> bool:  # noqa: N802
        return self._controller.dismiss_error()

    @Slot(int, int)
    def saveWindowSize(self, width: int, height: int) -> None:  # noqa: N802
        self._settings.save_window_size(width, height)

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self._cancel_queue_covers()
        self._cover_pool.shutdown(wait=False, cancel_futures=True)
        self._controller.remove_listener(self._on_playback_event)
        self._controller.remove_queue_listener(self._on_queue_changed)
        self._settings.flush()

    def _on_playback_event(self, event: PlaybackEvent) -> None:
        if self._disposed:
            return
        if isinstance(event, PlaybackStateChanged):
            self.playbackStateChanged.emit()
            self.refresh_preparing_playback()
            self.progressChanged.emit()
        elif isinstance(event, PlaybackTrackLoaded):
            self._cancel_seek_preview()
            self.trackChanged.emit()
            self.refresh_preparing_playback()
            self.errorPresentationChanged.emit()
            self.progressChanged.emit()
            self.songDetailsChanged.emit()
        elif isinstance(event, PlaybackTrackMetadataChanged):
            self.trackChanged.emit()
            self.songDetailsChanged.emit()
        elif isinstance(event, PlaybackPositionChanged):
            self.positionChanged.emit()
            self.progressChanged.emit()
        elif isinstance(event, PlaybackDurationChanged):
            if event.duration_ms <= 0:
                self._cancel_seek_preview()
            self.durationChanged.emit()
            self.progressChanged.emit()
            self.songDetailsChanged.emit()
        elif isinstance(event, PlaybackFinished):
            self._cancel_seek_preview()
            self.playbackFinished.emit()
        elif isinstance(event, PlaybackErrorOccurred):
            if (
                self._controller.last_error_ownership
                is not PlaybackErrorOwnership.ATTEMPTED_SOURCE
            ):
                self._cancel_seek_preview()
            self.refresh_preparing_playback()
            self.playbackErrorOccurred.emit()
            self.errorPresentationChanged.emit()
            self.progressChanged.emit()
        elif isinstance(event, PlaybackErrorDismissed):
            self.playbackErrorDismissed.emit()
            self.errorPresentationChanged.emit()
            self.progressChanged.emit()
        elif isinstance(event, AudioOutputDevicesChanged):
            current_id = (
                event.current_device.device_id
                if event.current_device is not None
                else ""
            )
            available_ids = {device.device_id for device in event.devices}
            if (
                self._last_output_device_id
                and self._last_output_device_id not in available_ids
            ):
                self._set_audio_output_feedback(
                    "原音频输出设备已断开，已切换到系统可用设备"
                    if current_id
                    else "当前没有可用的音频输出设备"
                )
            self._last_output_device_id = current_id
            if current_id:
                try:
                    self._settings.output_device_id = current_id
                except SettingsError:
                    LOGGER.warning("Could not persist selected audio output", exc_info=True)
            self.audioOutputChanged.emit()

    def _on_queue_changed(self, _snapshot: QueueSnapshot) -> None:
        if self._disposed:
            return
        # Current playback identity has a dedicated lightweight channel. It
        # must not replace a ListView model merely to move the current marker.
        self.queuePlaybackChanged.emit()
        self.playbackOptionsChanged.emit()
        if _snapshot.tracks == self._queue_structure:
            return
        before, self._queue_structure = self._queue_structure, _snapshot.tracks
        positions = self._matching(self._queue_search_query)
        if (positions == self._queue_rows.positions and len(before) == len(_snapshot.tracks)
                and all(a.track_id == b.track_id for a, b in zip(before, _snapshot.tracks))):
            self._queue_rows.update({i for i, (a, b) in enumerate(zip(before, _snapshot.tracks)) if a != b})
        else:
            self._cancel_queue_covers()
            self._queue_rows.reset(positions)
        self.showQueueWindow(*self._queue_window)
        live_keys = {(track.track_id, track.file_path) for track in _snapshot.tracks}
        if self._queue_anchors:
            live_ids = {key for key, _ in live_keys}
            self._queue_anchors = {s: saved for s, saved in self._queue_anchors.items() if saved[1] in live_ids}
        self._queue_artwork_cache = {
            key: value
            for key, value in self._queue_artwork_cache.items()
            if key in live_keys
        }
        self.queueChanged.emit()
        self.queueFilterChanged.emit()

    def refresh_sources(self):
        self._queue_rows.update({i for i, track in enumerate(self._queue_structure)
                                 if not track.file_path and track.track_id.startswith("provider:")})
        self.queueChanged.emit()
        self.queueFilterChanged.emit()
        self.songDetailsChanged.emit()

    def refresh_linked_covers(self):
        self._cancel_queue_covers()
        self._queue_artwork_cache.clear()
        self._queue_rows.update(self._queue_rows.positions)
        self.queueChanged.emit()
        self.queueFilterChanged.emit()

    def set_page_covers(self, urls):
        before = self._page_covers
        if before == urls:
            return
        self._page_covers = dict(urls)
        for key in before.keys() | urls.keys():
            if key not in self._session_covers and before.get(key) != urls.get(key):
                self.queueCoverReady.emit(key, "", urls.get(key, ""))
        # Thumbnail arrivals update existing delegates. They must not rebuild
        # the filtered queue or re-trigger artwork reads for every visible row.
        self.sessionArtworkChanged.emit()

    def set_session_cover(self, key, url):
        if url:
            self._session_covers[key] = url
        else:
            self._session_covers.pop(key, None)
        self.queueCoverReady.emit(key, "", url or self._page_covers.get(key, ""))
        self.sessionArtworkChanged.emit()

    def _resolve_cover(self, track, cached):
        if not track.file_path:
            return None, ""
        try:
            stat = Path(track.file_path).expanduser().stat()
            version = (stat.st_size, stat.st_mtime_ns)
        except OSError:
            version = None
        if cached and cached[0] == version:
            return cached
        path = self._queue_artwork_resolver(track) if self._queue_artwork_resolver else ""
        return version, QUrl.fromLocalFile(path).toString() if path else ""

    def _queue_artwork_url(self, track: Track) -> str:
        key = track.track_id, track.file_path
        try:
            result = self._resolve_cover(track, self._queue_artwork_cache.get(key))
        except (OSError, ValueError, sqlite3.Error):
            LOGGER.warning("Could not resolve queue artwork", exc_info=True)
            return ""
        self._queue_artwork_cache[key] = result
        return result[1]

    @Slot(int, str)
    def requestQueueCover(self, index: int, track_id: str) -> None:
        # Only instantiated delegates request I/O. Keep one worker and a bounded
        # backlog when the user drags the scrollbar through a long queue.
        if self._disposed or not 0 <= index < len(self._queue_structure):
            return
        track = self._queue_structure[index]
        key = track.track_id, track.file_path
        if track.track_id != track_id:
            return
        if not track.file_path:
            self.queueCoverReady.emit(track_id, "", self._session_covers.get(track_id, self._page_covers.get(track_id, "")))
            return
        previous = self._cover_requests.pop(key, None)
        if previous is not None:
            previous.cancel()
        if len(self._cover_requests) >= 128:
            self._cover_requests.pop(next(iter(self._cover_requests))).cancel()
        # External artwork can change without touching the audio. Re-check
        # the visible row in the worker, even when the audio stamp matches.
        self._cover_requests[key] = self._cover_pool.submit(self._resolve_cover, track, None)
        if not self._cover_timer.isActive():
            self._cover_timer.start()

    def _poll_queue_covers(self):
        for key, work in tuple(self._cover_requests.items()):
            if not work.done() or self._cover_requests.get(key) is not work:
                continue
            del self._cover_requests[key]
            try:
                result = work.result()
            except Exception:
                LOGGER.warning("Could not load queue artwork", exc_info=True)
                self.queueCoverReady.emit(*key, "")
            else:
                self._queue_artwork_cache[key] = result
                self.queueCoverReady.emit(*key, result[1])
        if not self._cover_requests:
            self._cover_timer.stop()

    def _cancel_queue_covers(self):
        self._cover_timer.stop()
        for work in self._cover_requests.values():
            work.cancel()
        self._cover_requests.clear()

    def _set_import_feedback(self, feedback: str) -> None:
        if feedback == self._import_feedback:
            if feedback:
                self.importFeedbackChanged.emit()
            return
        self._import_feedback = feedback
        self.importFeedbackChanged.emit()

    def _set_audio_output_feedback(self, feedback: str) -> None:
        if feedback == self._audio_output_feedback:
            return
        self._audio_output_feedback = feedback
        self.audioOutputFeedbackChanged.emit()

    def _restore_output_device(self) -> None:
        requested_id = self._settings.output_device_id
        if not requested_id:
            return
        available = {device.device_id for device in self._controller.output_devices}
        if requested_id in available:
            try:
                self._controller.select_output_device(requested_id)
            except PlaybackError:
                LOGGER.warning("Could not restore selected audio output", exc_info=True)
            return
        # The backend has already selected its system-default fallback.  Store
        # that resolved identity so an unavailable historical ID cannot warn on
        # every subsequent application launch.
        fallback = self._controller.current_output_device
        fallback_id = fallback.device_id if fallback is not None else ""
        if fallback_id:
            try:
                self._settings.output_device_id = fallback_id
                self._last_output_device_id = fallback_id
            except SettingsError:
                LOGGER.warning("Could not persist fallback audio output", exc_info=True)
        self._set_audio_output_feedback("已恢复为系统默认音频输出设备")

    def _cancel_seek_preview(self) -> None:
        if not self._is_seeking and self._seek_source_generation is None:
            return
        self._is_seeking = False
        self._seek_source_generation = None
        self.seekInteractionChanged.emit()
        self.progressChanged.emit()

    def _normalize_seek_target(self, value: float) -> int | None:
        if not self.canSeek:
            return None
        try:
            numeric_value = float(value)
        except (TypeError, ValueError):
            return None
        if not math.isfinite(numeric_value):
            return None
        return self._clamp_seek_target(int(numeric_value))

    def _clamp_seek_target(self, position_ms: int) -> int:
        return max(0, min(int(position_ms), self._controller.duration_ms))

    @staticmethod
    def _local_path(value: object) -> str:
        if isinstance(value, QUrl):
            return value.toLocalFile() if value.isLocalFile() else value.toString()
        text = str(value)
        url = QUrl(text)
        return url.toLocalFile() if url.isLocalFile() else text

    @staticmethod
    def _display_output_device_name(
        display_name: str,
        name_counts: dict[str, int],
        seen_names: dict[str, int],
    ) -> str:
        if name_counts[display_name] == 1:
            return display_name
        ordinal = seen_names.get(display_name, 0) + 1
        seen_names[display_name] = ordinal
        return display_name if ordinal == 1 else f"{display_name} ({ordinal})"

    @staticmethod
    def _localized_track_title(title: str) -> str:
        return "未知标题" if title == "Unknown Title" else title

    @staticmethod
    def _localized_artist(artist: str) -> str:
        return "未知艺术家" if artist == "Unknown Artist" else artist
