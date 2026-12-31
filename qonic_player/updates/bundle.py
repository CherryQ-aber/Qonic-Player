"""Strict Windows desktop format. Never call extractall or run anything from a ZIP."""
from __future__ import annotations

from hashlib import sha256
import os
import re
import stat
import struct
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
from zlib import error as DeflateError

from qonic_extension_api import _host as host
from . import UpdateError
from .manifest import DIGEST, MAX_TREE, parse
from .storage import MIB, directory, exists, ordinary, read, remove, write

MAX_FILES = 30000
MAX_INVENTORY = 12 * MIB
EXES = {"QonicPlayer.exe", "QonicRecovery.exe", "QonicUpdater.exe", "engine/python.exe", "player/python.exe",
        "player/packages/PySide6/QtWebEngineProcess.exe", "media/ffmpeg.exe", "media/ffprobe.exe"}
REQUIRED = EXES | {
    "README.txt", "THIRD_PARTY_NOTICES.txt", "version.json", "licenses/engine.tsv", "licenses/player.tsv",
    "licenses/GPL-3.0-only.txt", "licenses/LGPL-3.0-only.txt", "licenses/LGPL-2.1-only.txt",
    "licenses/GPL-2.0-only.txt", "engine/final0.ckpt", "engine/packages/torch/lib/torch_cpu.dll",
    "engine/packages/beat_this/inference.py", "engine/packages/madmom/features/downbeats.py",
    "player/_sqlite3.pyd", "player/sqlite3.dll",
} | {
    f"{channel}/{name}" for channel in ("engine", "player")
    for name in ("python314.dll", "python314.zip", "python314._pth", "LICENSE.txt", "msvcp140.dll")
} | {
    "player/packages/PySide6/" + name for name in (
        "Qt6Core.dll", "Qt6Gui.dll", "Qt6Multimedia.dll", "Qt6Quick.dll", "Qt6QuickControls2.dll",
        "Qt6Qml.dll", "Qt6WebEngineCore.dll", "Qt6WebEngineWidgets.dll", "QtWebEngineWidgets.pyd",
        "plugins/platforms/qwindows.dll", "plugins/imageformats/qjpeg.dll", "plugins/imageformats/qsvg.dll",
        "plugins/multimedia/ffmpegmediaplugin.dll", "plugins/multimedia/windowsmediaplugin.dll",
        "plugins/tls/qschannelbackend.dll", "resources/qtwebengine_resources.pak",
        "resources/qtwebengine_resources_100p.pak", "resources/qtwebengine_resources_200p.pak",
        "resources/icudtl.dat", "resources/v8_context_snapshot.bin",
        "translations/qtwebengine_locales/zh-CN.pak", "translations/qtwebengine_locales/en-US.pak",
        "avcodec-63.dll", "avformat-63.dll", "avutil-61.dll", "swresample-7.dll", "swscale-10.dll",
        "qml/QtQuick/Controls/Basic/qmldir", "qml/QtQuick/Dialogs/qmldir", "qml/QtQuick/Effects/qmldir",
        "qml/QtQuick/Shapes/qmldir", "qml/Qt5Compat/GraphicalEffects/qmldir",
    )
} | {
    "app/main.pyc", "app/qml/App.qml", "app/qml/shaders/manifest.json",
    "app/qonic_player/bootstrap/application.pyc", "app/qonic_player/updates/worker.pyc",
    "app/qonic_extension_api/_publisher.pyc", "app/qonic_extension_api/_host.pyc",
    "app/qml/components/SoftwareUpdate.qml", "app/qonic_player/app/viewmodels/updates.pyc",
}
INVALID = "更新包结构或发行清单异常，请重新下载。"
CHANGED = "程序文件与发行清单不符，已保留现有文件。"
COMPONENT = re.compile(r"[A-Za-z0-9_@+.-][A-Za-z0-9_@+. -]{0,179}")
DEVICE = re.compile(r"(?:con|prn|aux|nul|com\d|lpt\d)", re.I)


def _check(ok, message=INVALID):
    if not ok:
        raise UpdateError(message)


