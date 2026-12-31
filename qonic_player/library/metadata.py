from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Iterable
from contextlib import contextmanager
from pathlib import Path
import threading
import tempfile
from typing import Iterator

from mutagen import File as MutagenFile

from qonic_player.domain.media.track import Track
from qonic_player.app.services.local_media_importer import LocalMediaImporter

LOGGER = logging.getLogger("qonic_player.library.metadata")


class ArtworkCache:
    """Content-addressed cache for embedded artwork; source media is read-only."""

    MAX_ARTWORK_BYTES = 16 * 1024 * 1024

    def __init__(self, root: str | Path) -> None:
        self._root = Path(root).expanduser().resolve(strict=False)
        self._root.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._cleanup_defer_count = 0

    @contextmanager
    def defer_cleanup(self) -> Iterator[None]:
        """Protect artwork written before its repository/runtime reference exists."""

        with self._lock:
            self._cleanup_defer_count += 1
        try:
            yield
        finally:
            with self._lock:
                self._cleanup_defer_count -= 1

    def contains(self, path: Path) -> bool:
        return path.resolve().parent == self._root

    def store(self, data: bytes, mime_type: str = "") -> str:
        with self._lock:
            if not data or len(data) > self.MAX_ARTWORK_BYTES:
                return ""
            extension = {
                "image/jpeg": ".jpg",
                "image/jpg": ".jpg",
                "image/png": ".png",
                "image/webp": ".webp",
            }.get(mime_type.lower(), ".img")
            digest = hashlib.sha256(data).hexdigest()
            destination = self._root / f"{digest}{extension}"
            if not destination.exists():
                with tempfile.NamedTemporaryFile(dir=self._root, delete=False) as stream:
                    temporary = Path(stream.name)
                    stream.write(data)
                try:
                    if not destination.exists():
                        temporary.replace(destination)
                finally:
                    temporary.unlink(missing_ok=True)
            return str(destination)

    def cleanup_orphans(self, referenced_paths: Iterable[str | Path]) -> int:
        """Remove only unreferenced files inside this content-addressed cache."""
        with self._lock:
            if self._cleanup_defer_count:
                return 0
            referenced = {
                Path(path).expanduser().resolve(strict=False)
                for path in referenced_paths
                if str(path)
            }
            removed = 0
            for candidate in self._root.iterdir():
                # Only reclaim files in our content-addressed namespace. Lyrics,
                # user images and exports can legally share this directory.
                if (not re.fullmatch(r"[0-9a-f]{64}\.(?:jpg|png|webp|img)", candidate.name)
                        or candidate.is_symlink() or not candidate.is_file()
                        or candidate.resolve(strict=False) in referenced):
                    continue
                try:
                    with candidate.open("rb") as stream:
                        if hashlib.file_digest(stream, "sha256").hexdigest() != candidate.stem:
                            continue
                    candidate.unlink()
                except OSError:
                    LOGGER.warning("Could not remove orphan artwork: %s", candidate, exc_info=True)
                else:
                    removed += 1
            return removed


