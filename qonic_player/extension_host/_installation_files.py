"""Local program files only. Never follow a link or recursively copy/remove a tree."""
from __future__ import annotations

from contextlib import contextmanager, suppress
import os
from pathlib import Path
import stat
from time import sleep

_NO_FOLLOW = getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
LOCK_NAME = ".qonic-store.lock"


class InstallError(ValueError):
    """Bounded, path-free text suitable for an extension diagnostic."""


class BusyError(InstallError):
    """The program files are in use or a required filesystem operation was denied."""


@contextmanager
def checked():
    try:
        yield
    except PermissionError:
        raise BusyError("扩展程序文件被占用或没有访问权限，请检查权限后重启重试") from None
    except OSError as exc:
        if getattr(exc, "winerror", None) in (32, 33):
            raise BusyError("扩展程序文件正在使用，请重启重试") from None
        raise InstallError("扩展程序文件缺失或无法读写") from None


def local(path: Path) -> Path:
    if (not isinstance(path, Path) or not path.is_absolute() or not path.name
            or path.anchor.startswith(("\\\\", "//")) or ".." in path.parts or "\0" in str(path)):
        raise InstallError("需要独立的本机绝对路径")
    if os.name == "nt" and any(part.endswith((" ", ".")) or ":" in part for part in path.parts[1:]):
        raise InstallError("扩展路径无效")
    return path


def _check(info: os.stat_result, *, folder: bool) -> os.stat_result:
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or stat.S_ISLNK(info.st_mode)):
        raise InstallError("扩展路径禁止使用链接或重解析点")
    if folder:
        if not stat.S_ISDIR(info.st_mode):
            raise InstallError("扩展目录与现有文件冲突")
    elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise InstallError("需要独立的扩展普通文件")
    return info


def directory(path: Path, *, create: bool = False, optional: bool = False) -> bool:
    """Validate each ancestor before the next lookup, including the supplied root."""
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if not create:
                if optional:
                    return False
                raise
            part.mkdir(mode=0o700, exist_ok=True)
            info = part.lstat()
        _check(info, folder=True)
    return True


def regular(path: Path, limit: int) -> os.stat_result:
    directory(path.parent)
    info = _check(path.lstat(), folder=False)
    if info.st_size > limit:
        raise InstallError("扩展文件超过大小上限")
    return info


def _same(info: os.stat_result, other: os.stat_result) -> None:
    if not os.path.samestat(info, _check(other, folder=False)):
        raise InstallError("扩展文件已被替换，请重新检查")


def read(path: Path, limit: int) -> bytes:
    before = regular(path, limit)
    flags = os.O_RDONLY | _NO_FOLLOW | getattr(os, "O_NONBLOCK", 0)
    with os.fdopen(os.open(path, flags), "rb") as stream:
        _same(before, os.fstat(stream.fileno()))
        data = stream.read(before.st_size + 1)
        _same(before, regular(path, limit))
        if len(data) != before.st_size:
            raise InstallError("扩展文件在读取时发生变化")
        return data


