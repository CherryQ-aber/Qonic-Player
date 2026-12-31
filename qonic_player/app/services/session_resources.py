"""Session-only presentation, bounded worker admission and owner-thread publication."""
from collections import OrderedDict
from concurrent.futures import Future
from itertools import islice
from threading import BoundedSemaphore, Event, Thread
from uuid import uuid4

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, QTimer
from PySide6.QtGui import QImage, QImageReader
from PySide6.QtQuick import QQuickImageProvider

from .artwork_palette import ArtworkPresentation, presentation_from_image
from .thumbnail_cache import ThumbnailCache, thumbnail_key
from ...library.lyrics import LyricsDocument
from ...playback.events import PlaybackTrackLoaded
from ...providers.recording_resources import fetch, presentation_grant

_MAX_PREVIEW_WINDOW = 96


def _audio_busy(online, player):
    return (getattr(online, "pending", None) or getattr(online, "loading_slot", "")
            or getattr(online, "awaiting_pcm", False)
            or getattr(getattr(online, "stream", None), "waiting", None) is not None
            or getattr(player, "isSeeking", False))


def cover_window(rows, first, count):
    """Visible items first, then up to one screen in either direction."""
    if count <= 0 or not 0 <= first < len(rows):
        return ()
    count = min(count, _MAX_PREVIEW_WINDOW)
    margin = min(count, (_MAX_PREVIEW_WINDOW - count) // 2)
    end = first + count
    return (*rows[first:end], *rows[end:end + margin], *reversed(rows[max(0, first - margin):first]))


class Covers(QQuickImageProvider):
    def __init__(self, thumbnails=None):
        super().__init__(QQuickImageProvider.ImageType.Image)
        self.thumbnails = thumbnails or ThumbnailCache()
        self.images = {}

    def requestImage(self, identifier, size, requested_size):
        image = self.images.get(identifier)
        if image is None:
            image = self.thumbnails.image(identifier) if identifier in self.images else QImage()
        if size is not None:
            size.setWidth(image.width())
            size.setHeight(image.height())
        return image


def decode_cover(raw):
    if not raw:
        return QImage()
    buffer = QBuffer()
    buffer.setData(QByteArray(raw))
    buffer.open(QIODevice.ReadOnly)
    fmt = b"png" if raw.startswith(b"\x89PNG\r\n\x1a\n") else b"jpeg"
    reader = QImageReader(buffer, fmt)
    reader.setAutoDetectImageFormat(False)
    size = reader.size()
    if not (0 < size.width() <= 1024 and 0 < size.height() <= 1024):
        return QImage()
    return reader.read()


def _worker(item, cancel, future, slots, delivery):
    try:
        result = getattr(item, "resources", None)
        if result is None:
            grant = presentation_grant(item, delivery)
            read = getattr(delivery, "read_presentation", fetch)
            result = (read(item, grant, cancel, delivery) if item.recording.scope
                      else read(item, grant, cancel))
        if not cancel.is_set():
            image = decode_cover(result.cover)
            token = uuid4().hex
            palette = presentation_from_image(image, "image://sessionart/" + token)
            future.set_result((result, token, image, palette))
    except Exception:
        future.set_result(None)
    finally:
        slots.release()


class _CoverBatch:
    """One short serial read. Finish the in-flight pixel on scroll, abort on logout."""

    def __init__(self, rows):
        self.rows = rows
        self.superseded = False
        self.cancel = Event()
        self.pause = Event()
        self.progress = Event()
        self.done = Event()

    def run(self, cache):
        try:
            while self.rows and not (self.cancel.is_set() or self.pause.is_set()):
                key, item, fetch = self.rows.pop(0)
                try:
                    if cache.load(key, lambda: decode_cover(fetch(item, self.cancel)), self.cancel):
                        self.progress.set()
                except Exception:
                    continue
        finally:
            self.done.set()


class PageCovers(QObject):
    """One bounded reader for overlapping windows, backed by the session pixel LRU."""

    def __init__(self, presenter, catalog):
        super().__init__(presenter)
        self.host = presenter
        self.cache = presenter.covers.thumbnails
        self.windows = OrderedDict()
        self.current = {}
        self.tokens = {}
        self.job = None
        self.pending = []
        self.timer = QTimer(self)
        self.timer.setInterval(24)
        self.timer.timeout.connect(self._poll)
        catalog.previewRequested.connect(self.request)
        if hasattr(catalog, "previewWindowRequested"):
            catalog.previewWindowRequested.connect(self.request_window)
        if hasattr(presenter.player, "queuePreviewRequested"):
            presenter.player.queuePreviewRequested.connect(self._queue)

    def request(self, items):
        self.request_window("catalog", items)

    def _queue(self, items):
        self.request_window("queue", items)

    def request_window(self, owner, items):
        window = {}
        for item in islice(items, _MAX_PREVIEW_WINDOW):
            if not getattr(item, "thumbnail_url", "") or item.key.provider not in self.host.online.sources:
                continue
            scope = item.recording.scope[:32] if item.recording else getattr(item, "viewer_scope", "")
            if scope and scope != getattr(self.host.online, "_scope", scope):
                continue
            adapter = self.host.online.sources[item.key.provider][0]
            key_for = getattr(getattr(adapter, "provider", None), "thumbnail_key", thumbnail_key)
            window[item.preview_key] = key_for(item.key.provider, scope, item.thumbnail_url), item
        if not window:
            if self.windows.pop(owner, None) is None:
                return
        else:
            self.windows[owner] = window
            self.windows.move_to_end(owner, last=False)
        self._refresh()

    def _refresh(self, *, force=False):
        current = {}
        for window in self.windows.values():
            for uid, entry in window.items():
                current.setdefault(uid, entry)
        if not force and current == self.current and tuple(current) == tuple(self.current):
            # Another view can evict an old token while the model stays unchanged.
            if all(self.cache.lookup(key, count=False) == self.tokens.get(uid)
                   for uid, (key, _) in current.items()):
                return
        previous = {key for key, _ in self.current.values()}
        self.current = current
        if self.job:
            # The outstanding fetch can satisfy the new window too. Do not
            # cancel and redownload it when the next row enters the viewport.
            self.job.superseded = True
            self.job.pause.set()
        self.pending = []
        missing = self._publish(previous)
        for key, item in missing.items():
            source = self.host.online.sources[item.key.provider][0]
            adapter = source.delivery(item) if item.recording else source.provider
            if adapter and callable(getattr(adapter, "thumbnail", None)):
                self.pending.append((key, item, adapter.thumbnail))
        if self.pending or self.job:
            if not self.timer.isActive():
                self.timer.start()
        else:
            self.timer.stop()

    def _publish(self, previous=None):
        lookup, tokens, missing = {}, {}, {}
        for uid, (key, item) in self.current.items():
            if key not in lookup:
                lookup[key] = self.cache.lookup(key, count=previous is not None and key not in previous)
            if lookup[key]:
                tokens[uid] = lookup[key]
            else:
                missing.setdefault(key, item)
        if tokens != self.tokens:
            for token in set(self.tokens.values()) - set(tokens.values()):
                self.host.covers.images.pop(token, None)
            for token in tokens.values():
                self.host.covers.images[token] = None
            self.tokens = tokens
            self.host.player.set_page_covers({k: "image://sessionart/" + v for k, v in tokens.items()})
        return missing

    def forget(self, provider, *, private_only=False):
        for owner, window in tuple(self.windows.items()):
            kept = {uid: entry for uid, entry in window.items()
                    if entry[0][0] != provider or (private_only and not entry[0][1])}
            if kept:
                self.windows[owner] = kept
            else:
                del self.windows[owner]
        if self.job:
            self.job.cancel.set()
        self.cache.discard(provider, private_only=private_only)
        self._refresh(force=True)

    def _poll(self):
        if self.job:
            job = self.job
            if not job.done.is_set():
                if _audio_busy(self.host.online, self.host.player):
                    job.pause.set()
                if not job.cancel.is_set() and job.progress.is_set():
                    job.progress.clear()
                    self._publish()
                return
            self.job = None
            if not job.cancel.is_set():
                if not job.superseded:
                    self.pending[:0] = job.rows  # Paused to give audio priority.
                missing = self._publish()
                self.pending = [row for row in self.pending if row[0] in missing]
        if not self.pending:
            self.timer.stop()
            return
        if _audio_busy(self.host.online, self.host.player):
            return
        rows, self.pending = self.pending[:4], self.pending[4:]
        self.job = _CoverBatch(rows)
        try:
            Thread(target=self.job.run, args=(self.cache,), name="qonic-cover-page", daemon=True).start()
        except RuntimeError:
            self.job = None
            self.timer.stop()


class SessionResources(QObject):
    def __init__(self, engine, online, library, player, catalog=None):
        super().__init__(online)
        self.online, self.library, self.player = online, library, player
        account = getattr(catalog, "account", None)
        self.covers = Covers(account.images.thumbnails if account else None)
        engine.addImageProvider("sessionart", self.covers)
        self.cache = OrderedDict()
        if catalog:
            self.page = PageCovers(self, catalog)
        self.slots = BoundedSemaphore(2)
        self.pending = self.owner = self._lease = self.presentation = None
        self.timer = QTimer(self)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self._poll)
        online.changed.connect(self._sync)
        # Resolution starts and ends even when Qt stays in StoppedState.
        if player is not None:
            online.changed.connect(player.refresh_preparing_playback)
            if hasattr(online, "sourcesChanged") and hasattr(player, "refresh_sources"):
                online.sourcesChanged.connect(player.refresh_sources)
        online.controller.add_listener(self._event)
        online.sourceDisabled.connect(self._purge)
        online.sessionEnded.connect(self._forget)

        online.accountResourcesReleased.connect(self._forget_account)

    def _forget_account(self, source):
        if hasattr(self, "page"):
            self.page.forget(source, private_only=True)
        else:
            self.covers.thumbnails.discard(source, private_only=True)

    def _forget(self, ids):
        for key in tuple(self.cache):
            if key in ids:
                self._evict(key)

    def _event(self, event):
        if isinstance(event, PlaybackTrackLoaded):
            self._cancel()
            if not getattr(self.online, "replacing_quality", False):
                self.presentation = None
            self.owner = self._lease = None

    def _cancel(self):
        if self.pending:
            self.pending[0].set()
            self.pending = None
        self.timer.stop()

    def _purge(self, source):
        if hasattr(self, "page"):
            self.page.forget(source)
        else:
            self.covers.thumbnails.discard(source)
        for key in tuple(self.cache):
            if key.startswith("provider:" + source + ":"):
                self._evict(key)

    def _evict(self, key):
        token = self.cache.pop(key, None)
        if token:
            self.covers.images.pop(token, None)
            self.player.set_session_cover(key, "")

    def _sync(self):
        lease = self.online.active
        if not lease:
            self.presentation = None
            if self.owner:
                key = self.owner[0].queue_id
                self._cancel()
                if self.owner[1] == self.online.controller.current_source_generation:
                    self._evict(key)
                    stopped = self.owner[1] == getattr(self.online, "retired_generation", None)
                    self.library.present_session(key, ArtworkPresentation(), LyricsDocument(),
                                                 "已停止播放" if stopped else "在线资源已失效")
                self.owner = self._lease = None
            return
        owner = lease.source, self.online.controller.current_source_generation
        if self.owner == owner and lease is self._lease:
            return
        self._cancel()
        self.owner, self._lease = owner, lease
        key = lease.source.queue_id
        item = self.online.sources[lease.source.provider_id][0].items.get(key)
        current = getattr(self.online, "active_item", None)
        if getattr(current, "resources", None) is not None and current.recording == lease.source:
            item = current
        if not item:
            return
        # Keep the last presentation only for a confirmed in-place quality change.
        if self.presentation and self.presentation[0] == lease.source:
            self.library.present_session(key, *self.presentation[1:])
        else:
            self.library.present_session(key, ArtworkPresentation(), LyricsDocument(), "正在核对在线资源", pending=True)
        self.pending = Event(), Future(), item, owner
        self.timer.start()
        self._start()

    def _start(self):
        # Keep presentation requests off the network until timed autoplay
        # has produced PCM, or the listener has deliberately paused it.
        if _audio_busy(self.online, self.player):
            return
        cancel, future, item, _ = self.pending
        if not future.running() and not future.done() and self.slots.acquire(blocking=False):
            future.set_running_or_notify_cancel()
            delivery = self.online.sources[item.recording.provider_id][0].delivery(item)
            Thread(target=_worker, args=(item, cancel, future, self.slots, delivery),
                   name="qonic-resource", daemon=True).start()

    def _poll(self):
        if not self.pending:
            return
        cancel, future, item, owner = self.pending
        if not future.done():
            self._start()
            return
        self.pending = None
        self.timer.stop()
        lease = self.online.active
        if (cancel.is_set() or not lease or lease is not self._lease or owner != self.owner
                or owner != (lease.source, self.online.controller.current_source_generation)
                or not self.online.sources[lease.source.provider_id][1].is_current(lease)):
            return
        key = item.recording.queue_id
        self.presentation = None
        self._evict(key)
        if not future.result():
            self.library.present_session(key, ArtworkPresentation(), LyricsDocument(), "在线资源暂不可用")
            return
        result, token, image, palette = future.result()
        if result.recording != lease.source:
            return
        if not image.isNull():
            while len(self.cache) >= 6:
                self._evict(next(iter(self.cache)))
            self.cache[key] = token
            self.covers.images[token] = image
            self.player.set_session_cover(key, palette.artwork_path)
        self.presentation = (lease.source, palette, result.lyrics, result.status)
        self.library.present_session(key, palette, result.lyrics, result.status)
