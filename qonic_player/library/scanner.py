from __future__ import annotations

import logging
import os
import threading
from concurrent.futures import CancelledError
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

from qonic_player.app.services.local_media_importer import LocalMediaImporter
from qonic_player.library.sources import covers, file_stamp, limit_children, offline_children
from qonic_player.library.metadata import MetadataReader
from qonic_player.library.models import ScanResult
from qonic_player.library.repository import LibraryRepository

LOGGER = logging.getLogger("qonic_player.library.scanner")


class LibraryScanner:
    """Deterministic source-scoped scanner intended to run outside the UI thread."""

    def __init__(
        self,
        repository: LibraryRepository,
        metadata_reader: MetadataReader,
    ) -> None:
        self._repository = repository
        self._metadata_reader = metadata_reader
        self.seen_in_batch = None

    def import_files(
        self, paths: tuple[Path, ...], cancel_event: threading.Event,
        progress_callback: Callable[[int, str], None],
    ) -> ScanResult:
        records = []
        for index, path in enumerate(paths, 1):
            self._raise_if_cancelled(cancel_event)
            progress_callback(index, str(path))
            try:
                stat = path.stat()
                track, artwork = self._metadata_reader.read(path)
                records.append((track, artwork, stat.st_size, stat.st_mtime_ns))
            except Exception:
                LOGGER.warning("Skipping unreadable media file: %s", path, exc_info=True)
        self._raise_if_cancelled(cancel_event)
        added = self._repository.add_individual_tracks(records)
        return ScanResult("", len(paths), added, len(paths) - added, 0)

    def scan(
        self,
        source_folder: str | Path,
        cancel_event: threading.Event | None = None,
        progress_callback: Callable[[int, str], None] | None = None,
    ) -> ScanResult:
        self._raise_if_cancelled(cancel_event)
        source = Path(source_folder).expanduser().resolve(strict=False)
        if not source.is_dir():
            raise ValueError(f"音乐文件夹不存在：{source}")
        normalized_source = self._repository.add_folder_source(source)
        rules = self._repository.source_rules()
        recursive = rules[normalized_source]
        stamps = []
        scan_cache = self._repository.source_scan_cache(normalized_source)
        blocked = {os.path.normcase(item["path"]) for item in self._repository.blocked_songs()}
        discovered = 0
        indexed = 0
        skipped = 0
        records = []
        present_file_paths: set[str] = set()
        retained: set[str] = set()
        watched = []
        traversal_errors: list[OSError] = []
        for root, directories, files in os.walk(
            source,
            followlinks=False,
            onerror=traversal_errors.append,
        ):
            self._raise_if_cancelled(cancel_event)
            limit_children(root, directories, recursive)
            watched.append(root)
            directories.sort(key=str.casefold)
            files.sort(key=str.casefold)
            for name in files:
                self._raise_if_cancelled(cancel_event)
                path = Path(root) / name
                if path.suffix.lower() not in LocalMediaImporter.SUPPORTED_SUFFIXES:
                    continue
                if path.is_symlink():
                    continue
                cached = scan_cache.get(os.path.normcase(path))
                if cached and cached[0].file_path != str(path):
                    retained.add(cached[0].file_path)
                if self.seen_in_batch is not None and path in self.seen_in_batch:
                    present_file_paths.add(str(path))
                    continue
                discovered += 1
                if progress_callback is not None:
                    progress_callback(discovered, str(path))
                if os.path.normcase(path) in blocked:
                    skipped += 1
                    continue
                # Presence and metadata-read success are separate facts. An existing
                # but temporarily unreadable file must not be reconciled as deleted.
                canonical = str(path.resolve(strict=False))
                present_file_paths.add(canonical)
                try:
                    stat = path.stat()
                    if (
                        cached is not None
                        and cached[0].format_name
                        and cached[0].file_path == canonical
                        and cached[2] == stat.st_size
                        and cached[3] == stat.st_mtime_ns
                    ):
                        track, artwork_path = cached[0], cached[1]
                    else:
                        track, artwork_path = self._metadata_reader.read(path)
                        # After a move the original ID need not be this path's
                        # hash. A Windows case-only rename must keep that ID.
                        if cached and cached[0].file_path != canonical:
                            track = replace(track, track_id=cached[0].track_id)
                except Exception:
                    skipped += 1
                    LOGGER.warning("Skipping unreadable media file: %s", path, exc_info=True)
                    continue
                records.append((track, artwork_path, stat.st_size, stat.st_mtime_ns))
                if stat.st_ino:
                    stamps.append((file_stamp(stat), str(path)))
                indexed += 1
        if traversal_errors:
            raise ValueError(
                f"无法完整扫描音乐文件夹：{traversal_errors[0]}"
            )
        if not source.is_dir():
            raise ValueError(f"扫描期间来源已断开：{source}")
        # A recursive parent may finish successfully while a registered child
        # is disconnected. Retain unprotected rows without publishing them as
        # visited files or adding unavailable directories to the watch list.
        offline = offline_children(rules, normalized_source)
        if offline:
            with self._repository._connect() as db:
                rows = db.execute("""SELECT file_path FROM tracks
                    WHERE track_id NOT IN (SELECT track_id FROM evidence)""")
                retained.update(file for file, in rows if any(covers(root, True, file) for root in offline))
        self._raise_if_cancelled(cancel_event)
        removed = self._repository.replace_source_tracks(
            normalized_source,
            records,
            present_file_paths=present_file_paths,
            retained_paths=retained,
        )
        with self._repository._connect() as db:
            db.executemany("""INSERT OR REPLACE INTO local_files(stamp,track_id)
                SELECT ?,track_id FROM tracks WHERE file_path=?""", stamps)
        if self.seen_in_batch is not None:
            self.seen_in_batch.update(Path(p) for p in present_file_paths)
        self._repository.save_watch_paths(normalized_source, watched)
        return ScanResult(
            source_folder=normalized_source,
            discovered=discovered,
            indexed=indexed,
            skipped=skipped,
            removed=removed,
        )

    @staticmethod
    def _raise_if_cancelled(cancel_event: threading.Event | None) -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise CancelledError("library scan cancelled")