def write(path: Path, data: bytes) -> None:
    directory(path.parent, create=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | _NO_FOLLOW
    fd = os.open(path, flags, 0o600)
    created = os.fstat(fd)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            _same(created, regular(path, len(data)))
    except OSError:
        # On an interrupted write (e.g. full volume), discard only this newly
        # created file, only if its identity and written prefix still match.
        with suppress(OSError, InstallError):
            _same(created, regular(path, len(data)))
            prefix = read(path, len(data))
            if data.startswith(prefix):
                remove_file(path, prefix)
        raise


def _retry_sharing(operation):
    # A transient Windows handle can block a just-written directory. Only retry
    # definite access failures, never a successful rename or a competing writer.
    for pause in (0.005, 0.015, 0.040):
        try:
            return operation()
        except OSError as exc:
            if getattr(exc, "winerror", None) not in (5, 32, 33):
                raise
            sleep(pause)
    return operation()


def _change_folder(source: Path, destination: Path | None) -> None:
    directory(source)
    before = source.lstat()

    def change():
        directory(source)
        if not os.path.samestat(before, source.lstat()):
            raise InstallError("扩展目录已被替换")
        if destination is None:
            source.rmdir()
        elif source.parent != destination.parent or directory(destination, optional=True):
            raise InstallError("扩展目标目录冲突")
        else:
            source.rename(destination)

    _retry_sharing(change)


def rename(source: Path, destination: Path) -> None:
    _change_folder(source, destination)


def remove_empty(path: Path) -> None:
    _change_folder(path, None)


def layout(base: Path, names: set[str], *, partial: bool = False) -> set[str]:
    """List just declared directories. Check every entry before destructive operations."""
    expected = {base: set()}
    for name in names:
        child = base / name
        if not child.is_relative_to(base) or ".." in child.parts:
            raise InstallError("扩展文件路径越界")
        while child != base:
            expected.setdefault(child.parent, set()).add(child.name)
            child = child.parent

    found = set()
    for folder in sorted(expected, key=lambda item: len(item.parts)):
        if not directory(folder, optional=partial):
            continue
        with os.scandir(folder) as entries:
            for item in entries:
                if item.name not in expected[folder]:
                    raise InstallError("扩展目录包含未登记的文件或目录")
                child = folder / item.name
                _check(child.lstat(), folder=child in expected)
                if child not in expected:
                    found.add(child.relative_to(base).as_posix())
    if not partial and found != names:
        raise InstallError("扩展安装不完整")
    return found


def removable(path: Path) -> None:
    if getattr(path.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_READONLY:
        raise BusyError("扩展程序文件只读，请检查权限后重试")
    if os.name == "nt":
        # Ask for DELETE access, sharing all modes, without deleting anything. A
        # live handle that omitted FILE_SHARE_DELETE must block the whole change.
        import _winapi
        handle = _retry_sharing(
            lambda: _winapi.CreateFile(str(path), 0x10000, 7, 0, _winapi.OPEN_EXISTING, 0x200000, 0)
        )
        _winapi.CloseHandle(handle)


def _remove_windows(path: Path, expected: bytes, before: os.stat_result) -> None:
    """Check and delete the same handle; deny concurrent opens for write/rename."""
    import _winapi
    import ctypes
    import msvcrt

    # GENERIC_READ | DELETE, FILE_SHARE_READ, FILE_FLAG_OPEN_REPARSE_POINT.
    handle = _retry_sharing(
        lambda: _winapi.CreateFile(str(path), 0x80010000, 1, 0, _winapi.OPEN_EXISTING, 0x200000, 0)
    )
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        _winapi.CloseHandle(handle)
        raise
    with os.fdopen(fd, "rb") as stream:
        _same(before, os.fstat(fd))
        if stream.read(len(expected) + 1) != expected:
            raise InstallError("扩展文件已改变，保留原文件")
        _same(before, regular(path, len(expected)))
        # FileDispositionInfo (4) takes FILE_DISPOSITION_INFO with a BOOLEAN flag.
        delete = ctypes.c_ubyte(1)
        if not ctypes.windll.kernel32.SetFileInformationByHandle(
            ctypes.c_void_p(handle), 4, ctypes.byref(delete), ctypes.sizeof(delete)
        ):
            raise ctypes.WinError()


def remove_file(path: Path, expected: bytes) -> None:
    before = regular(path, len(expected))
    if os.name == "nt":
        _remove_windows(path, expected, before)
        return
    # POSIX keeps the checked parent pinned through the final unlink.
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | _NO_FOLLOW)
    try:
        if read(path, len(expected)) != expected:
            raise InstallError("扩展文件已改变，保留原文件")
        _same(before, os.stat(path.name, dir_fd=parent, follow_symlinks=False))
        os.unlink(path.name, dir_fd=parent)
    finally:
        os.close(parent)


@contextmanager
def exclusive(root: Path):
    """Serialize recovery and writes across processes. OS releases the lock on exit."""
    directory(root)
    path = root / LOCK_NAME
    try:
        regular(path, 0)
    except FileNotFoundError:
        pass
    fd = os.open(path, os.O_RDWR | os.O_CREAT | _NO_FOLLOW, 0o600)
    try:
        _same(os.fstat(fd), regular(path, 0))
        try:
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise BusyError("扩展安装或恢复正在进行，请稍后重试") from None
        yield
    finally:
        os.close(fd)
