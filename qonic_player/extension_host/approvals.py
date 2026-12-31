"""Local file release approvals, independent of program files and profile grants.

Only the program-store lock may publish or settle a pending approval. A known
publisher stays bound after uninstall, including when personal data is cleared.
"""
from __future__ import annotations

from base64 import b64decode, b64encode
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
from secrets import token_hex

from qonic_extension_api._package import Package, document
from . import _installation_files as fs
from .protected import SOURCE_OWNERS
from .manifest import valid_id, version


@dataclass(frozen=True, slots=True)
class Pin:
    digest: str
    version: str
    publisher: str
    generation: str
    proof: str = ""

    @property
    def signature(self):
        return b64decode(self.proof, validate=True)

    @classmethod
    def candidate(cls, package: Package):
        proof = b64encode(package.signature).decode("ascii") if package.manifest.protected_source else ""
        return cls(package.digest, package.manifest.version, package.publisher, token_hex(16), proof)

    def check(self, package: Package):
        if self.publisher and self.publisher != package.publisher:
            if not package.publisher:
                raise fs.InstallError("不能以未签名版本替换已签名扩展，已保留原发布者")
            raise fs.InstallError("发布者签名密钥已改变，不能覆盖此扩展或接管其存档")
        incoming = version(package.manifest.version)
        if incoming < version(self.version):
            raise fs.InstallError("降级可能损坏已有存档，不能安装较早版本")
        if incoming == version(self.version) and (self.digest != package.digest or self.publisher != package.publisher):
            raise fs.InstallError("同版本的内容或发布者不同，请使用更高版本")


def _parse(value):
    if value is None:
        return None
    pin = Pin(**value)
    version(pin.version)
    if (not re.fullmatch("[0-9a-f]{64}", pin.digest) or not re.fullmatch("[0-9a-f]{32}", pin.generation)
            or pin.publisher != "" and not re.fullmatch("[0-9a-f]{64}", pin.publisher)):
        raise ValueError
    if type(pin.proof) is not str or len(pin.signature) > 2048:
        raise ValueError
    return pin


class Approvals:
    def __init__(self, directory: Path):
        self.directory = directory

    def _file(self, key):
        if not valid_id(key) or key.startswith("qonic.") and key not in SOURCE_OWNERS:
            raise fs.InstallError("不能为保留标识写入第三方授权")
        return self.directory / (key + ".json")

    @staticmethod
    def _limit(key):
        return 8192 if key in SOURCE_OWNERS else 2048

    def read(self, key) -> tuple[Pin | None, Pin | None]:
        path = self._file(key)
        try:
            obj = document(fs.read(path, self._limit(key)), "扩展授权")
            if obj.keys() != {"id", "current", "pending"} or obj["id"] != key:
                raise ValueError
            current, pending = _parse(obj["current"]), _parse(obj["pending"])
            if not (current or pending):
                raise ValueError
            return current, pending
        except FileNotFoundError:
            return None, None
        except (ValueError, TypeError, RecursionError):
            raise fs.InstallError("发布者授权记录异常，已暂停该扩展") from None

    def write(self, key, current: Pin | None, pending: Pin | None):
        path = self._file(key)
        if not current and not pending:
            fs.remove_file(path, fs.read(path, self._limit(key)))
            return
        fs.directory(self.directory, create=True)
        data = json.dumps(dict(id=key, current=asdict(current) if current else None,
                               pending=asdict(pending) if pending else None)).encode("ascii")
        temp = self.directory / (".publishing-" + token_hex(16))
        fs.write(temp, data)
        try:
            try:
                fs.regular(path, self._limit(key))
            except FileNotFoundError:
                pass
            os.replace(temp, path)
        except Exception:
            fs.remove_file(temp, data)
            raise
