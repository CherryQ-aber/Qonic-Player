"""Trusted, recoverable local program installation. Never runs source or touches user data."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
import os
from pathlib import Path
import re

from qonic_extension_api._package import (
    MAX_FILE as _FILE_LIMIT, MAX_ICON as _ICON_LIMIT, MAX_PAYLOAD as _PAYLOAD_LIMIT, Package,
)
from . import _installation_files as fs
from .approvals import Approvals, Pin
from .protected import SOURCE_OWNERS, authenticate, runtime_issue
from ._installation_files import BusyError, InstallError
from .manifest import MAX_MANIFEST, Manifest, ManifestError, parse, valid_id, version

__all__ = ("Store", "Record", "InstallError", "BusyError")

_MANIFEST = "manifest.json"
_RECEIPT = ".qonic-record"
_PHASES = (".stage-", ".previous-", ".undo-")
_JOURNAL = ".transaction-"


@dataclass(frozen=True, slots=True)
class Record:
    path: Path
    manifest: Manifest | None
    digest: str
    error: str = ""
    upgrade_only: bool = False
    approval: Pin | None = None

    @property
    def id(self) -> str:
        return self.manifest.id if self.manifest else self.path.name

    @property
    def third_party(self):
        return bool(self.approval and self.id not in SOURCE_OWNERS)

    @property
    def activation_issue(self) -> str:
        return "预览版已停止加载，请更新扩展。已有数据将保留" if self.upgrade_only else runtime_issue(self.manifest)


def _receipt(key: str, digest: str) -> bytes:
    return f"Qonic Extension 1\n{key}\n{digest}\n".encode("ascii")


def _validate_key(key: str) -> None:
    if not valid_id(key):
        raise InstallError("扩展标识无效")


def _hash(raw: bytes) -> str:
    return sha256(raw).hexdigest()


def _file(path: Path, expected: str, limit: int) -> bytes:
    raw = fs.read(path, limit)
    if _hash(raw) != expected:
        raise InstallError("扩展文件与可信清单不一致")
    return raw


def _locations(root: Path) -> dict[str, bool]:
    """Only recognized, case-exact installation IDs and their transaction siblings."""
    result = {}
    for name in os.listdir(root):
        folded = name.lower()
        for prefix in (*_PHASES, _JOURNAL):
            if folded.startswith(prefix):
                folded = folded[len(prefix):]
                break
        if valid_id(folded):
            result[folded] = result.get(folded, True) and name == name.lower()
    return result


class Store:
    """The host supplies registered absolute sources and the approved raw manifest pins."""

    def __init__(self, root: Path, trusted: frozenset[str], *, fault=None,
                 upgrade_only: frozenset[str] = frozenset(), approvals: Approvals | None = None):
        self.root = fs.local(root)
        self.trusted = frozenset(d for d in frozenset(trusted).union(upgrade_only)
                                 if type(d) is str and re.fullmatch("[0-9a-f]{64}", d))
        self.upgrade_only = self.trusted.intersection(upgrade_only)
        self.approvals = approvals
        self._fault = fault

    def _checkpoint(self, step: str) -> None:
        if self._fault:
            try:
                self._fault(step)
            except (InstallError, OSError):
                raise
            except Exception:
                raise InstallError("扩展文件事务中断") from None

    def _source(self, path: Path) -> None:
        fs.local(path)
        fs.directory(path)
        fs.directory(self.root, optional=True)
        root, source = self.root.resolve(), path.resolve(strict=True)
        if root.is_relative_to(source) or source.is_relative_to(root):
            raise InstallError("安装来源和安装目录必须独立")

    def _pins(self, key):
        if self.approvals is None or key is None or key.startswith("qonic.") and key not in SOURCE_OWNERS:
            return None, None
        return self.approvals.read(key)

    def publisher(self, key):
        current, pending = self._pins(key)
        if pending:
            # First install interrupted between recording approval and writing its journal.
            with fs.exclusive(self.root):
                self._prepare(key)
                current, _ = self._pins(key)
        return current

    def _metadata(self, path: Path, key: str | None = None) -> tuple[Record, bytes]:
        raw = fs.read(path / _MANIFEST, MAX_MANIFEST)
        digest = _hash(raw)
        approval = None
        if digest not in self.trusted:
            # External approvals cannot turn an arbitrary directory into a trusted source.
            approval = next((p for p in self._pins(key) if p and p.digest == digest), None)
            if not approval:
                raise InstallError("扩展清单未获信任或已改变")
        # Retired previews are recognized only for already installed, receipted
        # images and their transactions. Never accept them as a fresh offer.
        if key is None and digest in self.upgrade_only:
            raise InstallError("预览版已停止安装，请选择较新的版本")
        try:
            item = parse(raw)
        except ManifestError as exc:
            raise InstallError(str(exc)) from None
        if any({"__pycache__", "scripts", "tests"}.intersection(name.lower().split("/"))
               for name in item.files):
            raise InstallError("扩展载荷不能包含开发目录")
        if key is not None:
            if item.id != key or fs.read(path / _RECEIPT, 256) != _receipt(key, digest):
                raise InstallError("扩展安装登记与清单不匹配")
        if item.protected_source or item.id in SOURCE_OWNERS:
            if not approval:
                raise InstallError("受保护的来源仅可通过已验证的扩展包安装")
            # The matching approval and receipt were both checked above.
            authenticate(item, digest, approval.publisher, approval.signature, installed=key is not None)
        if approval and approval.version != item.version:
            raise InstallError("扩展版本与发布者授权不一致")
        return Record(path, item, digest, upgrade_only=digest in self.upgrade_only, approval=approval), raw

    def inspect(self, source: Path) -> Record:
        """Check metadata and file presence only. Development files never enter the image."""
        with fs.checked():
            self._source(source)
            record, _ = self._metadata(source)
            total = 0
            for name in record.manifest.files:
                total += fs.regular(source / name, _FILE_LIMIT).st_size
                if total > _PAYLOAD_LIMIT:
                    raise InstallError("扩展程序超过大小上限")
            return record

    def _image(self, path: Path, key: str | None = None, *, expected: str | None = None,
               partial: bool = False) -> tuple[Record, dict[str, bytes]]:
        record, raw = self._metadata(path, key)
        if expected is not None and record.digest != expected:
            raise InstallError("扩展版本已发生变化，请重新检查")
        manifest = record.manifest
        image = {_RECEIPT: _receipt(record.id, record.digest), _MANIFEST: raw}
        names = set(manifest.files)
        if key is not None:
            names = fs.layout(path, names | image.keys(), partial=partial)
        remaining = _PAYLOAD_LIMIT
        for name, digest in manifest.files.items():
            if name not in names:
                continue
            limit = _ICON_LIMIT if name == manifest.icon else _FILE_LIMIT
            data = _file(path / name, digest, min(limit, remaining))
            image[name] = data
            remaining -= len(data)
        return record, image

    def _current(self, record: Record) -> Path:
        _validate_key(record.id)
        path = self.root / record.id
        if record.error or not record.manifest or record.path != path:
            raise InstallError("需要有效的本机扩展安装记录")
        return path

    def payload(self, record: Record) -> dict[str, bytes]:
        """Always authenticate the *current* installation, including its exact file set."""
        path = self._current(record)
        if record.digest in self.upgrade_only:
            raise InstallError("已停用的预览版不能加载")
        with fs.checked(), fs.exclusive(self.root):
            current, image = self._image(path, record.id, expected=record.digest)
            if current.manifest != record.manifest or current.approval != record.approval:
                raise InstallError("扩展记录已改变")
            return {name: image[name] for name in current.manifest.files}

    def icon(self, record: Record) -> bytes:
        """Explicit management-page lookup, independent of entry point and payload reads."""
        with fs.checked():
            path = fs.local(record.path)
            if path.is_relative_to(self.root):
                with fs.exclusive(self.root):
                    current, _ = self._metadata(self._current(record), record.id)
                    return self._icon(current, record)
            self._source(path)
            current, _ = self._metadata(path)
            return self._icon(current, record)

    @staticmethod
    def _icon(current: Record, record: Record) -> bytes:
        if current != record:
            raise InstallError("扩展记录已改变")
        icon = current.manifest.icon
        return _file(current.path / icon, current.manifest.files[icon], _ICON_LIMIT)

    def discover(self) -> tuple[Record, ...]:
        with fs.checked():
            if not fs.directory(self.root, optional=True) or not _locations(self.root):
                return ()
            entries = []
            with fs.exclusive(self.root):
                for key, exact in sorted(_locations(self.root).items()):
                    path = self.root / key
                    try:
                        with fs.checked():
                            if not exact:
                                raise InstallError("扩展目录大小写冲突")
                            self._recover(key)
                            if fs.directory(path, optional=True):
                                entries.append(self._metadata(path, key)[0])
                    except InstallError as exc:
                        entries.append(Record(path, None, "", str(exc)))
            return tuple(entries)

    def _stage(self, key: str, image: dict[str, bytes]) -> Path:
        stage = self.root / (".stage-" + key)
        stage.mkdir(mode=0o700)
        for name, data in image.items():
            fs.write(stage / name, data)
            self._checkpoint("staging_file" if name in (_RECEIPT, _MANIFEST) else "staging_payload")
        self._checkpoint("staged")
        self._image(stage, key, expected=_hash(image[_MANIFEST]))
        return stage

    def _purge(self, path: Path, key: str, digest: str, *, removing: bool = False) -> None:
        """Remove only proven files. Keep the receipt and manifest until all children are gone."""
        fs.directory(path)
        names = set(os.listdir(path))
        if not names and not removing:
            # Crash between mkdir and first write, or last unlink and rmdir.
            fs.remove_empty(path)
            return
        if names == {_RECEIPT} and not removing:
            raw = fs.read(path / _RECEIPT, 256)
            if raw != _receipt(key, digest):
                raise InstallError("无法验证扩展事务登记")
            fs.remove_file(path / _RECEIPT, raw)
            fs.remove_empty(path)
            return

        record, files = self._image(path, key, expected=digest, partial=not removing)
        folders = set()
        for name in record.manifest.files:
            child = path / name
            if name in files:
                fs.remove_file(child, files[name])
                if removing:
                    self._checkpoint("uninstall_file")
                elif path.name.startswith((".previous-", ".undo-")):
                    self._checkpoint("cleanup_file")
            while child.parent != path:
                folders.add(child.parent)
                child = child.parent
        for folder in sorted(folders, key=lambda item: len(item.parts), reverse=True):
            if fs.directory(folder, optional=True):
                fs.remove_empty(folder)
        for name in (_MANIFEST, _RECEIPT):
            fs.remove_file(path / name, files[name])
        if removing:
            self._checkpoint("uninstall_empty")
        fs.remove_empty(path)

    def _begin(self, key: str, old: str, new: str) -> bytes:
        # Install/upgrade use a new pin. An empty new pin denotes uninstall.
        data = f"Qonic Transaction 1 {key} {old} {new}".encode("ascii")
        fs.write(self.root / (_JOURNAL + key), data)
        return data

    def _recover(self, key: str) -> None:
        self._recover_transaction(key)
        current, pending = self._pins(key)
        if pending:
            # The atomic program-directory rename, not this second write, is the commit point.
            active = self.root / key
            if fs.directory(active, optional=True):
                record, _ = self._image(active, key)
                if record.approval == pending:
                    current = pending
                elif not current or record.approval != current:
                    raise InstallError("扩展恢复时发布者登记发生变化")
            self.approvals.write(key, current, None)

    def _recover_transaction(self, key: str) -> None:
        """Under the store lock. Folder names encode commit points, never caller-provided paths."""
        active = self.root / key
        stage, previous, undo = (self.root / (prefix + key) for prefix in _PHASES)
        pending, detached, restoring = (fs.directory(p, optional=True) for p in (stage, previous, undo))
        journal = self.root / (_JOURNAL + key)
        try:
            raw = fs.read(journal, 256)
        except FileNotFoundError:
            if pending or detached or restoring:
                raise InstallError("扩展目录含未登记的事务文件，已保留原内容")
            return
        fields = raw.decode("ascii", errors="replace").split(" ")
        if len(fields) != 6 or fields[:4] != ["Qonic", "Transaction", "1", key]:
            raise InstallError("扩展事务登记无效")
        old, new = fields[-2:]
        trusted = self.trusted.union(p.digest for p in self._pins(key) if p)
        if (old == new or (old and old not in trusted) or (new and new not in trusted)
                or (restoring and new) or (detached and not (old and new))):
            raise InstallError("扩展事务版本未获信任")
        live = fs.directory(active, optional=True)
        if (restoring and (pending or detached)) or (pending and detached and live):
            raise InstallError("扩展存在冲突的未完成事务")
        if restoring and not live:  # Last rmdir committed the uninstall.
            self._purge(undo, key, old)
        elif restoring:
            _, image = self._image(undo, key, expected=old)
            existing = fs.layout(active, set(image), partial=True)
            for name in existing:
                if fs.read(active / name, len(image[name])) != image[name]:
                    raise InstallError("扩展恢复遇到未知内容，已保留原文件")
            for name, data in image.items():
                if name not in existing:
                    fs.write(active / name, data)
            self._image(active, key, expected=_hash(image[_MANIFEST]))
            fs.rename(undo, stage)
            pending = True
        if detached:
            if live:  # Publishing stage as active committed the upgrade.
                self._image(active, key, expected=new)
                self._purge(previous, key, old)
            else:
                self._image(previous, key, expected=old)
                fs.rename(previous, active)
        if pending:
            self._purge(stage, key, new or old)
        fs.remove_file(journal, raw)

    def _prepare(self, key: str) -> Path:
        if not _locations(self.root).get(key, True):
            raise InstallError("扩展目录大小写冲突")
        self._recover(key)
        return self.root / key

    def install(self, source: Path, *, expected_digest: str) -> Record:
        with fs.checked():
            if type(expected_digest) is not str or expected_digest not in self.trusted:
                raise InstallError("需要已登记的可信扩展版本")
            self._source(source)
            record, image = self._image(source, expected=expected_digest)
            return self._publish(record, image)

    def install_package(self, package: Package, *, expected: Record | None, prior: Pin | None) -> Record:
        """Verified in-memory image. No temporary extraction or installer execution."""
        # Derive every staging path from the re-parsed manifest, never from a
        # caller-supplied image. The normal file reader has already checked each hash.
        spec = parse(package.raw)
        if (spec != package.manifest or _hash(package.raw) != package.digest
                or spec.files.keys() != package.payload.keys()):
            raise InstallError("待写入的扩展清单已改变")
        key, digest = spec.id, package.digest
        approval = None
        protected = authenticate(spec, digest, package.publisher, package.signature)
        if digest in self.upgrade_only or protected and digest in self.trusted:
            raise InstallError("预览版已停止安装或来源登记冲突")
        if digest not in self.trusted:
            if self.approvals is None or key.startswith("qonic.") and not protected:
                raise InstallError("不能使用保留的官方扩展标识")
            approval = Pin.candidate(package)
        record = Record(self.root / key, package.manifest, digest, approval=approval)
        image = {_RECEIPT: _receipt(key, digest), _MANIFEST: package.raw}
        image.update((name, package.payload[name]) for name in spec.files)
        with fs.checked():
            return self._publish(record, image, package=package, expected=expected, prior=prior)

    def _publish(self, record, image, *, package=None, expected=None, prior=None):
        key = record.id
        fs.directory(self.root, create=True)
        with fs.exclusive(self.root):
            active = self._prepare(key)
            previous = self.root / (".previous-" + key)
            upgrade = fs.directory(active, optional=True)
            if upgrade:
                old, installed = self._image(active, key)
                if package and old != expected:
                    raise InstallError("现有安装已改变，请重新检查")
                if bool(old.approval) != bool(record.approval):
                    raise InstallError("不能跨来源覆盖现有安装")
                if old.digest == record.digest:
                    return old
                if version(record.manifest.version) <= version(old.manifest.version):
                    raise InstallError("不允许版本回退或同版本替换")
                for name in installed:
                    fs.removable(active / name)
            elif expected:
                raise InstallError("原扩展已卸载，请重新检查")
            old_digest = old.digest if upgrade else ""
            if record.approval:
                current = self._pins(key)[0]
                if current != prior:
                    raise InstallError("发布者记录已改变，请重新检查")
                if current:
                    current.check(package)
                self.approvals.write(key, current, record.approval)
            try:
                if record.approval:
                    self._checkpoint("approval_started")
                journal = self._begin(key, old_digest, record.digest)
                self._checkpoint("transaction_started")
                stage = self._stage(key, image)
                if upgrade:
                    fs.rename(active, previous)
                    self._checkpoint("upgrade_detached")
                    # Verify again after the old directory has moved.
                    self._image(stage, key, expected=record.digest)
                fs.rename(stage, active)
                self._checkpoint("install_committed")
                if upgrade:
                    self._purge(previous, key, old_digest)
                fs.remove_file(self.root / (_JOURNAL + key), journal)
                if record.approval:
                    self.approvals.write(key, record.approval, None)
            except Exception:
                self._recover(key)
                raise
            return Record(active, record.manifest, record.digest, approval=record.approval)

    def uninstall(self, extension_id: str, *, expected_digest: str | None = None) -> None:
        _validate_key(extension_id)
        with fs.checked():
            if not fs.directory(self.root, optional=True):
                return
            with fs.exclusive(self.root):
                active = self._prepare(extension_id)
                if not fs.directory(active, optional=True):
                    return
                # A deferred removal must never delete a newer installation.
                record, image = self._image(active, extension_id, expected=expected_digest)
                for name in image:
                    fs.removable(active / name)
                undo = self.root / (".undo-" + extension_id)
                journal = self._begin(extension_id, record.digest, "")
                try:
                    self._checkpoint("transaction_started")
                    stage = self._stage(extension_id, image)
                    fs.rename(stage, undo)
                    self._checkpoint("uninstall_backed_up")
                    self._purge(active, extension_id, record.digest, removing=True)
                    self._checkpoint("uninstall_committed")
                    self._purge(undo, extension_id, record.digest)
                    fs.remove_file(self.root / (_JOURNAL + extension_id), journal)
                except Exception:
                    self._recover(extension_id)
                    raise
