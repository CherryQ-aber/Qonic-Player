"""Host-side identity and replay policy for the v1 media capability."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re
import sqlite3

from qonic_extension_api import Media
from qonic_extension_api.activity import media_text
from qonic_player.library import safety, sources


def opaque(*parts):
    return sha256("\0".join(map(str, parts)).encode("utf-8", "replace")).hexdigest()[:40]


def clean(label):
    text = " ".join(str(label or "").split())[:512]
    if not media_text(text):
        return ""
    return text


@dataclass(frozen=True, slots=True)
class Identity:
    key: str
    ref: str = ""
    source: str = "local"
    physical: str = ""

    def describe(self, track):
        if not self.ref:
            return None
        if self.source == "netease":
            return Media(self.ref, self.source)
        return Media(self.ref, "local", clean(track.title), clean(track.artist))


def online_identity(item, scope):
    """One recording across quality choices and list occurrences. No account identifier."""
    ref = getattr(item, "recording", None)
    if (not ref or ref.provider_id != "netease" or not getattr(item, "checkable", False)
            or ref.scope and ref.scope[:32] != scope):
        return None
    key = "n." + opaque("netease", ref.provider_item_id, ref.recording_version)
    # An occurrence is session-random. Don't let a subsequent login or public
    # offer resurrect a private selection. Never store any part of the scope.
    handle = key if not ref.scope else "s." + opaque(key, scope)
    return Identity(key, handle, "netease", handle)


def _physical(stamp, size, modified):
    return "f." + opaque("file", stamp, size, modified)


def _local_key(info, row, track):
    # Prefer the same physical proof before and after a Safe-mode scan.
    # A changed file at the old path must never inherit a queued observation.
    if track.file_size_bytes and track.file_size_bytes != info.st_size:
        return ""
    stamp = sources.file_stamp(info)
    if row:
        if (os.path.normcase(row["file_path"]) != os.path.normcase(track.file_path)
                or (row["file_size"], row["modified_ns"]) != (info.st_size, info.st_mtime_ns)
                or row["stamp"] and row["stamp"] != stamp
                or row["state"] not in (None, "ready", "unchecked")):
            return ""
        if row["leader_stamp"] and row["digest"] and row["state"] == "ready":
            return _physical(row["leader_stamp"], row["leader_size"], row["leader_modified"])
    elif not track.file_size_bytes:
        return ""
    if info.st_ino:
        return _physical(stamp, info.st_size, info.st_mtime_ns)
    if row and row["digest"] and row["state"] == "ready" and row["stamp"] == stamp:
        return "d." + opaque("verified", row["digest"])
    return ""


def identify(repository, track, uncertain):
    """Delivery thread only. A missing proof cannot merge or resolve two songs."""
    physical = ""
    try:
        path = Path(track.file_path)
        if not path.is_absolute() or path.drive.startswith("\\\\"):
            return Identity(uncertain)
        # A failed catalog lookup does not discard evidence of a file replacement.
        info = path.stat()
        physical = _physical(sources.file_stamp(info), info.st_size, info.st_mtime_ns)
        with repository._connect() as db:
            row = db.execute("""SELECT t.file_path,t.file_size,t.modified_ns,coalesce(e.stamp,l.stamp) AS stamp,
                    e.state,e.digest,leader.stamp AS leader_stamp,
                    origin.file_size AS leader_size,origin.modified_ns AS leader_modified
                FROM tracks t LEFT JOIN evidence e USING(track_id) LEFT JOIN local_files l USING(track_id)
                LEFT JOIN evidence leader ON e.leader=leader.track_id AND leader.digest=e.digest
                    AND leader.state='ready' AND leader.track_id!=t.track_id
                    AND (SELECT value FROM library_meta WHERE key='mode')='safe'
                LEFT JOIN tracks origin ON leader.track_id=origin.track_id
                WHERE t.track_id=?""", (track.track_id,)).fetchone()
        key = _local_key(info, row, track)
    except (OSError, ValueError, sqlite3.Error):
        key = ""
    if not key:
        return Identity(uncertain, physical=physical)
    # The optional row key speeds up direct lookup. It is never sufficient
    # on its own; the physical proof must still match before replay.
    hint = track.track_id.removeprefix("local:")
    if not re.fullmatch(r"[a-f0-9]{32,64}", hint):
        hint = opaque("row", track.track_id)
    return Identity(key, key + "." + hint, physical=physical)


def _candidates(repository, handle, queue):
    kind, _, hint = handle.split(".")
    for track in queue:
        if track.file_path and (track.track_id.removeprefix("local:") == hint
                                or opaque("row", track.track_id) == hint):
            yield track.track_id, track
    direct = "local:" + hint
    yield direct, None
    # Search existing evidence after a library move. Do not revisit every
    # file on disk or calculate new content hashes.
    with repository._connect() as db:
        rows = db.execute("""SELECT t.track_id,e.digest,coalesce(e.stamp,l.stamp),t.file_size,t.modified_ns
            FROM tracks t LEFT JOIN evidence e USING(track_id) LEFT JOIN local_files l USING(track_id)
            WHERE e.state IS NULL OR e.state IN ('ready','unchecked')""")
        for row, digest, stamp, size, changed in rows:
            if row != direct and (opaque("row", row) == hint
                                  or kind == "d" and digest and opaque("verified", digest) == handle.split(".")[1]
                                  or kind == "f" and stamp and opaque("file", stamp, size, changed) == handle.split(".")[1]):
                yield row, None


def resolve_local(service, media, queue, *, artwork=True):
    """Background-only lookup. Never return a path to an extension or its scene."""
    from qonic_player.errors.errors import PlaybackError
    if not media or media.source != "local" or not re.fullmatch(r"[fd]\.[a-f0-9]{40}\.[a-f0-9]{32,64}", media.ref):
        return None, ""
    repository = service.repository
    candidates = _candidates(repository, media.ref, queue)
    try:
        for key, fallback in candidates:
            record = repository.track_by_id(key)
            if not record and not fallback:
                continue
            try:
                track = safety.resolve(repository, record.track if record else fallback)
                if identify(repository, track, "").key != media.ref.rsplit(".", 1)[0]:
                    continue
                cover = service.resolve_library_track_artwork(record) if artwork and record else ""
                return track, cover
            except (OSError, PlaybackError, ValueError):
                continue
    finally:
        candidates.close()
    return None, ""


def resolve_online(controller, media):
    """Only already-present live offers. No network lookup or online cache access."""
    online = controller.online
    if not online or media.source != "netease":
        return None
    denied = getattr(online, "row_outcomes", {})
    for track in controller.queue_snapshot.tracks:
        if (track.file_path or not track.track_id.startswith("provider:netease:")
                or track.track_id in denied):
            continue
        try:
            item = online.item_for(track.track_id)
        except (LookupError, OSError, ValueError, RuntimeError):
            # A retired session may no longer supply even a cached offer.
            return None
        identity = online_identity(item, online._scope)
        if identity and identity.ref == media.ref and item.recording.queue_id == track.track_id:
            return track
    return None


def current_captions(controller, card, track):
    """Return only an admitted public recording's live captions. Never archive them."""
    online = controller.online
    lease = getattr(online, "active", None)
    item = getattr(online, "active_item", None)
    if (not lease or not item or lease.source.scope or lease.source != item.recording
            or lease.source.queue_id != track.track_id or controller.current_track != track):
        return {}
    entry = online.sources.get("netease")
    identity = online_identity(item, online._scope)
    if not entry or not identity or identity.ref != card.ref:
        return {}
    try:
        if not entry[1].is_current(lease):
            return {}
    except (LookupError, OSError, ValueError, RuntimeError):
        return {}
    return dict(title=clean(item.title), artist=clean(item.artist))


def replay(controller, track):
    """Use the existing queue for a matching track; append a missing local song."""
    queue = controller.queue_snapshot.tracks
    index = next((i for i, x in enumerate(queue) if x.track_id == track.track_id), None)
    if index is not None and os.path.normcase(queue[index].file_path) != os.path.normcase(track.file_path):
        # A reused queue row must never substitute another file for the verified one.
        return False
    if index is None:
        if not track.file_path or not controller.add_tracks((track,)):
            return False
        index = next((i for i, x in enumerate(controller.queue_snapshot.tracks)
                      if x.track_id == track.track_id), None)
        if index is None:
            return False
    if track.file_path and controller.current_track and controller.current_track.track_id == track.track_id:
        if controller.can_seek:
            controller.seek(0)
    # Online admission is ALWAYS a fresh normal request, even for the current row.
    if not track.file_path:
        return bool(controller.online.request(track, True))
    controller.play_queue_index(index)
    return True
