from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from mutagen import File as MutagenFile


_CREDIT = re.compile(r"^(作词|作曲|编曲|制作人|制作|词|曲|Lyrics by|Produced by)\s*[:：]", re.I)
_LRC_TIMESTAMP = re.compile(r"\[(?P<minute>\d{1,3}):(?P<second>\d{2})(?:[.:](?P<fraction>\d{1,3}))?\]")
_LRC_METADATA = re.compile(r"^\[(?P<key>[A-Za-z]+):(?P<value>.*)\]$")


@dataclass(frozen=True, slots=True)
class LyricLine:
    text: str
    timestamp_ms: int | None = None
    secondary_texts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class LyricsDocument:
    source: str = "none"
    lines: tuple[LyricLine, ...] = ()
    offset_ms: int = 0
    needs_confirmation: bool = False
    file_path: str = ""

    def role(self, index: int, *, synced: bool | None = None) -> str:
        line = self.lines[index]
        if line.timestamp_ms is not None:
            return "timed"
        if re.fullmatch(r"本歌词由\s*CherryQ Audio Converter(?:\s+[^\n]+)?\s*编入[。.]?", line.text, re.I):
            return "editor"
        if _CREDIT.match(line.text):
            return "credit"
        return "intro" if (self.is_synced if synced is None else synced) else "plain"

    @property
    def is_synced(self) -> bool:
        return any(line.timestamp_ms is not None for line in self.lines)

    def current_line_index(self, position_ms: int) -> int:
        if not self.is_synced or not self.lines:
            return -1
        index = -1
        for candidate, line in enumerate(self.lines):
            if line.timestamp_ms is not None and line.timestamp_ms <= position_ms:
                index = candidate
            elif line.timestamp_ms is not None:
                break
        return index


class LyricsReader:
    """Select one usable local document. Never mix timelines across sources."""

    def read(self, track_path: str | Path) -> LyricsDocument:
        path = Path(track_path).expanduser().resolve(strict=False)
        for suffix, source in ((".lrc", "lrc"), (None, "embedded"),
                               (".txt", "plain"), (".lyrics", "plain")):
            try:
                if suffix is None:
                    text = self._embedded_lyrics(path)
                else:
                    adjacent = path.with_suffix(suffix)
                    if not adjacent.is_file():
                        continue
                    text = self._read_text(adjacent)
            except OSError:
                continue
            doc = self.parse(text, source=source)
            if any(line.text.strip() for line in doc.lines):
                return LyricsDocument(doc.source, doc.lines, doc.offset_ms,
                                      file_path=str(adjacent) if suffix else str(path))
        return LyricsDocument()

    def parse(self, text: str, *, source: str) -> LyricsDocument:
        raw_lines = text.lstrip("\ufeff").splitlines()
        offset_ms = self._lrc_offset(raw_lines)
        rows: list[LyricLine] = []
        # Each bucket retains physical order. Only consecutive ordinary LRC
        # records within a bucket can form a bilingual group.
        timed: dict[int, list[list[str]]] = {}
        groupable: set[int] = set()
        for raw in raw_lines:
            raw = raw.strip()
            if not raw or _LRC_METADATA.fullmatch(raw):
                continue
            timestamps = list(_LRC_TIMESTAMP.finditer(raw)) if not raw.startswith("{") else []
            content = _LRC_TIMESTAMP.sub("", raw).strip() if timestamps else raw
            if content.startswith("{"):
                try:
                    record = json.loads(content)
                except (ValueError, RecursionError):
                    continue
                if isinstance(record, dict) and "c" in record:
                    stamp, parts = record.get("t"), record["c"]
                    if not isinstance(parts, list):
                        continue
                    label = "".join(part["tx"] for part in parts
                                    if isinstance(part, dict) and isinstance(part.get("tx"), str))
                    if not label.strip():
                        continue
                    if type(stamp) is int and 0 <= stamp <= 2**53 - 1:
                        timed.setdefault(stamp, []).append([label])
                        groupable.discard(stamp)
                    elif "t" not in record and not self._is_link_credit(content):
                        rows.append(LyricLine(label))
                    continue
            if self._is_link_credit(content):
                continue
            if not timestamps:
                rows.append(LyricLine(content))
                continue
            credit = _CREDIT.match(content)
            for match in timestamps:
                fraction = (match.group("fraction") or "").ljust(3, "0")[:3]
                stamp = (int(match["minute"]) * 60 + int(match["second"])) * 1000 + int(fraction)
                groups = timed.setdefault(stamp, [])
                if not credit and stamp in groupable:
                    groups[-1].append(content)
                else:
                    groups.append([content])
                if credit:
                    groupable.discard(stamp)
                else:
                    groupable.add(stamp)
        for timestamp, groups in sorted(timed.items()):
            for group in groups:
                texts = [text for text in group if text] or [""]
                rows.append(LyricLine(texts[0], max(0, timestamp + offset_ms), tuple(texts[1:])))
        return LyricsDocument(source if rows else "none", tuple(rows), offset_ms if rows else 0)

    @staticmethod
    def _is_link_credit(text: str) -> bool:
        """Recognize linked lyric credit JSON, not arbitrary JSON or plain text."""
        if not text.startswith(("{", "[")):
            return False
        try:
            value = json.loads(text)
        except (ValueError, RecursionError):
            return False
        if isinstance(value, dict):
            entries = value.get("c", [value])
        else:
            entries = value
        if not isinstance(entries, list) or not entries:
            return False
        if not all(isinstance(entry, dict) and isinstance(entry.get("tx"), str) for entry in entries):
            return False
        return any(
            isinstance(entry.get(key), str)
            and entry[key].startswith(("http://", "https://", "orpheus://"))
            for entry in entries for key in ("li", "or")
        )

    @staticmethod
    def _lrc_offset(raw_lines: list[str]) -> int:
        for raw in raw_lines:
            match = _LRC_METADATA.fullmatch(raw.strip())
            if match is None or match.group("key").casefold() != "offset":
                continue
            try:
                return int(match.group("value").strip())
            except ValueError:
                return 0
        return 0

    @staticmethod
    def _read_text(path: Path) -> str:
        for encoding in ("utf-8-sig", "utf-8", "gb18030"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return ""

    @staticmethod
    def _embedded_lyrics(path: Path) -> str:
        try:
            audio = MutagenFile(path, easy=True)
            tags = getattr(audio, "tags", None)
            if tags is None:
                return ""
            for key in ("lyrics", "unsyncedlyrics", "syncedlyrics"):
                values = tags.get(key, [])
                if isinstance(values, str):
                    return values.strip()
                if values:
                    return str(values[0]).strip()
        except Exception:
            return ""
        return ""
