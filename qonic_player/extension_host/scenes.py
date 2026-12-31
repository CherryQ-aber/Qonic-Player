"""One operation-thread scene. No Qt, user data directory or file URL crosses the bridge."""
from __future__ import annotations

from dataclasses import dataclass
import json
from math import isfinite
import re
from struct import pack
from types import MappingProxyType
from uuid import uuid4

from .context import _key
from .installation import InstallError


@dataclass(frozen=True, slots=True)
class Ticket:
    owner: str
    profile: str
    digest: str
    generation: object
    request: int
    key: str
    token: str


@dataclass(frozen=True, slots=True)
class Proposal:
    ticket: Ticket
    entry: str
    archive: bytes
    state: dict
    demo: bool
    presented: frozenset[str]
    replaceable: frozenset[str]
    assets: frozenset[str]
    compiler_token: str
    sources: bytes


# A lint gate for the reviewed, in-process QtQuick dialect, not a sandbox for
# untrusted code. Review and pin the entire source, including all relative QML.
_UNSUPPORTED = re.compile(
    r"\b(?:Window|ApplicationWindow|window|Screen|Overlay|Popup|Shortcut|Action|Settings|"
    r"contentItem|children|resources|nextItemInFocusChain|activeFocusItem|focusObject|"
    r"XMLHttpRequest|WorkerScript|WebSocket|FontLoader|FolderListModel|OpenGLInfo|"
    r"eval|Function|constructor|globalThis|Reflect|prototype|__proto__|loadImage|"
    r"createObject|createComponent|createQmlObject|setSource|openUrlExternally)\b"
    r"|\bparent\b(?!\s*\.\s*(?:width|height|right|left|bottom|top|horizontalCenter|verticalCenter)\b)"
    r"|\bQt\b(?!\s*\.\s*(?:point|rect|size|rgba|callLater|[A-Z][A-Za-z0-9_]*)\b)"
    r"|(?:file|qrc|https?|image|data):/|[.][.][/\\]|\\u[0-9a-fA-F{]|\\x[a-fA-F0-9]"
)
_BINDING = re.compile(r"\b(?:source|fragmentShader|vertexShader)\s*[:=][^\n]*")


def check_component(data: bytes) -> None:
    """Keep reviewed UI on the narrow bridge and within its own resource prefix."""
    source = data.decode("utf8")
    source = re.sub(r"(?m)^[ \t]*//[^\n]*", "", source)
    source = re.sub(r"(?m)\banchors\.(?:fill|centerIn):[ \t]*parent[ \t]*(?=$|[;}])", "", source)
    if (_UNSUPPORTED.search(source) or "/*" in source
            or re.findall(r"\bimport\b[^\n]*", source) != ["import QtQuick"]
            or any(not re.fullmatch(
                r"\w+\s*:\s*sceneBridge\.asset\([^\n;()]*\)\s*", expr
            ) for expr in _BINDING.findall(source))):
        raise ValueError("Unsupported scene component")


def _name_hash(name: str) -> int:
    # RCC v1 uses Qt's stable resource-name ordering. Manifest segments are ASCII.
    h = 0
    for c in name:
        h = (h << 4) + ord(c)
        h = (h ^ ((h & 0xf0000000) >> 23)) & 0xfffffff
    return h


def _visuals(payload: dict[str, bytes]) -> dict[str, bytes]:
    visuals = {}
    for path, data in payload.items():
        if not path.startswith("resources/") or not path.endswith((".qml", ".qsb", ".png", ".svg")):
            continue
        if path.endswith(".qml"):
            check_component(data)
        visuals[path.removeprefix("resources/")] = data
    return visuals


def archive(payload: dict[str, bytes]) -> bytes:
    return _rcc(_visuals(payload))


def scene_archives(payload: dict[str, bytes]) -> tuple[bytes, bytes, frozenset[str]]:
    """Lint every component on every visit, sharing only this visit's immutable bytes."""
    visuals = _visuals(payload)
    sources = {name: data for name, data in visuals.items() if name.endswith(".qml")}
    return _rcc(visuals), _rcc(sources), frozenset(visuals)


