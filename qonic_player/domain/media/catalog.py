"""Read-only discovery values. No local Track, locator, user session or Qt object."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
import re

from qonic_player.domain.media.provider import ProviderRef, ResolutionError, valid_provider_id


class Kind(StrEnum):
    TRACK = "track"
    ARTIST = "artist"
    ALBUM = "album"
    PLAYLIST = "playlist"


@dataclass(frozen=True, slots=True)
class CatalogKey:
    provider: str
    kind: Kind
    item_id: str

    def __post_init__(self):
        if (not isinstance(self.kind, Kind) or not valid_provider_id(self.provider)
                or type(self.item_id) is not str or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", self.item_id)):
            raise ValueError("Invalid catalog identity")


@dataclass(frozen=True, slots=True)
class CatalogItem:
    key: CatalogKey
    title: str
    artist: str = ""
    album: str = ""
    seconds: int = 0
    count: int = 0
    recording: ProviderRef | None = None
    artist_key: CatalogKey | None = None
    album_key: CatalogKey | None = None
    # Some catalogs have distinct stable and public lookup identifiers.
    lookup_id: str = ""
    checkable: bool = False

    def __post_init__(self):
        if not self.title or not isinstance(self.title, str):
            raise ValueError("Missing catalog title")
        for child, kind in ((self.artist_key, Kind.ARTIST), (self.album_key, Kind.ALBUM)):
            if child and (child.provider != self.key.provider or child.kind != kind):
                raise ValueError("Cross-source reference")
        if self.key.kind == Kind.TRACK:
            if (not self.recording or self.recording.provider_id != self.key.provider
                    or self.recording.provider_item_id != self.key.item_id):
                raise ValueError("Unversioned or mismatched recording")
        elif self.recording or self.checkable:
            raise ValueError("Only a recording can have media")

    @property
    def preview_key(self):
        if self.recording:
            return self.recording.queue_id
        return f"catalog:{self.key.provider}:{self.key.kind.value}:{self.key.item_id}"


@dataclass(frozen=True, slots=True)
class CatalogQuery:
    kind: Kind
    text: str = ""
    parent: CatalogItem | None = None
    offset: int = 0
    mode: str = ""

    @property
    def page_size(self):
        # Legacy playlist offsets must keep their stride even on plain, detached catalog references.
        if self.parent and self.parent.key.provider == "netease" and self.parent.key.kind == Kind.PLAYLIST:
            return PLAYLIST_SONG_PAGE_SIZE
        return PAGE_SIZE


@dataclass(frozen=True, slots=True)
class CatalogIssue:
    """A failed search step. Never pass a response body, URL or query to the UI."""
    kind: Kind
    stage: str | None
    reason: ResolutionError
    status: int | None = None
    transport: bool = False
    cooldown: bool = False
    earlier: tuple[CatalogIssue, ...] = ()
    fault: str | None = None

    def __post_init__(self):
        if (not isinstance(self.kind, Kind) or not isinstance(self.reason, ResolutionError)
                or self.stage not in ("search", "details", "privileges", None)
                or self.fault not in (None, "json", "shape", "limit", "network", "timeout", "http", "source", "cooldown")
                or type(self.transport) is not bool or type(self.cooldown) is not bool
                or not isinstance(self.earlier, tuple) or len(self.earlier) >= len(Kind)
                or any(not isinstance(step, CatalogIssue) or step.earlier for step in self.earlier)
                or (self.status is not None and (type(self.status) is not int or abs(self.status) > 999999))):
            raise ValueError("Invalid catalog issue")


@dataclass(frozen=True, slots=True)
class SearchOutcome:
    """A completed, still-current search. No query text, catalog items or account data."""
    source: str
    surface: str
    category: str
    page: int
    started: float
    finished: float
    count: int | None
    partial: bool
    issue: CatalogIssue | ResolutionError | None
    # Process-local equality only. Never use this as a persistent identifier.
    match_key: int = field(repr=False)


@dataclass(frozen=True, slots=True)
class CatalogPage:
    items: tuple[CatalogItem, ...]
    has_more: bool
    # Collection endpoints can return all members at once. Page them in RAM.
    complete: bool = False
    total: int | None = None
    categories: tuple[str, ...] = ()
    partial: bool = False
    issue: CatalogIssue | None = None
    profile: CatalogItem | None = None


@dataclass(frozen=True, slots=True)
class MediaCheck:
    recording: ProviderRef
    media_type: str
    bytes_verified: int
    quality: str = ""


PAGE_SIZE = 12
# Presentation size for playlist songs. Do not change the provider's search request limit.
PLAYLIST_SONG_PAGE_SIZE = 24
