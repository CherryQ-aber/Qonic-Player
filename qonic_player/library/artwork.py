from __future__ import annotations

import os
from pathlib import Path


class ArtworkResolver:
    """Resolve one local-artwork policy for every Player surface."""

    IMAGE_SUFFIXES = frozenset({".jpg", ".jpeg", ".png", ".webp", ".bmp"})
    EXTERNAL_STEMS = ("cover", "folder", "front")

    def resolve(
        self,
        track_path: str | Path,
        *,
        embedded_path: str | Path = "",
        cached_path: str | Path = "",
    ) -> str:
        path = (self._valid_image(embedded_path)
                or self._valid_image(self._external_artwork(track_path))
                or self._valid_image(cached_path))
        return str(path) if path is not None else ""

    def _external_artwork(self, track_path: str | Path) -> Path | None:
        track = Path(track_path).expanduser().resolve(strict=False)
        folder = track.parent
        if not folder.is_dir():
            return None
        # Windows also supports case-sensitive directories. Probe the known
        # audio filename before relying on case-insensitive fixed lookups.
        insensitive = False
        if os.name == "nt" and track.suffix.lower() != track.suffix.upper():
            try:
                insensitive = track.samefile(track.with_suffix(track.suffix.swapcase()))
            except OSError:
                pass
        if insensitive:
            for stem in self.EXTERNAL_STEMS:
                for suffix in sorted(self.IMAGE_SUFFIXES):
                    candidate = folder / (stem + suffix)
                    if candidate.is_file():
                        return candidate
            return None
        # Preserve mixed-case filenames on case-sensitive volumes.
        candidates = sorted(
            (item for item in folder.iterdir()
             if item.suffix.casefold() in self.IMAGE_SUFFIXES and item.is_file()),
            key=lambda item: item.name.casefold(),
        )
        for stem in self.EXTERNAL_STEMS:
            match = next(
                (
                    item
                    for item in candidates
                    if item.stem.casefold() == stem and item.suffix.casefold() in self.IMAGE_SUFFIXES
                ),
                None,
            )
            if match is not None:
                return match
        return None

    def _valid_image(self, candidate: str | Path | None) -> Path | None:
        if not candidate:
            return None
        path = Path(candidate).expanduser().resolve(strict=False)
        return path if path.is_file() and path.suffix.casefold() in self.IMAGE_SUFFIXES else None
