"""Capability-scoped commands. A context and all its contributions have one owner."""
from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
import re
from threading import current_thread
from uuid import uuid4

from qonic_extension_api import Action, ErrorCode, Holdings, Media, RhythmFrame, SceneAction, SDKError
from .access import PermissionView, grants
from .manifest import Manifest
from .state import allocate, checked, profile_root


@dataclass(frozen=True, slots=True)
class PresentationPort:
    """Legacy synchronous adapter. Asynchronous visual requests never claim this lease."""

    enter: Callable[[str, str, str], bool] = lambda owner, kind, key: False
    leave: Callable[[str], None] = lambda owner: None
    sample: Callable[[], RhythmFrame | None] = lambda: None


@dataclass(slots=True)
class Registration:
    entry: str
    action: SceneAction
    presented: frozenset[str]
    replaceable: frozenset[str]


@dataclass(slots=True)
class Menu:
    title: str
    action: Action
    icon: str
    order: int
    enabled: bool
    position: str
    kind: str = ""
    priority: int = 0


def _key(value):
    if type(value) is not str or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", value):
        raise ValueError("Invalid command key")
    return value


def text(value, limit=160):
    if (type(value) is not str or not 0 < len(value) <= limit or not value.strip()
            or not value.isprintable() or "<" in value or ">" in value):
        raise ValueError("Invalid extension label")
    return value


