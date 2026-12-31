"""Adapt an activation-scoped Music Provider v1 to the existing catalog and media lanes."""
from __future__ import annotations

from dataclasses import dataclass, field, replace
from hashlib import sha256
from io import BytesIO
import re
import wave

from qonic_extension_api import MusicAudio, MusicEntry, MusicPage, MusicQuery, MusicRecording
from ..domain.media.catalog import CatalogItem, CatalogKey, CatalogPage, Kind
from ..domain.media.provider import Capability, ProviderRef, ResolutionError
from ..domain.media.track import Track
from ..extension_host.package_view import _passive_png
from .recording_resources import ResourceData, timed_lyrics


@dataclass(frozen=True, slots=True)
class MusicItem(CatalogItem):
    version: str = ""
    pcm_sha256: str = ""
    resources: ResourceData | None = field(default=None, repr=False, compare=False)

    @property
    def artist_links(self):
        return ((self.artist_key, self.artist),) if self.artist_key and self.artist else ()

    def queue_track(self):
        # Public immutable identity survives a revoked registration. No callback,
        # active media, URL or account is retained by a historical queue row.
        return MusicTrack(self.recording.queue_id, "", self.title, self.artist, self.album,
                          self.seconds * 1000, source_item=replace(self, resources=None))


@dataclass(frozen=True, slots=True)
class MusicTrack(Track):
    source_item: MusicItem = field(kw_only=True, repr=False)


def _text(value, limit=160):
    if type(value) is not str or len(value) > limit or any(c in "<>" or not c.isprintable() for c in value):
        raise ValueError("Invalid catalog text")
    return value.strip()


def _key(owner, kind, value):
    if type(value) is not str or value in ("private", "playlist"):
        raise ValueError("Invalid item ID")
    return CatalogKey(owner, kind, value)


