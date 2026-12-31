"""The offline SDK and host share this non-extracting, bounded .qonicext v1 reader."""
from __future__ import annotations

from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO, StringIO
import json
import re
import stat
import struct
import tokenize
from types import MappingProxyType
from typing import Mapping
from zipfile import BadZipFile, ZipFile, ZIP_DEFLATED, ZIP_STORED
import zlib

from ._manifest import MAX_MANIFEST, Manifest, parse
from ._publisher import verify

FORMAT = 1
MAX_FILE = 16 * 1024 * 1024
MAX_PAYLOAD = 64 * 1024 * 1024
MAX_ARCHIVE = MAX_PAYLOAD + 2 * 1024 * 1024
MAX_ICON = 64 * 1024
_METADATA = {"manifest.json": MAX_MANIFEST, "integrity.json": MAX_MANIFEST, "signature.json": 2048}
_LOCAL = struct.Struct("<4s5H3I2H")
_END = struct.Struct("<4s4H2IH")


@dataclass(frozen=True, slots=True)
class Package:
    manifest: Manifest
    raw: bytes
    payload: Mapping[str, bytes]
    publisher: str
    digest: str
    archive_digest: str
    signature: bytes = b""


class PackageError(ValueError):
    """Only static descriptions or manifest-validated names may reach player UI."""


def _require(ok, message):
    if not ok:
        raise PackageError(message)


def digest(raw):
    return sha256(raw).hexdigest()


def release_integrity(manifest_digest, hashes, publisher):
    """Deterministic SDK encoding for a signature rechecked after installation."""
    obj = dict(formatVersion=FORMAT, manifestSha256=manifest_digest,
               files=dict(sorted(hashes.items())), publisher=publisher)
    return (json.dumps(obj, ensure_ascii=False, indent=2) + "\n").encode("utf-8")


def _distinct(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError
    return result


def document(data, label):
    try:
        obj = json.loads(data.decode("utf-8"), object_pairs_hook=_distinct)
        if type(obj) is not dict:
            raise ValueError
        return obj
    except json.JSONDecodeError as exc:
        raise PackageError(f"{label} 第 {exc.lineno} 行第 {exc.colno} 列的 JSON 无效") from None
    except (ValueError, RecursionError):
        raise PackageError(f"{label} 需要 UTF-8 JSON 对象，字段不能重复") from None


def _directory(raw):
    # Bound central metadata *before* ZipFile allocates an object for each member.
    _require(type(raw) is bytes and _END.size <= len(raw) <= MAX_ARCHIVE, "扩展包大小无效")
    end, disk, start, entries, count, size, offset, comment = _END.unpack_from(raw, len(raw) - _END.size)
    _require(end == b"PK\x05\x06" and not (disk or start or comment) and 3 <= entries == count <= 515
             and 46 * count <= size <= 226 * count and offset + size + _END.size == len(raw),
             "ZIP 目录损坏、文件数量超限或包含不支持的附加数据")
    # Reject ZIP64 locators (including a disguised one at the end of a filename).
    _require(raw[-42:-38] != b"PK\x06\x07", "不支持 ZIP64")
    return count, offset


def _index(archive, count, offset):
    records = archive.infolist()
    _require(len(records) == count and archive.start_dir == offset, "ZIP 目录数量或偏移无效")
    result, used, total = {}, 0, 0
    for info in sorted(records, key=lambda x: x.header_offset):
        name = info.orig_filename
        _require(name == info.filename and name.isascii() and not info.extra and not info.comment
                 and not info.volume and not info.flag_bits & ~0x800
                 and info.compress_type in (ZIP_STORED, ZIP_DEFLATED)
                 and info.header_offset == used and len(name) <= 180
                 and stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG)
                 and not info.external_attr & 0x418 and not info.is_dir(),
                 "ZIP 含链接、重解析点、目录、特殊路径或不支持的文件属性")
        # Payload spelling, Windows components and every prefix are checked by Manifest._files.
        _require(name not in result and (name in _METADATA or name.startswith(("src/", "resources/"))),
                 "ZIP 文件路径重复、越界或不在扩展清单内")
        _require(info.file_size <= _METADATA.get(name, MAX_FILE)
                 and info.file_size <= max(65536, info.compress_size * 200), "ZIP 单文件大小或压缩比超限")
        total += info.file_size if name not in _METADATA else 0
        used += _LOCAL.size + len(name) + info.compress_size
        result[name] = info
    _require(used == offset and total <= MAX_PAYLOAD, "ZIP 文件区不连续或解压总量超限")
    _require({"manifest.json", "integrity.json"} <= result.keys(), "缺少 manifest.json 或 integrity.json")
    return result