class Commands:
    """Only the calling extension's registrations are reachable via these methods."""

    def __init__(self, manifest: Manifest, root: Path, profile: str, payload: dict[str, bytes],
                 legacy: Path | None, test_root: Path | None, port: PresentationPort, *,
                 demo=False, reload_resource=None, activity_port=None, allowed=None):
        self._grants = grants(manifest.capabilities, allowed)
        self.capabilities = PermissionView(self)
        self._services = None
        self._music = self._music_workers = None
        default = PresentationPort()
        self._can_enter, self._can_sample = port.enter is not default.enter, port.sample is not default.sample
        self._manifest = manifest
        self._root, self._profile, self._payload = root, profile, payload
        self._test, self._legacy = test_root, legacy
        self._storage = None
        self._activity_port = activity_port
        self._identity_scope = uuid4().hex if activity_port else ""
        self._binding = None
        self.activity = self.card = self.banner = None
        self.media_play = False
        self._port = port
        self._demo = demo
        self._reload_resource = reload_resource
        self.scenes: dict[str, Registration] = {}
        self.generation = object()
        self.compiler_token = uuid4().hex
        self.requested = self.presenting = None
        self.invalidated = False
        self._leased = False
        self._release_failed = False
        self._cleanups = []
        self._alive = True
        self._control = current_thread()
        self._retiring = False
        self._registrations = {}
        self.menus: dict[str, Menu] = {}
        self.options = {}
        self.subscriptions = {}
        self.themes = {}
        self.links: set[str] = set()
        self.message = self.guidance = ""
        self._receipts = OrderedDict()
        self._pulses: dict[str, tuple[int, bool]] = {}

    def _check(self, capability=None):
        if not self._alive:
            raise RuntimeError("Inactive extension")
        if capability and capability not in self._grants:
            raise PermissionError("Capability not declared")

    def _check_control(self, capability=None):
        # Qt serializes operations, but can use a different worker each time.
        if current_thread() is not self._control:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        if self._services is not None:
            from .mailbox import in_callback
            if in_callback():
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            if not self._services._live and not self._retiring:
                raise SDKError(ErrorCode.STALE_GENERATION)
        self._check(capability)

    @property
    def services(self):
        self._check()
        if self._services is None:
            raise SDKError(ErrorCode.PERMISSION_DENIED)
        return self._services

    @property
    def profile(self):
        return self._profile

    @property
    def test_root(self):
        return self._test

    @property
    def demo(self):
        return self._demo

    @property
    def storage(self):
        self._check("storage")
        if self._storage is None:
            self._storage = allocate(self._root, self._manifest.id, self.profile, self._legacy)
        return self._storage

    @property
    def has_settings(self):
        self._check("storage")
        base = profile_root(self._root, self._manifest.id, self.profile)
        return checked(base / "settings").is_dir()

    @property
    def activity_scope(self):
        self._check("activity.v1")
        return self._activity_port.scope if self._activity_port and not self._test else ""

    def observe_activity(self, consume, refresh, *, metadata=False):
        from .activity import Delivery, SourceBinding
        if (not self.activity_scope or self.activity_suspended or self.activity is not None or not callable(consume)
                or not callable(refresh) or type(metadata) is not bool):
            raise ValueError("Invalid activity subscription")
        if metadata:
            self._check("media.v1")
        self._binding = self._binding or SourceBinding()
        channel = self.activity = Delivery(self._activity_port, consume, refresh, metadata,
                                            identity_scope=self._identity_scope, binding=self._binding)

        def remove():
            if self._alive and self.activity is channel:
                self._check_control("activity.v1")
                if metadata:
                    self._check("media.v1")
                self.activity = None
                channel.close()
        return remove

    @property
    def activity_suspended(self):
        return bool(self.activity_scope and (self._manifest.id, self.profile) in self._activity_port.suspended)

    def inhibit_activity(self, suspended):
        if not self.activity_scope or type(suspended) is not bool:
            raise ValueError("Invalid activity state")
        block = self._activity_port.suspended
        (block.add if suspended else block.discard)((self._manifest.id, self.profile))
        if suspended and self.activity:
            self.activity.stop_intake()

    def drain_activity(self):
        """Only invoked on the serialized command worker, never on an audio or UI thread."""
        self._check("activity.v1")
        if self.activity:
            self.activity.drain()

    def capture_metadata(self, enabled):
        self._check("media.v1")
        if self.activity is None or not self.activity.live or type(enabled) is not bool:
            raise ValueError("Inactive subscription")
        self.activity.metadata = enabled

    def holdings(self, progress, cancelled):
        """The extension calls this on its import worker, not the UI/transport thread."""
        self._check("activity.v1")
        channel = self.activity
        if not channel or not channel.live or not callable(progress) or not callable(cancelled):
            raise ValueError("Inactive subscription")
        return channel.port.inventory(progress, lambda: not channel.live or cancelled())

    def holdings_revision(self):
        self._check("activity.v1")
        if not self.activity or not self.activity.live:
            raise ValueError("Inactive subscription")
        return self.activity.holdings_revision()

    def confirm_holdings(self, snapshot, expected):
        from datetime import datetime
        from qonic_extension_api import Activity
        self._check("activity.v1")
        if not self.activity or type(snapshot) is not Holdings or type(expected) is not int:
            raise ValueError("Invalid holdings")
        now = datetime.now().astimezone()
        return self.activity.submit(Activity("holdings.confirmed", int(now.timestamp()*1000),
                                             int(now.utcoffset().total_seconds() // 60), holdings=snapshot),
                                    expected=expected)

    def wake_activity(self):
        self._check("activity.v1")
        channel = self.activity
        if channel:
            channel.invalidate()

    def present_media(self, token, media, *, play=False):
        self._check("media.v1")
        if (not self.presenting or not self.activity_scope or type(media) is not Media
                or type(play) is not bool or type(token) is not str
                or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,144}", token)):
            raise ValueError("Invalid media request")
        self.card = (self.presenting, token, media)
        self.media_play = play

    def hide_media(self):
        self._check("media.v1")
        self.card = None
        self.media_play = False

    def notice(self, key, title, detail, *, accent, special, opened, displayed):
        self._check("notice.v1")
        if (key not in self.menus or accent not in ("blue", "violet", "gold", "green")
                or type(special) is not bool or not callable(opened) or not callable(displayed)):
            raise ValueError("Invalid notice")
        self.banner = (dict(token=uuid4().hex, title=text(title, 80), detail=text(detail, 160),
                            accent=accent, special=special), key, opened, displayed)

    def dismiss_notice(self):
        self._check("notice.v1")
        self.banner = None

    def resource(self, relative):
        self._check()
        if (self._reload_resource and relative.startswith("resources/")
                and relative in self._manifest.files and relative not in self._payload):
            return self._reload_resource(relative)
        if not relative.startswith("resources/") or relative not in self._payload:
            raise ValueError("Resource is not in the manifest")
        return self._payload[relative]

    def status(self, value, *, guidance=""):
        self._check()
        self.message, self.guidance = text(value), text(guidance) if guidance != "" else ""

    def _add(self, capability, bucket, key, item):
        if _key(key) in bucket or len(bucket) >= 32:
            raise ValueError("Duplicate registration or registration limit")
        bucket[key] = item
        slot, token = (id(bucket), key), object()
        self._registrations[slot] = token

        def remove():
            if self._alive and self._registrations.get(slot) is token:
                self._check_control(capability)
                del self._registrations[slot]
                del bucket[key]
                if bucket is self.menus:
                    self._pulses.pop(key, None)
                    if self.banner and self.banner[1] == key:
                        self.banner = None
                if bucket is self.scenes and self.requested == key:
                    self.requested = None
        return remove

    def menu(self, key, title, action, *, icon="extensions", order=100, enabled=True, position="personal"):
        self._check("menu")
        if (icon not in ("extensions", "star", "grid", "info", "visual", "settings", "library")
                or not callable(action) or type(enabled) is not bool or type(order) is not int
                or not -10000 <= order <= 10000 or position not in ("personal", "utility")):
            raise ValueError("Invalid menu command")
        return self._add("menu", self.menus, key, Menu(text(title, 64), action, icon, order, enabled, position))

    def update_menu(self, key, *, enabled):
        self._check("menu")
        if type(enabled) is not bool:
            raise ValueError("Expected a boolean")
        self.menus[key].enabled = enabled

    def settings(self, key, title, description, action=None):
        self._check("settings")
        if action is not None and not callable(action):
            raise ValueError("Invalid settings action")
        return self._add("settings", self.options, key, (text(title, 64), text(description, 240), action))

    def subscribe(self, topic, action):
        self._check("events")
        if (not callable(action) or (topic not in ("host.ready", "links.changed")
                                     and not (self._test and topic.startswith("test.")))):
            raise ValueError("Unsupported event")
        return self._add("events", self.subscriptions, topic, action)

    def connected(self, extension_id):
        self._check()
        return extension_id in self.links

    def unread(self, key, kind, *, priority=0):
        self._check("notification")
        if kind not in ("", "ordinary", "special") or type(priority) is not int or not 0 <= priority <= 100:
            raise ValueError("Invalid notification")
        entry = self.menus[key]
        entry.kind, entry.priority = kind, priority

    def notify(self, key, receipt, *, special=False, priority=0):
        self._check("notification")
        if type(special) is not bool:
            raise ValueError("Invalid notification type")
        stamp = (key, text(receipt, 256))
        if stamp in self._receipts:
            return False
        self.unread(key, "special" if special else "ordinary", priority=priority)
        # Short-term pulse coalescing only. Durable receipt and reading belong to the extension.
        self._receipts[stamp] = True
        if len(self._receipts) > 1024:
            self._receipts.popitem(last=False)
        self._pulses[key] = max(self._pulses.get(key, (0, False)), (priority, special))
        return True

    @property
    def pulse(self):
        return max(self._pulses.values(), default=None)

    def take_pulse(self):
        result = self.pulse
        self._pulses.clear()
        return result

    def defer(self, cleanup):
        self._check()
        if not callable(cleanup) or len(self._cleanups) >= 128:
            raise ValueError("Expected a cleanup within the registration limit")
        def run():
            try:
                cleanup()
            except BaseException:
                self._release_failed = True
                raise

        self._cleanups.append(run)

        def release():
            if self._alive and run in self._cleanups:
                self._check_control()
                self._cleanups.remove(run)
                run()
        return release

    def _enter(self, kind, key):
        self._check(kind)
        if self._leased or self.presenting or self.requested:
            return False
        self._leased = self._port.enter(self._manifest.id, kind, _key(key)) is True
        return self._leased

    def request_surface(self, key):
        return self._enter("surface", key)

    def request_scene(self, key):
        return self._enter("scene", key)

    def scene(self, key, entry, action, *, presented=(), replaceable=()):
        self._check("scene.ui")
        if (not callable(action) or type(entry) is not str or not entry.startswith("resources/")
                or not entry.endswith(".qml") or entry not in self._manifest.files):
            raise ValueError("Invalid scene registration")
        delivered, latest = (frozenset(_key(x) for x in group) for group in (presented, replaceable))
        if (delivered & latest or {"open", "close", "refresh"} & (delivered | latest)
                or len(delivered | latest) > 32):
            raise ValueError("Invalid action policy")
        return self._add("scene.ui", self.scenes, key, Registration(entry, action, delivered, latest))

    def open_scene(self, key):
        self._check("scene.ui")
        if _key(key) not in self.scenes or self._leased:
            raise ValueError("Unregistered or unavailable scene")
        self.requested = key

    def invalidate_scene(self):
        self._check("scene.ui")
        self.invalidated = bool(self.presenting)

    def leave_scene(self):
        self.card = None
        self.media_play = False
        self.invalidated = False
        self.requested = self.presenting = None
        if self._leased:
            self._leased = False
            try:
                self._port.leave(self._manifest.id)
            except BaseException:
                self._release_failed = True
                raise

    def theme(self, key, title):
        self._check("theme")
        return self._add("theme", self.themes, key, text(title, 64))

    def rhythm(self):
        self._check("rhythm")
        return self._port.sample()

    def _drop_music(self):
        if self._music:
            self._music.retired.set()
            self._music = None

    def revoke(self) -> bool:
        if not self._alive:
            return True
        self._drop_music()
        self._alive = False
        if self.activity is not None:
            try:
                self.activity.close()
            except BaseException:
                self._release_failed = True
            self.activity = None
        self.banner = self.card = self._activity_port = None
        self._registrations.clear()
        self.menus.clear()
        self.options.clear()
        self.scenes.clear()
        self.themes.clear()
        self.subscriptions.clear()
        self.links.clear()
        self._pulses.clear()
        self._receipts.clear()
        self._payload = {}
        self._reload_resource = None
        try:
            self.leave_scene()
        except BaseException:
            self._release_failed = True
        # Removing a resource can also release another resource in this stack.
        while self._cleanups:
            release = self._cleanups.pop()
            try:
                release()
            except BaseException:
                self._release_failed = True
        return not self._release_failed
