"""Sparse preferences by logical song. The audio and linked originals stay read-only."""
from __future__ import annotations

from concurrent.futures import CancelledError
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import time

from PySide6.QtCore import QStorageInfo
from PySide6.QtGui import QImage

from qonic_player.app.services.rhythm_phase12 import source_identity

from .lyrics import LyricsDocument

_DIGEST_LIMIT = 128
_FILETIME_UNIX_EPOCH = 116444736000000000  # 100 ns units since 1601


def install(db):
    # An explicit user link to a cache file protects the original even after unlink.
    db.execute("CREATE TABLE IF NOT EXISTS protected_cache_files(path TEXT PRIMARY KEY)")
    db.execute("""CREATE TABLE IF NOT EXISTS song_resources(
        track_id TEXT PRIMARY KEY REFERENCES tracks ON DELETE CASCADE,
        lyrics TEXT NOT NULL DEFAULT '', cover TEXT NOT NULL DEFAULT '',
        preview TEXT NOT NULL DEFAULT '', visual TEXT NOT NULL DEFAULT '{}')""")
    db.execute("""CREATE TABLE IF NOT EXISTS lyric_sources(
        owner TEXT REFERENCES song_resources ON DELETE CASCADE,
        audio_sha256 TEXT NOT NULL, PRIMARY KEY(owner,audio_sha256))""")


def _owner(db, key):
    # A merge never overwrites a member's old choices. Keep this mapping even
    # when safety is paused. A split makes the original preferences visible.
    row = db.execute("""SELECT coalesce(e.leader,t.track_id) FROM tracks t
        LEFT JOIN evidence e USING(track_id) WHERE t.track_id=?""", (key,)).fetchone()
    return row[0] if row else ""


def get(repo, track_id):
    with repo._connect() as db:
        owner = _owner(db, track_id)
        row = db.execute("SELECT * FROM song_resources WHERE track_id=?", (owner,)).fetchone()
    result = dict(owner=owner, visual={}, lyrics="", cover="", preview="")
    if row:
        result.update(dict(row))
        try:
            visual = json.loads(row["visual"])
        except (ValueError, TypeError):
            visual = {}
        result["visual"] = visual if isinstance(visual, dict) else {}
    return result


def save_visual(repo, owner, overrides):
    with repo._connect() as db:
        # The UI flushes a pending slider gesture at source handoff. Never
        # stall that event behind a long scan transaction.
        db.execute("PRAGMA busy_timeout=5")
        db.execute("BEGIN IMMEDIATE")
        if not owner or _owner(db, owner) != owner:
            raise ValueError("歌曲归属已变化，请重新打开外观设置")
        db.execute("""INSERT INTO song_resources(track_id,visual) VALUES(?,?)
            ON CONFLICT(track_id) DO UPDATE SET visual=excluded.visual""",
                   (owner, json.dumps(overrides, allow_nan=False)))
    return True


def _cover(cache, path):
    if path.suffix.lower() not in {".png", ".jpg", ".jpeg", ".webp"} or not path.is_file():
        return ""
    try:
        with path.open("rb") as handle:
            data = handle.read(cache.MAX_ARTWORK_BYTES + 1)
        if len(data) > cache.MAX_ARTWORK_BYTES or QImage.fromData(data).isNull():
            return ""
        mime = {".png": "image/png", ".webp": "image/webp"}.get(path.suffix.lower(), "image/jpeg")
        return cache.store(data, mime)
    except OSError:
        return ""


def refresh_cover(repo, track_id, cache):
    record = get(repo, track_id)
    if not record["cover"]:
        return ""
    with cache.defer_cleanup():
        cached = _cover(cache, Path(record["cover"]))
        if cached != record["preview"]:
            with repo._connect() as db:
                db.execute("""UPDATE song_resources SET preview=?
                    WHERE track_id=? AND cover=?""", (cached, record["owner"], record["cover"]))
        return cached


def _manual(reader, path):
    try:
        if path.is_file() and path.stat().st_size <= 4 * 1024 * 1024:
            raw = reader._read_text(path)
            if "\x00" not in raw:
                return reader.parse(raw, source="manual")
    except (OSError, ValueError, RecursionError):
        pass
    return LyricsDocument()


def _check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise CancelledError


def _audio_token(stream):
    # Bind the token to the actual stream being hashed. If the optional handle
    # probe is unavailable, re-read all bytes every time without caching.
    try:
        return source_identity._handle_signature(stream)
    except (AttributeError, OSError):
        return None


def _cacheable(path, token):
    if not token or not token[2] or not token[5]:
        return False
    if token[0] == "win32":
        if bytes(QStorageInfo(str(path)).fileSystemType()) not in (b"NTFS", b"ReFS"):
            return False
        changed_ns = (token[5] - _FILETIME_UNIX_EPOCH) * 100
    elif token[0] == "posix":
        changed_ns = token[5]  # POSIX ctime, not creation time
    else:
        return False
    # Two writes can share one filesystem clock tick, including on NTFS.
    # Do not retain a digest from that window, even if hashing took a while.
    return time.time_ns() - changed_ns >= 1_000_000_000


