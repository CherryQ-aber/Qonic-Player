"""Host preferences and user storage are never below the program store."""
from __future__ import annotations

from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile

from qonic_extension_api import PERMISSIONS, Storage
from . import _installation_files as fs
from .manifest import valid_id


def validate_profile(profile: str):
    if not re.fullmatch(r"[a-z][a-z0-9_-]{0,55}", profile) or not valid_id("user." + profile[:31]):
        raise ValueError("Invalid extension profile")


def checked(path: Path, *, directory=True) -> Path:
    """Fail closed on links, junctions and Windows reparse points in a managed path."""
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError("Expected a local absolute path")
    for current in (*reversed(path.parents), path):
        try:
            info = current.lstat()
        except FileNotFoundError:
            break
        if stat.S_ISLNK(info.st_mode) or (getattr(info, "st_file_attributes", 0) & 0x400):
            raise ValueError("Linked extension path")
        if current != path or directory:
            if not stat.S_ISDIR(info.st_mode):
                raise ValueError("Expected a directory")
        elif not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("Expected a private file")
    return path


def profile_root(root: Path, owner: str, profile: str) -> Path:
    if not valid_id(owner):
        raise ValueError("Invalid extension owner")
    validate_profile(profile)
    base = root / "extensions" / owner
    if profile != "local":
        base = base / "profiles" / profile
    return checked(base)


def available_backups(root: Path, owner: str, profile: str) -> Path | None:
    """Existing private directory only. No caller-supplied file, path or URL."""
    try:
        directory = checked(profile_root(root, owner, profile) / "backups")
        if directory.is_dir() and next(directory.iterdir(), None) is not None:
            return directory
    except (OSError, ValueError):
        pass
    return None


def allocate(root: Path, owner: str, profile: str, legacy: Path | None) -> Storage:
    base = profile_root(root, owner, profile)
    if legacy is not None:
        checked(legacy)
        if legacy.is_relative_to(root / "extension-packages"):
            raise ValueError("Program storage is not a legacy archive")
    folders = [checked(base / name) for name in ("data", "settings", "cache", "backups")]
    for path in folders:
        path.mkdir(parents=True, exist_ok=True)
        checked(path)
    return Storage(*folders, legacy=legacy)


@dataclass(frozen=True, slots=True)
class Intent:
    enabled: bool = False
    starting: bool = False
    remove: str = ""
    # Omitted in API v1 preferences. An empty list explicitly denies all grants.
    allowed: tuple[str, ...] | None = None
    # Each external installation needs its own explicit enable, even across profiles.
    generation: str | None = None


def _unique_fields(pairs):
    fields = dict(pairs)
    if len(fields) != len(pairs):
        raise ValueError("Conflicting extension preferences")
    return fields


class Preferences:
    """Atomic intent. A process exit during activation leaves an explicit recovery marker."""

    def __init__(self, root: Path, profile: str):
        validate_profile(profile)
        self.file = root / "extensions" / f"host-{profile}.json"
        self.values: dict[str, Intent] = {}
        self.damaged = False
        self._original = None
        try:
            self._original = self._read()
            if self._original is not None:
                raw = json.loads(self._original.decode("utf-8"), object_pairs_hook=_unique_fields)
                if not isinstance(raw, dict):
                    raise ValueError("Expected extension preferences")
                parsed = {}
                for key, flags in raw.items():
                    if isinstance(flags, dict) and "allowed" in flags:
                        allowed = flags["allowed"]
                        if (type(allowed) is not list or len(allowed) > len(PERMISSIONS)
                                or any(type(p) is not str or p not in PERMISSIONS for p in allowed)
                                or sorted(set(allowed)) != allowed):
                            raise ValueError("Invalid extension grants")
                        flags["allowed"] = tuple(allowed)
                    if (not valid_id(key) or not isinstance(flags, dict)
                            or set(flags) - {"allowed", "generation"} != {"enabled", "starting", "remove"}
                            or "generation" in flags and (type(flags["generation"]) is not str
                                or not re.fullmatch("[0-9a-f]{32}", flags["generation"]) or not flags["enabled"])
                            or any(type(flags[f]) is not bool for f in ("enabled", "starting"))
                            or type(flags["remove"]) is not str
                            or (flags["remove"] and (not re.fullmatch("[0-9a-f]{64}", flags["remove"])
                                                     or flags["enabled"]))
                            or (flags["starting"] and not flags["enabled"])):
                        raise ValueError("Invalid extension preferences")
                    parsed[key] = Intent(**flags)
                self.values = parsed
        except (OSError, ValueError, RecursionError):
            self.damaged = True

    def get(self, owner: str) -> Intent:
        return self.values.get(owner, Intent())

    def _read(self):
        try:
            return fs.read(self.file, 256 * 1024)
        except FileNotFoundError:
            return None

    def verify(self):
        # A second instance or an external edit invalidates this whole snapshot.
        try:
            if self.damaged or self._read() != self._original:
                raise ValueError("Extension preferences changed")
        except (OSError, ValueError):
            self.damaged = True
            raise

    def set(self, owner: str, value: Intent) -> None:
        if self.damaged or not valid_id(owner):
            raise ValueError("Extension settings unavailable")
        if self.get(owner) == value:
            self.verify()
            return
        fs.directory(self.file.parent, create=True)
        with fs.exclusive(self.file.parent):
            self.verify()
            self._write(owner, value)

    def _write(self, owner, value):
        updated = dict(self.values)
        if value == Intent():
            updated.pop(owner, None)
        else:
            updated[owner] = value
        raw = json.dumps({k: {field: flag for field, flag in asdict(v).items() if flag is not None}
                          for k, v in sorted(updated.items())}, separators=(",", ":"))
        if len(raw) > 256 * 1024:
            raise ValueError("Extension settings full")
        # A partial file is private to this write. Never replace a damaged user document.
        tmp = None
        try:
            with NamedTemporaryFile(mode="w", encoding="utf-8", dir=self.file.parent,
                                    prefix=".host-", suffix=".partial", delete=False) as handle:
                tmp = Path(handle.name)
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            self.verify()
            os.replace(tmp, self.file)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        self._original = raw.encode("utf-8")
        self.values = updated
