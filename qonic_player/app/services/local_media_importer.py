from __future__ import annotations

import hashlib
import os
from pathlib import Path

from qonic_player.domain.media.track import Track
from qonic_player.errors.errors import QueueError


class LocalMediaImporter:
    """Create minimal Track models from validated local audio paths."""

    SUPPORTED_SUFFIXES = frozenset(
        {".aac", ".flac", ".m4a", ".mp3", ".ogg", ".opus", ".wav", ".wma"}
    )

    def __init__(self, identify=None):
        self.identify = identify

    def create_track(self, raw_path: str | Path) -> Track:
        path = Path(raw_path).expanduser().resolve(strict=False)
        if not path.is_file():
            raise QueueError(f"Local media file does not exist: {path}")
        if path.suffix.lower() not in self.SUPPORTED_SUFFIXES:
            raise QueueError(f"Unsupported audio file extension: {path.suffix or '<none>'}")

        canonical_path = os.path.normcase(str(path))
        identity = hashlib.sha256(canonical_path.encode("utf-8")).hexdigest()
        track = Track(
            track_id=f"local:{identity}",
            file_path=str(path),
            title=path.stem,
            format_name=path.suffix.lstrip(".").upper(),
            file_size_bytes=max(0, path.stat().st_size),
        )
        return self.identify(track) if self.identify else track
