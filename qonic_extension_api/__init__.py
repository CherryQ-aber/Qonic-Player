"""Qonic Extension API v1. No Qt, player implementation, or extension dependencies."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Protocol

from .activity import ACTIVITY_VERSION, Activity, Holdings, Media
from .capabilities import CAPABILITIES, PERMISSIONS, SDK_VERSION, Access, Capability, compatible
from .errors import ERRORS, ErrorCode, ErrorPolicy, SDKError
from .music import (
    MusicAudio, MusicBrowse, MusicCheck, MusicEntry, MusicPage, MusicQuery, MusicRecording, MusicResolve, MusicSource,
)
from .services import (
    BusinessEvent, Call, Completion, DisplayItem, Field, Handler, Operation, Outcome, Payload, Request,
    Service, Services, ServiceStatus,
)
from .transport import Transport

API_VERSION = 1
Scalar = str | bool | int | float | None
Action = Callable[[], str | None]
Release = Callable[[], None]
SceneAction = Callable[[str, Mapping[str, Scalar]], dict]


@dataclass(frozen=True, slots=True)
class Storage:
    data: Path
    settings: Path
    cache: Path
    backups: Path
    # Only a separately validated legacy directory supplied by the owner.
    legacy: Path | None = None


@dataclass(frozen=True, slots=True)
class Event:
    name: str
    payload: Mapping[str, Scalar]

    def __post_init__(self) -> None:
        object.__setattr__(self, "payload", MappingProxyType(dict(self.payload)))


@dataclass(frozen=True, slots=True)
class RhythmFrame:
    """One previously computed sample. No audio source, clock or analyser is exposed."""

    position_ms: int
    pulse: float
    energy: float


class Context(Protocol):
    """One activation. Registration returns an idempotent, owner-scoped release."""

    @property
    def capabilities(self) -> Access:
        """Live access to this activation's permission and operation checks."""
        ...

    @property
    def services(self) -> Services:
        """Use only declared providers, operations and business events."""
        ...

    @property
    def profile(self) -> str: ...

    @property
    def test_root(self) -> Path | None: ...

    @property
    def storage(self) -> Storage: ...

    @property
    def has_settings(self) -> bool: ...

    @property
    def activity_scope(self) -> str: ...

    @property
    def activity_suspended(self) -> bool: ...

    def inhibit_activity(self, suspended: bool) -> None: ...
    def observe_activity(self, consume: Callable[[tuple[Activity, ...]], bool],
                         refresh: Callable[[str], None], *, metadata: bool = False) -> Release: ...
    def drain_activity(self) -> None: ...
    def capture_metadata(self, enabled: bool) -> None: ...
    def holdings(self, progress: Callable[[int], None], cancelled: Callable[[], bool]) -> Holdings: ...
    def holdings_revision(self) -> int: ...
    def confirm_holdings(self, snapshot: Holdings, expected: int) -> bool: ...
    def wake_activity(self) -> None: ...
    def present_media(self, token: str, media: Media, *, play: bool = False) -> None: ...
    def hide_media(self) -> None: ...
    def notice(self, key: str, title: str, detail: str, *, accent: str, special: bool,
               opened: Action, displayed: Action) -> None: ...
    def dismiss_notice(self) -> None: ...

    def on_refresh(self, action: Callable[[], None]) -> Release:
        """Register the one activation-scoped projection on the control lane."""
        ...
    def request_refresh(self) -> bool:
        """Schedule the projection without running it here. False means already pending."""
        ...

    def runtime_available(self, name: str) -> bool: ...
    def register_music_source(self, source: MusicSource, browse: MusicBrowse, *,
                              check: MusicCheck | None = None, resolve: MusicResolve | None = None) -> Release: ...
    def music_source(self) -> MusicSource | None: ...
    def music_playback_state(self) -> str: ...
    def set_music_available(self, available: bool) -> None: ...

    def resource(self, relative: str) -> bytes: ...
    def status(self, text: str, *, guidance: str = "") -> None: ...
    def menu(self, key: str, title: str, action: Action, *, icon: str = "extensions",
             order: int = 100, enabled: bool = True, position: str = "personal") -> Release: ...
    def update_menu(self, key: str, *, enabled: bool) -> None: ...
    def settings(self, key: str, title: str, description: str, action: Action | None = None) -> Release: ...
    def subscribe(self, topic: str, action: Callable[[Event], None]) -> Release: ...
    def connected(self, extension_id: str) -> bool: ...
    def unread(self, key: str, kind: str, *, priority: int = 0) -> None: ...
    def notify(self, key: str, receipt: str, *, special: bool = False, priority: int = 0) -> bool: ...
    def defer(self, cleanup: Release) -> Release: ...
    def request_surface(self, key: str) -> bool: ...
    def request_scene(self, key: str) -> bool: ...
    @property
    def demo(self) -> bool: ...
    def scene(self, key: str, entry: str, action: SceneAction, *,
              presented: tuple[str, ...] = (), replaceable: tuple[str, ...] = ()) -> Release: ...
    def open_scene(self, key: str) -> None:
        """Request asynchronous presentation from a menu action. This is not a lease."""
        ...
    def invalidate_scene(self) -> None:
        """Coalesce changes from an event into one refresh of the current scene."""
        ...
    def leave_scene(self) -> None: ...
    def theme(self, key: str, title: str) -> Release: ...
    def rhythm(self) -> RhythmFrame | None: ...


class Plugin(Protocol):
    """Entry module exports create() -> Plugin. No UI or audio ownership is transferred."""

    def register(self, context: Context) -> None: ...
    def activate(self) -> None: ...
    def deactivate(self) -> None: ...
    def shutdown(self) -> None: ...


__all__ = (
    "ACTIVITY_VERSION", "API_VERSION", "SDK_VERSION", "CAPABILITIES", "PERMISSIONS", "ERRORS",
    "Delivery", "DeliveryState", "DeliveryWorker", "Outbox", "business_digest",
    "Access", "Action", "Activity", "BusinessEvent", "Call", "Capability", "Completion", "Context", "DisplayItem",
    "ErrorCode", "ErrorPolicy", "Event", "Field", "Handler", "Holdings", "Media", "Operation", "Outcome",
    "MusicAudio", "MusicBrowse", "MusicCheck", "MusicEntry", "MusicPage", "MusicQuery", "MusicRecording",
    "MusicResolve", "MusicSource",
    "Payload", "Plugin", "Release", "Request", "RhythmFrame", "SDKError", "Scalar", "SceneAction", "Service",
    "ServiceStatus", "Services", "Storage", "Transport", "compatible",
)


def __getattr__(name):
    # Keep sqlite3 and the delivery runtime out of a pure player's SDK import.
    if name in ("Delivery", "DeliveryState", "DeliveryWorker", "Outbox", "business_digest"):
        from .delivery import Delivery, DeliveryState, Outbox, business_digest
        from ._delivery_worker import DeliveryWorker
        globals().update(Delivery=Delivery, DeliveryState=DeliveryState, DeliveryWorker=DeliveryWorker,
                         Outbox=Outbox, business_digest=business_digest)
        return globals()[name]
    raise AttributeError(name)