def inventory(raw, expected=None, total=None):
    fingerprint = sha256(raw).hexdigest()
    if expected is not None:
        _check(fingerprint == expected, CHANGED)
    obj = parse(raw, MAX_INVENTORY)
    files = obj.get("files")
    _check(obj.keys() == {"schema", "files"} and type(obj["schema"]) is int and obj["schema"] == 1
           and type(files) is dict and len(files) < MAX_FILES and REQUIRED <= files.keys())
    names, folders = {}, {}
    size = len(raw)
    for key, info in files.items():
        parts = key.split("/")
        _check(len(key) <= 210 and len(parts) <= 24 and all(
            COMPONENT.fullmatch(p) and (not p.startswith(".") or p == ".libs") and not p.endswith((".", " "))
            and not DEVICE.fullmatch(p.partition(".")[0].rstrip()) for p in parts))
        _check(key in REQUIRED or len(parts) > 1 and parts[0] in {"app", "engine", "player", "media", "licenses"})
        _check(not key.lower().endswith(".exe") or key in EXES)
        _check(not key.lower().endswith((".qonicext", ".qonickey", ".sqlite3", ".db", ".bat", ".cmd", ".ps1")))
        _check(type(info) is dict and info.keys() == {"bytes", "origin", "sha256"}
               and type(info["origin"]) is str and 0 < len(info["origin"]) <= 100
               and type(info["sha256"]) is str and DIGEST.fullmatch(info["sha256"])
               and type(info["bytes"]) is int and 0 <= info["bytes"] <= 1536 * MIB)
        _check(key not in REQUIRED or info["bytes"] > 0)
        lower = key.lower()
        _check(lower not in names and lower not in folders)
        names[lower] = key
        for i in range(1, len(parts)):
            parent = "/".join(parts[:i])
            _check(parent.lower() not in names and folders.setdefault(parent.lower(), parent) == parent)
        size += info["bytes"]
    _check(size <= MAX_TREE and (total is None or size == total))
    return files, set(folders.values()), fingerprint


def identity(root, *, release=None, current=False):
    directory(root)
    data = parse(read(root / "version.json", 8192))
    revision = data.get("revision")
    _check(type(revision) is str and re.fullmatch("[a-f0-9]{40}", revision), CHANGED)
    keys = host.identity(revision)
    _check(all(k in data and type(data[k]) is type(v) for k, v in keys.items()), CHANGED)
    _check(data["product"] == host.PRODUCT and data["platform"] == host.PLATFORM
           and data["architecture"] == host.ARCHITECTURE and data["channel"] == host.CHANNEL
           and data["dataEpoch"] == host.DATA_EPOCH and data["schemaVersion"] == host.UPDATE_SCHEMA
           and data["build"].endswith("-" + revision[:8]), CHANGED)
    if current:
        _check(all(data[k] == v for k, v in keys.items()), CHANGED)
    if release:
        _check(all(data[k] == release[k] for k in keys), CHANGED)
    return data


def _tree(root, files, folders, *, partial=False):
    found = set()
    stack = [root]
    while stack:
        parent = stack.pop()
        ordinary(parent, folder=True)
        for path in parent.iterdir():
            key = path.relative_to(root).as_posix()
            if key in folders:
                stack.append(path)
            elif key != "files.json":
                _check(key in files, "程序目录含额外文件，已停止更新。请将个人文件移至其他目录。")
                _check(ordinary(path).st_size == files[key]["bytes"], CHANGED)
                found.add(key)
    _check(partial or found == files.keys(), CHANGED)
    return found


def _hash(stream, poll, target=None):
    digest = sha256()
    while chunk := stream.read(MIB):
        poll()
        digest.update(chunk)
        if target:
            target.write(chunk)
    return digest.hexdigest()


def check_launchers(root):
    for name in EXES:
        with (root / name).open("rb") as stream:
            head = stream.read(64)
            _check(len(head) == 64 and head[:2] == b"MZ")
            stream.seek(int.from_bytes(head[60:64], "little"))
            _check(stream.read(6) == b"PE\0\0\x64\x86")


def verify_tree(root, expected, poll=lambda: None, *, release=None, current=False, partial=False):
    directory(root)
    files, folders, _ = inventory(read(root / "files.json", MAX_INVENTORY), expected,
                                  release["package"]["unpackedSize"] if release else None)
    found = _tree(root, files, folders, partial=partial)
    for name in found:
        poll()
        with (root / name).open("rb") as f:
            _check(_hash(f, poll) == files[name]["sha256"], CHANGED)
    if not partial:
        check_launchers(root)
        identity(root, release=release, current=current)
    return found, folders


