from __future__ import annotations

from concurrent.futures import CancelledError, Future
import logging
import sqlite3
from threading import Event
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

from qonic_player.errors.errors import PlaybackError
from qonic_player.library import folder_playlists, safety, track_actions, sources, resources
from PySide6.QtCore import QFileSystemWatcher, Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QColor

from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.services.artwork_palette import (
    ArtworkPresentation,
    resolve_artwork_presentation,
)
from qonic_player.library.models import (
    LibraryGroup,
    LibraryTrack,
    PlaylistSummary,
    ScanFailure,
    ScanResult,
)
from qonic_player.library.service import LibraryService
from qonic_player.library.lyrics import LyricsDocument
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.playback.events import (
    PlaybackEvent,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
)
from qonic_player.settings.preferences import DoubleClickPolicy

_UNKNOWN_GROUP_KEY = "__qonic_unknown_group__"
LOGGER = logging.getLogger("qonic_player.library.viewmodel")
LOOKUP_PAGE_SIZE = 50


class LibraryViewModel(QObject):
    """Qt adapter for persistent library data and background scan lifecycle."""

    libraryChanged = Signal()
    inventoryCommitted = Signal()
    tracksChanged = Signal()
    quickTracksChanged = Signal()
    playlistsChanged = Signal()
    playlistOrderChanged = Signal()
    copiesChanged = Signal()
    currentFavoriteChanged = Signal()
    favoriteAboutToChange = Signal(str)
    favoritesChanged = Signal()
    scanStateChanged = Signal()
    feedbackChanged = Signal()
    songRemovalFinished = Signal(str)
    folderPlaylistReady = Signal("QVariantList")
    folderPlaylistFinished = Signal("QVariantMap")
    folderPlaylistError = Signal(str)
    safetyStatusChanged = Signal()
    searchChanged = Signal()
    lookupChanged = Signal()
    groupFilterChanged = Signal()
    stageMediaChanged = Signal()
    currentArtworkChanged = Signal()
    artworkCornersChanged = Signal()
    artworkLuminanceChanged = Signal()
    currentAlbumChanged = Signal()
    recentChanged = Signal()
    lyricsChanged = Signal()
    resourcesChanged = Signal()
    linkedCoverChanged = Signal()

    def __init__(
        self,
        service: LibraryService,
        controller: PlaybackController,
        parent: QObject | None = None,
        *,
        double_click_policy_provider: Callable[[], DoubleClickPolicy] | None = None,
    ) -> None:
        super().__init__(parent)
        self._service = service
        self._controller = controller
        self._double_click_policy_provider = double_click_policy_provider or (
            lambda: DoubleClickPolicy.REPLACE_CONTEXT
        )
        self._search_query = ""
        self._quick_query = ""
        self._lookup_result = {}
        self._search_transfer = None
        self._library_revision = self._lookup_revision = 0
        self._lookup_job = None
        self._lookup_timer = QTimer(self, interval=30)
        self._lookup_timer.timeout.connect(self._finish_lookup)
        self._group_type = ""
        self._group_key = ""
        self._group_filter_name = ""
        self._feedback = ""
        self._active_playlist_id = -1
        # Session-only drafts, each with the saved order used for conflict detection.
        self._order_conflicts: set[int] = set()
        self._order_drafts: dict[int, tuple[tuple[str, ...], tuple[str, ...]]] = {}
        self._playlist_snapshot: tuple[LibraryTrack, ...] | None = None
        self._folder_catalog = None
        self._folder_job = None
        self._folder_cancel = Event()
        self._folder_poll = QTimer(self)
        self._folder_poll.setInterval(40)
        self._folder_poll.timeout.connect(self._poll_folder_playlists)
        self._scan_future: Future[object] | None = None
        self._source_plan = None
        self._removal_plan = None
        self._removing = False
        self._scan_status = ""
        self._scan_status_base = ""
        self._scan_discovered_count = 0
        self._pending_metadata_paths: set[Path] = set()
        self._metadata_rescan_requested = False
        self._direct_metadata_futures: dict[Path, Future[tuple[Track, str]]] = {}
        self._artwork_future: Future[ArtworkPresentation] | None = None
        self._artwork_corners: tuple[str, ...] = ()
        self._artwork_luminance = 0.0
        self._artwork_request_id = 0
        self._artwork_track_id = ""
        self._cover_owner = ""
        self._session_status = ""
        self._lyric_owner = ""
        self._current_artwork = ArtworkPresentation()
        self._favorite_cache: tuple[str, bool | None] | None = None
        self.libraryChanged.connect(self._clear_current_favorite)
        self.favoritesChanged.connect(self._clear_current_favorite)
        self._album_items_cache_key: tuple[object, ...] | None = None
        self._album_items_cache: list[dict[str, object]] = []
        self._lyrics_future: Future[LyricsDocument] | None = None
        self._resource_future = None
        self._resource_timer = QTimer(self, interval=60)
        self._resource_timer.timeout.connect(self._finish_resource)
        self._resource_owner = ""
        self.libraryChanged.connect(self._check_resource_owner)
        self.libraryChanged.connect(self.resourcesChanged.emit)
        self._lyrics_track_id = ""
        self._lyrics = LyricsDocument()
        self._copies = None
        self._copy_cache = {}
        self._copy_future = None
        self._copy_cancel = Event()
        self._fold = True
        self._copy_status = "按文件大小预筛选，再比较完整文件的 SHA-256"
        self._copy_timer = QTimer(self)
        self._copy_timer.setInterval(100)
        self._copy_timer.timeout.connect(self._finish_copies)
        self._disposed = False
        self._watcher = QFileSystemWatcher(self)
        self._debounce = QTimer(self, singleShot=True, interval=1800)
        self._watcher.directoryChanged.connect(lambda _: self._debounce.start())
        self._debounce.timeout.connect(self._watch_scan)
        self._watch_sources()
        self._poll_timer = QTimer(self)
        self._poll_timer.setInterval(100)
        self._poll_timer.timeout.connect(self._poll_scan)
        self._artwork_poll_timer = QTimer(self)
        self._artwork_poll_timer.setInterval(50)
        self._artwork_poll_timer.timeout.connect(self._poll_current_artwork)
        self._direct_metadata_poll_timer = QTimer(self)
        self._direct_metadata_poll_timer.setInterval(50)
        self._direct_metadata_poll_timer.timeout.connect(self._poll_direct_metadata)
        self._lyrics_poll_timer = QTimer(self)
        self._lyrics_poll_timer.setInterval(50)
        self._lyrics_poll_timer.timeout.connect(self._poll_lyrics)
        self._safety_status = None
        # Scans and resource updates can affect every projection. Filtering the
        # visible rows or editing a playlist does not change the safety report.
        self.libraryChanged.connect(self._invalidate_search_transfer)
        self.favoritesChanged.connect(self._invalidate_search_transfer)
        self.recentChanged.connect(self._invalidate_search_transfer)
        self.libraryChanged.connect(self.tracksChanged.emit)
        self.tracksChanged.connect(self.quickTracksChanged.emit)
        self.playlistsChanged.connect(self._refresh_playlist_order)
        self.libraryChanged.connect(self.playlistsChanged.emit)
        self.libraryChanged.connect(self._reset_safety_status)
        self.libraryChanged.connect(self._invalidate_album_items_cache)
        self.libraryChanged.connect(self.currentFavoriteChanged.emit)
        self.libraryChanged.connect(self.favoritesChanged.emit)
        self.currentAlbumChanged.connect(self.currentFavoriteChanged.emit)
        self._controller.add_listener(self._on_playback_event)
        self._controller.add_queue_listener(self._service.retain_queue_artwork)
        self._service.retain_queue_artwork(self._controller.queue_snapshot)
        self._resolve_current_artwork()
        if self.libraryMode == "safe":
            self._debounce.start()

    @Property("QVariantList", notify=tracksChanged)
    def tracks(self) -> list[dict[str, object]]:
        if self._search_transfer is not None and not self._group_type and not self._fold:
            return self._search_transfer
        return self._song_rows(self._search_query, self._group_type)

    @Property("QVariantList", notify=quickTracksChanged)
    def quickTracks(self):
        return self._song_rows(self._quick_query, "")

    @Slot(str)
    def setQuickSearch(self, text):
        if self._quick_query != text.strip():
            self._quick_query = text.strip()
            self.quickTracksChanged.emit()

    def _song_rows(self, query, group_type):
        records = self._service.tracks(query)
        if group_type == "folder":
            records = self._folder_members(records, self._group_key)
        elif group_type and self._group_key:
            records = tuple(
                record
                for record in records
                if self._record_group_key(record, group_type) == self._group_key
            )
        elif self._fold and self._copies:
            reps = self._copies.representatives()
            present = {row.track.track_id for row in records}
            records = [row for row in records if reps.get(row.track.track_id) not in present
                       or reps[row.track.track_id] == row.track.track_id]
        return [self._track_item(record) for record in records]

    @Property(bool, notify=copiesChanged)
    def comparingCopies(self):
        return self._copy_future is not None

    @Property(bool, notify=copiesChanged)
    def copiesFolded(self):
        return self._fold

    @Property(str, notify=copiesChanged)
    def copyStatus(self):
        return self._copy_status

    @Property("QVariantList", notify=copiesChanged)
    def copyRows(self):
        if not self._copies:
            return []
        return [dict(group=i, path=path, role="失效" if not live else "保留显示" if j == 0 else "副本")
                for i, group in enumerate(self._copies.groups, 1)
                for j, (_, path, live) in enumerate(group)]

    @Slot()
    def toggleCopies(self):
        self._fold = not self._fold
        self.copiesChanged.emit()
        self.libraryChanged.emit()

    @Slot()
    def checkCopies(self):
        if self._copy_future:
            self._copy_cancel.set()
            return
        if self._disposed or self.isScanning:
            return
        self._copy_cancel = Event()
        self._copy_future = self._service.compare_copies(self._copy_cache, self._copy_cancel)
        self._copy_status = "正在后台比较文件…"
        self._copy_timer.start()
        self.copiesChanged.emit()

    def _invalidate_copies(self):
        self._copy_cancel.set()
        self._copy_timer.stop()
        self._copy_future = None
        self._copies = None
        self._copy_status = "来源已变化，请重新检查"
        self.copiesChanged.emit()

    def _finish_copies(self):
        if not self._copy_future or not self._copy_future.done():
            return
        self._copy_timer.stop()
        future, self._copy_future = self._copy_future, None
        try:
            result = future.result()
            if self._copy_cancel.is_set():
                raise CancelledError
        except CancelledError:
            self._copy_status = "已取消，保留上次结果"
        except Exception:
            LOGGER.warning("Copy comparison failed", exc_info=True)
            self._copy_status = "检查失败，保留上次结果"
        else:
            self._copies, self._copy_cache = result, result.cache
            self._copy_status = (f"{len(result.groups)} 组 · 读取 {result.reads} · "
                                 f"缓存命中 {result.hits} · 跳过 {result.skipped}")
            self.libraryChanged.emit()
        self.copiesChanged.emit()

    @Property(int, notify=libraryChanged)
    def trackCount(self) -> int:  # noqa: N802
        return self._service.repository.track_count()

    @Property("QVariantList", notify=libraryChanged)
    def albums(self) -> list[dict[str, object]]:
        records = self._service.tracks()
        groups = self._service.albums()
        cache_key: tuple[object, ...] = (
            tuple((group.key, group.name, group.track_count) for group in groups),
            tuple(
                (
                    record.track.track_id,
                    record.track.file_path,
                    record.track.album,
                    record.track.album_artist,
                    record.track.year,
                    record.artwork_path,
                )
                for record in records
            ),
        )
        if cache_key == self._album_items_cache_key:
            return self._album_items_cache

        by_album = {}
        for record in records:
            by_album.setdefault(record.track.album, []).append(record)
        items: list[dict[str, object]] = []
        for group in groups:
            matches = by_album.get(group.key, ())
            representative = next(
                (record for record in matches if record.artwork_path),
                matches[0] if matches else None,
            )
            album_artist = next(
                (record.track.album_artist for record in matches if record.track.album_artist),
                "",
            )
            year = next((record.track.year for record in matches if record.track.year > 0), 0)
            artwork_path = (
                self._service.resolve_library_track_artwork(representative)
                if representative is not None
                else ""
            )
            items.append({
                **self._group_item(group),
                "albumArtist": album_artist,
                "year": year,
                "artworkUrl": (
                    QUrl.fromLocalFile(artwork_path).toString()
                    if artwork_path else ""
                ),
            })
        self._album_items_cache_key = cache_key
        self._album_items_cache = items
        return self._album_items_cache

    @Property("QVariantList", notify=libraryChanged)
    def artists(self) -> list[dict[str, object]]:
        return [self._group_item(group) for group in self._service.artists()]

    @Property("QVariantList", notify=libraryChanged)
    def folders(self) -> list[dict[str, object]]:
        return [
            {
                "key": group.key,
                "name": Path(group.key).name or group.key,
                "trackCount": group.track_count,
            }
            for group in self._service.folders()
        ]

    @Property("QVariantMap", notify=playlistsChanged)
    def playlistCovers(self) -> dict[str, list[str]]:  # noqa: N802
        return {
            str(key): [QUrl.fromLocalFile(path).toString() for path in paths]
            for key, paths in self._service.repository.playlist_artwork_paths().items()
        }

    @Property("QVariantList", notify=playlistsChanged)
    def playlists(self) -> list[dict[str, object]]:
        return [self._playlist_item(playlist) for playlist in self._service.playlists()]

    @Property(int, notify=playlistsChanged)
    def activePlaylistId(self) -> int:  # noqa: N802
        return self._active_playlist_id

    @Property(str, notify=playlistsChanged)
    def activePlaylistName(self) -> str:  # noqa: N802
        match = next(
            (item for item in self._service.playlists() if item.playlist_id == self._active_playlist_id),
            None,
        )
        return match.name if match is not None else ""

    def _refresh_playlist_order(self) -> None:
        self._playlist_snapshot = None
        key = self._active_playlist_id
        if key in self._order_drafts:
            self._playlist_snapshot = self._service.repository.playlist_tracks(key)
            saved = tuple(item.track.track_id for item in self._playlist_snapshot)
            previous, draft = self._order_drafts[key]
            if saved == previous:
                self._order_conflicts.discard(key)
            else:
                # Membership edits are immediate. Keep the relative order of surviving songs.
                members, original = set(saved), set(previous)
                revised = tuple(t for t in draft if t in members) + tuple(t for t in saved if t not in original)
                if saved == revised:
                    self._order_conflicts.discard(key)
                    self._order_drafts.pop(key)
                elif tuple(t for t in previous if t in members) == tuple(t for t in saved if t in original):
                    self._order_conflicts.discard(key)
                    self._order_drafts[key] = saved, revised
                elif key not in self._order_conflicts:
                    self._order_conflicts.add(key)
                    self._set_feedback("歌单顺序冲突，已保留草稿。点「还原」可加载最新顺序")
        self.playlistOrderChanged.emit()

    def _playlist_records(self, key: int) -> tuple[LibraryTrack, ...]:
        if key < 0:
            return ()
        if key == self._active_playlist_id:
            if self._playlist_snapshot is None:
                self._playlist_snapshot = self._service.repository.playlist_tracks(key)
            records = self._playlist_snapshot
        else:
            records = self._service.repository.playlist_tracks(key)
        if key not in self._order_drafts:
            return records
        by_id = {item.track.track_id: item for item in records}
        ordered = [by_id.pop(t) for t in self._order_drafts[key][1] if t in by_id]
        return (*ordered, *by_id.values())

    @Property("QVariantMap", notify=playlistOrderChanged)
    def playlistDrafts(self) -> dict[str, bool]:  # noqa: N802
        return {str(key): True for key in self._order_drafts}

    @Property(bool, notify=playlistOrderChanged)
    def playlistOrderConflict(self) -> bool:  # noqa: N802
        return self._active_playlist_id in self._order_conflicts

    @Property(bool, notify=playlistOrderChanged)
    def playlistOrderDirty(self) -> bool:  # noqa: N802
        return self._active_playlist_id in self._order_drafts

    @Property("QVariantList", notify=playlistOrderChanged)
    def playlistTracks(self) -> list[dict[str, object]]:  # noqa: N802
        return [self._track_item(record) for record in self._playlist_records(self._active_playlist_id)]

    @Property("QVariantMap", notify=favoritesChanged)
    def favoriteMembership(self) -> dict[str, bool]:  # noqa: N802
        return {record.track.track_id: True for record in self._service.favorites()}

    @Property("QVariantList", notify=favoritesChanged)
    def favorites(self) -> list[dict[str, object]]:
        return [self._track_item(record) for record in self._service.favorites()]

    @Property("QVariantList", notify=recentChanged)
    def recentTracks(self) -> list[dict[str, object]]:  # noqa: N802
        return [self._track_item(record) for record in self._service.recent()]

    @Property(str, notify=stageMediaChanged)
    def coverOwner(self) -> str:
        return self._cover_owner

    @Property(str, notify=stageMediaChanged)
    def lyricOwner(self) -> str:
        return self._lyric_owner

    def present_session(self, key, artwork, document, status, *, pending=False):
        track = self._controller.current_track
        if track is None or track.file_path or track.track_id != key:
            return
        self._cover_owner = key if artwork.artwork_path else ""
        self._lyric_owner = key
        self._lyrics = document
        self._session_status = status
        self._set_current_artwork(artwork, pending=pending)
        self.lyricsChanged.emit()
        self.stageMediaChanged.emit()
        self.resourcesChanged.emit()

    @Property(str, notify=lyricsChanged)
    def onlineResourceStatus(self):
        return self._session_status

    @Property(str, notify=currentArtworkChanged)
    def currentArtworkUrl(self) -> str:  # noqa: N802
        if self._current_artwork.artwork_path.startswith("image://sessionart/"):
            return self._current_artwork.artwork_path
        return (
            QUrl.fromLocalFile(self._current_artwork.artwork_path).toString()
            if self._current_artwork.artwork_path
            else ""
        )

    @Property("QStringList", notify=artworkCornersChanged)
    def artworkCorners(self) -> list[str]:
        return list(self._artwork_corners)

    @Property(float, notify=artworkLuminanceChanged)
    def artworkLuminance(self) -> float:
        return self._artwork_luminance

    @Property(QColor, notify=currentArtworkChanged)
    def currentArtworkBackgroundColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.background_color)

    @Property(QColor, notify=currentArtworkChanged)
    def currentArtworkSurfaceColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.surface_color)

    @Property(QColor, notify=currentArtworkChanged)
    def currentArtworkAccentColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.accent_color)

    @Property(QColor, notify=currentArtworkChanged)
    def currentAmbientTopColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.ambient_top_color)

    @Property(QColor, notify=currentArtworkChanged)
    def currentAmbientMiddleColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.ambient_middle_color)

    @Property(QColor, notify=currentArtworkChanged)
    def currentAmbientBottomColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.ambient_bottom_color)

    @Property(QColor, notify=currentArtworkChanged)
    def currentArtworkTextColor(self) -> QColor:  # noqa: N802
        return QColor(self._current_artwork.text_color)

    @Property("QVariantList", notify=lyricsChanged)
    def lyricsLines(self) -> list[dict[str, object]]:  # noqa: N802
        synced = self._lyrics.is_synced
        return [
            {
                "role": self._lyrics.role(index, synced=synced),
                "text": line.text,
                "timestampMs": -1 if line.timestamp_ms is None else line.timestamp_ms,
                "secondaryTexts": list(line.secondary_texts),
            }
            for index, line in enumerate(self._lyrics.lines)
        ]

    @Property("QVariantMap", notify=lyricsChanged)
    def lyricsSnapshot(self) -> dict[str, object]:  # noqa: N802
        """Publish owner, rows and synchronization state as one lyric revision."""
        return {
            "owner": self._lyric_owner,
            "lines": self.lyricsLines,
            "synced": self._lyrics.is_synced,
        }

    @Property("QVariantMap", notify=resourcesChanged)
    def songResources(self):
        current = self._controller.current_track
        if not current or not current.file_path:
            return {}
        info = resources.get(self._service.repository, current.track_id)
        label = {"lrc": "同名 LRC", "embedded": "内嵌歌词", "plain": "同名文本",
                 "manual": "指定文件", "none": "无歌词"}.get(self._lyrics.source, "自动读取")
        busy = self._lyrics_future is not None
        custom = bool(info["cover"] and info["preview"])
        return dict(trackId=current.track_id, indexed=bool(info["owner"]),
                    file=current.file_path, title=current.title,
                    sources=resources.members(self._service.repository, info["owner"]),
                    lyrics=info["lyrics"], cover=info["cover"],
                    lyricsSource="读取中…" if busy else label,
                    lyricsPath=info["lyrics"] if self._lyrics.source == "manual" else self._lyrics.file_path,
                    lyricsError=bool(info["lyrics"] and self._lyrics.source != "manual" and not busy),
                    needsSync=self._lyrics.needs_confirmation,
                    coverSource="读取中…" if self._artwork_future else
                                "指定图片" if custom else
                                "自动封面" if self._current_artwork.artwork_path else "无封面",
                    coverError=bool(info["cover"] and not custom and not self._artwork_future),
                    editing=self._resource_future is not None)

    @Slot(str, result="QVariantMap")
    def fileLinks(self, key):
        info = resources.get(self._service.repository, key)
        return {"lyrics": info["lyrics"], "cover": info["cover"], "owner": info["owner"]}

    @Slot(str, str, "QVariant", result=bool)
    def setSongFile(self, key, kind, url):
        if self._resource_future is not None:
            self._set_feedback("正在保存上一项关联，请稍后重试")
            return False
        repo = self._service.repository
        record = repo.track_by_id(key)
        if not record or kind not in ("cover", "lyrics", "sync"):
            self._set_feedback("请先将歌曲加入音乐库")
            return False
        info = resources.get(repo, key)
        current = self._controller.current_track
        if current and current.track_id == key:
            track = current
        else:
            try:
                track = safety.resolve(repo, record.track)
            except PlaybackError:
                track = record.track
        raw = info["lyrics"] if kind == "sync" else url
        path = self._local_path(raw)
        if (raw and path is None) or (kind == "sync" and not path):
            self._set_feedback("请选择本地资源文件")
            return False
        self._resource_future = self._service.link_resource(track, info["owner"], kind, path)
        self._resource_kind = kind
        self._resource_timer.start()
        self.resourcesChanged.emit()
        return True

    def _check_resource_owner(self):
        track = self._controller.current_track
        if track is not None:
            owner = resources.get(self._service.repository, track.track_id)["owner"]
            if owner != self._resource_owner:
                self._resource_owner = owner
                self.reloadSongFiles()

    @Slot()
    def reloadSongFiles(self):
        track = self._controller.current_track
        if track:
            self._resolve_lyrics(track)
            self._resolve_current_artwork()
            self.resourcesChanged.emit()

    def _finish_resource(self):
        if not self._resource_future.done():
            return
        self._resource_timer.stop()
        future, self._resource_future = self._resource_future, None
        try:
            owner = future.result()
        except (ValueError, OSError, sqlite3.Error) as exc:
            self._set_feedback(str(exc))
        except Exception:
            LOGGER.warning("Could not update song resource", exc_info=True)
            self._set_feedback("无法更新歌曲资源，请检查文件后重试")
        else:
            current = self._controller.current_track
            if current and resources.get(self._service.repository, current.track_id)["owner"] == owner:
                if self._resource_kind == "cover":
                    self._resolve_current_artwork()
                else:
                    self._resolve_lyrics(current)
            if self._resource_kind == "cover":
                self._notify_cover_change()
            self._set_feedback("已更新封面" if self._resource_kind == "cover" else "已更新歌词")
        self.resourcesChanged.emit()

    def _notify_cover_change(self):
        self.libraryChanged.emit()
        self.currentAlbumChanged.emit()
        self.linkedCoverChanged.emit()

    @Property(str, notify=lyricsChanged)
    def lyricsSource(self) -> str:  # noqa: N802
        return self._lyrics.source

    @Property(bool, notify=lyricsChanged)
    def lyricsSynced(self) -> bool:  # noqa: N802
        return self._lyrics.is_synced

    @Slot(int, result=int)
    def currentLyricLineIndex(self, position_ms: int) -> int:  # noqa: N802
        return self._lyrics.current_line_index(max(0, int(position_ms)))

    @Property("QVariantList", notify=currentAlbumChanged)
    def currentAlbumTracks(self) -> list[dict[str, object]]:  # noqa: N802
        track = self._controller.current_track
        if track is None:
            return []
        record = self._service.repository.track_by_id(track.track_id)
        if record is None:
            return []
        album_key = self._record_group_key(record, "album")
        return [self._track_item(item) for item in self._records_for_group("album", album_key)]

    @Property(str, notify=currentAlbumChanged)
    def currentAlbumArtist(self) -> str:  # noqa: N802
        track = self._controller.current_track
        return (track.album_artist or track.artist) if track is not None else ""

    @Property(int, notify=currentAlbumChanged)
    def currentAlbumYear(self) -> int:  # noqa: N802
        track = self._controller.current_track
        return track.year if track is not None else 0

    @Slot(result=bool)
    def playCurrentAlbum(self) -> bool:  # noqa: N802
        track = self._controller.current_track
        if track is None:
            return False
        record = self._service.repository.track_by_id(track.track_id)
        if record is None:
            return False
        return self.playGroup("album", self._record_group_key(record, "album"))

    @Slot(result=int)
    def addCurrentAlbumToQueue(self) -> int:  # noqa: N802
        track = self._controller.current_track
        if track is None:
            return 0
        record = self._service.repository.track_by_id(track.track_id)
        if record is None:
            return 0
        return self.addGroupToQueue("album", self._record_group_key(record, "album"))

    @Property("QVariantList", notify=libraryChanged)
    def folderSources(self) -> list[dict[str, object]]:  # noqa: N802
        return [
            dict(path=path, name=Path(path).name or path, recursive=bool(depth),
                 available=Path(path).is_dir())
            for path, depth in self._service.repository.source_rules().items()
        ]

    @Property(bool, notify=scanStateChanged)
    def isScanning(self) -> bool:  # noqa: N802
        return self._scan_future is not None

    @Property(str, notify=scanStateChanged)
    def scanStatus(self) -> str:  # noqa: N802
        return self._scan_status

    @Property(int, notify=scanStateChanged)
    def scanDiscoveredCount(self) -> int:  # noqa: N802
        return self._scan_discovered_count

    @Property(str, notify=feedbackChanged)
    def feedback(self) -> str:
        return self._feedback

    @Property("QVariantMap", notify=lookupChanged)
    def lookupResults(self):
        return self._lookup_result

    def _invalidate_search_transfer(self):
        self._search_transfer = None
        self._library_revision += 1

    @Slot(str)
    def openLookup(self, text):
        query = text.strip()[:256]
        result = self._lookup_result
        # A partial popup page cannot stand in for a full library search.
        self._search_transfer = None
        if (query and result.get("query") == query and not result.get("page") and not result.get("more")
                and not result.get("loading") and not result.get("error")
                and self._lookup_revision == self._library_revision):
            self._search_transfer = result["rows"]
        self._search_query = query
        self.clearGroupFilter()
        self.searchChanged.emit()
        self.tracksChanged.emit()

    @Slot()
    def cancelLookup(self):
        self._lookup_timer.stop()
        if self._lookup_job is not None:
            self._lookup_job.cancel()
            self._lookup_job = None
        if self._lookup_result:
            self._lookup_result = {}
            self.lookupChanged.emit()

    @Slot(str, int)
    def lookupTracks(self, text, page):
        self.cancelLookup()
        query = text.strip()[:256]
        if self._disposed or not query or page < 0:
            return
        self._lookup_revision = self._library_revision
        self._lookup_result = dict(query=query, page=page, loading=True, rows=[])
        self._lookup_job = self._service.lookup_tracks_async(query, page * LOOKUP_PAGE_SIZE, LOOKUP_PAGE_SIZE + 1)
        self._lookup_timer.start()
        self.lookupChanged.emit()

    def _finish_lookup(self):
        # Only the latest future is observed, including when a running read cannot be cancelled.
        job = self._lookup_job
        if job is None or not job.done():
            return
        self._lookup_timer.stop()
        self._lookup_job = None
        try:
            records = job.result()
            rows = [self._track_item(record) for record in records[:LOOKUP_PAGE_SIZE]]
            self._lookup_result = dict(self._lookup_result, rows=rows, more=len(records) > LOOKUP_PAGE_SIZE, loading=False)
        except (CancelledError, sqlite3.Error, OSError, ValueError):
            self._lookup_result = dict(self._lookup_result, error="暂时无法读取音乐库，请重试", loading=False)
        self.lookupChanged.emit()

    @Property(str, notify=searchChanged)
    def searchQuery(self) -> str:  # noqa: N802
        return self._search_query

    @Property(str, notify=groupFilterChanged)
    def groupFilterName(self) -> str:  # noqa: N802
        return self._group_filter_name

    @Slot(str)
    def setSearchQuery(self, query: str) -> None:  # noqa: N802
        normalized = query.strip()
        if normalized == self._search_query:
            return
        self._search_transfer = None
        self._search_query = normalized
        self.searchChanged.emit()
        self.tracksChanged.emit()

    @Slot(str, str, result=bool)
    def setGroupFilter(self, group_type: str, group_key: str) -> bool:  # noqa: N802
        normalized_type = group_type.strip().lower()
        normalized_key = group_key.strip()
        if normalized_type not in {"", "album", "artist", "folder"}:
            return False
        if bool(normalized_type) != bool(normalized_key):
            return False
        if normalized_type == self._group_type and normalized_key == self._group_key:
            return False
        self._group_type = normalized_type
        self._group_key = normalized_key
        self._group_filter_name = self._resolve_group_filter_name(
            normalized_type, normalized_key
        )
        self.groupFilterChanged.emit()
        self.tracksChanged.emit()
        return True

    @Slot(result=bool)
    def clearGroupFilter(self) -> bool:  # noqa: N802
        return self.setGroupFilter("", "")

    @Slot("QVariantList", result=bool)
    def importFiles(self, urls: list[object]) -> bool:  # noqa: N802
        if self.isScanning:
            self._set_feedback("扫描正在进行，请稍后再试")
            return False
        paths = tuple(path for url in urls if (path := self._local_path(url)) is not None)
        if not paths:
            self._set_feedback("请选择本地音频文件")
            return False
        status = f"正在导入 {len(paths)} 个文件"
        self._start_scan(self._service.import_files_async(paths), status)
        self._set_feedback(status)
        return True

    @Slot(QUrl, result=str)
    def folderLabel(self, url):
        return str(Path(url.toLocalFile())) if url.isLocalFile() else ""

    @Slot("QVariant", result=bool)
    @Slot("QVariant", bool, result=bool)
    def addFolder(self, raw_folder: object, recursive=False) -> bool:  # noqa: N802
        if self.isScanning:
            self._set_feedback("扫描正在进行，请稍后再试")
            return False
        path = self._local_path(raw_folder)
        if path is None or not path.is_dir():
            self._set_feedback("请选择有效的音乐文件夹")
            return False
        if path.resolve() in map(Path, self._service.repository.folder_sources()):
            self._set_feedback("此来源已登记，请在设置的音乐库中调整扫描范围")
            return False
        status = f"正在扫描：{path}"
        self._start_scan(self._service.scan_source_async(path, recursive), status)
        self._set_feedback(status)
        return True

    @Slot(result=bool)
    def rescan(self) -> bool:
        if self.isScanning:
            return False
        if self.libraryMode != "safe" and not self._service.repository.folder_sources():
            self._set_feedback("请先添加音乐文件夹")
            return False
        status = "正在扫描音乐库"
        self._start_scan(self._service.scan_all_async(), status)
        self._set_feedback(status)
        return True

    def _watch_sources(self):
        repo = self._service.repository
        roots = set(repo.folder_sources())
        desired = roots | repo.watched_paths() if roots else set()
        # SQLite WAL and cache writes must never schedule another scan.
        desired.discard(str(repo.database_path.parent))
        current = set(self._watcher.directories())
        if current - desired:
            self._watcher.removePaths(list(current - desired))
        if desired - current:
            self._watcher.addPaths(list(desired - current))

    def _watch_scan(self):
        if self._disposed:
            return
        if self.isScanning:
            self._debounce.start()
        elif self.libraryMode:
            self.rescan()

    @Property(str, notify=libraryChanged)
    def libraryMode(self):
        return self._service.repository.mode

    @Slot(str)
    def chooseLibraryMode(self, value):
        if self.isScanning:
            return
        self._service.repository.choose_mode(value)
        self.inventoryCommitted.emit()
        self.libraryChanged.emit()
        if value == "safe":
            self.rescan()

    def _reset_safety_status(self):
        # QML can re-read properties before Python listeners on libraryChanged run.
        self._safety_status = None
        self.safetyStatusChanged.emit()

    @Property(str, notify=safetyStatusChanged)
    def safetyStatus(self):  # noqa: N802
        if self._safety_status is None:
            self._safety_status = (safety.review(self._service.repository)["status"]
                                   if self.libraryMode == "safe" else "inactive")
        return self._safety_status

    @Property("QVariantList", notify=libraryChanged)
    def blockedSongs(self):  # noqa: N802
        return self._service.repository.blocked_songs()

    @Slot(str)
    def unblockSong(self, path):  # noqa: N802
        if not self.isScanning and self._service.repository.unblock_song(path):
            self.libraryChanged.emit()
            self._set_feedback("已解除黑名单，重新扫描或添加文件后可入库")

    @Property(bool, notify=scanStateChanged)
    def removingSongs(self):  # noqa: N802
        return self._removing

    @Slot(str, "QVariantList", result="QVariantMap")
    def prepareSongRemoval(self, action, keys):  # noqa: N802
        self._removal_plan = None
        if self.isScanning or action not in ("delete", "block"):
            return {}
        try:
            targets = track_actions.prepare(self._service.repository, keys)
        except (ValueError, sqlite3.Error) as exc:
            self._set_feedback(str(exc))
            return {}
        token = uuid4().hex
        self._removal_plan = (token, action, targets)
        return dict(token=token, entries=[dict(title=t.title, path=t.path, unavailable=t.unavailable)
                                         for t in targets])

    @Slot(str, bool)
    def finishSongRemoval(self, token, confirmed):  # noqa: N802
        plan = self._removal_plan
        if not plan or token != plan[0]:
            return
        self._removal_plan = None
        if not confirmed:
            return
        if self.isScanning:
            self._set_feedback("扫描期间无法修改歌曲，请稍后重试")
            return
        _, action, targets = plan
        self._removing = True
        self._start_scan(self._service.remove_songs_async(targets, action), "正在处理歌曲…")

    @Slot(result="QVariantMap")
    def safetyReview(self):
        return safety.review(self._service.repository, presentation=True)

    @Slot(str, str, str)
    @Slot(str, str, str, str, result=bool)
    def safetyAction(self, action, key, other, preferred=None):
        if self.isScanning or self.libraryMode != "safe":
            return False
        try:
            if action == "locate":
                path = QUrl(other).toLocalFile()
                self._start_scan(self._service.relocate_async(key, path))
            else:
                safety.manage(self._service.repository, action, key, other, preferred=preferred)
                if action in ("merge", "split", "remove"):
                    self.inventoryCommitted.emit()
                    self._notify_cover_change()
                else:
                    self.libraryChanged.emit()
        except (ValueError, sqlite3.Error) as exc:
            self._set_feedback(str(exc))
            return False
        return True

    @Slot(result=bool)
    def cancelScan(self) -> bool:  # noqa: N802
        if self._removing or not self.isScanning:
            return False
        self._debounce.stop()
        self._service.cancel_scan()
        self._scan_status = "正在取消扫描…"
        self.scanStateChanged.emit()
        return True

    @Slot(str)
    def scanSource(self, path):
        if not self.isScanning and path in self._service.repository.source_rules():
            self._start_scan(self._service.scan_source_async(path), "正在扫描来源")

    @Slot(str, bool, result=str)
    def sourceImpact(self, path, remove):
        repo = self._service.repository
        with repo._connect() as db:
            keep, drop = sources.plan(db, repo._INDIVIDUAL, path, None if remove else False)
        self._source_plan = (path, remove, (keep, drop))
        return (("移除此来源？" if remove else "停止扫描子文件夹？")
                + f"\n其他来源保留 {len(keep)} 首，{len(drop)} 首将离开音乐库。"
                + "离库歌曲的歌单关联、收藏、历史和单曲设置也会移除。磁盘文件不变。\n" + path)

    @Slot(str, result=bool)
    def removeFolder(self, folder: str) -> bool:  # noqa: N802
        return self._change_scope(folder, None)

    @Slot(str, bool)
    def setSourceRecursive(self, path, recursive):
        if self._change_scope(path, recursive) and recursive:
            self.scanSource(path)

    def _change_scope(self, path, recursive):
        if self.isScanning:
            self._set_feedback("扫描期间不能修改来源")
            return False
        plan, self._source_plan = self._source_plan, None
        expected = plan[2] if plan and plan[:2] == (path, recursive is None) else None
        try:
            kept, dropped = sources.change(self._service.repository, path, recursive, expected)
        except (ValueError, sqlite3.Error) as error:
            self._set_feedback(str(error))
            return False
        self._watch_sources()
        self._invalidate_copies()
        self._set_feedback("已包含子文件夹" if recursive else
                           f"其他来源保留 {kept} 首，离库 {dropped} 首，磁盘文件不变")
        if dropped:
            self.inventoryCommitted.emit()
        self.libraryChanged.emit()
        self.recentChanged.emit()
        return True

    @Slot(str, result=bool)
    def addTrackToQueue(self, track_id: str) -> bool:  # noqa: N802
        record = self._service.repository.track_by_id(track_id)
        if record is None:
            self._set_feedback("音乐库中找不到该歌曲")
            return False
        added = self._controller.add_tracks([record.track])
        self._set_feedback(
            f"已加入队列：《{record.track.title}》"
            if added
            else "歌曲已在播放队列中"
        )
        return bool(added)

    @Slot(str, result=str)
    def trackPath(self, track_id: str) -> str:  # noqa: N802
        record = self._service.repository.track_by_id(track_id)
        return record.track.file_path if record is not None else ""

    @Slot(str, result=bool)
    def playNext(self, track_id: str) -> bool:  # noqa: N802
        record = self._service.repository.track_by_id(track_id)
        if record is None:
            self._set_feedback("音乐库中找不到该歌曲")
            return False
        inserted = self._controller.play_next(record.track)
        self._set_feedback(
            f"已设为下一首：《{record.track.title}》" if inserted else "歌曲已在播放队列中"
        )
        return inserted

    @Slot(str, result=bool)
    def playTrack(self, track_id: str) -> bool:  # noqa: N802
        record = self._service.repository.track_by_id(track_id)
        if record is None:
            self._set_feedback("音乐库中找不到该歌曲")
            return False
        return self._play_records(self._context_records(), track_id)

    @Slot("QVariantList", str, result=bool)
    def playVisibleCollectionFrom(  # noqa: N802
        self,
        track_ids: list[object],
        clicked_track_id: str,
    ) -> bool:
        """Apply the persisted double-click policy to an explicit visible snapshot."""

        clicked_id = clicked_track_id.strip()
        clicked_record = self._service.repository.track_by_id(clicked_id)
        if clicked_record is None:
            self._set_feedback("音乐库中找不到该歌曲")
            return False

        if (
            self._double_click_policy_provider()
            is DoubleClickPolicy.ADD_TO_QUEUE_AND_PLAY
        ):
            if self.libraryMode == "safe":
                try:
                    safety.resolve(self._service.repository, clicked_record.track)
                except PlaybackError as error:
                    self._set_feedback(str(error))
                    return False
            self._controller.add_tracks((clicked_record.track,))
            index = next(
                index
                for index, track in enumerate(self._controller.queue_snapshot.tracks)
                if track.track_id == clicked_id
            )
            self._controller.play_queue_index(index)
            return True

        records: list[LibraryTrack] = []
        seen: set[str] = set()
        by_id = self._service.repository.tracks_by_ids([str(k).strip() for k in track_ids])
        for raw_track_id in track_ids:
            track_id = str(raw_track_id).strip()
            if not track_id or track_id in seen:
                continue
            seen.add(track_id)
            record = by_id.get(track_id)
            if record is None:
                LOGGER.warning(
                    "Visible playback snapshot omitted unavailable track %s",
                    track_id,
                )
                continue
            records.append(record)

        if clicked_id not in {record.track.track_id for record in records}:
            LOGGER.warning(
                "Visible playback snapshot did not contain clicked track %s; including it",
                clicked_id,
            )
            records.append(clicked_record)

        return self._play_records(tuple(records), clicked_id)

    @Slot(str, str, result=bool)
    def playGroup(self, group_type: str, group_key: str) -> bool:  # noqa: N802
        records = self._records_for_group(group_type, group_key)
        if not records:
            self._set_feedback("该分组中没有可播放的歌曲")
            return False
        return self._play_records(records, records[0].track.track_id)

    @Slot(str, str, result=int)
    def addGroupToQueue(self, group_type: str, group_key: str) -> int:  # noqa: N802
        records = self._records_for_group(group_type, group_key)
        added = self._controller.add_tracks(record.track for record in records)
        if added:
            self._set_feedback(f"已将 {len(added)} 首歌曲加入队列")
        return len(added)

    def _clear_current_favorite(self) -> None:
        self._favorite_cache = None

    def _current_favorite(self) -> bool | None:
        # The player bar, mini player and taskbar all read these bindings on
        # track changes. Share one lookup. None means absent from the library.
        current = self._controller.current_track
        if current is None:
            return None
        if self._favorite_cache is None or self._favorite_cache[0] != current.track_id:
            record = self._service.repository.track_by_id(current.track_id)
            self._favorite_cache = (current.track_id, record.is_favorite if record else None)
        return self._favorite_cache[1]

    @Property(bool, notify=currentFavoriteChanged)
    def currentTrackCanFavorite(self) -> bool:  # noqa: N802
        return self._current_favorite() is not None

    @Property(bool, notify=currentFavoriteChanged)
    def currentTrackFavorite(self) -> bool:  # noqa: N802
        return bool(self._current_favorite())

    @Slot(str, result=bool)
    def toggleFavorite(self, track_id: str) -> bool:  # noqa: N802
        record = self._service.repository.track_by_id(track_id)
        if record is None:
            return False
        self.favoriteAboutToChange.emit(track_id)
        if not self._service.repository.set_favorite(track_id, not record.is_favorite):
            return False
        # A favorite is a membership change, not a library rescan. Keep all
        # other QVariantList models stable so their viewport does not reset.
        self.favoritesChanged.emit()
        self.currentFavoriteChanged.emit()
        return True

    @property
    def folder_job_active(self):
        return self._folder_job is not None and not self._folder_job.done()

    @Slot()
    def prepareFolderPlaylists(self):
        self.cancelFolderPlaylists()
        self._folder_cancel = Event()
        self._folder_job = self._service.folder_playlist_catalog_async(self._folder_cancel)
        self._folder_poll.start()

    @Slot()
    def cancelFolderPlaylists(self):
        self._folder_poll.stop()
        self._folder_cancel.set()
        if self._folder_job is not None:
            self._folder_job.cancel()
            self._folder_job = None
        self._folder_catalog = None

    @Slot("QVariantList", str, bool, result="QVariantList")
    def previewFolderPlaylists(self, requests, policy, recursive):
        if self._folder_catalog is None:
            return []
        try:
            return folder_playlists.plan(self._folder_catalog, requests, policy, recursive)
        except (ValueError, KeyError, TypeError):
            return []

    @Slot("QVariantList", bool, str, result=bool)
    def createFolderPlaylists(self, requests, recursive, policy):
        if self._folder_job is not None or self._folder_catalog is None:
            return False
        self._folder_job = self._service.create_folder_playlists_async(
            self._folder_catalog, requests, recursive, policy, self._folder_cancel)
        self._folder_poll.start()
        return True

    def _poll_folder_playlists(self):
        job = self._folder_job
        if job is None or not job.done():
            return
        self._folder_poll.stop()
        self._folder_job = None
        writing = self._folder_catalog is not None
        try:
            result = job.result()
        except CancelledError:
            return
        except Exception as exc:
            LOGGER.warning("Folder playlist operation failed", exc_info=True)
            error = str(exc) if isinstance(exc, ValueError) else "请检查曲库权限、磁盘空间或数据库占用后重试"
            message = "本批未写入任何歌单。" if writing else "无法读取文件夹。"
            self.folderPlaylistError.emit(message + error)
            return
        if not writing:
            self._folder_catalog = result
            self.folderPlaylistReady.emit(result.preview())
            return
        self._folder_catalog = None
        if result["added"]:
            self.playlistsChanged.emit()
        self.folderPlaylistFinished.emit(result)
        self._set_feedback(result["summary"])

    @Slot(str, result=int)
    def createPlaylist(self, name: str) -> int:  # noqa: N802
        try:
            playlist_id = self._service.repository.create_playlist(name)
        except (ValueError, sqlite3.IntegrityError):
            self._set_feedback("播放列表名称无效或已存在")
            return -1
        self._set_feedback(f"已创建播放列表：《{name.strip()}》")
        self.playlistsChanged.emit()
        return playlist_id

    @Slot(int, result=bool)
    def selectPlaylist(self, playlist_id: int) -> bool:  # noqa: N802
        known = any(
            playlist.playlist_id == playlist_id
            for playlist in self._service.playlists()
        )
        if not known:
            return False
        if playlist_id == self._active_playlist_id:
            return False
        self._active_playlist_id = playlist_id
        self.playlistsChanged.emit()
        return True

    @Slot(result=bool)
    def clearPlaylistSelection(self) -> bool:  # noqa: N802
        if self._active_playlist_id < 0:
            return False
        self._active_playlist_id = -1
        self.playlistsChanged.emit()
        return True

    @Slot(int, str, result=bool)
    def addTrackToPlaylist(self, playlist_id: int, track_id: str) -> bool:  # noqa: N802
        try:
            added = self._service.repository.add_to_playlist(playlist_id, track_id)
        except sqlite3.IntegrityError:
            self._set_feedback("无法加入播放列表")
            return False
        if added:
            self._set_feedback("已加入播放列表")
            self.playlistsChanged.emit()
        else:
            self._set_feedback("歌曲已在播放列表中")
        return added

    @Slot(int, str, result=bool)
    def renamePlaylist(self, playlist_id: int, name: str) -> bool:  # noqa: N802
        try:
            changed = self._service.repository.rename_playlist(playlist_id, name)
        except (ValueError, sqlite3.IntegrityError):
            self._set_feedback("播放列表名称无效或已存在")
            return False
        if changed:
            self._set_feedback(f"已重命名播放列表：《{name.strip()}》")
            self.playlistsChanged.emit()
        return changed

    @Slot(int, result=bool)
    def deletePlaylist(self, playlist_id: int) -> bool:  # noqa: N802
        if not self._service.repository.delete_playlist(playlist_id):
            return False
        self._order_drafts.pop(playlist_id, None)
        self._order_conflicts.discard(playlist_id)
        if self._active_playlist_id == playlist_id:
            self._active_playlist_id = -1
        self._set_feedback("已删除播放列表")
        self.playlistsChanged.emit()
        return True

    @Slot(int, str, result=bool)
    def removeTrackFromPlaylist(self, playlist_id: int, track_id: str) -> bool:  # noqa: N802
        changed = self._service.repository.remove_from_playlist(playlist_id, track_id)
        if changed:
            self._set_feedback("已从播放列表移除歌曲")
            self.playlistsChanged.emit()
        return changed

    @Slot(int, int, int, result=bool)
    def movePlaylistTrack(self, playlist_id: int, source_index: int, target_index: int) -> bool:  # noqa: N802
        if self.playlistOrderConflict or playlist_id != self._active_playlist_id or source_index == target_index:
            return False
        ids = [item.track.track_id for item in self._playlist_records(playlist_id)]
        if not (0 <= source_index < len(ids) and 0 <= target_index < len(ids)):
            return False
        saved = self._order_drafts[playlist_id][0] if self.playlistOrderDirty else tuple(ids)
        ids.insert(target_index, ids.pop(source_index))
        if tuple(ids) == saved:
            self._order_drafts.pop(playlist_id, None)
        else:
            self._order_drafts[playlist_id] = saved, tuple(ids)
        self.playlistOrderChanged.emit()
        return True

    @Slot(result=bool)
    def discardPlaylistOrder(self) -> bool:  # noqa: N802
        if not self._order_drafts.pop(self._active_playlist_id, None):
            return False
        self._order_conflicts.discard(self._active_playlist_id)
        self._refresh_playlist_order()
        return True

    @Slot()
    def discardAllPlaylistOrders(self) -> None:  # noqa: N802
        self._order_drafts.clear()
        self._order_conflicts.clear()
        self._refresh_playlist_order()

    def _save_orders(self, keys: tuple[int, ...]) -> str:
        failed = []
        changed = False
        for key in keys:
            try:
                if key in self._order_conflicts or not self._service.repository.save_playlist_order(
                    key, *self._order_drafts[key]
                ):
                    failed.append((key, "内容已变化"))
                    changed = True
                    continue
            except (sqlite3.Error, ValueError):
                LOGGER.warning("Could not save playlist order %s", key, exc_info=True)
                failed.append((key, "写入失败"))
                continue
            del self._order_drafts[key]
            changed = True
        if changed:
            self.playlistsChanged.emit()
        if not failed:
            return ""
        try:
            names = {p.playlist_id: p.name for p in self._service.playlists()}
        except sqlite3.Error:
            names = {}
        details = "、".join(f"《{names.get(k, k)}》{reason}" for k, reason in failed[:3])
        return f"已保存 {len(keys)-len(failed)} 个，{len(failed)} 个未保存。{details}。请核对歌单后重试或还原。"

    @Slot(result=str)
    def saveAllPlaylistOrders(self) -> str:  # noqa: N802
        return self._save_orders(tuple(self._order_drafts))

    @Slot(result=bool)
    def savePlaylistOrder(self) -> bool:  # noqa: N802
        if not self.playlistOrderDirty:
            return False
        error = self._save_orders((self._active_playlist_id,))
        self._set_feedback(error or "已保存歌单顺序")
        return not error

    @Slot(int, result=bool)
    def playPlaylist(self, playlist_id: int) -> bool:  # noqa: N802
        records = self._playlist_records(playlist_id)
        return self._play_records(records, records[0].track.track_id) if records else False

    @Slot(int, result=int)
    def addPlaylistToQueue(self, playlist_id: int) -> int:  # noqa: N802
        records = self._playlist_records(playlist_id)
        return len(self._controller.add_tracks(record.track for record in records))

    @Slot(result=bool)
    def playFavorites(self) -> bool:  # noqa: N802
        records = self._service.favorites()
        return self._play_records(records, records[0].track.track_id) if records else False

    @Slot(result=int)
    def addFavoritesToQueue(self) -> int:  # noqa: N802
        return len(self._controller.add_tracks(record.track for record in self._service.favorites()))

    @Slot()
    def clearFeedback(self) -> None:  # noqa: N802
        self._set_feedback("")

    def handle_external_metadata_changed(self, raw_path: str) -> bool:
        """Accept a peer notification without changing playback ownership."""

        path = Path(raw_path).expanduser().resolve(strict=False)
        current = self._controller.current_track
        current_matches = (
            current is not None
            and current.file_path
            and Path(current.file_path).expanduser().resolve(strict=False) == path
        )
        library_matches = self._service.repository.track_at_path(path) is not None
        if current_matches:
            self._resolve_current_artwork()
            if not library_matches:
                self._request_direct_metadata_read(path)
        if library_matches:
            self._pending_metadata_paths.add(path)
            if self.isScanning:
                self._metadata_rescan_requested = True
            else:
                self.rescan()
        return bool(current_matches or library_matches)

    def dispose(self) -> None:
        if self._disposed:
            return
        self._disposed = True
        self.cancelLookup()
        self.cancelFolderPlaylists()
        # Release native directory notifications before any temporary sources disappear.
        watched = self._watcher.directories()
        if watched:
            self._watcher.removePaths(watched)
        self._debounce.stop()
        self._copy_cancel.set()
        self._copy_timer.stop()
        self._poll_timer.stop()
        self._resource_timer.stop()
        self._artwork_poll_timer.stop()
        self._direct_metadata_poll_timer.stop()
        self._lyrics_poll_timer.stop()
        for future in self._direct_metadata_futures.values():
            future.cancel()
        self._direct_metadata_futures.clear()
        self._artwork_request_id += 1
        self._service.clear_current_artwork(self._artwork_request_id)
        self._controller.remove_listener(self._on_playback_event)
        self._controller.remove_queue_listener(self._service.retain_queue_artwork)
        self._service.close()

    def _start_scan(self, future: Future[object], status: str = "正在扫描音乐库") -> None:
        if self._copies or self._copy_future:
            self._invalidate_copies()
            self.libraryChanged.emit()
        self._scan_future = future
        self._scan_status_base = status
        self._scan_status = status
        self._scan_discovered_count = 0
        self.scanStateChanged.emit()
        self._poll_timer.start()

    def _poll_scan(self) -> None:
        future = self._scan_future
        if future is None:
            return
        if not future.done():
            if self._removing:
                return
            discovered = self._service.scan_discovered_count
            if discovered != self._scan_discovered_count:
                self._scan_discovered_count = discovered
                self._scan_status = f"{self._scan_status_base} · 已发现 {discovered} 首"
                self.scanStateChanged.emit()
            return
        self._poll_timer.stop()
        self._scan_future = None
        self._removing = False
        self._scan_status = ""
        try:
            result = future.result()
        except CancelledError:
            self._set_feedback("音乐库扫描已取消")
        except ValueError as error:
            self._set_feedback(str(error))
        except Exception:
            LOGGER.warning("Library scan failed", exc_info=True)
            self._set_feedback("音乐库扫描失败，请检查文件夹访问权限")
        else:
            self._watch_sources()
            if isinstance(result, str):
                self._set_feedback(result)
                self.songRemovalFinished.emit(result)
                self.recentChanged.emit()
                self.currentAlbumChanged.emit()
            else:
                results = result if isinstance(result, tuple) else (result,)
                scans = [item for item in results if isinstance(item, ScanResult)]
                failures = [item for item in results if isinstance(item, ScanFailure)]
                indexed = sum(item.indexed for item in scans)
                skipped = sum(item.skipped for item in scans)
                removed = sum(item.removed for item in scans)
                feedback = (
                    f"扫描完成：索引 {indexed} 首，跳过 {skipped} 项，移除 {removed} 条失效记录"
                )
                if isinstance(result, ScanResult) and not result.source_folder:
                    feedback = f"已加入音乐库 {indexed} 首，跳过重复或无效文件 {skipped} 项"
                if failures:
                    names = "、".join(
                        Path(item.source_folder).name or item.source_folder
                        for item in failures
                    )
                    feedback += f"；{len(failures)} 个来源扫描失败：{names}"
                self._set_feedback(feedback)
            if isinstance(result, str) or scans:
                self.inventoryCommitted.emit()
            self.libraryChanged.emit()
            self._resolve_current_artwork()
        self.scanStateChanged.emit()
        if (
            self._metadata_rescan_requested
            and self._service.repository.folder_sources()
            and not self._disposed
        ):
            self._metadata_rescan_requested = False
            self._start_scan(self._service.scan_all_async())
            self._set_feedback("检测到扫描期间的元数据更新，正在合并刷新")
            return
        self._apply_pending_metadata_refresh()

    def _on_playback_event(self, event: PlaybackEvent) -> None:
        if isinstance(event, PlaybackTrackLoaded):
            self._resolve_current_artwork(new_source=True)
            self._resource_owner = resources.get(self._service.repository, event.track.track_id)["owner"]
            self._resolve_lyrics(event.track)
            self.resourcesChanged.emit()
            self.currentAlbumChanged.emit()
        elif (
            isinstance(event, PlaybackStateChanged)
            and event.current_state is PlaybackState.PLAYING
        ):
            # History changes only the Recent page. Re-emitting the entire
            # Library model here would reset an unrelated Songs viewport.
            self.recentChanged.emit()

    def _request_direct_metadata_read(self, path: Path) -> None:
        if path in self._direct_metadata_futures:
            return
        try:
            self._direct_metadata_futures[path] = self._service.read_metadata_async(path)
        except Exception:
            LOGGER.warning("Could not schedule direct-import metadata refresh", exc_info=True)
            return
        self._direct_metadata_poll_timer.start()

    def _poll_direct_metadata(self) -> None:
        completed = [
            (path, future)
            for path, future in self._direct_metadata_futures.items()
            if future.done()
        ]
        for path, future in completed:
            self._direct_metadata_futures.pop(path, None)
            try:
                track, _artwork_path = future.result()
            except Exception:
                LOGGER.warning(
                    "Could not refresh direct-import metadata for %s", path, exc_info=True
                )
                continue
            self._controller.refresh_track_metadata(track)
            current = self._controller.current_track
            if current is not None and current.track_id == track.track_id:
                self._resolve_current_artwork()
        if not self._direct_metadata_futures:
            self._direct_metadata_poll_timer.stop()

    def _resolve_current_artwork(self, *, new_source=False) -> None:
        current = self._controller.current_track
        if current is not None and not current.file_path and not new_source:
            # A local library refresh does not supersede the current online owner.
            return
        # The main artwork may remain visible while loading. Never label it as
        # spatial samples for the next track.
        if self._artwork_corners:
            self._artwork_corners = ()
            self.artworkCornersChanged.emit()
        self._cover_owner = ""
        self.stageMediaChanged.emit()
        self._artwork_request_id += 1
        request_id = self._artwork_request_id
        if current is None or not current.file_path:
            self._artwork_future = None
            self._artwork_track_id = ""
            self._artwork_poll_timer.stop()
            self._service.clear_current_artwork(request_id)
            self._set_current_artwork(ArtworkPresentation(), pending=current is not None)
            return
        self._preview_before = resources.get(self._service.repository, current.track_id)["preview"]
        self._artwork_track_id = current.track_id
        self._artwork_future = self._service.resolve_current_artwork_async(
            current,
            resolve_artwork_presentation,
            request_id,
        )
        self._artwork_poll_timer.start()

    def _poll_current_artwork(self) -> None:
        future = self._artwork_future
        if future is None or not future.done():
            return
        self._artwork_poll_timer.stop()
        self._artwork_future = None
        expected_track_id = self._artwork_track_id
        current = self._controller.current_track
        if current is None or current.track_id != expected_track_id:
            return
        try:
            artwork = future.result()
        except Exception:
            LOGGER.warning("Could not resolve current artwork", exc_info=True)
            artwork = ArtworkPresentation()
        self._set_current_artwork(artwork)
        self._cover_owner = expected_track_id
        if self._preview_before != resources.get(self._service.repository, current.track_id)["preview"]:
            self._notify_cover_change()
        self.resourcesChanged.emit()
        self.stageMediaChanged.emit()

    def _set_current_artwork(self, artwork: ArtworkPresentation, *, pending: bool = False) -> None:
        # Clear image ownership immediately. Hold only the glass brightness while
        # resolving a new cover, including an online placeholder followed by a miss.
        if not pending:
            luminance = artwork.luminance
            if luminance != self._artwork_luminance:
                self._artwork_luminance = luminance
                self.artworkLuminanceChanged.emit()
        if artwork.corners != self._artwork_corners:
            self._artwork_corners = artwork.corners
            self.artworkCornersChanged.emit()
        if artwork == self._current_artwork:
            return
        self._current_artwork = artwork
        self.currentArtworkChanged.emit()

    def _resolve_lyrics(self, track: Track) -> None:
        # Never expose the preceding track's document while the new read is pending.
        self._session_status = ""
        self._lyric_owner = ""
        self._lyrics = LyricsDocument()
        self.lyricsChanged.emit()
        self.stageMediaChanged.emit()
        self._lyrics_track_id = track.track_id
        if not track.file_path:
            self._lyrics_future = None
            self._lyrics_poll_timer.stop()
            return
        self._lyrics_future = self._service.read_lyrics_async(track)
        self._lyrics_poll_timer.start()

    def _poll_lyrics(self) -> None:
        future = self._lyrics_future
        if future is None or not future.done():
            return
        self._lyrics_poll_timer.stop()
        self._lyrics_future = None
        current = self._controller.current_track
        if current is None or current.track_id != self._lyrics_track_id:
            return
        try:
            resolved = future.result()
        except Exception:
            LOGGER.warning("Could not resolve local lyrics", exc_info=True)
            resolved = LyricsDocument()
        self._lyrics = resolved
        self._lyric_owner = current.track_id
        self.resourcesChanged.emit()
        # Even identical/empty lyrics belong to a new owner and need notification.
        self.lyricsChanged.emit()
        self.stageMediaChanged.emit()

    def _context_records(self) -> tuple[LibraryTrack, ...]:
        if self._active_playlist_id >= 0:
            return self._playlist_records(self._active_playlist_id)
        if self._group_type == "album" and self._group_key:
            return self._records_for_group(
                "album", self._group_key, search_query=self._search_query
            )
        if self._group_type and self._group_key:
            return self._records_for_group(
                self._group_type, self._group_key, search_query=self._search_query
            )
        return self._service.tracks(self._search_query)

    def _folder_members(self, records, root):
        rules = self._service.repository.source_rules()
        return tuple(r for r in records if root in rules and sources.covers(
            root, rules[root], r.track.file_path))

    def _records_for_group(
        self, group_type: str, group_key: str, *, search_query: str = ""
    ) -> tuple[LibraryTrack, ...]:
        normalized_type = group_type.strip().lower()
        normalized_key = group_key.strip()
        if normalized_type not in {"album", "artist", "folder"} or not normalized_key:
            return ()
        if normalized_type == "folder":
            return self._folder_members(self._service.tracks(search_query), normalized_key)
        if normalized_type != "album":
            return tuple(record for record in self._service.tracks(search_query)
                         if self._record_group_key(record, normalized_type) == normalized_key)
        album = "" if normalized_key == _UNKNOWN_GROUP_KEY else normalized_key
        records = list(self._service.repository.tracks(search_query, album=album))
        if records:
            records.sort(key=lambda item: (
                item.track.disc_number or 1_000_000,
                item.track.track_number or 1_000_000,
                item.track.title.casefold(), item.track.track_id,
            ))
        return tuple(records)

    def _play_records(self, records: tuple[LibraryTrack, ...], track_id: str) -> bool:
        if not any(record.track.track_id == track_id for record in records):
            self._set_feedback("播放集合中找不到该歌曲")
            return False
        return self._controller.play_from_collection((record.track for record in records), track_id)

    def _apply_pending_metadata_refresh(self) -> None:
        if not self._pending_metadata_paths:
            return
        pending = set(self._pending_metadata_paths)
        self._pending_metadata_paths.clear()
        refreshed = 0
        for path in pending:
            record = self._service.repository.track_at_path(path)
            if not record or record.availability not in ("", "ready"):
                continue
            active = self._controller.current_track
            queued = self._controller.queue_snapshot.tracks
            if any(t and t.track_id == record.track.track_id and t.file_path != str(path) for t in (*queued, active)):
                continue
            if self._controller.refresh_track_metadata(record.track):
                refreshed += 1
        if refreshed:
            self.libraryChanged.emit()

    def _set_feedback(self, feedback: str) -> None:
        if feedback == self._feedback:
            if feedback:
                self.feedbackChanged.emit()
            return
        self._feedback = feedback
        self.feedbackChanged.emit()

    def _invalidate_album_items_cache(self) -> None:
        self._album_items_cache_key = None
        self._album_items_cache = []

    @staticmethod
    def _local_path(value: object) -> Path | None:
        if isinstance(value, QUrl):
            raw = value.toLocalFile()
        else:
            raw = str(value) if value is not None else ""
        return Path(raw).expanduser().resolve(strict=False) if raw else None

    @staticmethod
    def _track_item(record: LibraryTrack) -> dict[str, object]:
        track = record.track
        return {
            "availability": safety.LABELS.get(record.availability, "") if record.availability != "ready" else "",
            "trackId": track.track_id,
            "title": "未知标题" if track.title == "Unknown Title" else track.title,
            "artist": (
                "未知艺术家"
                if not track.artist or track.artist == "Unknown Artist"
                else track.artist
            ),
            "album": track.album or "未知专辑",
            "albumArtist": track.album_artist,
            "trackNumber": track.track_number,
            "discNumber": track.disc_number,
            "year": track.year,
            "durationMs": track.duration_ms,
            "filePath": track.file_path,
            "artworkUrl": (
                QUrl.fromLocalFile(record.artwork_path).toString()
                if record.artwork_path
                else ""
            ),
            "favorite": record.is_favorite,
            "lastPlayedAt": record.last_played_at,
        }

    @staticmethod
    def _group_item(group: LibraryGroup) -> dict[str, object]:
        return {
            "key": _UNKNOWN_GROUP_KEY if group.key == "" else group.key,
            "name": group.name,
            "trackCount": group.track_count,
        }

    @staticmethod
    def _playlist_item(playlist: PlaylistSummary) -> dict[str, object]:
        return {
            "playlistId": playlist.playlist_id,
            "name": playlist.name,
            "trackCount": playlist.track_count,
        }

    @staticmethod
    def _record_group_key(record: LibraryTrack, group_type: str) -> str:
        if group_type == "album":
            return record.track.album or _UNKNOWN_GROUP_KEY
        if group_type == "artist":
            return record.track.artist or _UNKNOWN_GROUP_KEY
        if group_type == "folder":
            return record.source_folder
        return ""

    def _resolve_group_filter_name(self, group_type: str, group_key: str) -> str:
        if not group_type:
            return ""
        groups = {
            "album": self._service.albums,
            "artist": self._service.artists,
            "folder": self._service.folders,
        }[group_type]()
        raw_key = "" if group_key == _UNKNOWN_GROUP_KEY else group_key
        match = next((group for group in groups if group.key == raw_key), None)
        return match.name if match is not None else group_key
