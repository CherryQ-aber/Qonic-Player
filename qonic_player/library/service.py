from __future__ import annotations

import logging
import os
import threading
from collections import OrderedDict
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from collections.abc import Callable
from pathlib import Path
from typing import TypeVar

from qonic_player.domain.media.track import Track
from qonic_player.library.metadata import ArtworkCache, MetadataReader
from qonic_player.library.artwork import ArtworkResolver
from qonic_player.library.lyrics import LyricsDocument, LyricsReader
from qonic_player.library.models import (
    LibraryGroup,
    LibraryTrack,
    PlaylistSummary,
    ScanFailure,
    ScanResult,
)
from qonic_player.library import safety, track_actions, resources, sources as folder_rules
from qonic_player.library.repository import LibraryRepository
from qonic_player.library.scanner import LibraryScanner

_ArtworkResult = TypeVar("_ArtworkResult")
_LOGGER = logging.getLogger("qonic_player.library.service")
_ADHOC_ARTWORK_LIMIT = 128


class LibraryService:
    """Application service combining persistence with one background scanner."""

    def __init__(
        self,
        database_path: str | Path,
        artwork_cache_path: str | Path,
    ) -> None:
        self.repository = LibraryRepository(database_path)
        self._artwork_cache = ArtworkCache(artwork_cache_path)
        self._metadata_reader = MetadataReader(self._artwork_cache)
        self._artwork_resolver = ArtworkResolver()
        self._lyrics_reader = LyricsReader()
        self._scanner = LibraryScanner(
            self.repository,
            self._metadata_reader,
        )
        self._scan_executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="qonic-library-scan",
        )
        self._artwork_executor = ThreadPoolExecutor(
            max_workers=1,
            thread_name_prefix="qonic-artwork-presentation",
        )
        self._cancel_event = threading.Event()
        self._scan_progress_lock = threading.Lock()
        self._scan_discovered_count = 0
        self._scan_current_path = ""
        self._artwork_lock = threading.Lock()
        self._artwork_request_id = 0
        self._runtime_artwork_path = ""
        self._adhoc_artwork_cache: OrderedDict[str, tuple[int, int, str]] = OrderedDict()
        self._queue_tracks = ()
        self._queue_artwork: dict[str, str] = {}
        self._artwork_future: Future[object] | None = None
        # Both association and presentation run on the single artwork worker.
        self._lyric_digests: OrderedDict[tuple, str] = OrderedDict()
        self._lyrics_future: Future[LyricsDocument] | None = None
        self._lyrics_cancel = threading.Event()
        self._resource_cancel = threading.Event()
        self._closed = False
        # Serialize the v5 identity backfill with subsequent user scans.
        self._identity_index = self._scan_executor.submit(
            folder_rules.prime_local_files, self.repository, self._cancel_event
        ) if self.repository.folder_sources() else None

    def remove_songs_async(self, targets, action):
        return self._scan_executor.submit(track_actions.apply, self.repository, targets, action)

    def compare_copies(self, previous, cancel):
        from qonic_player.library.duplicates import compare

        return self._scan_executor.submit(lambda: compare(self.tracks(), previous, cancel))

    def import_files_async(self, paths: tuple[Path, ...]) -> Future[ScanResult]:
        if self._closed:
            raise RuntimeError("library service is closed")
        self._cancel_event.clear()
        self._reset_scan_progress()
        return self._scan_executor.submit(self._import_files, paths)

    def _import_files(self, paths: tuple[Path, ...]) -> ScanResult:
        with self._artwork_cache.defer_cleanup():
            if self.repository.mode == "safe":
                return self._protect(paths)
            return self._scanner.import_files(paths, self._cancel_event, self._set_scan_progress)

    def scan_source_async(self, folder, recursive=None):
        self._cancel_event.clear()
        self._reset_scan_progress()
        return self._scan_executor.submit(self._scan_source, folder, recursive)

    def _scan_source(self, folder, recursive):
        if not Path(folder).is_dir():
            raise ValueError("来源不可用，请检查文件夹")
        root = self.repository.add_folder_source(folder, recursive)
        if self.repository.mode == "safe":
            return self._protect(only=root)
        return self._scan_folder(root)

    def scan_folder_async(self, folder: str | Path) -> Future[ScanResult]:
        if self._closed:
            raise RuntimeError("library service is closed")
        self._cancel_event.clear()
        self._reset_scan_progress()
        return self._scan_executor.submit(self._scan_folder, folder)

    def scan_all_async(self) -> Future[tuple[ScanResult | ScanFailure, ...]]:
        if self._closed:
            raise RuntimeError("library service is closed")
        self._cancel_event.clear()
        self._reset_scan_progress()
        sources = self.repository.folder_sources()
        return self._scan_executor.submit(self._scan_all, sources)

    def cancel_scan(self) -> None:
        """Request cooperative cancellation without rolling back committed records."""

        self._cancel_event.set()

    @property
    def scan_discovered_count(self) -> int:
        with self._scan_progress_lock:
            return self._scan_discovered_count

    @property
    def scan_current_path(self) -> str:
        with self._scan_progress_lock:
            return self._scan_current_path

    def remove_folder(self, folder: str | Path) -> bool:
        removed = self.repository.remove_folder_source(folder)
        if removed:
            self._cleanup_artwork()
        return removed

    def resolve_current_artwork_async(
        self,
        track: Track,
        presenter: Callable[[str], _ArtworkResult],
        request_id: int,
    ) -> Future[_ArtworkResult]:
        if self._closed:
            raise RuntimeError("library service is closed")
        with self._artwork_lock:
            if self._artwork_future is not None and not self._artwork_future.done():
                self._artwork_future.cancel()
            self._artwork_request_id = request_id
            self._runtime_artwork_path = ""
            future = self._artwork_executor.submit(
                self._resolve_current_artwork,
                track,
                presenter,
                request_id,
            )
            self._artwork_future = future
        return future

    def read_metadata_async(self, path: str | Path) -> Future[tuple[Track, str]]:
        """Read an external metadata update without scanning or loading media."""

        if self._closed:
            raise RuntimeError("library service is closed")
        return self._artwork_executor.submit(self._read_metadata, Path(path))

    def read_lyrics_async(self, track: Track) -> Future[LyricsDocument]:
        """Only the latest presentation request can be displayed."""
        with self._artwork_lock:
            if self._closed:
                raise RuntimeError("library service is closed")
            previous = self._lyrics_future
            self._lyrics_cancel.set()
            self._lyrics_cancel = threading.Event()
            future = self._artwork_executor.submit(
                resources.read_lyrics, self.repository, track, self._lyrics_reader,
                digests=self._lyric_digests, cancel=self._lyrics_cancel,
            )
            self._lyrics_future = future
        if previous is not None:
            previous.cancel()
        return future

    def link_resource(self, track, owner, kind, path):
        # Switching songs supersedes display requests, not deliberate edits.
        return self._artwork_executor.submit(resources.link, self.repository, track, owner,
                                             kind, path, self._lyrics_reader, self._artwork_cache,
                                             digests=self._lyric_digests, cancel=self._resource_cancel)

    def clear_current_artwork(self, request_id: int) -> None:
        with self._artwork_lock:
            self._artwork_request_id = request_id
            self._runtime_artwork_path = ""
            if self._artwork_future is not None and not self._artwork_future.done():
                self._artwork_future.cancel()

    def tracks(self, search: str = "") -> tuple[LibraryTrack, ...]:
        return self.repository.tracks(search)

    def lookup_tracks_async(self, text: str, offset: int, limit: int) -> Future[tuple[LibraryTrack, ...]]:
        # A read-only lookup must not wait behind a folder scan or block the QML thread.
        return self._artwork_executor.submit(self.repository.tracks, text, limit=limit, offset=offset)

    def albums(self) -> tuple[LibraryGroup, ...]:
        return self.repository.groups("album")

    def artists(self) -> tuple[LibraryGroup, ...]:
        return self.repository.groups("artist")

    def folders(self) -> tuple[LibraryGroup, ...]:
        return self.repository.groups("source_folder")

    def folder_playlist_catalog_async(self, cancel):
        return self._scan_executor.submit(self.repository.folder_playlist_catalog, cancel)

    def create_folder_playlists_async(self, index, requests, recursive, policy, cancel):
        return self._scan_executor.submit(
            self.repository.create_folder_playlists, index, requests, recursive, policy, cancel)

    def playlists(self) -> tuple[PlaylistSummary, ...]:
        return self.repository.playlists()

    def favorites(self) -> tuple[LibraryTrack, ...]:
        return self.repository.favorite_tracks()

    def recent(self) -> tuple[LibraryTrack, ...]:
        return self.repository.recent_tracks()

    def resolve_library_track_artwork(self, record: LibraryTrack) -> str:
        """Resolve persistent-library artwork through the shared policy.

        ``artwork_path`` is the extracted, cached representation of embedded
        artwork. It keeps embedded-artwork priority while the resolver still
        provides the formal external-artwork and fallback paths.
        """

        return self._artwork_resolver.resolve(
            record.track.file_path,
            embedded_path=record.artwork_path,
            cached_path=record.artwork_path,
        )

    def retain_queue_artwork(self, snapshot) -> None:
        """Keep live ad-hoc thumbnails protected from orphan cleanup after LRU eviction."""
        if snapshot.tracks == self._queue_tracks:
            return
        self._queue_tracks = snapshot.tracks
        with self._artwork_lock:
            self._queue_artwork = {
                track.file_path: self._queue_artwork.get(track.file_path, "")
                for track in snapshot.tracks
            }

    def resolve_track_artwork(self, track: Track) -> str:
        """Resolve queue artwork through the same canonical library policy."""

        if not track.file_path:
            return ""
        record = self.repository.track_at_path(track.file_path)
        if record is not None:
            return self.resolve_library_track_artwork(record)
        media_path = Path(track.file_path).expanduser().resolve(strict=False)
        embedded_path = ""
        try:
            signature = media_path.stat()
        except OSError:
            signature = None
        cache_key = os.path.normcase(str(media_path))
        if signature is not None:
            with self._artwork_lock:
                cached = self._adhoc_artwork_cache.get(cache_key)
                if cached is not None:
                    self._adhoc_artwork_cache.move_to_end(cache_key)
            if (
                cached is not None
                and cached[0] == signature.st_size
                and cached[1] == signature.st_mtime_ns
                and (not cached[2] or Path(cached[2]).is_file())
            ):
                embedded_path = cached[2]
            else:
                with self._artwork_cache.defer_cleanup():
                    try:
                        _, embedded_path = self._metadata_reader.read(media_path)
                    except (OSError, ValueError):
                        _LOGGER.warning(
                            "Could not resolve ad-hoc queue artwork for %s",
                            media_path,
                            exc_info=True,
                        )
                        embedded_path = ""
                    with self._artwork_lock:
                        self._adhoc_artwork_cache[cache_key] = (
                            signature.st_size,
                            signature.st_mtime_ns,
                            embedded_path,
                        )
                        if len(self._adhoc_artwork_cache) > _ADHOC_ARTWORK_LIMIT:
                            self._adhoc_artwork_cache.popitem(last=False)
            with self._artwork_lock:
                if track.file_path in self._queue_artwork:
                    self._queue_artwork[track.file_path] = embedded_path
        return self._artwork_resolver.resolve(
            media_path,
            embedded_path=embedded_path,
            cached_path=embedded_path,
        )

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._cancel_event.set()
        self._resource_cancel.set()
        with self._artwork_lock:
            self._lyrics_cancel.set()
            self._artwork_request_id += 1
            self._runtime_artwork_path = ""
        self._artwork_executor.shutdown(wait=False, cancel_futures=True)
        self._scan_executor.shutdown(wait=False, cancel_futures=True)

    def _protect(self, paths=(), relocate=None, only=None):
        with self._artwork_cache.defer_cleanup():
            return safety.scan(self.repository, self._metadata_reader, self._cancel_event,
                               self._set_scan_progress, paths, relocate, only)

    def relocate_async(self, key, path):
        self._cancel_event.clear()
        return self._scan_executor.submit(self._protect, (), (key, Path(path)))

    def _scan_folder(self, folder: str | Path) -> ScanResult:
        with self._artwork_cache.defer_cleanup():
            if self.repository.mode == "safe":
                self.repository.add_folder_source(folder)
                return self._protect()
            folder_rules.reconcile_local_moves(self.repository, self._cancel_event,
                                                self.repository._normalize_path(folder))
            result = self._scanner.scan(folder, self._cancel_event, self._set_scan_progress)
        self._cleanup_artwork()
        return result

    def _scan_all(
        self, sources: tuple[str, ...]
    ) -> tuple[ScanResult | ScanFailure, ...]:
        if self.repository.mode == "safe":
            return (self._protect(),)
        folder_rules.reconcile_local_moves(self.repository, self._cancel_event)
        self._scanner.seen_in_batch = set()
        try:
            return self._scan_standard(sources)
        finally:
            self._scanner.seen_in_batch = None

    def _scan_standard(self, sources):
        results: list[ScanResult | ScanFailure] = []
        completed_discovered = 0
        for source in sources:
            if self._cancel_event.is_set():
                raise CancelledError("library scan cancelled")
            source_discovered = 0

            def report_progress(discovered_count: int, current_path: str) -> None:
                nonlocal source_discovered
                source_discovered = max(source_discovered, max(0, int(discovered_count)))
                self._set_scan_progress(
                    completed_discovered + source_discovered,
                    current_path,
                )

            try:
                with self._artwork_cache.defer_cleanup():
                    result = self._scanner.scan(
                        source,
                        self._cancel_event,
                        report_progress,
                    )
                results.append(result)
                completed_discovered += max(source_discovered, result.discovered)
            except CancelledError:
                raise
            except (OSError, ValueError) as error:
                results.append(ScanFailure(source, str(error)))
                # A failed source may already have reported real discoveries.
                # Carry them forward so a later source never moves the overall
                # user-visible count backwards.
                completed_discovered += source_discovered
        self._cleanup_artwork()
        return tuple(results)

    def _cleanup_artwork(self) -> int:
        with self._artwork_lock:
            runtime_path = self._runtime_artwork_path
            adhoc_paths = {
                item[2] for item in self._adhoc_artwork_cache.values() if item[2]
            }
            adhoc_paths.update(path for path in self._queue_artwork.values() if path)
        return self._artwork_cache.cleanup_orphans(
            self.repository.referenced_artwork_paths()
            | ({runtime_path} if runtime_path else set())
            | adhoc_paths
        )

    def _reset_scan_progress(self) -> None:
        with self._scan_progress_lock:
            self._scan_discovered_count = 0
            self._scan_current_path = ""

    def _set_scan_progress(self, discovered_count: int, current_path: str) -> None:
        with self._scan_progress_lock:
            self._scan_discovered_count = max(0, int(discovered_count))
            self._scan_current_path = str(current_path)

    def _resolve_current_artwork(
        self,
        track: Track,
        presenter: Callable[[str], _ArtworkResult],
        request_id: int,
    ) -> _ArtworkResult:
        if not track.file_path:
            return presenter("")
        embedded_path = resources.refresh_cover(self.repository, track.track_id, self._artwork_cache)
        record = self.repository.track_at_path(track.file_path)
        if not embedded_path and record is not None and record.artwork_path:
            candidate = Path(record.artwork_path)
            if candidate.is_file():
                embedded_path = str(candidate.resolve(strict=False))
        if not embedded_path and record is None:
            with self._artwork_cache.defer_cleanup():
                try:
                    _, embedded_path = self._metadata_reader.read(track.file_path)
                except Exception:
                    _LOGGER.warning(
                        "Could not resolve embedded artwork for current track %s",
                        track.file_path,
                        exc_info=True,
                    )
                    embedded_path = ""
                with self._artwork_lock:
                    if request_id == self._artwork_request_id:
                        self._runtime_artwork_path = self._artwork_resolver.resolve(
                            track.file_path, embedded_path=embedded_path
                        )
        else:
            with self._artwork_lock:
                if request_id == self._artwork_request_id:
                    self._runtime_artwork_path = self._artwork_resolver.resolve(
                        track.file_path, embedded_path=embedded_path
                    )
        artwork_path = self._artwork_resolver.resolve(
            track.file_path, embedded_path=embedded_path
        )
        result = presenter(artwork_path)
        return result

    def _read_metadata(self, path: Path) -> tuple[Track, str]:
        with self._artwork_cache.defer_cleanup():
            track, art = self._metadata_reader.read(path)
            return self.repository.identify(track), art
