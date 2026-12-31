"""Folder membership is derived from normalized roots, not the tracks FK.

The FK names one custodian for SQLite. All matching roots cover the file even
when a nested source was added later or is temporarily offline.
"""
from collections import Counter
import logging
import os
import re
import sqlite3
from pathlib import Path


def install(db):
    if "recursive" not in {r["name"] for r in db.execute("PRAGMA table_info(folder_sources)")}:
        db.execute("ALTER TABLE folder_sources ADD COLUMN recursive INTEGER NOT NULL DEFAULT 1")
        db.execute("DELETE FROM library_meta WHERE key='folder_source_policy'")
    db.execute("""CREATE TABLE IF NOT EXISTS directory_watches(
        root TEXT REFERENCES folder_sources(path) ON DELETE CASCADE,
        path TEXT NOT NULL, PRIMARY KEY(root,path))""")
    if db.execute("SELECT 1 FROM sqlite_master WHERE name='watch_paths'").fetchone():
        db.execute("""INSERT OR IGNORE INTO directory_watches
            SELECT root,path FROM watch_paths WHERE root IN (SELECT path FROM folder_sources)""")
        db.execute("DROP TABLE watch_paths")
    db.execute("""CREATE TABLE IF NOT EXISTS individual_members(
        track_id TEXT PRIMARY KEY REFERENCES tracks ON DELETE CASCADE)""")
    db.execute("""INSERT OR IGNORE INTO individual_members SELECT track_id FROM tracks
        WHERE source_folder='qonic:individual-files'""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS remember_single AFTER INSERT ON tracks
        WHEN new.source_folder='qonic:individual-files' BEGIN
        INSERT OR IGNORE INTO individual_members VALUES(new.track_id);
        END""")
    db.execute("""CREATE TABLE IF NOT EXISTS local_files(
        track_id TEXT PRIMARY KEY REFERENCES tracks ON DELETE CASCADE, stamp TEXT NOT NULL)""")


def rules(db, individual):
    return dict(db.execute("""SELECT path,recursive FROM folder_sources
        WHERE path!=? ORDER BY path COLLATE NOCASE""", (individual,)))


def covers(root, recursive, path):
    parent = os.path.dirname(os.path.normcase(path))
    key = os.path.normcase(root)
    return parent == key or bool(recursive and parent.startswith(key.rstrip(os.sep) + os.sep))


def membership_counts(ruleset, paths):
    """Count visible physical paths once, including overlapping ancestors."""
    direct = Counter(os.path.dirname(os.path.normcase(path)) for path in paths)
    recursive = direct.copy()
    for folder, count in direct.items():
        # Walk directory boundaries only. Do not touch the filesystem here:
        # offline roots and missing placeholders have the same membership.
        parent = os.path.dirname(folder)
        while parent and parent != folder:
            recursive[parent] += count
            folder, parent = parent, os.path.dirname(parent)
    return {root: (recursive if depth else direct)[os.path.normcase(root)]
            for root, depth in ruleset.items()}


def offline_children(ruleset, root):
    """An accessible parent does not prove a nested source is mounted."""
    if not ruleset[root]:
        return ()
    prefix = os.path.normcase(root).rstrip(os.sep) + os.sep
    return tuple(path for path in ruleset if path != root
                 and os.path.normcase(path).startswith(prefix) and not Path(path).is_dir())


def confirmed_missing(path, ruleset):
    # Path.exists() also returns False on access errors. Those are not moves.
    try:
        path.stat()
    except FileNotFoundError:
        return all(Path(root).is_dir() for root in ruleset if covers(root, True, path))
    except OSError:
        pass
    return False


def limit_children(folder, children, recursive):
    # NTFS junctions are followed by os.walk even with followlinks=False.
    if not recursive:
        children.clear()
    else:
        children[:] = [name for name in children if not
                       ((Path(folder) / name).is_symlink() or
                        getattr(Path(folder) / name, "is_junction", lambda: False)())]


