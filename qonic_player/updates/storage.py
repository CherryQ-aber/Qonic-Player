"""Bounded local files and locations derived only from the running installation."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256, file_digest
import json
import os
from pathlib import Path
import shutil
import stat
import tempfile

from . import UpdateError
from .manifest import MAX_INDEX, parse

MIB = 1024**2
RESERVE = 128 * MIB
SUFFIX = ".qonic-update"


def ordinary(path: Path, *, folder=False):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (not stat.S_ISDIR(info.st_mode) if folder else
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)):
        raise UpdateError("检测到链接或特殊文件，已保留现场并停止更新。")
    return info


def exists(path: Path, *, folder=False):
    try:
        ordinary(path, folder=folder)
        return True
    except FileNotFoundError:
        return False


def directory(path: Path):
    if not path.is_absolute() or path.resolve() != path or str(path).startswith("\\\\"):
        raise UpdateError("请将完整播放器解压到本机普通目录后再更新。")
    for parent in (*reversed(path.parents), path):
        ordinary(parent, folder=True)
    return path


def digest(path):
    ordinary(path)
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()


def read(path, limit=MAX_INDEX):
    ordinary(path)
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) > limit:
        raise UpdateError("更新文件超出允许大小。")
    return raw


def load(path, limit=MAX_INDEX):
    return parse(read(path, limit), limit)


def write(path, value):
    """Replace a single owned control file on the same volume."""
    raw = value if isinstance(value, bytes) else json.dumps(value, ensure_ascii=False).encode("utf8")
    exists(path)
    temporary = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(temporary.name)
    try:
        with temporary as out:
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


def remove(path):
    if exists(path):
        path.unlink()


def identifier(path):
    return sha256(str(path).casefold().encode("utf8")).hexdigest()[:24]


def require_space(path, required):
    free = shutil.disk_usage(path).free
    if free < required:
        raise UpdateError(f"{path.drive or '当前磁盘'} 空间不足，需 {required/MIB:.0f} MiB，"
                          f"可用 {free/MIB:.0f} MiB。请释放空间后重试。")


@dataclass(frozen=True)
class Locations:
    home: Path
    profile: Path

    @property
    def work(self):
        return self.home.with_name(self.home.name + SUFFIX)

    @property
    def cache(self):
        return self.profile / "updates" / identifier(self.home)

    @property
    def stage(self):
        return self.work / "next"

    @property
    def prior(self):
        return self.work / "previous"

    @property
    def runner(self):
        return self.work / "helper"

    @property
    def journal(self):
        return self.work / "transaction.json"

    def init(self, *, cache=False, create=False):
        root = self.cache if cache else self.work
        directory(self.home.parent)
        if (not self.home.name or self.home.name.lower().endswith(SUFFIX)
                or self.home.is_relative_to(self.profile) or self.profile.is_relative_to(self.home)
                or root == self.home or self.profile.is_relative_to(self.work)
                or self.work.is_relative_to(self.profile)):
            raise UpdateError("更新区与个人数据目录冲突，请单独解压播放器。")
        if cache:
            directory(self.profile)
            (self.profile / "updates").mkdir(exist_ok=True)
        directory(root.parent)
        marker = root / "owner.json"
        expected = {"scope": "download" if cache else "desktop", "installation": identifier(self.home),
                    "profile": identifier(self.profile)}
        if create and not exists(root, folder=True):
            root.mkdir()
            write(marker, expected)
        directory(root)
        if not exists(marker) or load(marker) != expected:
            raise UpdateError("暂存目录已被占用，请检查播放器旁的更新目录。")
        return root

    def space(self, package, received=0, staged=False):
        # Old tree becomes 'previous' by rename. Its allocated space is never counted as free.
        target = self.home.parent
        remaining = max(0, package["size"] - received)
        needed = (0 if staged else package["unpackedSize"]) + RESERVE
        if self.profile.stat().st_dev == target.stat().st_dev:
            require_space(target, remaining + needed)
        else:
            require_space(target, needed)
            require_space(self.profile, remaining + 8 * MIB)


@contextmanager
def exclusive(path):
    """Windows byte lock, automatically released on process exit."""
    import msvcrt
    exists(path)
    with path.open("a+b") as stream:
        stream.seek(0)
        try:
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise UpdateError("已有更新正在进行，请等待更新结束。") from None
        try:
            yield
        finally:
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
