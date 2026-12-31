from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Track:
    """Minimal track model and future Shared Core candidate."""

    track_id: str
    file_path: str
    title: str = "Unknown Title"
    artist: str = "Unknown Artist"
    album: str = ""
    duration_ms: int = 0
    album_artist: str = ""
    track_number: int = 0
    disc_number: int = 0
    year: int = 0
    genre: str = ""
    format_name: str = ""
    codec: str = ""
    sample_rate_hz: int = 0
    bit_depth: int = 0
    bitrate_bps: int = 0
    channels: int = 0
    file_size_bytes: int = 0

    def __post_init__(self) -> None:
        if not self.track_id.strip():
            raise ValueError("track_id must not be empty")
        if self.duration_ms < 0:
            raise ValueError("duration_ms must not be negative")
        if self.track_number < 0 or self.disc_number < 0:
            raise ValueError("track and disc numbers must not be negative")
        if self.year < 0:
            raise ValueError("year must not be negative")
        if min(
            self.sample_rate_hz,
            self.bit_depth,
            self.bitrate_bps,
            self.channels,
            self.file_size_bytes,
        ) < 0:
            raise ValueError("audio properties must not be negative")