def plan(db, individual, path, recursive):
    roots = rules(db, individual)
    if path not in roots:
        raise ValueError("来源已变化，请重新选择")
    previous = roots.pop(path)
    retained, removed = {}, {}
    singles = {r[0] for r in db.execute("SELECT track_id FROM individual_members")}
    for key, file, owner in db.execute("SELECT track_id,file_path,source_folder FROM tracks"):
        if owner != path and not covers(path, previous, file):
            continue
        if recursive is not None and covers(path, recursive, file):
            continue
        other = owner if owner != path else next(
            (r for r, depth in roots.items() if covers(r, depth, file)), None)
        if other is None and key in singles:
            other = individual
        if other is None:
            removed[key] = file
        else:
            retained[key] = other
    return retained, removed


def change(repo, path, recursive, expected=None):
    with repo._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        keep, drop = plan(db, repo._INDIVIDUAL, path, recursive)
        if expected is not None and expected != (keep, drop):
            raise ValueError("歌曲范围已变化，请重新确认")
        db.executemany("UPDATE tracks SET source_folder=? WHERE track_id=? AND source_folder=?",
                       ((owner, key, path) for key, owner in keep.items()))
        # A saved queue must not follow a removed identity to a different file
        # at the same location, even if that directory is later added again.
        db.executemany("INSERT INTO retired VALUES(?, 'local:' || lower(hex(randomblob(16))))",
                       ((key,) for key in drop))
        db.executemany("DELETE FROM tracks WHERE track_id=?", ((key,) for key in drop))
        if drop:
            for row in db.execute("SELECT playlist_id FROM playlists"):
                repo._normalize_playlist_positions(db, row[0])
        if recursive is None:
            if db.execute("SELECT 1 FROM tracks WHERE source_folder=?", (path,)).fetchone():
                raise ValueError("仍有未核对的来源记录，已取消移除")
            db.execute("DELETE FROM folder_sources WHERE path=?", (path,))
        else:
            db.execute("UPDATE folder_sources SET recursive=? WHERE path=?", (recursive, path))
            if not recursive:
                db.execute("DELETE FROM directory_watches WHERE root=? AND path!=root", (path,))
        if recursive is not True:
            update_report(db, {path: True}, rules(db, repo._INDIVIDUAL))
    return len(keep), len(drop)


def update_report(db, scanned, active, added=None, moved=0, offline=(), failed=(), *, full=False):
    """Replace only diagnostics in the scanned scope, retaining unrelated alerts."""
    unlisted = 0
    unavailable = list(offline)
    errors = list(failed)
    previous = db.execute("SELECT value FROM library_meta WHERE key='report'").fetchone()
    if not full and previous and previous[0]:
        header, *paths = previous[0].splitlines()
        count = re.search(r"来源异常 ([0-9]+)", header)
        boundary = int(count[1]) if count else 0
        # Pre-v7 reports included at most ten failure paths. Only a complete
        # inventory can clear failures whose source is unknown.
        total = re.search(r"读取失败 ([0-9]+)", header)
        if total:
            unlisted = max(0, int(total[1]) - len(paths[boundary:]))
        unavailable.extend(path for path in paths[:boundary] if path in active
                           and (path not in scanned or added is None))
        for path in paths[boundary:]:
            if not any(covers(r, depth, path) for r, depth in scanned.items()):
                errors.append(path)
            elif added is None and any(covers(r, depth, path) for r, depth in active.items()):
                errors.append(path)
        if added is None:  # A scope reduction is not a scan.
            prefix = header.split(" · 来源异常 ")[0]
    elif added is None:
        return
    if added is not None:
        prefix = f"新增 {added} · 迁移 {moved}"
    summary = f"{prefix} · 来源异常 {len(unavailable)} · 读取失败 {len(errors) + unlisted}"
    db.execute("INSERT OR REPLACE INTO library_meta VALUES('report',?)",
               ("\n".join([summary, *unavailable, *errors]),))


def file_stamp(info):
    return f"{info.st_dev}:{info.st_ino}:{info.st_ctime_ns}"


