"""Player activity v1. Optional, read-only facts with no application object references."""
from __future__ import annotations

from dataclasses import dataclass, field
import re
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .transport import Transport

ACTIVITY_VERSION = 1
_KEY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._-]{0,127}")
_LOCATOR = re.compile(r"://|[\\]|[a-zA-Z]:/|^\s*/|(?:^|\s)/\S*/|(?:cookie|token|signature|authorization)\s*[:=]", re.I)


def media_text(value):
    return (type(value) is str and len(value) <= 512
            and (not value or value.isprintable() and not _LOCATOR.search(value)))


def opaque(value):
    return type(value) is str and _KEY.fullmatch(value) is not None


def _number(value):
    return type(value) is int and 0 <= value < 2**63


@dataclass(frozen=True, slots=True)
class Media:
    """Opaque lookup handle. Private/online text and locators never cross the API."""
    ref: str = field(repr=False)
    source: str
    title: str = field(default="", repr=False)
    artist: str = field(default="", repr=False)

    def __post_init__(self):
        if not opaque(self.ref) or self.source not in ("local", "netease"):
            raise ValueError("Invalid media reference")
        for label in (self.title, self.artist):
            if not media_text(label) or label and self.source != "local":
                raise ValueError("Invalid media text")


@dataclass(frozen=True, slots=True)
class Holdings:
    """Same-snapshot local counts. No names, dates or item lists."""
    library: int
    favorites: int
    playlists: int

    def __post_init__(self):
        if not all(map(_number, (self.library, self.favorites, self.playlists))) or self.favorites > self.library:
            raise ValueError("Invalid holdings")


@dataclass(frozen=True, slots=True)
class Activity:
    kind: str
    utc_ms: int
    utc_offset_minutes: int
    object_id: str = field(default="", repr=False)
    theme: str = ""
    media: Media | None = field(default=None, repr=False)
    sample: Transport | None = None
    count: int | None = None
    enabled: bool | None = None
    holdings: Holdings | None = None
    version: int = ACTIVITY_VERSION
    available_favorites: int | None = None
    # Ephemeral continuity evidence, never a recording key or replay handle.
    playback_id: str = field(default="", repr=False)

    def __post_init__(self):
        if (type(self.version) is not int or self.version != ACTIVITY_VERSION
                or not _number(self.utc_ms) or self.utc_ms > 253402214399999
                or type(self.utc_offset_minutes) is not int or abs(self.utc_offset_minutes) > 840
                or self.media is not None and type(self.media) is not Media
                or type(self.kind) is not str):
            raise ValueError("Invalid activity envelope")
        if type(self.playback_id) is not str or self.playback_id and (
                self.kind != "transport" or not re.fullmatch(r"[0-9a-f]{32}", self.playback_id)):
            raise ValueError("Invalid playback instance")
        keys = {
            "transport": ("object_id", "sample"), "favorite.changed": ("object_id", "enabled", "count"),
            "playlist.created": ("object_id", "count"), "playlist.deleted": ("object_id", "count"),
            "playlist.added": ("object_id",), "library.changed": ("count",),
            "playlists.changed": ("count",), "theme.selected": ("theme",),
            "holdings.confirmed": ("holdings",),
        }.get(self.kind)
        if keys is None:
            raise ValueError("Unregistered activity")
        for name in ("object_id", "theme", "sample", "count", "enabled", "holdings"):
            value = getattr(self, name)
            blank = "" if name in ("object_id", "theme") else None
            if name not in keys and not (self.kind == "transport" and name == "theme"):
                if value != blank:
                    raise ValueError("Unexpected activity field")
            elif name in ("object_id", "theme"):
                if not opaque(value) and not (self.kind == "transport" and name == "theme" and value == ""):
                    raise ValueError("Invalid activity key")
            elif (name == "count" and not _number(value)
                  or name == "enabled" and type(value) is not bool
                  or name == "holdings" and type(value) is not Holdings):
                raise ValueError("Invalid activity field")
        if self.kind == "transport":
            from .transport import Transport
            if (type(self.sample) is not Transport or self.utc_ms != self.sample.utc_ms
                    or self.utc_offset_minutes != self.sample.utc_offset_minutes):
                raise ValueError("Invalid transport evidence")
        if self.kind == "holdings.confirmed" and self.media is not None:
            raise ValueError("No listening context for a snapshot")
        if self.available_favorites is not None and (
                self.kind != "library.changed" or not _number(self.available_favorites)
                or self.available_favorites > self.count):
            raise ValueError("Invalid related inventory")
