"""Copy the updater, its standard library and the small verification dependency closure."""
from __future__ import annotations

import os
import shutil
import subprocess

from . import UpdateError
from .bundle import MAX_INVENTORY, inventory
from .storage import digest, directory, exists, ordinary, read, remove

RUNTIME = {"QonicUpdater.exe", "app/qonic_player/__init__.pyc"} | {
    "player/" + name for name in (
        "python314.dll", "python314._pth", "python314.zip", "vcruntime140.dll", "vcruntime140_1.dll",
        "_ctypes.pyd", "libffi-8.dll", "_hashlib.pyd", "libcrypto-3.dll", "_bz2.pyd",
        "_lzma.pyd", "_zstd.pyd", "_socket.pyd", "select.pyd", "unicodedata.pyd",
    )
} | {
    "app/qonic_player/updates/" + name + ".pyc" for name in (
        "__init__", "manifest", "trust", "bundle", "storage", "helper", "transaction", "worker", "registration",
    )
} | {
    "app/qonic_extension_api/" + name + ".pyc" for name in (
        "__init__", "_publisher", "_host", "activity", "capabilities", "errors", "music",
        "services", "transport",
    )
}


def _contents(root, files, *, complete):
    directory(root)
    found, folders = set(), []
    stack = [root]
    while stack:
        folder = stack.pop()
        for path in folder.iterdir():
            name = path.relative_to(root).as_posix()
            if any(key.startswith(name + "/") for key in RUNTIME):
                ordinary(path, folder=True)
                folders.append(path)
                stack.append(path)
            elif name in RUNTIME and name in files and digest(path) == files[name]["sha256"]:
                found.add(name)
            else:
                raise UpdateError("更新助手目录有未知或已变化的文件，已停止操作。")
    if complete and found != RUNTIME:
        raise UpdateError("更新助手不完整，请重新准备更新。")
    return found, folders


def runner(paths, expected, *, install=False, retire=False):
    previous = paths.prior if retire and exists(paths.prior, folder=True) else paths.home
    files, _, _ = inventory(read(previous / "files.json", MAX_INVENTORY), expected)
    root = paths.runner
    if retire and not exists(root, folder=True):
        return
    if not install and not retire:
        _contents(root, files, complete=True)
        return
    if install:
        root.mkdir(exist_ok=True)
    found, folders = _contents(root, files, complete=False)
    if retire:
        for name in found:
            remove(root / name)
        for folder in reversed(folders):
            folder.rmdir()
        root.rmdir()
        return
    if not RUNTIME <= files.keys():
        raise UpdateError("缺少更新助手所需的组件，请重新获取完整程序。")
    for name in RUNTIME - found:
        src, dst = paths.home / name, root / name
        ordinary(src)
        dst.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as source, dst.open("xb") as out:
            shutil.copyfileobj(source, out)
    _contents(root, files, complete=True)


def launch(root, program, **updates):
    # Never forward a command from the release statement, journal or user settings.
    windows = os.environ["SystemRoot"]
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ("PYTHON", "QONIC_", "QT_", "QTWEBENGINE", "QML_", "QSG_", "QQUICK", "VIRTUAL_ENV"))}
    env.update(PATH=os.pathsep.join((os.path.join(windows, "System32"), windows)), **updates)
    exe = directory(root) / program
    ordinary(exe)
    return subprocess.Popen([str(exe)], cwd=root, env=env, close_fds=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
