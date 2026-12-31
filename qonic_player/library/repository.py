from __future__ import annotations

import json
from dataclasses import replace
from qonic_player.library import folder_playlists, safety, sources, resources
import os
import sqlite3
from collections.abc import Iterable, Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from qonic_player.domain.media.track import Track
from qonic_player.library.models import LibraryGroup, LibraryTrack, PlaylistSummary


class LibraryRepository:
    """Thread-safe-by-connection SQLite store for the local music library."""

    SCHEMA_VERSION = 7
    # Reserved non-filesystem key, excluded from recursive scans.
    _INDIVIDUAL = "qonic:individual-files"

    def __init__(self, database_path: str | Path) -> None:
        self.membership_observer = None
        self._database_path = Path(database_path).expanduser().resolve(strict=False)
        self._database_path.parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    @property
    def database_path(self) -> Path:
        return self._database_path

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        # sqlite3's own context manager commits or rolls back but leaves the
        # file and WAL open. Release both at the operation boundary on Windows.
        with closing(sqlite3.connect(self._database_path, timeout=10.0)) as connection, connection:
            connection.row_factory = sqlite3.Row
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA busy_timeout = 10000")
            yield connection

    def _initialize(self) -> None:
        with self._connect() as connection:
            safety.backup_before_upgrade(connection, self.database_path, self.SCHEMA_VERSION)
            connection.execute("PRAGMA journal_mode = WAL")
            connection.executescript(
                """
                BEGIN IMMEDIATE;
                CREATE TABLE IF NOT EXISTS library_meta (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS folder_sources (
                    path TEXT PRIMARY KEY,
                    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS tracks (
                    track_id TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL UNIQUE,
                    source_folder TEXT NOT NULL,
                    title TEXT NOT NULL,
                    artist TEXT NOT NULL,
                    album TEXT NOT NULL,
                    album_artist TEXT NOT NULL DEFAULT '',
                    track_number INTEGER NOT NULL DEFAULT 0 CHECK(track_number >= 0),
                    disc_number INTEGER NOT NULL DEFAULT 0 CHECK(disc_number >= 0),
                    year INTEGER NOT NULL DEFAULT 0 CHECK(year >= 0),
                    genre TEXT NOT NULL DEFAULT '',
                    format_name TEXT NOT NULL DEFAULT '',
                    codec TEXT NOT NULL DEFAULT '',
                    sample_rate_hz INTEGER NOT NULL DEFAULT 0 CHECK(sample_rate_hz >= 0),
                    bit_depth INTEGER NOT NULL DEFAULT 0 CHECK(bit_depth >= 0),
                    bitrate_bps INTEGER NOT NULL DEFAULT 0 CHECK(bitrate_bps >= 0),
                    channels INTEGER NOT NULL DEFAULT 0 CHECK(channels >= 0),
                    duration_ms INTEGER NOT NULL CHECK(duration_ms >= 0),
                    artwork_path TEXT NOT NULL DEFAULT '',
                    file_size INTEGER NOT NULL CHECK(file_size >= 0),
                    modified_ns INTEGER NOT NULL CHECK(modified_ns >= 0),
                    last_played_at TEXT NOT NULL DEFAULT '',
                    FOREIGN KEY(source_folder) REFERENCES folder_sources(path)
                        ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS tracks_title_idx ON tracks(title COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS tracks_artist_idx ON tracks(artist COLLATE NOCASE);
                CREATE INDEX IF NOT EXISTS tracks_album_idx ON tracks(album COLLATE NOCASE);
                CREATE TABLE IF NOT EXISTS favorites (
                    track_id TEXT PRIMARY KEY,
                    added_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(track_id) REFERENCES tracks(track_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS play_history (
                    history_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    track_id TEXT NOT NULL,
                    played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY(track_id) REFERENCES tracks(track_id) ON DELETE CASCADE
                );
                CREATE INDEX IF NOT EXISTS play_history_time_idx
                    ON play_history(played_at DESC, history_id DESC);
                CREATE TABLE IF NOT EXISTS playlists (
                    playlist_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT NOT NULL UNIQUE COLLATE NOCASE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
                );
                CREATE TABLE IF NOT EXISTS playlist_tracks (
                    playlist_id INTEGER NOT NULL,
                    track_id TEXT NOT NULL,
                    position INTEGER NOT NULL CHECK(position >= 0),
                    PRIMARY KEY(playlist_id, track_id),
                    UNIQUE(playlist_id, position),
                    FOREIGN KEY(playlist_id) REFERENCES playlists(playlist_id)
                        ON DELETE CASCADE,
                    FOREIGN KEY(track_id) REFERENCES tracks(track_id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS app_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )
            # Existing libraries predate the extended tag schema.  These are
            # additive migrations only: users keep their tracks, playlists,
            # history and source records intact.
            self._migrate_tracks_schema(connection)
            safety.install(connection)
            connection.execute("""CREATE TABLE IF NOT EXISTS blocked_songs(
                path_key TEXT PRIMARY KEY, file_path TEXT NOT NULL, title TEXT NOT NULL)""")
            connection.execute(
                "INSERT OR REPLACE INTO library_meta(key, value) VALUES('schema_version', ?)",
                (str(self.SCHEMA_VERSION),),
            )
            sources.install(connection)
            resources.install(connection)

    @staticmethod
    def blocked_keys(db):
        return {row[0] for row in db.execute("SELECT path_key FROM blocked_songs")}

    def blocked_songs(self):
        with self._connect() as db:
            return [dict(row) for row in db.execute(
                "SELECT file_path AS path, title FROM blocked_songs ORDER BY title COLLATE NOCASE")]

    def unblock_song(self, path):
        with self._connect() as db:
            return db.execute("DELETE FROM blocked_songs WHERE path_key=?", (self._path_key(path),)).rowcount

    def watched_paths(self):
        with self._connect() as db:
            return {r[0] for r in db.execute("SELECT DISTINCT path FROM directory_watches")}

    def save_watch_paths(self, root, paths):
        with self._connect() as db:
            db.execute("DELETE FROM directory_watches WHERE root=?", (root,))
            db.executemany("INSERT OR IGNORE INTO directory_watches VALUES(?,?)", ((root,p) for p in paths))

    def add_folder_source(self, folder: str | Path, recursive=False) -> str:
        normalized = self._normalize_path(folder)
        with self._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for existing in sources.rules(db, self._INDIVIDUAL):
                if self._same_path(existing, normalized):
                    return existing
            db.execute("INSERT INTO folder_sources(path,recursive) VALUES(?,?)",
                       (normalized, bool(recursive)))
        return normalized

    def remove_folder_source(self, folder: str | Path) -> bool:
        normalized = self._normalize_path(folder)
        for root in self.folder_sources():
            if self._same_path(root, normalized):
                sources.change(self, root, None)
                return True
        return False

    def source_rules(self):
        with self._connect() as db:
            return sources.rules(db, self._INDIVIDUAL)

    def folder_sources(self) -> tuple[str, ...]:
        return tuple(self.source_rules())

    def replace_source_tracks(
        self,
        source_folder: str,
        records: Iterable[tuple[Track, str, int, int]],
        *,
        present_file_paths: Iterable[str | Path] | None = None,
        retained_paths: Iterable[str] = (),
    ) -> int:
        return self._write_tracks(source_folder, records, present_file_paths, retained_paths)

    def add_individual_tracks(self, records: Iterable[tuple[Track, str, int, int]]) -> int:
        return self._write_tracks(self._INDIVIDUAL, records, None)

    def _write_tracks(
        self, source_folder: str, records: Iterable[tuple[Track, str, int, int]],
        present_file_paths: Iterable[str | Path] | None,
        retained_paths: Iterable[str] = (),
    ) -> int:
        materialized = tuple(records)
        individual = source_folder == self._INDIVIDUAL
        if individual and not materialized:
            return 0
        present_paths = {
            self._normalize_path(path)
            for path in (
                present_file_paths
                if present_file_paths is not None
                else (track.file_path for track, _, _, _ in materialized)
            )
        }
        # These are exact stored spellings. Resolving them again could follow
        # a changed filename or attempt to access a disconnected device.
        present_paths.update(retained_paths)
        with self._connect() as connection:
            if individual:
                connection.execute("INSERT OR IGNORE INTO folder_sources(path) VALUES(?)", (source_folder,))
            before = int(
                connection.execute(
                    "SELECT COUNT(*) FROM tracks WHERE source_folder = ?",
                    (source_folder,),
                ).fetchone()[0]
            )
            blocked = self.blocked_keys(connection)
            records = []
            for track, art, size, modified in materialized:
                if self._path_key(track.file_path) in blocked:
                    continue
                key = safety.path_id(connection, track)
                records.append((replace(track, track_id=key), art, size, modified))
            connection.executemany("""UPDATE evidence SET stamp=NULL WHERE track_id=? AND EXISTS
                (SELECT 1 FROM tracks WHERE tracks.track_id=evidence.track_id
                AND (file_size!=? OR modified_ns!=?))""",
                ((track.track_id,size,modified) for track,_,size,modified in records))
            self.upsert(connection, source_folder, records, individual)
            if individual:
                # Append only. Duplicates must keep folder ownership and playlists.
                after = connection.execute(
                    "SELECT COUNT(*) FROM tracks WHERE source_folder = ?", (source_folder,)
                ).fetchone()[0]
                return int(after) - before
            # Any root can reconcile a missing member in its own completed inventory.
            depth = sources.rules(connection, self._INDIVIDUAL).get(source_folder, False)
            missing = [(key,) for key, file in connection.execute(
                "SELECT track_id,file_path FROM tracks WHERE source_folder NOT IN (?,?)",
                (source_folder, self._INDIVIDUAL))
                if sources.covers(source_folder, depth, file) and file not in present_paths]
            connection.executemany("UPDATE evidence SET state='missing' WHERE track_id=?", missing)
            removed_shared = connection.executemany("""DELETE FROM tracks WHERE track_id=?
                AND track_id NOT IN (SELECT track_id FROM evidence)""", missing).rowcount
            # Dormant protected rows retain foreign keys across mode changes.
            connection.execute("CREATE TEMP TABLE seen(path TEXT PRIMARY KEY)")
            connection.executemany("INSERT OR IGNORE INTO seen VALUES(?)", ((x,) for x in present_paths))
            connection.execute("""UPDATE evidence SET state=CASE WHEN track_id IN
                (SELECT track_id FROM tracks JOIN seen ON file_path=path) THEN 'unchecked' ELSE 'missing' END
                WHERE track_id IN (SELECT track_id FROM tracks WHERE source_folder=?)""", (source_folder,))
            # Reuse the inventory. One SQL parameter per file can exceed SQLite's limit.
            connection.execute("""DELETE FROM tracks WHERE source_folder=?
                AND track_id NOT IN (SELECT track_id FROM evidence)
                AND file_path NOT IN (SELECT path FROM seen)""", (source_folder,))
            after = int(
                connection.execute(
                    "SELECT COUNT(*) FROM tracks WHERE source_folder = ?",
                    (source_folder,),
                ).fetchone()[0]
            )
        return max(0, before - after) + max(0, removed_shared)

    @staticmethod
    def upsert(connection, source_folder, materialized, individual=False):
        for track, artwork_path, file_size, modified_ns in materialized:
            connection.execute(
                """
                INSERT INTO tracks(
                    track_id, file_path, source_folder, title, artist, album,
                    album_artist, track_number, disc_number, year, genre,
                    format_name, codec, sample_rate_hz, bit_depth, bitrate_bps,
                    channels, duration_ms,
                    artwork_path, file_size, modified_ns
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_id) DO UPDATE SET
                    file_path = excluded.file_path,
                    source_folder = excluded.source_folder,
                    title = excluded.title,
                    artist = excluded.artist,
                    album = excluded.album,
                    album_artist = excluded.album_artist,
                    track_number = excluded.track_number,
                    disc_number = excluded.disc_number,
                    year = excluded.year,
                    genre = excluded.genre,
                    format_name = excluded.format_name,
                    codec = excluded.codec,
                    sample_rate_hz = excluded.sample_rate_hz,
                    bit_depth = excluded.bit_depth,
                    bitrate_bps = excluded.bitrate_bps,
                    channels = excluded.channels,
                    duration_ms = excluded.duration_ms,
                    artwork_path = excluded.artwork_path,
                    file_size = excluded.file_size,
                    modified_ns = excluded.modified_ns
                WHERE NOT ?
                """,
                (
                    track.track_id,
                    track.file_path,
                    source_folder,
                    track.title,
                    track.artist,
                    track.album,
                    track.album_artist,
                    track.track_number,
                    track.disc_number,
                    track.year,
                    track.genre,
                    track.format_name,
                    track.codec,
                    track.sample_rate_hz,
                    track.bit_depth,
                    track.bitrate_bps,
                    track.channels,
                    track.duration_ms,
                    artwork_path,
                    file_size,
                    modified_ns,
                    individual,
                ),
            )

    @property
    def mode(self):
        with self._connect() as db:
            return safety.mode(db)

    def choose_mode(self, mode):
        if mode not in ("standard", "safe"):
            raise ValueError(mode)
        with self._connect() as db:
            db.execute("INSERT OR REPLACE INTO library_meta VALUES('mode',?)", (mode,))

    def identify(self, track):
        with self._connect() as db:
            return replace(track, track_id=safety.path_id(db, track))

    @staticmethod
    def _visible(db):
        if safety.mode(db) == "safe":
            return "t.track_id NOT IN (SELECT track_id FROM evidence WHERE leader != track_id)"
        return "t.track_id NOT IN (SELECT track_id FROM evidence WHERE state='missing')"

    def track_count(self) -> int:
        with self._connect() as db:
            return db.execute("SELECT count(*) FROM tracks t WHERE " + self._visible(db)).fetchone()[0]

    def tracks(self, search: str = "", *, album: str | None = None,
               limit: int | None = None, offset: int = 0) -> tuple[LibraryTrack, ...]:
        query = search.strip()
        sql = self._track_select() + " WHERE "
        parameters = []
        if album is not None:
            sql += "t.album = ? AND "
            parameters.append(album)
        if query:
            sql += "(t.title LIKE ? OR t.artist LIKE ? OR t.album LIKE ? OR t.album_artist LIKE ?) AND "
            parameters.extend([f"%{query}%"] * 4)
        with self._connect() as db:
            sql += self._visible(db) + " ORDER BY t.title COLLATE NOCASE, t.artist COLLATE NOCASE"
            if limit is not None:
                sql += ", t.track_id LIMIT ? OFFSET ?"
                parameters.extend((max(0, limit), max(0, offset)))
            rows = db.execute(sql, parameters).fetchall()
        return tuple(self._row_to_library_track(row) for row in rows)

    def track_at_path(self, path):
        with self._connect() as db:
            row = db.execute(self._track_select() + " WHERE t.file_path=?", (str(path),)).fetchone()
        return self._row_to_library_track(row) if row else None

    def tracks_by_ids(self, ids):
        # One consistent snapshot, including non-leading playlist identities.
        with self._connect() as db:
            rows = db.execute(self._track_select() +
                " WHERE t.track_id IN (SELECT value FROM json_each(?))", (json.dumps(ids),))
            return {r["track_id"]: self._row_to_library_track(r) for r in rows}

    def track_by_id(self, track_id: str) -> LibraryTrack | None:
        with self._connect() as connection:
            row = connection.execute(
                self._track_select() + " WHERE t.track_id = ?", (track_id,)
            ).fetchone()
        return self._row_to_library_track(row) if row is not None else None

    def source_scan_cache(
        self, source_folder: str | Path
    ) -> dict[str, tuple[Track, str, int, int]]:
        """Index cached metadata by canonical path key for a background rescan."""
        normalized = str(Path(source_folder).expanduser().resolve(strict=False))
        with self._connect() as connection:
            rules = sources.rules(connection, self._INDIVIDUAL)
            rows = [r for r in connection.execute("SELECT * FROM tracks")
                    if sources.covers(normalized, rules.get(normalized), r["file_path"])]
        return {
            self._path_key(row["file_path"]): (
                Track(
                    track_id=str(row["track_id"]),
                    file_path=str(row["file_path"]),
                    title=str(row["title"]),
                    artist=str(row["artist"]),
                    album=str(row["album"]),
                    duration_ms=int(row["duration_ms"]),
                    album_artist=str(row["album_artist"]),
                    track_number=int(row["track_number"]),
                    disc_number=int(row["disc_number"]),
                    year=int(row["year"]),
                    genre=str(row["genre"]),
                    format_name=str(row["format_name"]),
                    codec=str(row["codec"]),
                    sample_rate_hz=int(row["sample_rate_hz"]),
                    bit_depth=int(row["bit_depth"]),
                    bitrate_bps=int(row["bitrate_bps"]),
                    channels=int(row["channels"]),
                    file_size_bytes=int(row["file_size"]),
                ),
                str(row["artwork_path"]),
                int(row["file_size"]),
                int(row["modified_ns"]),
            )
            for row in rows
        }

    def referenced_artwork_paths(self) -> frozenset[str]:
        with self._connect() as connection:
            rows = connection.execute(
                """SELECT artwork_path FROM tracks WHERE artwork_path != ''
                UNION SELECT preview FROM song_resources WHERE preview != ''
                UNION SELECT path FROM protected_cache_files"""
            ).fetchall()
        return frozenset(str(row["artwork_path"]) for row in rows)

    def groups(self, field: str) -> tuple[LibraryGroup, ...]:
        if field not in {"album", "artist", "source_folder"}:
            raise ValueError("unsupported library group field")
        if field == "source_folder":
            with self._connect() as db:
                db.execute("BEGIN")
                rules = sources.rules(db, self._INDIVIDUAL)
                rows = db.execute("SELECT t.file_path FROM tracks t WHERE " + self._visible(db))
                counts = sources.membership_counts(rules, (row[0] for row in rows))
            return tuple(LibraryGroup(root, root, count) for root, count in counts.items())
        fallback = {
            "album": "未知专辑",
            "artist": "未知艺术家",
            "source_folder": "未知文件夹",
        }[field]
        with self._connect() as connection:
            filter_sql = ("WHERE track_id NOT IN (SELECT track_id FROM evidence WHERE leader!=track_id)"
                          if safety.mode(connection) == "safe" else
                          "WHERE track_id NOT IN (SELECT track_id FROM evidence WHERE state='missing')")
            rows = connection.execute(
                f"""
                SELECT {field} AS group_key,
                       CASE WHEN TRIM({field}) = '' THEN ? ELSE {field} END AS group_name,
                       COUNT(*) AS track_count
                FROM tracks {filter_sql}
                GROUP BY {field}
                ORDER BY group_name COLLATE NOCASE
                """,
                (fallback,),
            ).fetchall()
        return tuple(
            LibraryGroup(str(row["group_key"]), str(row["group_name"]), int(row["track_count"]))
            for row in rows
        )

    def _membership(self, db, kind, key, enabled=None):
        """Publish only committed edits. Never group the library on the GUI thread."""
        observer = self.membership_observer
        if observer is None:
            return None
        size = None
        if kind in ("playlist.created", "playlist.deleted"):
            try:
                size = db.execute("SELECT COUNT(*) FROM playlists").fetchone()[0]
            except sqlite3.Error:
                pass

        def published():
            if observer is self.membership_observer:
                try:
                    frozen = size
                    if kind == "favorite.changed":
                        from .activity import pin
                        frozen = pin(self, "favorites")
                    observer(kind, key, frozen, enabled)
                except Exception:
                    import logging
                    logging.getLogger(__name__).warning("Local observation unavailable")
        return published

    def set_favorite(self, track_id: str, favorite: bool) -> bool:
        with self._connect() as connection:
            if favorite:
                cursor = connection.execute(
                    "INSERT OR IGNORE INTO favorites(track_id) VALUES(?)", (track_id,)
                )
            else:
                cursor = connection.execute(
                    "DELETE FROM favorites WHERE track_id = ?", (track_id,)
                )
            notify = cursor.rowcount and self._membership(connection, "favorite.changed", track_id, favorite)
        if notify:
            notify()
        return cursor.rowcount > 0

    def favorite_tracks(self) -> tuple[LibraryTrack, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                self._track_select()
                + " WHERE f.track_id IS NOT NULL ORDER BY f.added_at DESC"
            ).fetchall()
        return tuple(self._row_to_library_track(row) for row in rows)

    def record_played(self, track_id: str) -> bool:
        with self._connect() as connection:
            exists = connection.execute(
                "SELECT 1 FROM tracks WHERE track_id = ?", (track_id,)
            ).fetchone()
            if exists is None:
                return False
            connection.execute(
                "INSERT INTO play_history(track_id) VALUES(?)", (track_id,)
            )
            connection.execute(
                "UPDATE tracks SET last_played_at = CURRENT_TIMESTAMP WHERE track_id = ?",
                (track_id,),
            )
            connection.execute(
                """
                DELETE FROM play_history WHERE history_id NOT IN (
                    SELECT history_id FROM play_history
                    ORDER BY played_at DESC, history_id DESC LIMIT 500
                )
                """
            )
        return True

    def recent_tracks(self, limit: int = 100) -> tuple[LibraryTrack, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                self._track_select()
                + " JOIN ("
                + "SELECT track_id, MAX(history_id) AS latest_history_id "
                + "FROM play_history GROUP BY track_id"
                + ") h ON h.track_id = t.track_id "
                + "ORDER BY h.latest_history_id DESC LIMIT ?",
                (max(1, int(limit)),),
            ).fetchall()
        return tuple(self._row_to_library_track(row) for row in rows)

    def folder_playlist_catalog(self, cancel):
        return folder_playlists.catalog(self, cancel)

    def create_folder_playlists(self, index, requests, recursive, policy, cancel):
        return folder_playlists.apply(self, index, requests, recursive, policy, cancel)

    def create_playlist(self, name: str) -> int:
        normalized = name.strip()
        if not normalized:
            raise ValueError("playlist name must not be empty")
        with self._connect() as connection:
            cursor = connection.execute(
                "INSERT INTO playlists(name) VALUES(?)", (normalized,)
            )
            notify = self._membership(connection, "playlist.created", cursor.lastrowid)
        if notify:
            notify()
        return int(cursor.lastrowid)

    def playlist_artwork_paths(self) -> dict[int, list[str]]:
        """Ordered cached covers for the collection, without loading track objects."""
        covers: dict[int, list[str]] = {}
        with self._connect() as connection:
            for row in connection.execute(
                """
                SELECT pt.playlist_id, coalesce(nullif(sr.preview,''), t.artwork_path) AS artwork_path
                FROM playlist_tracks pt JOIN tracks t ON t.track_id = pt.track_id
                LEFT JOIN evidence ev ON ev.track_id=t.track_id
                LEFT JOIN song_resources sr ON sr.track_id=coalesce(ev.leader,t.track_id)
                WHERE t.artwork_path <> '' OR sr.preview <> ''
                GROUP BY pt.playlist_id, coalesce(nullif(sr.preview,''), t.artwork_path)
                ORDER BY pt.playlist_id, MIN(pt.position)
                """
            ):
                covers.setdefault(row["playlist_id"], []).append(row["artwork_path"])
        return covers

    def playlists(self) -> tuple[PlaylistSummary, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT p.playlist_id, p.name, COUNT(pt.track_id) AS track_count
                FROM playlists p
                LEFT JOIN playlist_tracks pt ON pt.playlist_id = p.playlist_id
                GROUP BY p.playlist_id
                ORDER BY p.name COLLATE NOCASE
                """
            ).fetchall()
        return tuple(
            PlaylistSummary(int(row["playlist_id"]), str(row["name"]), int(row["track_count"]))
            for row in rows
        )

    def add_to_playlist(self, playlist_id: int, track_id: str) -> bool:
        with self._connect() as connection:
            next_position = int(
                connection.execute(
                    "SELECT COALESCE(MAX(position), -1) + 1 FROM playlist_tracks "
                    "WHERE playlist_id = ?",
                    (playlist_id,),
                ).fetchone()[0]
            )
            cursor = connection.execute(
                "INSERT OR IGNORE INTO playlist_tracks(playlist_id, track_id, position) "
                "VALUES(?, ?, ?)",
                (playlist_id, track_id, next_position),
            )
            if cursor.rowcount:
                connection.execute(
                    "UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE playlist_id = ?",
                    (playlist_id,),
                )
            notify = cursor.rowcount and self._membership(connection, "playlist.added", track_id)
        if notify:
            notify()
        return cursor.rowcount > 0

    def playlist_tracks(self, playlist_id: int) -> tuple[LibraryTrack, ...]:
        with self._connect() as connection:
            rows = connection.execute(
                self._track_select()
                + " JOIN playlist_tracks pt ON pt.track_id = t.track_id "
                + "WHERE pt.playlist_id = ? ORDER BY pt.position",
                (playlist_id,),
            ).fetchall()
        return tuple(self._row_to_library_track(row) for row in rows)

    def rename_playlist(self, playlist_id: int, name: str) -> bool:
        normalized = name.strip()
        if not normalized:
            raise ValueError("playlist name must not be empty")
        with self._connect() as connection:
            cursor = connection.execute(
                "UPDATE playlists SET name = ?, updated_at = CURRENT_TIMESTAMP WHERE playlist_id = ?",
                (normalized, playlist_id),
            )
        return cursor.rowcount > 0

    def delete_playlist(self, playlist_id: int) -> bool:
        with self._connect() as connection:
            cursor = connection.execute("DELETE FROM playlists WHERE playlist_id = ?", (playlist_id,))
            notify = cursor.rowcount and self._membership(connection, "playlist.deleted", playlist_id)
        if notify:
            notify()
        return cursor.rowcount > 0

    def remove_from_playlist(self, playlist_id: int, track_id: str) -> bool:
        with self._connect() as connection:
            cursor = connection.execute(
                "DELETE FROM playlist_tracks WHERE playlist_id = ? AND track_id = ?",
                (playlist_id, track_id),
            )
            if not cursor.rowcount:
                return False
            self._normalize_playlist_positions(connection, playlist_id)
            connection.execute(
                "UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE playlist_id = ?",
                (playlist_id,),
            )
        return True

    def move_playlist_track(self, playlist_id: int, source_index: int, target_index: int) -> bool:
        tracks = list(self.playlist_tracks(playlist_id))
        if not 0 <= source_index < len(tracks) or not 0 <= target_index < len(tracks):
            raise ValueError("playlist track index out of range")
        if source_index == target_index:
            return False
        expected = tuple(item.track.track_id for item in tracks)
        tracks.insert(target_index, tracks.pop(source_index))
        return self.save_playlist_order(playlist_id, expected, tuple(item.track.track_id for item in tracks))

    def save_playlist_order(
        self, playlist_id: int, expected: tuple[str, ...], ordered: tuple[str, ...]
    ) -> bool:
        if len(set(ordered)) != len(ordered) or set(ordered) != set(expected):
            raise ValueError("playlist order must preserve all members")
        with self._connect() as connection:
            # Compare and reorder under the same lock, including offline members.
            connection.execute("BEGIN IMMEDIATE")
            current = tuple(row[0] for row in connection.execute(
                "SELECT track_id FROM playlist_tracks WHERE playlist_id = ? ORDER BY position",
                (playlist_id,),
            ))
            if current != expected or current == ordered:
                return False
            self._write_playlist_order(connection, playlist_id, list(ordered))
            connection.execute(
                "UPDATE playlists SET updated_at = CURRENT_TIMESTAMP WHERE playlist_id = ?",
                (playlist_id,),
            )
        return True

    def save_session(self, state: dict[str, object]) -> None:
        payload = json.dumps(state, ensure_ascii=False, separators=(",", ":"))
        with self._connect() as connection:
            connection.execute(
                "INSERT INTO app_state(key, value) VALUES('playback_session', ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                (payload,),
            )

    def load_session(self) -> dict[str, object]:
        with self._connect() as connection:
            row = connection.execute(
                "SELECT value FROM app_state WHERE key = 'playback_session'"
            ).fetchone()
        if row is None:
            return {}
        try:
            value = json.loads(str(row["value"]))
        except (json.JSONDecodeError, TypeError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _track_select() -> str:
        return """
            SELECT t.*, ev.stamp AS identity_stamp, sr.preview AS custom_cover,
                CASE WHEN (SELECT value FROM library_meta WHERE key='mode')='safe'
                     THEN ev.state ELSE NULL END AS source_state,
                CASE WHEN f.track_id IS NULL THEN 0 ELSE 1 END AS is_favorite
            FROM tracks t
            LEFT JOIN favorites f ON f.track_id = t.track_id
            LEFT JOIN evidence ev ON ev.track_id = t.track_id
            LEFT JOIN song_resources sr ON sr.track_id = coalesce(ev.leader,t.track_id)
        """

    @staticmethod
    def _row_to_library_track(row: sqlite3.Row) -> LibraryTrack:
        return LibraryTrack(
            track=Track(
                track_id=str(row["track_id"]),
                file_path=str(row["file_path"]),
                title=str(row["title"]),
                artist=str(row["artist"]),
                album=str(row["album"]),
                duration_ms=int(row["duration_ms"]),
                album_artist=str(row["album_artist"]),
                track_number=int(row["track_number"]),
                disc_number=int(row["disc_number"]),
                year=int(row["year"]),
                genre=str(row["genre"]),
                format_name=str(row["format_name"]),
                codec=str(row["codec"]),
                sample_rate_hz=int(row["sample_rate_hz"]),
                bit_depth=int(row["bit_depth"]),
                bitrate_bps=int(row["bitrate_bps"]),
                channels=int(row["channels"]),
                file_size_bytes=int(row["file_size"]),
            ),
            availability=row["source_state"] or "",
            source_folder=str(row["source_folder"]),
            artwork_path=str(row["custom_cover"] or row["artwork_path"]),
            is_favorite=bool(row["is_favorite"]),
            last_played_at=str(row["last_played_at"]),
        )

    @staticmethod
    def _normalize_path(path: str | Path) -> str:
        return str(Path(path).expanduser().resolve(strict=False))

    @staticmethod
    def _path_key(path: str | Path) -> str:
        return os.path.normcase(str(path))

    @classmethod
    def _same_path(cls, left: str | Path, right: str | Path) -> bool:
        return cls._path_key(left) == cls._path_key(right)

    @staticmethod
    def _migrate_tracks_schema(connection: sqlite3.Connection) -> None:
        columns = {str(row["name"]) for row in connection.execute("PRAGMA table_info(tracks)")}
        additions = (
            ("album_artist", "TEXT NOT NULL DEFAULT ''"),
            ("track_number", "INTEGER NOT NULL DEFAULT 0 CHECK(track_number >= 0)"),
            ("disc_number", "INTEGER NOT NULL DEFAULT 0 CHECK(disc_number >= 0)"),
            ("year", "INTEGER NOT NULL DEFAULT 0 CHECK(year >= 0)"),
            ("genre", "TEXT NOT NULL DEFAULT ''"),
            ("format_name", "TEXT NOT NULL DEFAULT ''"),
            ("codec", "TEXT NOT NULL DEFAULT ''"),
            ("sample_rate_hz", "INTEGER NOT NULL DEFAULT 0 CHECK(sample_rate_hz >= 0)"),
            ("bit_depth", "INTEGER NOT NULL DEFAULT 0 CHECK(bit_depth >= 0)"),
            ("bitrate_bps", "INTEGER NOT NULL DEFAULT 0 CHECK(bitrate_bps >= 0)"),
            ("channels", "INTEGER NOT NULL DEFAULT 0 CHECK(channels >= 0)"),
        )
        for name, definition in additions:
            if name not in columns:
                connection.execute(f"ALTER TABLE tracks ADD COLUMN {name} {definition}")

    @classmethod
    def _normalize_playlist_positions(cls, connection: sqlite3.Connection, playlist_id: int) -> None:
        ids = [
            str(row["track_id"])
            for row in connection.execute(
                "SELECT track_id FROM playlist_tracks WHERE playlist_id = ? ORDER BY position",
                (playlist_id,),
            )
        ]
        cls._write_playlist_order(connection, playlist_id, ids)

    @staticmethod
    def _write_playlist_order(
        connection: sqlite3.Connection, playlist_id: int, track_ids: list[str]
    ) -> None:
        # Move all positions out of the unique range before writing the stable
        # final order, avoiding transient UNIQUE(playlist_id, position) clashes.
        connection.execute(
            "UPDATE playlist_tracks SET position = position + 1000000 WHERE playlist_id = ?",
            (playlist_id,),
        )
        for position, track_id in enumerate(track_ids):
            connection.execute(
                "UPDATE playlist_tracks SET position = ? WHERE playlist_id = ? AND track_id = ?",
                (position, playlist_id, track_id),
            )
