"""Byte-bounded, session-only thumbnail store shared by virtualized views."""
from collections import OrderedDict
from threading import Event, Lock
from uuid import uuid4

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage

from ...providers.provider_http import request_started


THUMBNAIL_BUDGET = 64 * 1024**2
def thumbnail_key(provider, scope, url):
    return provider, scope, url


class _Flight:
    def __init__(self):
        self.ready = Event()
        self.revoked = False


class _Usage:
    """A read-only diagnostic counter set per source."""

    def __init__(self, lock, budget):
        self._lock = lock
        self.budget = budget
        self.hits = self.misses = self.requests = self.evictions = 0
        self.loads = self.reloads = self.bytes = self.peak = 0

    def metrics(self):
        with self._lock:
            return dict(hits=self.hits, misses=self.misses, requests=self.requests,
                        loads=self.loads, reloads=self.reloads, evictions=self.evictions,
                        bytes=self.bytes, peak_bytes=self.peak, budget=self.budget)


class ThumbnailCache:
    """Evict decoded pixels, not queue positions. Never cache a grant or an audio buffer."""

    def __init__(self, budget=THUMBNAIL_BUDGET):
        self.budget = budget
        self._lock = Lock()
        self._lru = OrderedDict()
        self._by_token = {}
        self._loaded = set()
        self._inflight = {}
        self._total = _Usage(self._lock, budget)
        self._sources = {}

    def metrics(self):
        return self._total.metrics()

    def _counter(self, source):
        if source not in self._sources:
            self._sources[source] = _Usage(self._lock, self.budget)
        return self._sources[source]

    def for_source(self, source):
        with self._lock:
            return self._counter(source)

    def _usage(self, key):
        return self._total, self._counter(key[0])

    def _requested(self, key):
        with self._lock:
            for stats in self._usage(key):
                stats.requests += 1

    def image(self, token):
        with self._lock:
            entry = self._by_token.get(token)
            if entry is None:
                return QImage()
            key, image = entry
            self._lru.move_to_end(key)
            for stats in self._usage(key):
                stats.loads += 1
                if token in self._loaded:
                    stats.reloads += 1
            self._loaded.add(token)
            return QImage(image)  # implicit sharing, safe after eviction

    def _remove(self, key, *, evicted=False):
        token = self._lru.pop(key)
        _, image = self._by_token.pop(token)
        self._loaded.discard(token)
        for stats in self._usage(key):
            stats.bytes -= image.sizeInBytes()
            stats.evictions += int(evicted)

    def discard(self, provider, scope=None, *, private_only=False):
        """Invalidate pending insertions too, even when a fetch ignores cancellation."""
        with self._lock:
            for table in (self._lru, self._inflight):
                for key in tuple(table):
                    if private_only and not key[1]:
                        continue
                    if key[0] == provider and (scope is None or key[1] == scope):
                        if table is self._lru:
                            self._remove(key)
                        else:
                            pending = self._inflight.pop(key)
                            pending.revoked = True
                            pending.ready.set()

    def lookup(self, key, *, count=True):
        with self._lock:
            token = self._lru.get(key)
            if token:
                self._lru.move_to_end(key)
            if count:
                for stats in self._usage(key):
                    if token:
                        stats.hits += 1
                    else:
                        stats.misses += 1
            return token

    def load(self, key, fetch, cancelled):
        """Worker-only. Coalesce duplicate reads without holding a lock across I/O."""
        pending = None
        while not cancelled.is_set():
            with self._lock:
                if pending is not None and pending.revoked:
                    return None
                if key in self._lru:
                    self._lru.move_to_end(key)
                    return self._lru[key]
                pending = self._inflight.get(key)
                if pending is None:
                    self._inflight[key] = pending = _Flight()
                    break
            pending.ready.wait(.08)
        else:
            return None
        observer = request_started.set(lambda: self._requested(key))
        try:
            image = fetch()
            if image is None or image.isNull():
                return None
            if max(image.width(), image.height()) > 256:
                image = image.scaled(256, 256, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            cost = image.sizeInBytes()
            if not 0 < cost <= self.budget:
                return None
            token = uuid4().hex
            with self._lock:
                if cancelled.is_set() or self._inflight.get(key) is not pending:
                    return None
                while self._total.bytes + cost > self.budget or len(self._lru) >= 4096:
                    self._remove(next(iter(self._lru)), evicted=True)
                self._by_token[token] = (key, image)
                self._lru[key] = token
                for stats in self._usage(key):
                    stats.bytes += cost
                    stats.peak = max(stats.peak, stats.bytes)
                return token
        finally:
            request_started.reset(observer)
            with self._lock:
                if self._inflight.get(key) is pending:
                    self._inflight.pop(key)
                pending.ready.set()
