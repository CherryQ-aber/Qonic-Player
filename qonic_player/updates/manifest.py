"""Small, declarative, domain-separated desktop release statements."""
from __future__ import annotations

from datetime import datetime
import json
import re

from qonic_extension_api import _host as host
from qonic_extension_api._publisher import SignatureError, verify
from . import UpdateError

MAX_INDEX = 96 * 1024
MAX_ZIP = 4 * 1024**3
MAX_TREE = 8 * 1024**3
DIGEST = re.compile("[0-9a-f]{64}")
FIELDS = {*host.identity(""), "minUpdater", "publishedAt", "releaseNotes", "package"}
PACKAGE = {"url", "size", "sha256", "filesSha256", "unpackedSize"}
INVALID = "更新清单验证失败，请稍后重新检查。"


def _unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("Duplicate keys")
    return obj


def parse(raw, limit=MAX_INDEX):
    try:
        if len(raw) <= limit:
            obj = json.loads(raw.decode("utf8"), object_pairs_hook=_unique,
                             parse_constant=lambda _: None)
            if type(obj) is dict:
                return obj
    except (ValueError, RecursionError, OverflowError):
        pass
    raise UpdateError(INVALID)


def message(body: dict) -> bytes:
    canonical = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)
    return b"Qonic Desktop Release\0" + canonical.encode("utf8")


def order(value: str, channel=host.CHANNEL):
    """Numeric X.Y.Z, optionally -rc.N in preview only. No lexical / revision ordering."""
    part = r"(0|[1-9][0-9]{0,4})"
    match = re.fullmatch(r"\.".join([part] * 3) + r"(?:-rc\.([1-9][0-9]{0,4}))?", value) if type(value) is str else None
    if not match or (match[4] and channel != "preview"):
        raise UpdateError("版本号与当前发行渠道不兼容。")
    parts = tuple(int(n) for n in match.groups()[:3])
    if max(parts) > 65535:
        raise UpdateError(INVALID)
    return (*parts, not match[4], int(match[4] or 0))


def valid_int(value, maximum=65535):
    return type(value) is int and 0 < value <= maximum


def validate(body, source):
    if (type(body) is not dict or body.keys() != FIELDS or not valid_int(body["schemaVersion"])
            or body["schemaVersion"] != host.UPDATE_SCHEMA):
        raise UpdateError(INVALID)
    if body["product"] != host.PRODUCT or body["channel"] != host.CHANNEL:
        raise UpdateError("更新产品或发行渠道不匹配。")
    if body["platform"] != host.PLATFORM or body["architecture"] != host.ARCHITECTURE:
        raise UpdateError("当前系统或处理器架构与此版本不兼容。")
    if (not all(valid_int(body[key]) for key in ("dataEpoch", "minUpdater", "updaterVersion"))
            or body["minUpdater"] > host.UPDATER_VERSION or body["updaterVersion"] < host.UPDATER_VERSION):
        raise UpdateError("更新程序版本不兼容，请使用完整发行包。")
    if body["dataEpoch"] != host.DATA_EPOCH:
        raise UpdateError("此版本涉及不兼容的数据迁移，已停止安装。请先备份并查看发行说明。")
    order(body["version"])
    notes = body["releaseNotes"]
    if (type(body["build"]) is not str or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", body["build"])
            or type(body["publishedAt"]) is not str or type(notes) is not list or not 1 <= len(notes) <= 60
            or not all(type(s) is str and s.strip() and len(s) <= 800 and s.isprintable() for s in notes)):
        raise UpdateError(INVALID)
    try:
        stamp = body["publishedAt"]
        fmt = "%Y-%m-%dT%H:%M:%SZ"
        if datetime.strptime(stamp, fmt).strftime(fmt) != stamp:
            raise ValueError
    except ValueError:
        raise UpdateError(INVALID) from None
    package = body["package"]
    if (type(package) is not dict or package.keys() != PACKAGE
            or not valid_int(package["size"], MAX_ZIP)
            or not valid_int(package["unpackedSize"], MAX_TREE)
            or not all(type(package[k]) is str and DIGEST.fullmatch(package[k])
                       for k in ("sha256", "filesSha256"))
            or type(package["url"]) is not str or not package["url"].endswith(".zip")):
        raise UpdateError(INVALID)
    source.check(package["url"], "asset")
    if hasattr(source, "check_release"):
        source.check_release(body["version"], package["url"])
    return body


def verified(raw: bytes, source) -> dict:
    if source is None or not DIGEST.fullmatch(source.publisher):
        raise UpdateError("更新来源尚未配置。")
    obj = parse(raw)
    if obj.keys() != {"release", "signature"}:
        raise UpdateError(INVALID)
    try:
        verify(obj["signature"], message(obj["release"]), source.publisher)
    except (SignatureError, UnicodeError, RecursionError, OverflowError, ValueError):
        raise UpdateError("更新清单验证失败，无法确认软件发布者。") from None
    return validate(obj["release"], source)


def compare(body, current, installed_digest):
    left, right = order(body["version"]), order(current["version"])
    if left == right and (body["build"] != current["build"]
                          or body["package"]["filesSha256"] != installed_digest):
        raise UpdateError("相同版本的程序内容或构建标识有变化，请重新核实发行信息。")
    return (left > right) - (left < right)


def upgrade(raw, source, current, installed_digest):
    release = verified(raw, source)
    if compare(release, current, installed_digest) != 1:
        raise UpdateError("已停止重复安装或降级，请重新检查更新。")
    return release
