"""Make ordinary playlist snapshots from indexed directories, never by rescanning."""
from __future__ import annotations

from collections import Counter, defaultdict
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
from pathlib import Path
import stat

from qonic_player.library import sources


@dataclass(frozen=True)
class Song:
    key: str
    path: str
    leader: str
    size: int
    modified: int
    stamp: str | None
    state: str | None


@dataclass
class Scope:
    songs: dict[str, Song] = field(default_factory=dict)
    invalid: Counter = field(default_factory=Counter)
    duplicates: int = 0
    offline: bool = False

    def add(self, song, reason):
        if reason:
            self.invalid[reason] += 1
        elif song.leader in self.songs:
            self.duplicates += 1
        else:
            self.songs[song.leader] = song

    def preview(self):
        details = [f"{label} {number}" for label, number in self.invalid.items()]
        if self.offline and not self.invalid:
            details.append("目录离线")
        if self.duplicates:
            details.append(f"重复 {self.duplicates}")
        return dict(count=len(self.songs), notes=" · ".join(details))


@dataclass
class Catalog:
    rows: tuple[Song, ...]
    names: dict[int, str]
    folders: dict[str, tuple[Scope, Scope]]

    def preview(self):
        return [dict(path=path, name=Path(path).name or path,
                     direct=direct.preview(), tree=tree.preview())
                for path, (direct, tree) in self.folders.items()]


def _index(db):
    # The physical file determines folder membership. The leader only controls
    # deduplication, so a valid member in a different folder stays selectable.
    rows = tuple(Song(*row) for row in db.execute("""
        SELECT t.track_id, t.file_path, coalesce(e.leader, t.track_id),
               t.file_size, t.modified_ns, coalesce(e.stamp,l.stamp),
               CASE WHEN e.state='unchecked' AND e.stamp IS NULL
                          AND (SELECT value FROM library_meta WHERE key='mode')='safe'
                    THEN 'changed' ELSE e.state END
        FROM tracks t LEFT JOIN evidence e USING(track_id)
        LEFT JOIN local_files l USING(track_id)
        ORDER BY t.file_path COLLATE NOCASE, t.file_path
    """))
    names = dict(db.execute("SELECT playlist_id, name FROM playlists ORDER BY playlist_id"))
    return rows, names


def _unavailable(song):
    if song.state in ("offline", "missing", "changed"):
        return {"offline": "离线", "missing": "丢失", "changed": "待核对"}[song.state]
    path = Path(song.path)
    try:
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or not info.st_size:
            return "不可读"
        if ((info.st_size, info.st_mtime_ns) != (song.size, song.modified)
                or (song.stamp and sources.file_stamp(info) != song.stamp)):
            return "待核对"
        # Check read access without reading media bytes or parsing tags.
        with path.open("rb"):
            pass
    except FileNotFoundError:
        return "丢失" if path.parent.is_dir() else "离线"
    except (OSError, ValueError):
        return "不可读"
    return ""


def catalog(repo, cancel):
    with repo._connect() as db:
        db.execute("BEGIN")
        directories = {Path(root) for root in sources.rules(db, repo._INDIVIDUAL)}
        directories.update(Path(r[0]) for r in db.execute("SELECT DISTINCT path FROM directory_watches"))
        rows, names = _index(db)
    directories.update(Path(song.path).parent for song in rows)
    scopes = {}
    for path in sorted(directories, key=lambda p: str(p).casefold()):
        if cancel.is_set():
            raise CancelledError
        offline = not path.is_dir()
        scopes[path] = Scope(offline=offline), Scope(offline=offline)
    for song in rows:
        if cancel.is_set():
            raise CancelledError
        folder = Path(song.path).parent
        reason = _unavailable(song)
        direct, tree = scopes[folder]
        direct.add(song, reason)
        tree.add(song, reason)
        for parent in folder.parents:
            if parent in scopes:
                scopes[parent][1].add(song, reason)
    return Catalog(rows, names, {str(path): pair for path, pair in scopes.items()})