def _rcc(visuals: dict[str, bytes]) -> bytes:
    """Build a small uncompressed RCC v1 from Store-verified visual files only.

    Neither a manifest-supplied RCC nor an extension-supplied resource prefix
    can be mounted. Offset tables are generated here, with a breadth-first tree.
    """
    root = {}
    for path, data in visuals.items():
        *dirs, leaf = path.split("/")
        node = root
        for directory in dirs:
            node = node.setdefault(directory, {})
        node[leaf] = data
    names, tree, data = bytearray(), bytearray(), bytearray()
    entries = [("", root)]
    for name, node in entries:
        offset = len(names)
        if name:
            names.extend(pack(">HI", len(name), _name_hash(name)))
            names.extend(name.encode("utf-16-be"))
        if isinstance(node, dict):
            tree.extend(pack(">IHII", offset, 2, len(node), len(entries)))
            entries.extend((key, node[key]) for key in sorted(node, key=_name_hash))
        else:
            tree.extend(pack(">IHHHI", offset, 0, 0, 1, len(data)))
            data.extend(pack(">I", len(node)))
            data.extend(node)
    header = pack(">4sIIII", b"qres", 1, 20+len(data)+len(names), 20, 20+len(data))
    return b"".join((header, data, names, tree))


def _public(value: dict) -> dict:
    """Copy out a finite, bounded JSON value without retaining extension objects."""
    if type(value) is not dict:
        raise ValueError("Expected a scene snapshot")
    encoded = json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()
    if len(encoded) > 2 * 1024 * 1024:
        raise ValueError("Scene snapshot exceeds limit")
    return json.loads(encoded)


def check_message(name, values):
    if (_key(name) in ("open", "close") or type(values) is not dict or len(values) > 32
            or any(type(k) is not str or not re.fullmatch("[A-Za-z][A-Za-z0-9_]{0,63}", k)
                   or type(v) not in (bool, str, int, float, type(None))
                   or type(v) is float and not isfinite(v)
                   or type(v) is int and abs(v) > 2**53-1
                   or type(v) is str and len(v) > 2048 for k,v in values.items())):
        raise ValueError("Invalid scene command")


class Scenes:
    """A single prepared or displayed scene. Only the serial host calls this adapter."""

    def __init__(self, host):
        self.host = host
        self.ticket = self._registration = None

    def current(self, ticket):
        if ticket is None or ticket != self.ticket or self.host.profile != ticket.profile:
            return False
        session = self.host.active.get(ticket.owner)
        record = self.host.installed.get(ticket.owner)
        if not session or not record or record.digest != ticket.digest:
            return False
        ctx = session.context
        return (ticket.generation is ctx.generation and ctx.presenting == ticket.token
                and ctx.scenes.get(ticket.key) is self._registration)

    def prepare(self, owner, request):
        session = self.host.active.get(owner)
        if not session or not session.context.requested:
            return None
        ctx = session.context
        key, ctx.requested = ctx.requested, None
        if self.ticket or ctx.profile != self.host.profile:
            raise InstallError("扩展舞台已占用或档案已改变")
        reg = ctx.scenes[key]
        record = self.host.installed[owner]
        # Re-authenticate all bytes (including code) under the install lock. The
        # GUI only receives our immutable in-memory image, never a local path.
        image = self.host.catalog.store.payload(record)
        ticket = Ticket(owner, ctx.profile, record.digest, ctx.generation, request, key, uuid4().hex)
        self.ticket, self._registration = ticket, reg
        ctx.presenting = ticket.token
        try:
            state = _public(reg.action("open", MappingProxyType({})))
            if not self.current(ticket):
                self.release(ticket)
                return None
            # The compiler sees only verified QML, never other resources or a
            # user profile. Keep that URL stable for this activation alone.
            visuals, sources, assets = scene_archives(image)
            return Proposal(ticket, reg.entry.removeprefix("resources/"), visuals,
                            state, ctx.demo, reg.presented, reg.replaceable,
                            assets, ctx.compiler_token, sources)
        except BaseException:
            self.release(ticket)
            self._failed(owner)

    def refresh(self):
        """Drain one owner-scoped invalidation at the serial operation boundary."""
        ticket = self.ticket
        if self.current(ticket):
            ctx = self.host.active[ticket.owner].context
            if ctx.invalidated:
                ctx.invalidated = False
                return self.dispatch(ticket, "refresh", {}, False)
        return None

    def dispatch(self, ticket, action, values, presented):
        if not self.current(ticket):
            return None
        check_message(action, values)
        if (action in self._registration.presented) != presented:
            raise ValueError("Wrong presentation channel")
        try:
            value = _public(self._registration.action(action, MappingProxyType(dict(values))))
            return value if self.current(ticket) else None
        except BaseException:
            self.release(ticket)
            self._failed(ticket.owner)

    def _failed(self, owner):
        self.host._callback_failure(owner)
        self.host._sync_links()
        raise InstallError("扩展舞台未能响应，已停止运行") from None

    def release(self, ticket) -> bool:
        if ticket is None or ticket != self.ticket:
            return True
        registration = self._registration
        self.ticket = self._registration = None
        session = self.host.active.get(ticket.owner)
        if session and session.context.generation is ticket.generation:
            session.context.leave_scene()
            try:
                registration.action("close", MappingProxyType({}))
            except BaseException:
                return False
        return True
