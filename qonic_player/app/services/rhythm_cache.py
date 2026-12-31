from __future__ import annotations

from dataclasses import dataclass, replace
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import threading
import time

from qonic_player.domain.audio.rhythm import BeatTimeline, RHYTHM_ANALYSIS_VERSION
from qonic_player.domain.media.track import Track
from qonic_player.app.services.rhythm_phase12.backend import ResolvedRhythmBackend, timeline_from_payload
from qonic_player.app.services.rhythm_backend import LibrosaRhythmBackend
from qonic_player.app.services.rhythm_phase12.motion_adapter import VisualCalibration
from qonic_player.app.services.rhythm_phase12.source_identity import verify_source


def content_backend(backend_id):
    return backend_id in (ResolvedRhythmBackend.backend_id, LibrosaRhythmBackend.backend_id)


def _audio_digest(path):
    with Path(path).open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


@dataclass(frozen=True, slots=True)
class _FileIdentity:
    path: str
    size: int
    modified_ns: int


class RhythmAnalysisCache:
    """Independent additive cache; library and playback persistence stay untouched."""

    def __init__(self, database_path: str | Path) -> None:
        self._path = Path(database_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self._hits = 0
        self._misses = 0
        self._initialize()

    @property
    def diagnostic_snapshot(self) -> dict[str, int | str]:
        with self._lock:
            return {
                "database_path": str(self._path),
                "cache_hits": self._hits,
                "cache_misses": self._misses,
            }

    def load(self, track: Track, *, backend_id: str) -> BeatTimeline | None:
        identity = _file_identity(track)
        if identity is None:
            self._record_miss()
            return None
        with self._lock, closing(self._connect()) as connection:
            # Shortlist by size. On a unique candidate the existing full verification
            # below is the only content read, including after a move or rename.
            if content_backend(backend_id):
                candidates = connection.execute("""
                    SELECT DISTINCT source_sha256 FROM track_rhythm_analysis
                    WHERE file_size=? AND analysis_version=? AND backend_id=?
                    AND source_sha256!='' LIMIT 2
                """, (identity.size, RHYTHM_ANALYSIS_VERSION, backend_id)).fetchall()
                if not candidates:
                    self._misses += 1
                    return None
                try:
                    digest = candidates[0][0] if len(candidates) == 1 else _audio_digest(identity.path)
                except OSError:
                    self._misses += 1
                    return None
                key = "source_sha256=?"
                params = (digest,)
            else:
                key = "track_id=? AND file_path=? AND modified_ns=?"
                params = (track.track_id, identity.path, identity.modified_ns)
            row = connection.execute(
                f"""
                SELECT tempo_bpm, beat_times_json, confidence,
                       analysis_duration_seconds, timeline_duration_seconds,
                       phase_origin_seconds, rhythm_active_from_seconds, resolved_grid_json,
                       modified_ns, source_sha256
                FROM track_rhythm_analysis
                WHERE {key} AND file_size=? AND analysis_version=? AND backend_id=?
                ORDER BY analyzed_at DESC LIMIT 1
                """,
                (*params, identity.size, RHYTHM_ANALYSIS_VERSION, backend_id),
            ).fetchone()
            if row is None:
                self._misses += 1
                return None
            try:
                payload = json.loads(row[7])
                if backend_id == ResolvedRhythmBackend.backend_id:
                    if (not _grid_identity_matches(payload, replace(identity, modified_ns=row[8]))
                            or payload["source_audio_sha256"] != row[9]):
                        raise ValueError("Resolved grid source identity mismatch")
                    # The stored grid is immutable. Rebind only the presentation copy
                    # to the observed timestamp, subject to the digest check below.
                    payload["source_modified_ns"] = identity.modified_ns
                    result = timeline_from_payload(track.track_id, payload, row[3])
                    if result.beat_times_seconds != tuple(json.loads(row[1])):
                        raise ValueError("Resolved grid and cached timeline disagree")
                    # Verify after the SQL read and validation, not before them.
                    verified = _verify_grid_source(track, payload, identity)
                    if verified is None:
                        raise ValueError("Resolved grid content identity mismatch")
                    result = replace(result, verified_source=verified)
                else:
                    result = BeatTimeline(
                        track_id=track.track_id,
                        backend_id=backend_id,
                        beat_times_seconds=tuple(json.loads(row[1])),
                        average_tempo_bpm=row[0],
                        confidence=row[2],
                        analysis_duration_seconds=row[3],
                        timeline_duration_seconds=row[4],
                        phase_origin_seconds=row[5],
                        rhythm_active_from_seconds=row[6],
                        resolved_grid=None,
                    )
                    if content_backend(backend_id):
                        token = verify_source(identity.path, row[9], identity.size)
                        if token is None or _file_identity(track) != identity:
                            raise ValueError("Audio changed since analysis")
                        result = replace(result, verified_source=token)
            except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
                self._misses += 1
                return None
            self._hits += 1
            return result

    def store(self, track: Track, result: BeatTimeline) -> bool:
        return self.store_for_delivery(track, result) is not None

    def store_for_delivery(
        self, track: Track, result: BeatTimeline, *, expected_source=None
    ) -> BeatTimeline | None:
        """Return the exact verified result for queued delivery, or reject it."""
        identity = _file_identity(track)
        if identity is None or result.track_id != track.track_id or result.provisional:
            return None
        if result.backend_id == ResolvedRhythmBackend.backend_id:
            if not _grid_identity_matches(result.resolved_grid, identity):
                return None
            try:
                validated = timeline_from_payload(track.track_id, result.resolved_grid,
                                                  result.analysis_duration_seconds)
                if validated.beat_times_seconds != result.beat_times_seconds:
                    return None
                result = validated
            except (TypeError, ValueError, KeyError, AttributeError, OverflowError):
                return None
        digest = ""
        if result.resolved_grid:
            digest = result.resolved_grid["source_audio_sha256"]
        elif content_backend(result.backend_id):
            try:
                digest = _audio_digest(identity.path)
            except OSError:
                return None
        with self._lock, closing(self._connect()) as connection:
            with connection:
                # v4 has a single track_id PK. Keep existing rows in place and
                # allocate a separate slot if a group switches physical sources.
                slot = track.track_id
                if digest:
                    existing = connection.execute("""
                        SELECT track_id FROM track_rhythm_analysis WHERE source_sha256=?
                        AND backend_id=? AND analysis_version=? AND file_size=? LIMIT 1""",
                        (digest, result.backend_id, result.analysis_version, identity.size)).fetchone()
                    if existing:
                        slot = existing[0]
                    elif connection.execute(
                        "SELECT 1 FROM track_rhythm_analysis WHERE track_id=? AND source_sha256!=''",
                        (slot,),
                    ).fetchone():
                        slot = f"source:{result.backend_id}:{result.analysis_version}:{digest}"
                connection.execute(
                    """
                INSERT INTO track_rhythm_analysis (
                    track_id, file_path, file_size, modified_ns, analysis_version,
                    backend_id, tempo_bpm, beat_times_json, confidence,
                    analyzed_at, analysis_duration_seconds,
                    beat_interval_seconds, beat_offset_seconds,
                    timeline_duration_seconds, detected_beat_times_json,
                    phase_origin_seconds, rhythm_active_from_seconds, resolved_grid_json, source_sha256
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(track_id) DO UPDATE SET
                    file_path=excluded.file_path,
                    file_size=excluded.file_size,
                    modified_ns=excluded.modified_ns,
                    analysis_version=excluded.analysis_version,
                    backend_id=excluded.backend_id,
                    tempo_bpm=excluded.tempo_bpm,
                    beat_times_json=excluded.beat_times_json,
                    confidence=excluded.confidence,
                    analyzed_at=excluded.analyzed_at,
                    analysis_duration_seconds=excluded.analysis_duration_seconds,
                    beat_interval_seconds=excluded.beat_interval_seconds,
                    beat_offset_seconds=excluded.beat_offset_seconds,
                    timeline_duration_seconds=excluded.timeline_duration_seconds,
                    detected_beat_times_json=excluded.detected_beat_times_json,
                    phase_origin_seconds=excluded.phase_origin_seconds,
                    rhythm_active_from_seconds=excluded.rhythm_active_from_seconds,
                    resolved_grid_json=excluded.resolved_grid_json,
                    source_sha256=excluded.source_sha256
                    """,
                    (
                        slot,
                        identity.path,
                        identity.size,
                        identity.modified_ns,
                        result.analysis_version,
                        result.backend_id,
                        result.average_tempo_bpm,
                        json.dumps(result.beat_times_seconds, separators=(",", ":")),
                        result.confidence,
                        int(time.time()),
                        result.analysis_duration_seconds,
                        0.0,
                        0.0,
                        result.timeline_duration_seconds,
                        "[]",
                        result.phase_origin_seconds,
                        result.rhythm_active_from_seconds,
                        json.dumps(result.resolved_grid, separators=(",", ":"), allow_nan=False),
                        digest,
                    ),
                )
                if result.backend_id == ResolvedRhythmBackend.backend_id:
                    # The write is still uncommitted: roll back if the source changed.
                    verified = _verify_grid_source(track, result.resolved_grid, identity)
                    if verified is None:
                        connection.rollback()
                        return None
                    result = replace(result, verified_source=verified)
                elif digest:
                    token = verify_source(identity.path, digest, identity.size)
                    if (token is None or _file_identity(track) != identity
                            or (expected_source is not None and token != expected_source)):
                        connection.rollback()
                        return None
                    result = replace(result, verified_source=token)
        return result

    def _initialize(self) -> None:
        with closing(self._connect()) as connection:
            with connection:
                # DDL and digest migration must succeed or roll back together.
                connection.execute("BEGIN IMMEDIATE")
                connection.execute(
                    """
                CREATE TABLE IF NOT EXISTS track_rhythm_analysis (
                    track_id TEXT PRIMARY KEY,
                    file_path TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    modified_ns INTEGER NOT NULL,
                    analysis_version INTEGER NOT NULL,
                    backend_id TEXT NOT NULL,
                    tempo_bpm REAL NOT NULL,
                    beat_times_json TEXT NOT NULL,
                    confidence REAL NOT NULL,
                    analyzed_at INTEGER NOT NULL,
                    analysis_duration_seconds REAL NOT NULL
                )
                    """
                )
                columns = {
                    str(row[1])
                    for row in connection.execute(
                        "PRAGMA table_info(track_rhythm_analysis)"
                    )
                }
                additions = {
                    "source_sha256": "TEXT NOT NULL DEFAULT ''",
                    "beat_interval_seconds": "REAL NOT NULL DEFAULT 0",
                    "beat_offset_seconds": "REAL NOT NULL DEFAULT 0",
                    "timeline_duration_seconds": "REAL NOT NULL DEFAULT 0",
                    "detected_beat_times_json": "TEXT NOT NULL DEFAULT '[]'",
                    "phase_origin_seconds": "REAL NOT NULL DEFAULT 0",
                    "rhythm_active_from_seconds": "REAL NOT NULL DEFAULT 0",
                    "resolved_grid_json": "TEXT NOT NULL DEFAULT 'null'",
                }
                for name, declaration in additions.items():
                    if name not in columns:
                        connection.execute(
                            f"ALTER TABLE track_rhythm_analysis ADD COLUMN {name} {declaration}"
                        )

                if "source_sha256" not in columns:
                    # Old resolved grids carry a verifiable digest. Unhashed
                    # legacy rows cannot establish compatibility after moves.
                    for key, raw in connection.execute(
                        "SELECT track_id,resolved_grid_json FROM track_rhythm_analysis WHERE backend_id=?",
                        (ResolvedRhythmBackend.backend_id,),
                    ):
                        try:
                            sha = json.loads(raw)["source_audio_sha256"]
                        except (ValueError, KeyError, TypeError):
                            continue
                        if isinstance(sha, str) and len(sha) == 64:
                            connection.execute("UPDATE track_rhythm_analysis SET source_sha256=? WHERE track_id=?",
                                               (sha, key))
                connection.execute("""CREATE INDEX IF NOT EXISTS rhythm_content ON track_rhythm_analysis(
                    file_size,analysis_version,backend_id,source_sha256)""")
                connection.execute("""CREATE TABLE IF NOT EXISTS rhythm_calibration(
                    source_sha256 TEXT, backend_id TEXT, analysis_version INTEGER,
                    rate REAL, parity INTEGER, phase_ms INTEGER, av_ms INTEGER,
                    PRIMARY KEY(source_sha256,backend_id,analysis_version))""")

    @staticmethod
    def _calibration_key(timeline):
        if timeline.verified_source is None or not timeline.resolved_grid:
            return None
        return (timeline.resolved_grid["source_audio_sha256"], timeline.backend_id, timeline.analysis_version)

    def calibration(self, timeline):
        key = self._calibration_key(timeline)
        if key is None:
            return VisualCalibration()
        try:
            with closing(sqlite3.connect(self._path, timeout=.005)) as db:
                row = db.execute("""SELECT rate,parity,phase_ms,av_ms FROM rhythm_calibration
                    WHERE source_sha256=? AND backend_id=? AND analysis_version=?""", key).fetchone()
                return VisualCalibration(*row) if row else VisualCalibration()
        except (sqlite3.Error, ValueError, TypeError):
            return VisualCalibration()

    def save_calibration(self, timeline, calibration):
        key = self._calibration_key(timeline)
        if key is None:
            return False
        try:
            with closing(sqlite3.connect(self._path, timeout=.005)) as db, db:
                if calibration == VisualCalibration():
                    db.execute("""DELETE FROM rhythm_calibration WHERE source_sha256=?
                        AND backend_id=? AND analysis_version=?""", key)
                else:
                    db.execute("""INSERT OR REPLACE INTO rhythm_calibration VALUES(?,?,?,?,?,?,?)""",
                               (*key, calibration.rate, calibration.parity, calibration.phase_ms, calibration.av_ms))
            return True
        except sqlite3.Error:
            return False

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self._path, timeout=5.0)

    def _record_miss(self) -> None:
        with self._lock:
            self._misses += 1


def _file_identity(track: Track) -> _FileIdentity | None:
    path = Path(track.file_path)
    try:
        stat = path.stat()
        return _FileIdentity(str(path.resolve()), stat.st_size, stat.st_mtime_ns)
    except OSError:
        return None


def _grid_identity_matches(payload, identity):
    return (isinstance(payload, dict)
            and payload.get("source_file_size") == identity.size
            and payload.get("source_modified_ns") == identity.modified_ns)


def _verify_grid_source(track, payload, identity):
    if not _grid_identity_matches(payload, identity):
        return None
    try:
        path = Path(track.file_path)
        if str(path.resolve()) != identity.path:
            return None
        token = verify_source(path, payload["source_audio_sha256"], identity.size)
        # Compare pathname stat with pathname stat only; the handle token
        # independently identifies the bytes that were hashed.
        if token is not None and _file_identity(track) == identity:
            return token
    except OSError:
        pass
    return None
