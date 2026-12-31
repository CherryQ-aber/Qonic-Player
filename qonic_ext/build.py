"""Build an explicit v1 program tree, never the surrounding project or virtual environment."""
from __future__ import annotations

import ast
from contextlib import nullcontext
from io import BytesIO
import json
from pathlib import Path
import stat
from zipfile import ZipFile, ZipInfo

from qonic_extension_api._manifest import MAX_MANIFEST, parse
from qonic_extension_api._package import (
    MAX_ARCHIVE, MAX_FILE, MAX_PAYLOAD, digest, document, inspect_package, release_integrity,
)
from .signing import MAGIC, signer


def read_file(path, limit):
    info = _check(path, False)
    if info.st_size > limit or info.st_nlink != 1:
        raise ValueError(f"{path.name} 超过文件上限或存在硬链接")
    with path.open("rb") as stream:
        data = stream.read(info.st_size + 1)
    if len(data) != info.st_size:
        raise ValueError(f"{path.name} 读取期间发生变化")
    return data


def _check(path, directory):
    info = path.lstat()
    valid = stat.S_ISDIR if directory else stat.S_ISREG
    if not valid(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
        raise ValueError(f"{path.name} 必须是普通目录或文件，不能使用链接")
    return info


def _payload(root):
    files, total = {}, 0

    def visit(directory, depth):
        nonlocal total
        _check(directory, True)
        for path in directory.iterdir():
            if depth > 10 or len(files) >= 512:
                raise ValueError("程序目录太深或文件数超限")
            if path.is_dir():
                if path.name != "__pycache__":
                    visit(path, depth + 1)
                continue
            name = path.relative_to(root).as_posix()
            if path.suffix.lower() not in (".py", ".svg", ".png", ".qml", ".qsb", ".json", ".txt"):
                raise ValueError(f"{name} 资源类型不支持，私钥和开发文件必须放在程序目录外")
            data = read_file(path, min(MAX_FILE, MAX_PAYLOAD - total))
            if MAGIC in data or b"PRIVATE KEY-----" in data:
                raise ValueError(f"{name} 疑似密钥材料，请移出扩展")
            total += len(data)
            files[name] = data

    for subdir in ("src", "resources"):
        visit(root / subdir, 2)
    return dict(sorted(files.items()))


def _encode(obj):
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _source(root: Path, refresh: bool):
    _check(root, True)
    raw = read_file(root / "manifest.json", MAX_MANIFEST)
    doc = document(raw, "manifest.json")
    payload = _payload(root)
    hashes = {name: digest(data) for name, data in payload.items()}
    if hashes != doc.get("files"):
        if not refresh:
            old = doc.get("files")
            if not isinstance(old, dict):
                raise ValueError("manifest.json 缺少 files 对象，可用 build 重新生成")
            changed = next(k for k in sorted(set(hashes) | old.keys()) if hashes.get(k) != old.get(k)
                           or k not in hashes)
            raise ValueError(f"manifest.json.files 与 {changed} 不一致，build 将重算包内清单")
        doc["files"] = hashes
        raw = _encode(doc)
    spec = parse(raw)
    if any(marker in raw for marker in (b"PRIVATE KEY-----", MAGIC.rstrip())):
        raise ValueError("manifest.json 不能包含密钥材料")
    if issue := spec.incompatibility():
        raise ValueError("manifest.json " + issue)
    for name, data in payload.items():
        if name.endswith(".py"):
            try:
                ast.parse(data.decode("utf-8-sig"), filename=name)
            except SyntaxError as exc:
                raise ValueError(f"{name}:{exc.lineno} Python 语法错误") from None
    return raw, payload, hashes


def build(root: Path, *, refresh=False, key: Path | None = None):
    if key and key.resolve().is_relative_to(root.resolve()):
        raise ValueError("签名密钥不能存放在扩展目录内")
    raw, payload, hashes = _source(root, refresh)
    with signer(key) if key else nullcontext(("", None)) as (publisher, sign):
        integrity = release_integrity(digest(raw), hashes, publisher)
        files = {"manifest.json": raw, "integrity.json": integrity}
        if sign:
            files["signature.json"] = _encode(sign(integrity))
    output = BytesIO()
    with ZipFile(output, "w", allowZip64=False) as archive:
        for name, contents in {**files, **payload}.items():
            archive.writestr(ZipInfo(name), contents)
    data = output.getvalue()
    return inspect_package(data), data


def inspect(path: Path):
    return inspect_package(read_file(path, MAX_ARCHIVE))
