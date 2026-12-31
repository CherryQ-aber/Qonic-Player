from __future__ import annotations

from dataclasses import dataclass

from qonic_player.domain.media.track import Track


@dataclass(frozen=True, slots=True)
class LibraryTrack:
    track: Track
    source_folder: str
    artwork_path: str = ""
    is_favorite: bool = False
    last_played_at: str = ""
    availability: str = ""


@dataclass(frozen=True, slots=True)
class LibraryGroup:
    key: str
    name: str
    track_count: int


@dataclass(frozen=True, slots=True)
class PlaylistSummary:
    playlist_id: int
    name: str
    track_count: int


@dataclass(frozen=True, slots=True)
class ScanResult:
    source_folder: str
    discovered: int
    indexed: int
    skipped: int
    removed: int


@dataclass(frozen=True, slots=True)
class ScanFailure:
    source_folder: str
    message: str
