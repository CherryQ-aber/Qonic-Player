"""Music Provider v1. Immutable public values, with no transport or player dependency."""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class MusicSource:
    """One source per owner. Name, icon and version come from the verified manifest."""
    source_id: str
    kinds: tuple[str, ...] = ("track",)
    search: bool = False
    playback: bool = False
    seek: bool = False
    lyrics: bool = False
    artwork: bool = False
    available: bool = True


@dataclass(frozen=True, slots=True)
class MusicQuery:
    """Read one page. A parent selects its members. Empty text requests a directory."""
    kind: str
    text: str
    offset: int
    limit: int
    parent_kind: str = ""
    parent_id: str = ""


@dataclass(frozen=True, slots=True)
class MusicEntry:
    """A public catalog row. Playable tracks pin the digest of the exact PCM payload."""
    kind: str
    item_id: str
    title: str
    artist: str = ""
    album: str = ""
    artist_id: str = ""
    album_id: str = ""
    seconds: int = 0
    count: int = 0
    version: str = ""
    pcm_sha256: str = ""


@dataclass(frozen=True, slots=True)
class MusicPage:
    items: tuple[MusicEntry, ...]
    more: bool = False
    total: int | None = None


@dataclass(frozen=True, slots=True)
class MusicRecording:
    source_id: str
    item_id: str
    version: str
    pcm_sha256: str


@dataclass(frozen=True, slots=True)
class MusicAudio:
    """Private reply to the host, never an inter-extension service payload."""
    recording: MusicRecording
    pcm: bytes = field(repr=False)
    sample_rate: int
    channels: int
    lyrics: str = field(default="", repr=False)
    cover_png: bytes = field(default=b"", repr=False)


MusicBrowse = Callable[[MusicQuery, Callable[[], bool]], MusicPage]
MusicCheck = Callable[[MusicRecording, Callable[[], bool]], bool]
MusicResolve = Callable[[MusicRecording, Callable[[], bool]], MusicAudio | None]