def _stamp(info):
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def _hash_audio(stream, cancel):
    digest = hashlib.sha256()
    buffer = bytearray(256 * 1024)
    view = memoryview(buffer)
    while True:
        _check_cancel(cancel)
        count = stream.readinto(buffer)
        if not count:
            return digest.hexdigest()
        digest.update(view[:count])


def _audio_digest(track, digests=None, cancel=None):
    """Use only verified, service-local content hashes. Never trust path/mtime alone."""
    _check_cancel(cancel)
    try:
        path = Path(track.file_path)
        with path.open("rb") as stream:
            before = _stamp(os.fstat(stream.fileno()))
            token = _audio_token(stream)
            reuse = digests is not None and _cacheable(path, token)
            digest = digests.get(token) if reuse else None
            if not digest:
                digest = _hash_audio(stream, cancel)
                if stream.tell() != before[2]:
                    return ""
            _check_cancel(cancel)
            if token:
                if _audio_token(stream) != token or source_identity.probe_source(path) != token:
                    return ""
            elif before != _stamp(os.fstat(stream.fileno())) or before != _stamp(path.stat()):
                return ""
        _check_cancel(cancel)
        if reuse:
            digests[token] = digest
            digests.move_to_end(token)
            if len(digests) > _DIGEST_LIMIT:
                digests.popitem(last=False)
        return digest
    except OSError:
        return ""


def read_lyrics(repo, track, reader, *, digests=None, cancel=None):
    _check_cancel(cancel)
    resource = get(repo, track.track_id)
    if resource["lyrics"]:
        doc = _manual(reader, Path(resource["lyrics"]))
        if any(line.text.strip() for line in doc.lines):
            if doc.is_synced:
                digest = _audio_digest(track, digests, cancel)
                _check_cancel(cancel)
                # The song may have been regrouped or unlinked during the read.
                # Recheck both ownership and permission in one current snapshot.
                with repo._connect() as db:
                    row = db.execute(
                        """SELECT EXISTS(SELECT 1 FROM lyric_sources WHERE owner=s.track_id
                                         AND audio_sha256=?)
                           FROM tracks t LEFT JOIN evidence e USING(track_id)
                           JOIN song_resources s ON s.track_id=coalesce(e.leader,t.track_id)
                           WHERE t.track_id=? AND s.track_id=? AND s.lyrics=?""",
                        (digest, track.track_id, resource["owner"], resource["lyrics"])).fetchone()
                if not row:
                    return LyricsDocument()
                if not digest or not row[0]:
                    lines = tuple(replace(line, timestamp_ms=None) for line in doc.lines)
                    return replace(doc, lines=lines, offset_ms=0, needs_confirmation=True)
            return doc
    _check_cancel(cancel)
    return reader.read(track.file_path)


def link(repo, track, owner, kind, path, reader, cache, *, digests=None, cancel=None):
    """Background operation. Validate the replacement before retiring a good link."""
    if kind not in ("cover", "lyrics", "sync"):
        raise ValueError("未知资源类型")
    preview = digest = ""
    with cache.defer_cleanup():
        if path:
            if kind == "cover":
                preview = _cover(cache, path)
                if not preview:
                    raise ValueError("封面不可用，请选择 16 MB 以内的 PNG、JPEG 或 WebP 图片")
            else:
                doc = _manual(reader, path)
                if not any(line.text.strip() for line in doc.lines):
                    raise ValueError("无法读取歌词，请检查文件格式和内容")
                if doc.is_synced:
                    digest = _audio_digest(track, digests, cancel)
                    if kind == "sync" and not digest:
                        raise ValueError("音源不可读，暂时无法确认同步")
        _check_cancel(cancel)
        value = str(path) if path else ""
        with repo._connect() as db:
            db.execute("BEGIN IMMEDIATE")
            if not owner or _owner(db, track.track_id) != owner:
                raise ValueError("歌曲归属已变化，请重新选择")
            if path and cache.contains(path):
                db.execute("INSERT OR IGNORE INTO protected_cache_files VALUES(?)", (value,))
            db.execute("INSERT OR IGNORE INTO song_resources(track_id) VALUES(?)", (owner,))
            if kind == "cover":
                db.execute("UPDATE song_resources SET cover=?,preview=? WHERE track_id=?",
                           (value, preview, owner))
            elif kind == "lyrics":
                db.execute("UPDATE song_resources SET lyrics=? WHERE track_id=?", (value, owner))
                db.execute("DELETE FROM lyric_sources WHERE owner=?", (owner,))
            elif not value or db.execute("SELECT lyrics FROM song_resources WHERE track_id=?",
                                         (owner,)).fetchone()[0] != value:
                raise ValueError("歌词关联已变化")
            if digest:
                db.execute("INSERT OR IGNORE INTO lyric_sources VALUES(?,?)", (owner, digest))
    return owner


def members(repo, owner):
    with repo._connect() as db:
        rows = db.execute("""SELECT e.track_id, t.file_path, t.format_name, e.state, e.preferred
            FROM tracks t JOIN evidence e USING(track_id) WHERE e.leader=?
            ORDER BY e.preferred=e.track_id DESC,t.file_path""", (owner,)).fetchall()
    return [dict(key=key, path=path, format=fmt, ready=state == "ready", preferred=key == default)
            for key,path,fmt,state,default in rows] if len(rows)>1 else []
