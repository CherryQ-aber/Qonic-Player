"""Composition-time trust, separate from preferences and the working directory."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from qonic_player.bootstrap.extension_catalog import OFFICIAL, UPGRADE_ONLY
from qonic_player.runtime import layout
from .approvals import Approvals
from .installation import InstallError, Record, Store
from .state import checked
from .protected import SOURCE_OWNERS


@dataclass(frozen=True, slots=True)
class Development:
    """Explicit injection for a test process with its own isolated application data."""

    root: Path
    sources: tuple[Path, ...] = ()
    trusted: frozenset[str] = frozenset()
    test_root: Path | None = None
    legacy_owner: str = ""
    legacy: Path | None = None
    demo_owner: str = ""


class Catalog:
    def __init__(self, root: Path, sources: tuple[Path, ...], dev: Development | None):
        if dev:
            if dev.root != root:
                raise ValueError("Development activation needs a dedicated data root")
            if dev.demo_owner and (not dev.test_root or not dev.trusted):
                raise ValueError("A preview requires an explicit isolated fixture and source")
            for path in (dev.test_root, dev.legacy):
                if path is not None:
                    checked(path)
        self.official = {digest: key for _, key, digest in OFFICIAL}
        trust = frozenset(self.official)
        if dev:
            trust = trust | dev.trusted
        self.store = Store(root / "extension-packages", trust, upgrade_only=UPGRADE_ONLY,
                           approvals=Approvals(root / "extension-approvals"))
        self._data = root / "extensions"
        self._sources, self.dev = sources, dev
        self.offers: dict[str, Record] = {}
        self.conflicts: set[str] = set()
        self.errors: list[str] = []

    def _identity(self, record: Record) -> Record:
        if record.id in SOURCE_OWNERS and record.manifest:
            if record.approval and record.path.parent == self.store.root and record.manifest.protected_source:
                return record  # The Store authenticates the installed proof on every metadata read.
            raise InstallError("受保护的音乐源无法通过目录登记")
        if record.upgrade_only and record.path.parent == self.store.root and record.id in self.official.values():
            return record
        if (record.approval and record.path.parent == self.store.root and not record.id.startswith("qonic.")
                and record.id not in self.official.values() and record.digest not in self.store.trusted):
            return record
        if record.manifest and self.official.get(record.digest) != record.id and (
                record.id in self.official.values() or not self.dev or record.digest not in self.dev.trusted):
            raise InstallError("扩展 ID 与登记来源冲突")
        return record

    def installed(self) -> dict[str, Record]:
        result = {}
        for record in self.store.discover():
            try:
                result[record.id] = self._identity(record)
            except InstallError as exc:
                result[record.id] = Record(record.path, None, "", str(exc))
        return result

    def origin(self, record: Record) -> str:
        if record.error:
            return "来源未验证"
        if record.upgrade_only:
            return "本地预览版"
        if record.manifest.protected_source:
            return "Qonic 第一方接入 · " + ("发布者签名" if record.approval.publisher else "已登记原包")
        if record.approval:
            return "已签名第三方扩展" if record.approval.publisher else "未签名第三方扩展"
        if record.digest not in self.official:
            return "开发验证"
        if record.path.parent == self.store.root:
            return "本地官方安装"
        return "官方本地来源" if record.path in self._sources else "随附官方来源"

    def refresh(self):
        """Called only when opening management or explicitly inspecting local offers."""
        self.offers.clear()
        self.conflicts.clear()
        self.errors.clear()
        base = layout.resources / "extensions"
        bundled = {} if layout.packaged else {base / folder: key for folder, key, _ in OFFICIAL}
        testing = self.dev.sources if self.dev else ()
        for path in dict.fromkeys((*bundled, *self._sources, *testing)):
            try:
                if path in bundled and path not in self._sources and not path.exists():
                    continue
                if path.is_relative_to(self._data):
                    raise InstallError("不能从扩展用户存档安装程序")
                record = self._identity(self.store.inspect(path))
                if ((path not in testing and record.digest not in self.official)
                        or (path in bundled and record.id != bundled[path])):
                    raise InstallError("扩展与登记的来源不匹配")
                if record.id in self.offers:
                    self.conflicts.add(record.id)
                else:
                    self.offers[record.id] = record
            except InstallError as exc:
                self.errors.append(str(exc))
            except (OSError, ValueError):
                self.errors.append("无法读取本机扩展来源")