def discard(root, expected, poll=lambda: None):
    """Only known, still byte-identical entries. No recursive remove on a supplied path."""
    if not exists(root, folder=True):
        return
    directory(root)
    if not exists(root / "files.json"):
        root.rmdir()  # empty stage interrupted before writing the inventory
        return
    found, folders = verify_tree(root, expected, poll, partial=True)
    for name in found:
        remove(root / name)
    for name in sorted(folders, key=len, reverse=True):
        if exists(root / name, folder=True):
            (root / name).rmdir()
    remove(root / "files.json")
    root.rmdir()


def _members(archive, package):
    prefix = host.PRODUCT + "/"
    entries = archive.infolist()
    _check(len(entries) < MAX_FILES + 1 and not archive.comment)
    listing = {}
    total = 0
    for info in entries:
        name = info.filename.removeprefix(prefix)
        mode = info.external_attr >> 16
        _check(info.orig_filename == prefix + name == info.filename and name not in listing
               and not info.is_dir() and not (info.external_attr & (stat.FILE_ATTRIBUTE_REPARSE_POINT | 16))
               and stat.S_IFMT(mode) in (0, stat.S_IFREG) and info.flag_bits & ~0x800 == 0
               and info.compress_type in (ZIP_DEFLATED, ZIP_STORED)
               and info.file_size <= max(4096, info.compress_size * 300))
        total += info.file_size
        listing[name] = info
    _check(total == package["unpackedSize"] and "files.json" in listing)
    _check(listing["files.json"].file_size <= MAX_INVENTORY)
    raw = archive.read(listing.pop("files.json"))
    files, folders, _ = inventory(raw, package["filesSha256"], total)
    _check(files.keys() == listing.keys() and all(listing[k].file_size == v["bytes"] for k, v in files.items()))
    return raw, files, folders, listing


def unpack(paths, archive_path, release, poll, progress):
    package = release["package"]
    _check(ordinary(archive_path).st_size == package["size"], "更新包大小异常，请重新下载。")
    directory(paths.work)
    paths.space(package, package["size"])
    stage = paths.stage
    scratch = paths.work / ("member-" + package["sha256"] + ".tmp")
    # A crash leaves at most the last incomplete file outside the destination.
    remove(scratch)
    try:
        with archive_path.open("rb") as stream:
            _check(_hash(stream, poll) == package["sha256"], "更新包完整性校验失败，请重新下载。")
            # Bound the ordinary, single-disk central directory before zipfile allocates entries.
            _check(stream.tell() >= 22)
            stream.seek(-22, os.SEEK_END)
            magic, disk, start, items, count, size, offset, comment = struct.unpack("<4s4H2IH", stream.read(22))
            _check(magic == b"PK\x05\x06" and not (disk or start or comment)
                   and items == count <= MAX_FILES and size <= 16 * MIB
                   and offset + size + 22 == package["size"])
            with ZipFile(stream) as archive:
                _check(len(archive.infolist()) == count)
                raw, files, folders, listing = _members(archive, package)
                stage.mkdir()
                write(stage / "files.json", raw)
                for folder in sorted(folders, key=len):
                    poll()
                    path = stage / folder
                    _check(path.parent.resolve().is_relative_to(stage))
                    path.mkdir()
                done = 0
                for name, info in listing.items():
                    poll()
                    target = stage / name
                    _check(target.parent.resolve().is_relative_to(stage) and not exists(target))
                    with archive.open(info) as member, scratch.open("xb") as out:
                        actual = _hash(member, poll, out)
                        _check(out.tell() == info.file_size and actual == files[name]["sha256"], INVALID)
                    scratch.rename(target)
                    done += info.file_size
                    progress(done, package["unpackedSize"])
        _tree(stage, files, folders)
        check_launchers(stage)
        identity(stage, release=release)
    except (BadZipFile, EOFError, DeflateError, NotImplementedError, UnicodeError, OverflowError, struct.error):
        raise UpdateError(INVALID) from None
    finally:
        remove(scratch)
