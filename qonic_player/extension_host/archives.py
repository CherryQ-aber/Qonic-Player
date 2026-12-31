"""Explicit local third-party data removal, limited to one owner and one profile."""
from __future__ import annotations

from . import _installation_files as fs
from .manifest import valid_id
from .state import profile_root

_AREAS = ("settings", "data", "cache", "backups")
_AUDIO = {".mp3", ".flac", ".wav", ".m4a", ".ogg", ".opus", ".aac", ".aiff", ".ape", ".ncm", ".wma"}


def has_data(host, key):
    try:
        root = profile_root(host.root, key, host.profile)
        return any(fs.directory(root / area, optional=True) for area in _AREAS)
    except (ValueError, OSError):
        return False


def retained(host):
    # Only visit known approval records while the user is in management.
    folder = host.catalog.store.approvals.directory
    try:
        if fs.directory(folder, optional=True):
            for item in sorted(folder.iterdir()):
                key = item.stem
                if (item.suffix == ".json" and key not in host.installed and valid_id(key)
                        and not key.startswith("qonic.") and has_data(host, key)):
                    yield key
    except (OSError, ValueError):
        return


def _remove(root):
    # Reject the entire operation during preflight if even one entry is unsafe.
    files, folders = {}, []
    total = 0

    def inspect(folder, depth):
        nonlocal total
        if depth > 12 or len(folders) >= 1024:
            raise fs.InstallError("存档目录过多或层级过深，已保留原内容")
        fs.directory(folder)
        folders.append(folder)
        for item in folder.iterdir():
            if item.name.endswith((" ", ".")) or ":" in item.name or item.suffix.lower() in _AUDIO:
                raise fs.InstallError("存档含特殊文件或音频，已保留原内容")
            if item.is_symlink() or getattr(item.lstat(), "st_file_attributes", 0) & 0x400:
                raise fs.InstallError("存档存在链接，已保留原内容")
            if item.is_dir():
                inspect(item, depth + 1)
            else:
                if len(files) >= 4096:
                    raise fs.InstallError("存档文件过多，已保留原内容")
                fs.removable(item)
                data = fs.read(item, min(32 * 1024**2, 64 * 1024**2 - total))
                total += len(data)
                files[item] = data

    for name in _AREAS:
        if fs.directory(root / name, optional=True):
            inspect(root / name, 1)
    for path, original in files.items():
        fs.remove_file(path, original)
    for folder in reversed(folders):
        fs.remove_empty(folder)


def clear(host, key, *, confirmed: bool):
    host.start()
    if (confirmed is not True or not valid_id(key) or key.startswith("qonic.") or key in host.active
            or key in host.restart or host.wanted(key) or host.preferences.get(key).remove):
        raise fs.InstallError("仅在扩展停止后才可确认清除本档案数据")
    store = host.catalog.store
    record = host.installed.get(key)
    with fs.checked(), fs.exclusive(store.root):
        current, pending = store.approvals.read(key)
        if (not current or pending or record and current != record.approval
                or fs.directory(store.root / key, optional=True) != bool(record)):
            raise fs.InstallError("扩展身份或安装状态已改变，不能清除数据")
        try:
            host.preferences.verify()
            root = profile_root(host.root, key, host.profile)
        except (OSError, ValueError):
            raise fs.InstallError("存档路径或设置异常，已停止清除") from None
        _remove(root)