class MetadataReader:
    """Read common tags, duration and embedded artwork without playing media."""

    def __init__(
        self,
        artwork_cache: ArtworkCache,
        importer: LocalMediaImporter | None = None,
    ) -> None:
        self._artwork_cache = artwork_cache
        self._importer = importer or LocalMediaImporter()

    def read(self, path: str | Path) -> tuple[Track, str]:
        file_path = Path(path).expanduser().resolve(strict=False)
        fallback = self._importer.create_track(file_path)
        title = fallback.title
        artist = fallback.artist
        album = ""
        album_artist = ""
        track_number = 0
        disc_number = 0
        year = 0
        genre = ""
        duration_ms = 0
        artwork_path = ""
        try:
            easy_audio = MutagenFile(file_path, easy=True)
        except Exception as error:
            raise ValueError(f"无法读取音频元数据：{file_path}") from error
        if easy_audio is None:
            raise ValueError(f"无法识别音频格式：{file_path}")
        title = self._first_tag(easy_audio, "title", title)
        artist = self._first_tag(easy_audio, "artist", artist)
        album = self._first_tag(easy_audio, "album", album)
        album_artist = self._first_tag(easy_audio, "albumartist", "")
        track_number = self._tag_number(easy_audio, "tracknumber")
        disc_number = self._tag_number(easy_audio, "discnumber")
        year = self._tag_number(easy_audio, "date")
        genre = self._first_tag(easy_audio, "genre", "")
        info = getattr(easy_audio, "info", None)
        length = getattr(info, "length", 0.0)
        duration_ms = max(0, round(float(length or 0.0) * 1000))
        try:
            full_audio = MutagenFile(file_path, easy=False)
            artwork = self._embedded_artwork(full_audio)
            if artwork is not None:
                artwork_path = self._artwork_cache.store(*artwork)
        except Exception:
            LOGGER.warning("Could not read embedded artwork for %s", file_path, exc_info=True)
        return (
            Track(
                fallback.track_id,
                fallback.file_path,
                title or fallback.title,
                artist or fallback.artist,
                album,
                duration_ms,
                album_artist,
                track_number,
                disc_number,
                year,
                genre,
                file_path.suffix.lstrip(".").upper(),
                self._codec_name(info),
                self._positive_integer(getattr(info, "sample_rate", 0)),
                self._positive_integer(getattr(info, "bits_per_sample", 0)),
                self._positive_integer(getattr(info, "bitrate", 0)),
                self._positive_integer(getattr(info, "channels", 0)),
                max(0, file_path.stat().st_size),
            ),
            artwork_path,
        )

    @staticmethod
    def _first_tag(audio: object, key: str, fallback: str) -> str:
        tags = getattr(audio, "tags", None)
        if tags is None:
            return fallback
        values = tags.get(key, [])
        if not values:
            values = tags.get(
                {"title": "TIT2", "artist": "TPE1", "album": "TALB"}.get(key, key),
                [],
            )
        if hasattr(values, "text"):
            values = values.text
        if isinstance(values, str):
            return values.strip() or fallback
        if values:
            return str(values[0]).strip() or fallback
        return fallback

    @classmethod
    def _tag_number(cls, audio: object, key: str) -> int:
        """Read common ``n/total`` tag forms without making metadata invalid."""

        value = cls._first_tag(audio, key, "")
        match = re.match(r"\d+", value.split("/", 1)[0].strip())
        try:
            return max(0, int(match.group(0))) if match is not None else 0
        except (TypeError, ValueError):
            return 0

    @staticmethod
    def _positive_integer(value: object) -> int:
        try:
            return max(0, round(float(value or 0)))
        except (TypeError, ValueError):
            return 0

    @classmethod
    def _codec_name(cls, info: object | None) -> str:
        if info is None:
            return ""
        for attribute in ("codec", "codec_description", "codec_name"):
            value = getattr(info, attribute, "")
            if value:
                return str(value).strip()
        return ""

    @staticmethod
    def _embedded_artwork(audio: object | None) -> tuple[bytes, str] | None:
        if audio is None:
            return None
        pictures = getattr(audio, "pictures", None)
        if pictures:
            picture = pictures[0]
            return bytes(picture.data), str(getattr(picture, "mime", ""))
        tags = getattr(audio, "tags", None)
        if tags is None:
            return None
        values = tags.values() if hasattr(tags, "values") else ()
        for value in values:
            if hasattr(value, "data") and value.__class__.__name__.startswith("APIC"):
                return bytes(value.data), str(getattr(value, "mime", ""))
        covers = tags.get("covr", []) if hasattr(tags, "get") else []
        if covers:
            cover = covers[0]
            image_format = getattr(cover, "imageformat", None)
            mime_type = "image/png" if image_format == 14 else "image/jpeg"
            return bytes(cover), mime_type
        return None
