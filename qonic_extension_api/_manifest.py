"""Small, bounded and declarative v1 manifests. Parsing never imports an entry point."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
import json
import keyword
import re
from types import MappingProxyType
import unicodedata

from qonic_extension_api import API_VERSION, CAPABILITIES as INDEX, PERMISSIONS, SDK_VERSION, compatible
from ._declarations import Contracts, parse_contracts
from ._host import VERSION

# SDK v1 manifests use the three numeric components even on preview hosts.
HOST_VERSION = VERSION.partition("-")[0]

MAX_MANIFEST = 256 * 1024
CAPABILITIES = PERMISSIONS
_OPTIONAL = {"protectedSource", "author", "locales", "minSdkVersion", "capabilityDependencies", "providedServices", "serviceDependencies"}
_FIELDS = frozenset(("manifestVersion", "id", "name", "displayName", "version", "description",
                     "category", "icon", "entry", "apiVersion", "minHostVersion", "capabilities",
                     "activation", "dependencies", "optionalDependencies", "enabledByDefault", "files"))
_ID = re.compile(r"[a-z][a-z0-9_-]{0,30}(?:\.[a-z][a-z0-9_-]{0,30})+")
_RESERVED = {"con", "prn", "aux", "nul", *(f"{p}{n}" for p in ("com", "lpt") for n in range(10))}


class ManifestError(ValueError):
    """Only bounded, non-private failure descriptions are shown to the user."""


def _require(ok, message="扩展清单格式无效"):
    if not ok:
        raise ManifestError(message)


def _object(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs), "扩展清单存在重复字段")
    return result


def _text(value, size=96):
    _require(type(value) is str and 0 < len(value) <= size and value == value.strip()
             and value.isprintable() and not any(c in value for c in "<>"))
    return value


def valid_id(value: str) -> bool:
    return (type(value) is str and len(value) <= 96 and bool(_ID.fullmatch(value))
            and not re.fullmatch(r"host-[a-z][a-z0-9_-]*\.json", value)
            and not _RESERVED.intersection(value.split(".")))


def version(value: str) -> tuple[int, ...]:
    parts = _text(value, 23).split(".")
    _require(len(parts) == 3 and all(re.fullmatch(r"0|[1-9][0-9]{0,6}", part) for part in parts),
             "版本须为三段数字")
    return tuple(map(int, parts))


def _list(value, limit=32):
    _require(type(value) is list and len(value) <= limit)
    return value


def _names(value, allowed):
    items = _list(value)
    _require(all(type(v) is str for v in items) and len(set(items)) == len(items)
             and set(items) <= allowed, "扩展能力或激活条件无效")
    return frozenset(items)


def _dependencies(value, seen):
    result = {}
    for item in _list(value):
        if type(item) is str:
            item = {"id": item, "minVersion": "0.0.0"}
        _require(type(item) is dict and item.keys() == {"id", "minVersion"})
        key = item["id"]
        _require(valid_id(key) and key not in seen, "重复依赖或依赖自身")
        seen.add(key)
        version(item["minVersion"])
        result[key] = item["minVersion"]
    return MappingProxyType(result)


def _files(files, entry, icon):
    _require(type(files) is dict and 1 <= len(files) <= 512, "缺少扩展文件清单")
    package = entry.split(".")[0]
    folded = {}
    for name, digest in files.items():
        _require(type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest), "文件摘要无效")
        parts = name.split("/")
        _require(2 <= len(parts) <= 10 and len(name) <= 180, "文件路径无效")
        for i, part in enumerate(parts):
            _require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", part)
                     and not part.endswith(".") and part.split(".")[0].lower() not in _RESERVED,
                     "文件路径无效")
            prefix = "/".join(parts[:i+1])
            _require(folded.setdefault(prefix.lower(), prefix) == prefix
                     and (i == len(parts)-1 or prefix not in files), "文件路径冲突")
        if parts[0] == "src":
            _require(len(parts) >= 3 and parts[1] == package and name.endswith(".py")
                     and all(p.isidentifier() and not keyword.iskeyword(p)
                             for p in [*parts[1:-1], parts[-1][:-3]])
                     and all("/".join(parts[:i]) + "/__init__.py" in files for i in range(2, len(parts))),
                     "扩展模块必须在独立包内")
        else:
            _require(parts[0] == "resources" and parts[-1].rsplit(".", 1)[-1] in
                     {"svg", "png", "json", "qml", "txt", "qsb"}, "不支持的扩展资源")
    for path in folded:
        if path.startswith("src/") and path.endswith(".py"):
            _require(path[:-3] not in folded, "模块和包不能同名")
    _require("src/" + entry.replace(".", "/") + ".py" in files, "缺少扩展入口")
    _require(icon in files and icon.startswith("resources/") and icon.endswith((".svg", ".png")),
             "缺少扩展图标")
    return MappingProxyType(files)


@dataclass(frozen=True, slots=True)
class ProtectedSource:
    """Private adapter declaration. Only the player can authenticate its owner."""

    source: str
    runtime: frozenset[str]
    permissions: frozenset[str]


def _protected(doc, caps):
    if "protectedSource" not in doc:
        return None
    value = doc["protectedSource"]
    _require(doc["id"].startswith("qonic.") and "music.sources.v1" in caps
             and type(value) is dict and value.keys() == {"apiVersion", "id", "runtime", "permissions"}
             and type(value["apiVersion"]) is int and value["apiVersion"] == 1
             and type(value["id"]) is str and re.fullmatch("[a-z][a-z0-9_-]{0,30}", value["id"]),
             "受保护来源需要第一方身份、音乐源能力及兼容的适配接口")
    runtime = _names(value["runtime"], {"qt.webengine"})
    permissions = _names(value["permissions"], {"managed.stream", "source.ui", "source.network",
                                                 "account.session", "account.edit", "edit.diagnostics"})
    _require("account.edit" not in permissions or "account.session" in permissions,
             "平台编辑需要独立账号会话声明")
    return ProtectedSource(value["id"], runtime, permissions)


@dataclass(frozen=True, slots=True)
class Manifest:
    id: str
    name: str
    display_name: str
    description: str
    category: str
    icon: str
    version: str
    api_version: int
    min_host_version: str
    entry: str
    capabilities: frozenset[str]
    activation: str
    dependencies: Mapping[str, str]
    optional_dependencies: Mapping[str, str]
    files: Mapping[str, str]
    locales: Mapping[str, Mapping[str, str]]
    contracts: Contracts
    author: str = ""
    protected_source: ProtectedSource | None = None

    def incompatibility(self) -> str:
        if self.api_version != API_VERSION:
            return f"需要扩展 API {self.api_version}，当前为 {API_VERSION}"
        if version(self.min_host_version) > version(HOST_VERSION):
            return f"需要 Qonic Player {self.min_host_version} 或更高版本"
        if not compatible(SDK_VERSION, self.contracts.sdk):
            return f"需要兼容的扩展 SDK {self.contracts.sdk}"
        for key, requirement in self.contracts.capabilities.items():
            if requirement.optional:
                continue
            capability = INDEX.get(key)
            if not capability or not capability.version or not compatible(capability.version, requirement.minimum):
                return f"缺少兼容的能力 {key} {requirement.minimum}"
            if not self.capabilities.issuperset(capability.required_permissions):
                return f"缺少能力授权声明 {key}"
        return ""

    def translated(self, locale: str) -> tuple[str, str]:
        variant = self.locales.get(locale) or self.locales.get(locale.partition("-")[0])
        if variant:
            return variant["displayName"], variant["description"]
        return self.display_name, self.description


def parse(raw: bytes) -> Manifest:
    _require(type(raw) is bytes and len(raw) <= MAX_MANIFEST, "扩展清单过大或无法读取")
    try:
        doc = json.loads(raw.decode("utf-8"), object_pairs_hook=_object)
    except (ValueError, RecursionError) as exc:
        raise ManifestError("清单不是有效的 UTF-8 JSON 或包含重复字段") from exc
    _require(type(doc) is dict, "manifest.json 需要对象")
    if missing := _FIELDS - doc.keys():
        raise ManifestError("manifest.json 缺少字段 " + "、".join(sorted(missing)))
    if unknown := doc.keys() - _FIELDS - _OPTIONAL:
        name = next(iter(unknown))
        detail = " " + name if re.fullmatch(r"[a-zA-Z][a-zA-Z0-9_]{0,48}", name) else ""
        raise ManifestError("manifest.json 未知字段" + detail)
    _require(type(doc["manifestVersion"]) is int and doc["manifestVersion"] == 1, "清单版本不兼容")
    _require(valid_id(doc["id"]), "manifest.json 的 id 无效，请检查命名空间、大小写和保留名")
    _require(type(doc["apiVersion"]) is int and 1 <= doc["apiVersion"] <= 65535, "API 版本无效")
    _require(doc["enabledByDefault"] is False, "扩展必须由用户主动启用")
    _require(doc["category"] in ("tools", "personal", "visual", "experimental"), "未知扩展分类")
    entry = _text(doc["entry"])
    _require(re.fullmatch(r"[a-z][a-z0-9_]{1,63}\.[a-z][a-z0-9_]{0,62}", entry)
             and entry.split(".")[0] not in ("qonic_player", "qonic_extension_api"), "扩展入口无效")
    for field in ("version", "minHostVersion"):
        try:
            version(doc[field])
        except ManifestError:
            raise ManifestError(f"manifest.json 的 {field} 须为三段数字") from None
    caps = _names(doc["capabilities"], CAPABILITIES)
    for key in sorted(caps):
        _require(caps.issuperset(INDEX[key].dependencies), f"{key} 缺少配套能力声明")
    try:
        contracts = parse_contracts(doc, caps)
    except ValueError:
        raise ManifestError("扩展服务、版本或权限声明无效") from None
    if any(key.startswith("music.") for key in caps):
        _require(compatible(contracts.sdk, "1.2.0"), "音乐源需要 minSdkVersion 1.2.0 或更高的兼容版本")
    activation = _names(doc["activation"], {"onPlayerReady", "onDemand"})
    _require(len(activation) == 1, "只允许一个激活条件")
    translations = doc.get("locales", {})
    _require(type(translations) is dict and len(translations) <= 32)
    for lang, values in translations.items():
        _require(re.fullmatch(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}", lang)
                 and type(values) is dict and values.keys() == {"displayName", "description"})
        _text(values["displayName"], 64)
        _text(values["description"], 360)
    author = _text(doc["author"], 64) if "author" in doc else ""
    if author and not doc["id"].startswith("qonic."):
        label = "".join(unicodedata.normalize("NFKC", author).casefold().split())
        _require(label not in {"qonic", "qonicplayer", "qonic官方", "qonicplayer官方", "cherryqstudio"},
                 "第三方扩展不能使用官方作者标识")
    seen = {doc["id"]}
    return Manifest(doc["id"], _text(doc["name"]), _text(doc["displayName"], 64),
                    _text(doc["description"], 360), doc["category"], _text(doc["icon"], 180),
                    doc["version"], doc["apiVersion"], doc["minHostVersion"], entry,
                    caps, next(iter(activation)), _dependencies(doc["dependencies"], seen),
                    _dependencies(doc["optionalDependencies"], seen), _files(doc["files"], entry, doc["icon"]),
                    MappingProxyType({k: MappingProxyType(v) for k, v in translations.items()}),
                    contracts, author, _protected(doc, caps))