def prime_local_files(repo, cancel):
    """Backfill unchanged v5 files off the UI thread without a scan or media reads."""
    try:
        with repo._connect() as db:
            rows = db.execute("""SELECT track_id,file_path,file_size,modified_ns
                FROM tracks LEFT JOIN local_files l USING(track_id) LEFT JOIN evidence e USING(track_id)
                WHERE source_folder!=? AND l.stamp IS NULL AND e.stamp IS NULL""",
                (repo._INDIVIDUAL,)).fetchall()
        for start in range(0, len(rows), 128):
            updates, unavailable = [], []
            for key, file, size, modified in rows[start:start + 128]:
                if cancel.is_set():
                    return
                try:
                    info = Path(file).stat()
                except OSError:
                    # A legacy source may already have moved. Keep its old ID
                    # available for recovery instead of guessing a new location.
                    unavailable.append((key, file))
                    continue
                if info.st_ino and (size, modified) == (info.st_size, info.st_mtime_ns):
                    updates.append((file_stamp(info), key, file, size, modified))
            if updates or unavailable:
                with repo._connect() as db:
                    db.executemany("""INSERT OR IGNORE INTO evidence(track_id,state,leader,preferred)
                        SELECT track_id,'unchecked',track_id,track_id FROM tracks
                        WHERE track_id=? AND file_path=?""", unavailable)
                    db.executemany("""INSERT OR IGNORE INTO local_files(stamp,track_id)
                        SELECT ?,track_id FROM tracks WHERE track_id=? AND file_path=?
                        AND file_size=? AND modified_ns=?""", updates)
    except sqlite3.Error:
        logging.getLogger(__name__).warning("Deferred legacy identity indexing", exc_info=True)


def reconcile_local_moves(repo, cancel, only=None):
    """Use unique filesystem identities before standard scans retire old paths.

    No tag reads or hashes. Cross-volume matching requires safe mode.
    """
    from collections import defaultdict
    from .safety import check

    ruleset = repo.source_rules()
    with repo._connect() as db:
        blocked = repo.blocked_keys(db)
        rows = db.execute("""SELECT track_id,file_path,coalesce(e.stamp,l.stamp),file_size,modified_ns,source_folder
            FROM tracks LEFT JOIN local_files l USING(track_id) LEFT JOIN evidence e USING(track_id)
            WHERE source_folder!=? AND coalesce(e.stamp,l.stamp) IS NOT NULL""",
                          (repo._INDIVIDUAL,)).fetchall()
    previous = defaultdict(list)
    for key, path, stamp, size, mtime, source in rows:
        check(cancel)
        if confirmed_missing(Path(path), ruleset) and source in ruleset:
            previous[stamp, size, mtime].append((key, path))
    if not previous:
        return
    matches = defaultdict(dict)
    # This pass establishes positive matches only. An unrelated offline
    # directory must not suppress a verified same-volume move elsewhere.
    for source, recursive in ruleset.items():
        for root, children, names in os.walk(source):
            limit_children(root, children, recursive)
            for name in names:
                check(cancel)
                path = Path(root) / name
                try:
                    if path.is_symlink() or repo._path_key(path) in blocked:
                        continue
                    stat = path.stat()
                except OSError:
                    continue
                identity = (file_stamp(stat), stat.st_size, stat.st_mtime_ns)
                if identity in previous and stat.st_nlink == 1:
                    matches[identity][path] = source
    with repo._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        for stamp, candidates in matches.items():
            check(cancel)
            if len(candidates) != 1 or len(previous[stamp]) != 1:
                continue
            key, old = previous[stamp][0]
            path, root = next(iter(candidates.items()))
            if only and not any(covers(only, ruleset.get(only, False), p) for p in (path, old)):
                continue
            if path.suffix.lower() != Path(old).suffix.lower() or Path(old).exists():
                continue
            db.execute("""UPDATE tracks SET file_path=?,source_folder=?,format_name=''
                WHERE track_id=? AND file_path=? AND NOT EXISTS
                (SELECT 1 FROM tracks WHERE file_path=?)""", (str(path), root, key, old, str(path)))