def plan(index, requests, policy, recursive=False):
    if policy not in ("skip", "append", "separate"):
        raise ValueError("请选择同名歌单处理方式")
    named = defaultdict(list)
    for key, name in index.names.items():
        named[name.casefold()].append(key)
    used = set(named)
    next_suffix = {}
    targets, seen = set(), set()
    rows = []
    for request in requests:
        path = request["path"]
        if path not in index.folders or path in seen:
            raise ValueError("文件夹选择已变化，请重新打开")
        seen.add(path)
        name = request["name"].strip()
        matches = named.get(name.casefold(), [])
        item = dict(path=path, name=name, action="create", target=0,
                    choices=[], hint="新建")
        scope = index.folders[path][int(recursive)]
        if not scope.songs:
            reason = "目录离线" if scope.offline else "无可用歌曲" if scope.invalid else "空文件夹"
            item.update(action="skip", hint=reason)
        elif not name or "\0" in name:
            item.update(action="error", hint="请填写有效歌单名称")
        elif matches and policy == "skip":
            item.update(action="skip", hint="已有同名歌单，将跳过")
        elif matches and policy == "append":
            target = matches[0] if len(matches) == 1 else request.get("targetId")
            if len(matches) > 1:
                item["choices"] = [dict(key=k, label=f"{index.names[k]}  ·  #{k}") for k in matches]
            if target not in matches:
                item.update(action="error", hint="请选择要追加的歌单")
            elif target in targets:
                item.update(action="error", hint="已选用此歌单，请改名或另选目标")
            else:
                targets.add(target)
                item.update(action="append", name=index.names[target], target=target, hint="仅追加新歌")
        else:
            suffix = next_suffix.get(name.casefold(), 2)
            while item["name"].casefold() in used:
                item.update(name=f"{name} ({suffix})")
                suffix += 1
            next_suffix[name.casefold()] = suffix
            used.add(item["name"].casefold())
            if item["name"] != name:
                item.update(hint=f"将新建「{item['name']}」")
        rows.append(item)
    return rows


def apply(repo, index, requests, recursive, policy, cancel):
    actions = plan(index, requests, policy, recursive)
    if not actions or any(item["action"] == "error" for item in actions):
        raise ValueError("请先检查选择、歌单名称与追加目标")
    changed = "曲库、文件或歌单已变化，请刷新后重新确认"
    selection = [(item, index.folders[item["path"]][int(recursive)]) for item in actions]
    verified = set()
    for item, scope in selection:
        if item["action"] == "skip":
            continue
        for song in scope.songs.values():
            if cancel.is_set():
                raise CancelledError
            if song.key not in verified and _unavailable(song):
                raise ValueError(changed)
            verified.add(song.key)

    # No filesystem I/O while holding the write lock. A stale preview cannot
    # silently redirect an append to a renamed or recreated playlist.
    created = appended = added = skipped = duplicates = invalid = 0
    details = []
    empty = offline = 0
    with repo._connect() as db:
        db.execute("BEGIN IMMEDIATE")
        if _index(db) != (index.rows, index.names):
            raise ValueError(changed)
        for item, scope in selection:
            if cancel.is_set():
                raise CancelledError
            action, name, key = item["action"], item["name"], item["target"]
            invalid += sum(scope.invalid.values())
            duplicates += scope.duplicates
            if action == "skip":
                skipped += 1
                reason = item["hint"]
                empty += reason == "空文件夹"
                offline += reason == "目录离线"
                details.append(f"{name} · {reason}")
                continue
            position, present = 0, set()
            if action == "append":
                for pos, leader in db.execute("""
                        SELECT pt.position, coalesce(e.leader,pt.track_id)
                        FROM playlist_tracks pt LEFT JOIN evidence e USING(track_id)
                        WHERE pt.playlist_id=?""", (key,)):
                    position = max(position, pos + 1)
                    present.add(leader)
            else:
                key = db.execute("INSERT INTO playlists(name) VALUES(?)", (name,)).lastrowid
                created += 1
            keys = [s.key for leader, s in scope.songs.items() if leader not in present]
            duplicates += len(scope.songs) - len(keys)
            db.executemany("INSERT INTO playlist_tracks(playlist_id,track_id,position) VALUES(?,?,?)",
                           ((key, song, position+i) for i, song in enumerate(keys)))
            if action == "append" and keys:
                db.execute("UPDATE playlists SET updated_at=CURRENT_TIMESTAMP WHERE playlist_id=?", (key,))
                appended += 1
            added += len(keys)
            if not keys:
                skipped += 1
            details.append(f"{name} · 加入 {len(keys)} 首" if keys else f"{name} · 已全部包含")
        if cancel.is_set():
            raise CancelledError
    summary = (f"新建 {created} 个 · 追加 {appended} 个 · 加入 {added} 首 · "
               f"跳过 {skipped} 个 · 重复 {duplicates} 首 · 不可用 {invalid} 首")
    if empty:
        summary += f" · 空目录 {empty} 个"
    if offline:
        summary += f" · 离线目录 {offline} 个"
    return dict(created=created, appended=appended, added=added, skipped=skipped,
                duplicates=duplicates, invalid=invalid, details=details, summary=summary)
