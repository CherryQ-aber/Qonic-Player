"""Check a sealed desktop payload against a separately retained manifest hash."""
from __future__ import annotations

from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import re

from qonic_player.bootstrap.visual_shader_assets import ALL_SHADERS, shader_assets_ready

from qonic_player.updates.bundle import EXES as EXECUTABLES, REQUIRED
from .credits import NOTICES

LEGAL = {"licenses/" + name for name in NOTICES} | {"licenses/FFmpeg-builds.txt"}

BLOCKED_PARTS = {
    ".git", ".venv", "venv", "__pycache__", "tests", "test", ".pytest_cache",
    "protected-session", "extension-approvals", "extension-packages", "qonic_netease", "netease",
    "pip", "sample_data",
}
BLOCKED_SUFFIXES = {
    ".mp3", ".wav", ".m4a", ".aac", ".opus", ".ogg", ".flac", ".mp4", ".lrc", ".webm", ".mkv",
    ".sqlite", ".sqlite3", ".db", ".dpapi", ".jsonl", ".ini", ".log", ".qonickey", ".qonicext",
    ".key", ".p12", ".pfx", ".whl", ".bat", ".cmd", ".ps1", ".pth", ".pdb", ".lib", ".env", ".ipynb",
}


def safe_name(name, forbidden):
    path = Path(name)
    parts = set(name.lower().split("/"))
    if (not name or name != path.as_posix() or ":" in name or "\\" in name or path.anchor
            or any(part.endswith((".", " ")) or (hasattr(os.path, "isreserved") and os.path.isreserved(part))
                   for part in path.parts)
            or parts & (BLOCKED_PARTS | {"..", ".", ""}) or path.suffix.lower() in BLOCKED_SUFFIXES
            or any(term in name.lower() for term in forbidden)
            or path.name.lower() in {"cookies", "login data", "local state", "history", "direct_url.json",
                                     "pyvenv.cfg", "credentials.json", "token.json", "id_rsa"}
            or (path.suffix.lower() == ".exe" and name not in EXECUTABLES)
            or (path.suffix.lower() == ".zip" and name not in {"player/python314.zip", "engine/python314.zip"})
            or (path.suffix.lower() == ".pem" and name != "player/packages/certifi/cacert.pem")
            or (path.suffix.lower() == ".ckpt" and name != "engine/final0.ckpt")
            or (name not in REQUIRED and name not in LEGAL and not name.startswith(("app/", "engine/", "player/")))):
        raise ValueError(f"Forbidden desktop entry: {name}")


def key_material(raw):
    # Qt's TLS libraries contain standalone PEM delimiter constants.
    return (b"Qonic Publisher Key 1\n" in raw or
            re.search(rb"-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----[ \t]*\r?\n"
                      rb"(?:Proc-Type:|[A-Za-z0-9+/=]{20,})", raw) is not None)


def ordinary(path, *, folder):
    info = path.lstat()
    if (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
            or (not stat.S_ISDIR(info.st_mode) if folder else
                not stat.S_ISREG(info.st_mode) or info.st_nlink != 1)):
        raise ValueError(f"Unexpected link or file type: {path.name}")


def verify_desktop(root, manifest_sha256):
    from scripts.check_release_isolation import _FORBIDDEN, runtime_sources

    ordinary(root, folder=True)
    manifest = root / "files.json"
    ordinary(manifest, folder=False)
    raw = manifest.read_bytes()
    if sha256(raw).hexdigest() != manifest_sha256:
        raise ValueError("Desktop manifest does not match the independent build receipt")
    data = json.loads(raw)
    if data["schema"] != 1:
        raise ValueError("Unexpected manifest version")
    files = data["files"]
    expected = {"app/" + (p.with_suffix(".pyc") if p.suffix == ".py" else p).as_posix()
                for p in runtime_sources()}
    required = REQUIRED
    if not LEGAL <= files.keys():
        raise ValueError("Missing upstream notices")
    if {k for k in files if k.startswith("app/")} != expected or not required.issubset(files):
        raise ValueError(f"Incomplete desktop or changed app projection: {sorted((expected | required) - files.keys())}")
    directories = set()
    for name in files:
        safe_name(name, _FORBIDDEN)
        directories.update(p.as_posix() for p in Path(name).parents)
    needles = [term.encode(enc) for term in (str(Path.home()), Path.home().as_posix(),
                                              str(root.resolve()), root.resolve().as_posix())
               for enc in ("utf-8", "utf-16le")]
    found = set()
    for path in root.rglob("*"):
        name = path.relative_to(root).as_posix()
        folder = path.is_dir()
        ordinary(path, folder=folder)
        if folder:
            if name not in directories:
                raise ValueError(f"Extra directory: {name}")
            continue
        if name == "files.json":
            continue
        if name not in files:
            raise ValueError(f"Unlisted desktop file: {name}")
        raw = path.read_bytes()
        if len(raw) != files[name]["bytes"] or sha256(raw).hexdigest() != files[name]["sha256"]:
            raise ValueError(f"Changed desktop file: {name}")
        if any(term in raw for term in needles) or key_material(raw):
            raise ValueError(f"Private content in {name}")
        if name in EXECUTABLES:
            offset = int.from_bytes(raw[60:64], "little")
            if raw[:2] != b"MZ" or raw[offset:offset+6] != b"PE\0\0\x64\x86":
                raise ValueError(f"Not a Windows x64 executable: {name}")
        found.add(name)
    if found != files.keys():
        raise ValueError(f"Missing desktop files: {sorted(files.keys() - found)}")
    if not shader_assets_ready(root / "app/qml/shaders", ALL_SHADERS):
        raise ValueError("Installed shader package does not match its sources")
    return len(found) + 1