def _read(raw, info):
    # ZipExtFile normally stops at the declared length. Check the actual stream
    # terminator too, so a false size cannot conceal additional inflated bytes.
    base = info.header_offset
    magic, _, flags, method, _, _, crc, packed, size, names, extra = _LOCAL.unpack_from(raw, base)
    start = base + _LOCAL.size
    _require(magic == b"PK\x03\x04" and not extra and flags == info.flag_bits
             and method == info.compress_type and crc == info.CRC and packed == info.compress_size
             and size == info.file_size and raw[start:start + names] == info.filename.encode("ascii"),
             "ZIP 本地文件头与目录冲突")
    data = raw[start + names:start + names + packed]
    if method == ZIP_DEFLATED:
        inflater = zlib.decompressobj(-15)
        data = inflater.decompress(data, size + 1)
        _require(inflater.eof and not inflater.unused_data, "ZIP 解压长度异常或数据不完整")
    _require(len(data) == size and zlib.crc32(data) == crc, "ZIP 文件长度或校验错误")
    return data


def _factory(source: bytes, name: str):
    # No import, encoding-cookie lookup or evaluation on the installation path.
    try:
        if len(source) <= 512 * 1024:
            tokens = tokenize.generate_tokens(StringIO(source.decode("utf-8-sig")).readline)
            for token in tokens:
                if token.start[1] == 0 and token.string == "def" and next(tokens).string == "create":
                    if next(tokens).string == "(" and next(tokens).string == ")" and next(tokens).string in (":", "->"):
                        return
                    break
    except (UnicodeError, tokenize.TokenError, SyntaxError, StopIteration):
        pass
    raise PackageError(f"{name} 需要 UTF-8、至多 512 KiB 和顶层 def create()")


def inspect_package(raw: bytes) -> Package:
    """Verify exact byte sets, publisher and structure. Official identity belongs to the host."""
    count, offset = _directory(raw)
    try:
        with ZipFile(BytesIO(raw)) as archive:
            index = _index(archive, count, offset)
        manifest_raw = _read(raw, index["manifest.json"])
        manifest = parse(manifest_raw)
        _require(manifest.author or manifest.id.startswith("qonic."), "manifest.json 缺少第三方作者 author")
        _require(index.keys() - _METADATA.keys() == manifest.files.keys(), "ZIP 载荷与 manifest.json 文件列表不符")
        _require(index[manifest.icon].file_size <= MAX_ICON, "图标超过 64 KiB")
        integrity = _read(raw, index["integrity.json"])
        obj = document(integrity, "integrity.json")
        expected = digest(manifest_raw)
        _require(obj.keys() == {"formatVersion", "manifestSha256", "files", "publisher"}
                 and type(obj["formatVersion"]) is int and obj["formatVersion"] == FORMAT
                 and obj["manifestSha256"] == expected and obj["files"] == manifest.files,
                 "integrity.json 包格式版本、清单或文件摘要不一致")
        publisher = obj["publisher"]
        _require(type(publisher) is str and (publisher == "" or re.fullmatch("[a-f0-9]{64}", publisher))
                 and bool(publisher) == ("signature.json" in index), "签名文件与发布者标记不一致")
        signature = _read(raw, index["signature.json"]) if publisher else b""
        if publisher:
            verify(document(signature, "signature.json"), integrity, publisher)
        payload = {}
        for name, checksum in manifest.files.items():
            _require(not {"scripts", "tests", "__pycache__"}.intersection(name.lower().split("/")),
                     f"{name} 不能包含开发目录")
            data = _read(raw, index[name])
            _require(digest(data) == checksum, f"{name} 文件完整性校验失败")
            payload[name] = data
        entry = "src/" + manifest.entry.replace(".", "/") + ".py"
        _factory(payload[entry], entry)
        return Package(manifest, manifest_raw, MappingProxyType(payload), publisher, expected, digest(raw), signature)
    except (BadZipFile, NotImplementedError, UnicodeError, struct.error, zlib.error, RecursionError, EOFError):
        raise PackageError("ZIP 格式或压缩数据损坏") from None
