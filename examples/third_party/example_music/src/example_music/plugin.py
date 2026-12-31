"""A standalone music source. Only the standard library and the public SDK are used."""
from hashlib import sha256
import math
from struct import pack
import zlib

from qonic_extension_api import (
    Context, MusicAudio, MusicEntry, MusicPage, MusicQuery, MusicRecording, MusicSource, Plugin,
)

OWNER = "example.music.provider"
RATE = 16000
SECONDS = 24
ARTISTS = {"1": "澄波实验室", "2": "南岸信号站"}
ALBUMS = {"1": "小岛校准", "2": "岸边仪器"}
# Independent, low-level constant test tones, never a melody or an audio file.
SIGNALS = {"1": ("晴空标记", "1", 330), "2": ("回声坐标", "1", 440), "3": ("深水探针", "2", 220)}
LISTS = {"1": ("午后测试", ("1", "2")), "2": ("沿岸巡检", ("3", "1"))}


def _pcm(hz):
    # Fade each second at both ends. Keep the test signal quiet.
    second = b"".join(pack("<h", round(1200 * math.sin(math.tau * hz * n / RATE)
                                        * min(1, n / 480, (RATE - n - 1) / 480))) for n in range(RATE))
    return second * SECONDS


def _cover(key):
    def chunk(kind, data):
        return pack(">I", len(data)) + kind + data + pack(">I", zlib.crc32(kind + data))

    pixels = bytearray()
    for y in range(128):
        pixels.append(0)
        for x in range(128):
            d = (x - 64)**2 + (y - 64)**2
            ring = 2400 <= d <= 2600 or 560 <= d <= 710 or d <= 65
            pixels.extend((160, 255, 224) if ring else (16 + int(key) * 14, 58 + x // 2, 80 + y // 2))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", pack(">IIBBBBB", 128, 128, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(pixels)) + chunk(b"IEND", b""))


class Example:
    release = None

    def register(self, context: Context) -> None:
        self.context = context
        self.digests = {key: sha256(_pcm(hz)).hexdigest() for key, (_, _, hz) in SIGNALS.items()}
        source = MusicSource(OWNER, ("track", "artist", "album", "playlist"),
                             search=True, playback=True, seek=True, lyrics=True, artwork=True)
        self.release = context.register_music_source(source, self.browse, check=self.check, resolve=self.resolve)
        context.menu("state", "Example Music · 查看播放状态", self.status, icon="info")
        context.menu("toggle", "Example Music · 模拟不可用 / 恢复", self.toggle, icon="library")

    def activate(self) -> None:
        self.context.status("在音乐库选择 Example Music。可搜索“晴空”或打开测试歌单。")

    def status(self) -> str:
        state = self.context.music_playback_state()
        labels = {"idle": "未在播放本来源", "playing": "正在播放", "paused": "已暂停", "loading": "正在加载",
                  "buffering": "正在缓冲", "stopped": "已停止", "error": "播放失败"}
        message = "Example Music · " + labels[state]
        self.context.status(message)
        return message

    def toggle(self) -> str:
        enable = not self.context.music_source().available
        self.context.set_music_available(enable)
        message = "Example Music 已恢复，请重新选择歌曲" if enable else "Example Music 已模拟不可用"
        self.context.status(message)
        return message

    def browse(self, query: MusicQuery, cancelled) -> MusicPage:
        rows = []
        prefix, parent = query.parent_kind, query.parent_id
        if query.kind == "track":
            keys = LISTS[parent][1] if prefix == "playlist" else SIGNALS
            for key in keys:
                title, group, _ = SIGNALS[key]
                if prefix in ("album", "artist") and group != parent:
                    continue
                rows.append(MusicEntry("track", key, title, ARTISTS[group], ALBUMS[group], group, group,
                                       SECONDS, version="v1", pcm_sha256=self.digests[key]))
        elif query.kind == "playlist":
            rows = [MusicEntry("playlist", k, title, count=len(keys)) for k, (title, keys) in LISTS.items()]
        elif query.kind == "album":
            rows = [MusicEntry("album", k, name, ARTISTS[k], artist_id=k) for k, name in ALBUMS.items()
                    if not parent or parent == k]
        elif query.kind == "artist":
            rows = [MusicEntry("artist", k, name) for k, name in ARTISTS.items()]
        if cancelled():
            return MusicPage(())
        text = query.text.casefold()
        matches = [row for row in rows if text in " ".join((row.title, row.artist, row.album)).casefold()]
        end = query.offset + query.limit
        return MusicPage(tuple(matches[query.offset:end]), end < len(matches), len(matches))

    def check(self, recording: MusicRecording, cancelled) -> bool:
        return (not cancelled() and recording.source_id == OWNER and recording.version == "v1"
                and self.digests.get(recording.item_id) == recording.pcm_sha256)

    def resolve(self, recording: MusicRecording, cancelled) -> MusicAudio | None:
        if not self.check(recording, cancelled):
            return None
        title, _, hz = SIGNALS[recording.item_id]
        lrc = (f"[00:00.00]{title} · {hz} Hz\n[00:04.00]这是本地合成测试信号\n"
               "[00:10.00]试试暂停、恢复和定位\n[00:17.00]切换到沉浸模式查看实时频谱")
        pcm = _pcm(hz)
        if cancelled():
            return None
        return MusicAudio(recording, pcm, RATE, 1, lyrics=lrc, cover_png=_cover(recording.item_id))

    def deactivate(self) -> None:
        if self.release:
            self.release()
            self.release = None

    def shutdown(self) -> None:
        self.deactivate()


def create() -> Plugin:
    return Example()
