"""Reconcile a complete inventory before publishing any change to the library."""
import hashlib
import os
import re
import sqlite3
import uuid
from collections import defaultdict
from concurrent.futures import CancelledError
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from qonic_player.app.services.local_media_importer import LocalMediaImporter
from qonic_player.errors.errors import PlaybackError
from qonic_player.library.models import ScanResult
from qonic_player.library import sources


def backup_before_upgrade(db, path, version):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='tracks'").fetchone():
        return
    row = db.execute("SELECT value FROM library_meta WHERE key='schema_version'").fetchone() if db.execute(
        "SELECT 1 FROM sqlite_master WHERE name='library_meta'").fetchone() else None
    old = int(row[0]) if row else 0
    if old > version:
        raise ValueError("音乐库版本高于当前程序支持的版本")
    if old == version:
        return
    prefix = f"{path.name}.pre-v{old}-"
    previous = sorted(p for p in path.parent.glob(prefix + "????????-??????-??????.bak")
                      if p.stem[len(prefix):].replace("-", "").isdigit())
    target = path.with_name(prefix + datetime.now().strftime("%Y%m%d-%H%M%S-%f") + ".bak")
    with closing(sqlite3.connect(target)) as copy:
        db.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("音乐库备份校验失败")
    for stale in previous[:-1]:
        try:
            stale.unlink()
        except PermissionError:
            # A restore may still have the oldest snapshot open on Windows.
            pass


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS evidence(
        track_id TEXT PRIMARY KEY REFERENCES tracks ON DELETE CASCADE,
        digest TEXT, state TEXT NOT NULL, leader TEXT NOT NULL, preferred TEXT NOT NULL,
        pending TEXT, confirmed TEXT, stamp TEXT)""")
    db.execute("""CREATE TABLE IF NOT EXISTS kept_placeholders(
        track_id TEXT PRIMARY KEY REFERENCES tracks ON DELETE CASCADE, state TEXT NOT NULL)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS clear_placeholder AFTER UPDATE OF state ON evidence
        WHEN old.state != new.state BEGIN
        DELETE FROM kept_placeholders WHERE track_id=new.track_id;
        END""")
    db.execute("CREATE TABLE IF NOT EXISTS retired(track_id TEXT PRIMARY KEY, successor TEXT NOT NULL)")
    db.execute("CREATE INDEX IF NOT EXISTS members ON evidence(leader)")
    db.execute("""CREATE TABLE IF NOT EXISTS decisions(
        pair TEXT PRIMARY KEY, evidence TEXT, action TEXT)""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS dissolve AFTER DELETE ON evidence
        WHEN old.track_id IN (old.leader,old.preferred) BEGIN
        UPDATE evidence SET leader=track_id, preferred=track_id WHERE leader=old.leader;
        END""")


def mode(db):
    row = db.execute("SELECT value FROM library_meta WHERE key='mode'").fetchone()
    return row[0] if row else ""


def path_id(db, track):
    row = db.execute("SELECT track_id FROM tracks WHERE file_path=?", (track.file_path,)).fetchone()
    if row:
        return row[0]
    key = track.track_id
    while True:
        successor = db.execute("SELECT successor FROM retired WHERE track_id=?", (key,)).fetchone()
        if successor:
            key = successor[0]
            continue
        occupied = db.execute("SELECT file_path FROM tracks WHERE track_id=?", (key,)).fetchone()
        if not occupied or os.path.normcase(occupied[0]) == os.path.normcase(track.file_path):
            return key
        key = "local:" + uuid.uuid5(uuid.NAMESPACE_URL, key + occupied[0]).hex


def check(cancel):
    if cancel.is_set():
        raise CancelledError()


def signature(path):
    info = path.stat()
    return info.st_size, info.st_mtime_ns, sources.file_stamp(info)


def digest(path, cancel):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            check(cancel)
            result.update(chunk)
    return result.hexdigest()


def scan(repo, reader, cancel, progress, paths=(), relocate=None, only=None):
    rules = repo.source_rules()
    roots = {only: rules[only]} if only else rules
    with repo._connect() as db:
        blocked = repo.blocked_keys(db)
        old = {Path(r["file_path"]): r for r in db.execute(
            "SELECT t.*,e.digest,e.state,e.pending,e.stamp FROM tracks t LEFT JOIN evidence e USING(track_id)")}
    files = {p: repo._INDIVIDUAL for p, r in old.items() if r["source_folder"] == repo._INDIVIDUAL}
    if only:
        files.clear()
    files.update({Path(p).resolve(): repo._INDIVIDUAL for p in paths})
    if relocate:
        target = relocate[1].resolve()
        if target in old and old[target]["track_id"] != relocate[0]:
            raise ValueError("目标已入库，请先核对并移除目标记录")
        # Confirming a file inside a registered folder is not a separate
        # single-file import. Preserve the original membership on recheck.
        files[target] = next((root for root, depth in rules.items()
                              if sources.covers(root, depth, target)), repo._INDIVIDUAL)
    offline = []
    directories = []
    for root in roots:
        errors = []
        for folder, children, names in os.walk(root, onerror=errors.append):
            sources.limit_children(folder, children, roots[root])
            check(cancel)
            directories.append((root,folder))
            for name in names:
                if Path(name).suffix.lower() in LocalMediaImporter.SUPPORTED_SUFFIXES:
                    path = Path(folder) / name
                    if not path.is_symlink():
                        files.setdefault(path, root)
        if errors or not Path(root).is_dir():
            offline.append(root)

    if relocate and repo._path_key(target) in blocked:
        raise ValueError("目标在歌曲黑名单中，请先解除")
    files = {p: root for p, root in files.items() if repo._path_key(p) not in blocked}
    states, updates = {}, {}
    missing, incoming = defaultdict(list), defaultdict(list)
    outside = defaultdict(list)
    used_digests = set()
    unavailable_roots = list(offline)
    if only:
        unavailable_roots.extend(sources.offline_children(rules, only))
    for path, row in old.items():
        check(cancel)
        if only and not sources.covers(only, roots[only], path):
            if row["digest"]:
                outside[row["digest"]].append((path, row))
            continue
        if path in files:
            used_digests.add(row["digest"])
            continue
        unavailable = any(sources.covers(root, True, path) for root in unavailable_roots)
        states[row["track_id"]] = ("offline" if unavailable else "missing", None)
        if unavailable:
            used_digests.add(row["digest"])
        elif row["digest"]:
            missing[row["digest"]].append(row)
    failed = []
    observed = {}
    ownership = []
    if relocate:
        origin = next((p for p, r in old.items() if r["track_id"] == relocate[0]), None)
        if origin is None or (origin != target and origin.is_file()):
            raise ValueError("原音源仍存在或记录已变化")
    for index, (path, root) in enumerate(files.items(), 1):
        check(cancel)
        progress(index, str(path))
        row = old.get(path)
        key = row["track_id"] if row else None
        manual = bool(relocate and path == target)
        try:
            stamp = signature(path)
            observed[path] = stamp
            unchanged = row and stamp[:2] == (row["file_size"], row["modified_ns"])
            if row and not manual and row["pending"] and row["pending"].endswith("|"+str(stamp)):
                states[key] = ("changed", row["pending"])
                continue
            if row and row["digest"]:
                unchanged = unchanged and row["stamp"] == stamp[2]
            if unchanged and row["digest"] and not manual and row["state"] != "changed":
                owner = row["source_folder"] if root == repo._INDIVIDUAL else root
                if row["source_folder"] != owner or row["file_path"] != str(path):
                    ownership.append((owner, str(path), key))
                states[key] = ("ready", None)
                continue
            sha = digest(path, cancel)
            if row and not manual and (sha != row["digest"] if row["digest"] else not unchanged):
                states[key] = ("changed", sha+"|"+str(stamp))
                continue
            track, art = reader.read(path)
            if signature(path) != stamp or not track.duration_ms:
                raise ValueError("文件尚未稳定")
        except (OSError, ValueError) as error:
            failed.append(str(path))
            if manual:
                raise ValueError("无法验证目标文件") from error
            if row:
                states[key] = ("missing" if isinstance(error, FileNotFoundError)
                               and path.parent.is_dir() else "offline", None)
            continue
        if manual:
            key = relocate[0]
        elif not row:
            incoming[sha].append(path)
        updates[path] = [key, root, (track, art, *stamp[:2]), sha]

    # A targeted scan may see the destination before the origin gets scanned.
    # Probe only matching old candidates and never infer a move from offline media.
    if only:
        for sha, candidates in incoming.items():
            check(cancel)
            peers = outside.get(sha)
            if not peers:
                continue
            if len(candidates) == len(peers) == 1 and not missing[sha] and sha not in used_digests:
                origin, row = peers[0]
                if row["source_folder"] in rules and sources.confirmed_missing(origin, rules):
                    missing[sha].append(row)
                    continue
            used_digests.add(sha)

    # Verify even cached entries outside the write transaction. No directory I/O
    # while holding the SQLite writer lock.
    for path, stamp in observed.items():
        check(cancel)
        if signature(path) != stamp:
            raise ValueError("扫描期间文件变化，请稍后重新检查")
    for rows in missing.values():
        for row in rows:
            check(cancel)
            if not sources.confirmed_missing(Path(row["file_path"]), rules):
                raise ValueError("扫描期间原文件或来源状态变化，请重新检查")
    moved = added = 0
    with repo._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if mode(db) != "safe" or rules != sources.rules(db, repo._INDIVIDUAL) or blocked != repo.blocked_keys(db):
            raise CancelledError()
        db.execute("INSERT OR IGNORE INTO folder_sources(path) VALUES(?)", (repo._INDIVIDUAL,))
        db.execute("""INSERT OR IGNORE INTO evidence(track_id,state,leader,preferred)
                      SELECT track_id,'unchecked',track_id,track_id FROM tracks""")
        db.executemany("UPDATE tracks SET source_folder=?,file_path=? WHERE track_id=?", ownership)
        for key, (state, pending) in states.items():
            check(cancel)
            db.execute("UPDATE evidence SET state=?,pending=? WHERE track_id=?", (state, pending, key))
        for path, (key, root, record, sha) in updates.items():
            check(cancel)
            if key is None:
                if (not offline and not failed and sha not in used_digests
                        and len(missing[sha]) == len(incoming[sha]) == 1
                        and (not relocate or missing[sha][0]["track_id"] != relocate[0])):
                    key = missing[sha][0]["track_id"]
                    moved += 1
                else:
                    key = path_id(db, record[0])
                    added += 1
            if relocate and key == relocate[0] and path != target:
                raise ValueError("原音源仍可用，请重新检查")
            repo.upsert(db, root, [(replace(record[0], track_id=key), *record[1:])])
            if relocate and path == target and root == repo._INDIVIDUAL:
                db.execute("INSERT OR IGNORE INTO individual_members VALUES(?)", (key,))
            db.execute("""INSERT INTO evidence VALUES(?,?,'ready',?,?,NULL,CURRENT_TIMESTAMP,?)
                ON CONFLICT(track_id) DO UPDATE SET digest=excluded.digest,state='ready',
                pending=NULL,confirmed=CURRENT_TIMESTAMP,stamp=excluded.stamp""",
                       (key, sha, key, key, observed[path][2]))
        sources.update_report(db, roots, rules, added, moved, offline, failed, full=not only)
        db.executemany("DELETE FROM directory_watches WHERE root=?", ((r,) for r in roots if r not in offline))
        db.executemany("INSERT OR REPLACE INTO directory_watches VALUES(?,?)", directories)
        check(cancel)
    return ScanResult("音乐库", len(files), len(files)-len(failed), len(failed), 0)


def resolve(repo, track):
    with repo._connect() as db:
        safe = mode(db) == "safe"
        row = db.execute("""SELECT t.*,e.leader FROM tracks t LEFT JOIN evidence e USING(track_id)
                            WHERE track_id=?""", (track.track_id,)).fetchone()
        if not row:
            if db.execute("SELECT 1 FROM retired WHERE track_id=?", (track.track_id,)).fetchone():
                raise PlaybackError("此记录已移除，请重新选择歌曲")
            return track
        if safe and not row["leader"]:
            try:
                if signature(Path(row["file_path"]))[:2] != (row["file_size"], row["modified_ns"]):
                    raise PlaybackError("文件已变化，请先完成安全检查")
            except OSError as error:
                raise PlaybackError("音源不可用，请先完成安全检查") from error
        if not safe or not row["leader"]:
            if row["file_path"] == track.file_path:
                return track
            return repo.track_by_id(track.track_id).track
        sources = db.execute(repo._track_select() + """ JOIN evidence e ON e.track_id=t.track_id
            WHERE e.leader=? AND e.state IN ('ready','unchecked') ORDER BY e.preferred=e.track_id DESC,t.track_id""",
            (row["leader"],)).fetchall()
    for source in sources:
        try:
            if signature(Path(source["file_path"])) == (source["file_size"], source["modified_ns"], source["identity_stamp"]):
                return replace(repo._row_to_library_track(source).track, track_id=track.track_id)
        except OSError:
            continue
    raise PlaybackError("音源不可用或已变化，请在音乐库安全检查中核对")

LABELS = dict(missing="丢失", offline="暂不可访问", changed="内容变化 · 待确认",
              ready="可用", unchecked="待检查")


def description(row):
    return (f"{row['title']} · {row['artist']} · {LABELS[row['state']]}\n"
            f"{row['file_path']}\n{row['format_name']} · {row['duration_ms']/1000:g} 秒 · "
            f"{row['sample_rate_hz']} Hz · {row['bit_depth']} bit · {row['bitrate_bps']//1000} kbps")


def review(repo, *, presentation=False):
    with repo._connect() as db:
        report = db.execute("SELECT value FROM library_meta WHERE key='report'").fetchone()
        choices = dict(db.execute("SELECT pair,evidence FROM decisions WHERE action='independent'"))
        kept = dict(db.execute("SELECT track_id,state FROM kept_placeholders"))
        rows = db.execute("""SELECT t.*,e.* FROM tracks t JOIN evidence e USING(track_id)
                           ORDER BY t.track_id""").fetchall()
    issues = []
    exact, similar = {}, {}
    sizes = {}
    for row in rows:
        sizes[row["leader"]] = sizes.get(row["leader"], 0) + 1
    for row in rows:
        key = row["track_id"]
        if row["state"] != "ready":
            issues.append(dict(kind="issue", key=key, other="", text=description(row),
                               kept=kept.get(key) == row["state"]))
        if sizes[row["leader"]] > 1:
            issues.append(dict(kind="member", key=key, other=row["leader"],
                               text=("默认音源" if row["preferred"] == key else "备用音源")
                               + " · " + description(row)))
        if not row["digest"] or row["state"] != "ready":
            continue
        tag = (row["title"].casefold(), row["artist"].casefold(), round(row["duration_ms"]/2000))
        first = exact.setdefault(row["digest"], row)
        peer = similar.setdefault(tag, row)
        if first is row and tag[0] and tag[1]:
            first = peer
        if first["leader"] == row["leader"]:
            continue
        other = first["track_id"]
        if choices.get(other+"|"+key) == first["digest"]+row["digest"]:
            continue
        reason = "文件内容相同" if first["digest"] == row["digest"] else "曲名、艺术家与时长相近 · 版本待核对"
        issues.append(dict(kind="pair", key=key, other=other,
                           text=reason+"\n"+description(first)+"\n"+description(row)))
    for row in rows:
        if row["state"] == "missing" and row["digest"] in exact:
            peer = exact[row["digest"]]
            if (peer["leader"] != row["leader"] and
                    choices.get(peer["track_id"]+"|"+row["track_id"]) != peer["digest"]+row["digest"]):
                issues.append(dict(kind="pair", key=row["track_id"], other=peer["track_id"],
                                   text="位置待确认 · 已有相同内容，可归并保留原记录\n"
                                   + description(peer)+"\n"+description(row)))
    counts = {state: sum(row["state"] == state for row in rows)
              for state in ("missing", "changed", "offline")}
    pairs = sum(i["kind"] == "pair" for i in issues)
    summary = (f"丢失 {counts['missing']} · 待确认 {counts['changed']} · 暂不可用 {counts['offline']} · 候选 {pairs}")
    lines = report[0].splitlines() if report else []
    counts = dict(re.findall(r"(来源异常|读取失败) (\d+)", lines[0] if lines else ""))
    known = {row["file_path"] for row in rows if row["state"] in ("missing", "offline")}
    unresolved = (int(counts.get("来源异常", 0)) or int(counts.get("读取失败", 0)) > len(lines[1:])
                  or any(path not in known for path in lines[1:])
                  or any(i["kind"] != "member" and not i.get("kept") for i in issues))
    status = "alert" if unresolved else "kept" if any(i.get("kept") for i in issues) else "clear"
    result = dict(status=status, summary=summary+"\n"+(report[0] if report else "等待首次检查"),
                  items=issues, pairs=pairs)
    if presentation:
        from qonic_player.library.safety_presentation import project
        return project(result, rows, sizes, LABELS, report[0] if report else "")
    return result


def _pair_snapshot(db, key, other):
    return {row["track_id"]: tuple(row) for row in db.execute("""
        SELECT t.track_id,t.file_path,e.state,t.file_size,t.modified_ns,e.stamp,e.leader
        FROM tracks t JOIN evidence e USING(track_id) WHERE t.track_id IN (?,?)""", (key, other))}


def _validate_merge(snapshot, key, other, preferred):
    if not preferred or preferred not in (key, other) or len(snapshot) != 2:
        raise ValueError("请选择本次归并中的默认音源")
    for source, file, state, size, modified, stamp, _ in snapshot.values():
        try:
            observed = signature(Path(file))
        except FileNotFoundError as exc:
            if state == "missing" and source == key and source != preferred:
                continue
            raise ValueError("音源已移走，请重新检查") from exc
        except OSError as exc:
            raise ValueError("音源暂不可用，请重新检查") from exc
        if state != "ready" or observed != (size, modified, stamp):
            raise ValueError("音源已变化，请重新检查")


def manage(repo, action, key, other, *, preferred=None):
    with repo._connect() as db:
        snapshot = None
        if action == "merge" and preferred is not None:
            # Watcher notifications may still be pending on either side.
            # Check both files before acquiring the SQLite write lock.
            snapshot = _pair_snapshot(db, key, other)
            _validate_merge(snapshot, key, other, preferred)
        db.execute("BEGIN IMMEDIATE")
        if mode(db) != "safe":
            raise ValueError("请先启用安全模式")
        if action == "allIndependent":
            for issue in review(repo)["items"]:
                if issue["kind"] != "pair":
                    continue
                db.execute("""INSERT OR REPLACE INTO decisions
                    SELECT a.track_id||'|'||b.track_id,a.digest||b.digest,'independent'
                    FROM evidence a,evidence b WHERE a.track_id=? AND b.track_id=?""",
                    (issue["other"], issue["key"]))
            return
        row = db.execute("SELECT * FROM evidence WHERE track_id=?", (key,)).fetchone()
        if not row:
            raise ValueError("记录已变化")
        leader = row["leader"]
        if action in ("keep", "unkeep"):
            if row["state"] not in ("missing", "offline"):
                raise ValueError("该音源状态已变化，请重新检查")
            if action == "keep":
                db.execute("INSERT OR REPLACE INTO kept_placeholders VALUES(?,?)", (key, row["state"]))
            else:
                db.execute("DELETE FROM kept_placeholders WHERE track_id=?", (key,))
        elif action == "remove":
            db.execute("INSERT OR REPLACE INTO retired VALUES(?,?)", (key, "local:"+uuid.uuid4().hex))
            db.execute("DELETE FROM tracks WHERE track_id=?", (key,))
            for item in db.execute("SELECT playlist_id FROM playlists"):
                repo._normalize_playlist_positions(db, item[0])
        elif action == "split":
            db.execute("UPDATE evidence SET preferred=track_id,leader=track_id WHERE leader=?", (leader,))
        elif action == "default":
            db.execute("UPDATE evidence SET preferred=? WHERE leader=?", (key, leader))
        elif action in ("merge","independent"):
            peer = db.execute("SELECT * FROM evidence WHERE track_id=?", (other,)).fetchone()
            if not peer or peer["state"] != "ready" or row["state"] not in ("ready","missing"):
                raise ValueError("请重新检查音源")
            if action == "merge":
                if leader == peer["leader"]:
                    raise ValueError("音源已在同一组，请重新检查")
                if snapshot is not None and snapshot != _pair_snapshot(db, key, other):
                    raise ValueError("音源已变化，请重新检查")
                # Keep A's logical identity and resource ownership, independently
                # of which physical file is preferred across the combined groups.
                db.execute("UPDATE evidence SET leader=?,preferred=? WHERE leader IN (?,?)",
                           (peer["leader"], preferred if preferred is not None else peer["preferred"],
                            peer["leader"], leader))
            else:
                db.execute("INSERT OR REPLACE INTO decisions VALUES(?,?,?)",
                           (other+"|"+key,peer["digest"]+row["digest"],action))
        else:
            raise ValueError(action)