class ExtensionMusic:
    def __init__(self, binding):
        self.binding = binding
        self.provider_id = binding.owner
        source = binding.source
        self.kinds = frozenset(map(Kind, source.kinds))
        self.capabilities = frozenset({Capability.CATALOG} | (
            {Capability.PLAYLIST_READ} if Kind.PLAYLIST in self.kinds else set()))
        self.playback_capabilities = (frozenset({Capability.STREAM, Capability.LIVE_PCM})
                                      if source.playback else frozenset())
        self.seekable = source.seek

    @property
    def available(self):
        return self.binding.source.available and not self.binding.retired.is_set()

    def _entry(self, row, kind):
        if (type(row) is not MusicEntry or type(row.kind) is not str or row.kind != kind.value
                or type(row.seconds) is not int or not 0 <= row.seconds <= 86400
                or type(row.count) is not int or not 0 <= row.count <= 10_000_000
                or type(row.version) is not str or type(row.pcm_sha256) is not str):
            raise ValueError("Invalid catalog entry")
        key = _key(self.provider_id, kind, row.item_id)

        def link(target, value):
            if type(value) is not str or value and target not in self.kinds:
                raise ValueError("Undeclared relation")
            return _key(self.provider_id, target, value) if value else None

        ref = None
        if kind == Kind.TRACK:
            if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", row.version):
                raise ValueError("Missing recording version")
            if row.pcm_sha256 and (not self.binding.source.playback or not row.seconds
                                   or not re.fullmatch("[0-9a-f]{64}", row.pcm_sha256)):
                raise ValueError("Invalid playback declaration")
            # The queue key distinguishes changed bytes even if a provider reuses its version.
            version = row.version + ("_" + row.pcm_sha256 if row.pcm_sha256 else "")
            ref = ProviderRef(self.provider_id, key.item_id, version)
        elif row.version or row.pcm_sha256:
            raise ValueError("Only tracks have recordings")
        return MusicItem(key, _text(row.title), _text(row.artist), _text(row.album),
                         row.seconds, row.count, ref, link(Kind.ARTIST, row.artist_id),
                         link(Kind.ALBUM, row.album_id), checkable=bool(row.pcm_sha256),
                         version=row.version, pcm_sha256=row.pcm_sha256)

    def browse(self, query, cancelled):
        parent = query.parent.key if query.parent else None
        if (not self.available or query.kind not in self.kinds or query.mode
                or (query.text and not self.binding.source.search)
                or (parent and (parent.provider != self.provider_id or parent.kind not in self.kinds))):
            return ResolutionError.DENIED
        request = MusicQuery(query.kind.value, query.text, query.offset, query.page_size,
                             parent.kind.value if parent else "", parent.item_id if parent else "")
        page = self.binding.invoke(self.binding.browse, request, cancelled, 15)
        if (type(page) is not MusicPage or type(page.items) is not tuple
                or len(page.items) > query.page_size or type(page.more) is not bool
                or page.more and len(page.items) != query.page_size
                or page.total is not None and (type(page.total) is not int or not 0 <= page.total <= 10_000_000
                    or page.total < query.offset + len(page.items)
                    or page.more != (page.total > query.offset + len(page.items)))):
            return ResolutionError.INVALID_MEDIA
        try:
            rows = tuple(self._entry(row, query.kind) for row in page.items)
        except ValueError:
            return ResolutionError.INVALID_MEDIA
        if len({row.key for row in rows}) != len(rows):
            return ResolutionError.INVALID_MEDIA
        return CatalogPage(rows, page.more, total=page.total)

    def _recording(self, item):
        return MusicRecording(self.provider_id, item.key.item_id, item.version, item.pcm_sha256)

    def check_access(self, item, cancelled):
        if (not self.available or not self.binding.source.playback or type(item) is not MusicItem
                or not item.checkable or item.key.provider != self.provider_id):
            return ResolutionError.DENIED
        result = self.binding.invoke(self.binding.check, self._recording(item), cancelled, 10)
        return True if result is True else ResolutionError.DENIED

    def prepare_music(self, item, cancelled):
        # No extension code runs under the shared playback reservation or in a Qt slot.
        if self.check_access(item, cancelled) is not True:
            return ResolutionError.DENIED
        audio = self.binding.invoke(self.binding.resolve, self._recording(item), cancelled, 25)
        if audio is None:
            return ResolutionError.UNAVAILABLE
        if (type(audio) is not MusicAudio or type(audio.recording) is not MusicRecording
                or not all(type(v) is str for v in (audio.recording.source_id, audio.recording.item_id,
                                                     audio.recording.version, audio.recording.pcm_sha256))
                or audio.recording != self._recording(item)):
            return ResolutionError.VERSION_MISMATCH
        data, rate, channels = audio.pcm, audio.sample_rate, audio.channels
        if (type(data) is not bytes or not 0 < len(data) <= 8 * 1024 * 1024
                or type(rate) is not int or rate not in (8000, 16000, 22050, 24000, 32000, 44100, 48000)
                or type(channels) is not int or channels not in (1, 2) or len(data) % (2 * channels)
                or abs(len(data) / (2 * channels * rate) - item.seconds) > .5):
            return ResolutionError.INVALID_MEDIA
        if sha256(data).hexdigest() != item.pcm_sha256:
            return ResolutionError.INTEGRITY
        source = self.binding.source
        lrc, cover = audio.lyrics, audio.cover_png
        if (type(lrc) is not str or len(lrc) > 64000 or "<" in lrc or ">" in lrc or lrc and not source.lyrics
                or type(cover) is not bytes or len(cover) > 256 * 1024
                or cover and (not source.artwork or not _passive_png(cover))):
            return ResolutionError.INVALID_MEDIA
        lyrics = timed_lyrics(lrc, item.seconds)
        resources = ResourceData(item.recording, cover, lyrics, "" if lyrics.lines else "无可用同步歌词")
        output = BytesIO()
        with wave.open(output, "wb") as writer:
            writer.setparams((channels, 2, rate, 0, "NONE", "not compressed"))
            writer.writeframes(data)
        if self.check_access(item, cancelled) is not True:
            return ResolutionError.DENIED
        return replace(item, resources=resources), output.getvalue()
