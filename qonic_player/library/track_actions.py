"""Confirmed operations on indexed songs. Never expand a selection to its source group."""
from dataclasses import dataclass
from pathlib import Path
import sqlite3
import uuid

from PySide6.QtCore import QFile

from qonic_player.app.services.local_media_importer import LocalMediaImporter
from qonic_player.library import safety


@dataclass(frozen=True)
class Target:
    key: str
    path: str
    title: str
    size: int
    modified: int
    state: str
    stamp: str | None
    pending: str | None

    @property
    def unavailable(self):
        return self.state in ("missing", "offline")


def lookup(db, key):
    row = db.execute("""SELECT t.track_id,t.file_path,t.title,t.file_size,t.modified_ns,
        coalesce(e.state,''),e.stamp,e.pending FROM tracks t LEFT JOIN evidence e USING(track_id)
        WHERE t.track_id=?""", (key,)).fetchone()
    return Target(*row) if row else None


def prepare(repo, keys):
    with repo._connect() as db:
        targets = tuple(lookup(db, key) for key in dict.fromkeys(keys))
    if not targets or None in targets:
        raise ValueError("歌曲记录已变化，请重新选择")
    return targets


def recycle(target):
    path = Path(target.path)
    if target.unavailable:
        # An inaccessible device may come back. Never trash a file in this branch.
        if path.is_file():
            raise ValueError("文件已恢复，请重新检查")
        return
    if (not path.is_absolute() or path.suffix.lower() not in LocalMediaImporter.SUPPORTED_SUFFIXES
            or path.is_symlink() or not path.is_file() or path.resolve(strict=True) != path):
        raise ValueError("文件不可用或路径不安全，请重新检查")
    stamp = safety.signature(path)
    if target.state == "changed":
        valid = target.pending and target.pending.endswith("|" + str(stamp))
    else:
        valid = stamp[:2] == (target.size, target.modified) and (not target.stamp or target.stamp == stamp[2])
    if not valid:
        raise ValueError("文件已变化，请重新扫描后确认")
    if not QFile.moveToTrash(str(path)):
        raise OSError("无法移到回收站，请检查占用或权限")


def apply(repo, targets, action):
    if action not in ("block", "delete"):
        raise ValueError("操作无效")
    failures = []
    done = 0
    with repo._connect() as db:
        for target in targets:
            try:
                with db:
                    db.execute("BEGIN IMMEDIATE")
                    if lookup(db, target.key) != target:
                        raise ValueError("歌曲记录已变化")
                    if action == "block":
                        db.execute("INSERT OR REPLACE INTO blocked_songs VALUES(?,?,?)",
                                   (repo._path_key(target.path), target.path, target.title))
                    playlists = list(db.execute("SELECT playlist_id FROM playlist_tracks WHERE track_id=?",
                                                (target.key,)))
                    db.execute("INSERT OR REPLACE INTO retired VALUES(?,?)",
                               (target.key, "local:" + uuid.uuid4().hex))
                    db.execute("DELETE FROM tracks WHERE track_id=?", (target.key,))
                    for playlist, in playlists:
                        repo._normalize_playlist_positions(db, playlist)
                    # Failure rolls back this song, including cascaded memberships.
                    if action == "delete":
                        recycle(target)
                done += 1
            except (OSError, ValueError, sqlite3.Error, RuntimeError) as exc:
                failures.append(f"{target.title} · {exc}")
    label = "已移除并加入黑名单" if action == "block" else "已删除"
    message = f"{label} {done} 首"
    if failures:
        message += f"；失败 {len(failures)} 首：{failures[0]}"
    return message
