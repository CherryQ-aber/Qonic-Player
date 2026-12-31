"""Session-only replay of verified pages, within the existing active audio budget."""
from collections import OrderedDict
from dataclasses import dataclass
from math import ceil
from threading import Lock
from time import monotonic

from PySide6.QtCore import QTimer

from .online_buffer import RETAIN, RangeCache


@dataclass(frozen=True, slots=True, repr=False)
class _Pages:
    owner: object  # weak reference only, never keeps a login alive
    until: float
    size: int
    pages: OrderedDict
    info: object
    container: str


class VerifiedReplays:
    """One writer on the Qt thread. A resolver may read only after a new grant."""

    def __init__(self, parent):
        self._entries = OrderedDict()
        self._lock = Lock()
        self._expiry = QTimer(parent)
        self._expiry.setSingleShot(True)
        self._expiry.timeout.connect(self._trim)

    @property
    def held(self):
        with self._lock:
            return sum(row.size for row in self._entries.values())

    def _trim(self, limit=RETAIN):
        now = monotonic()
        with self._lock:
            for key, row in tuple(self._entries.items()):
                if row.until <= now or (row.owner is not None and row.owner() is None):
                    del self._entries[key]
            while len(self._entries) > 4 or sum(row.size for row in self._entries.values()) > limit:
                self._entries.popitem(last=False)
            due = min((row.until for row in self._entries.values()), default=None)
        if due is None:
            self._expiry.stop()
        else:
            self._expiry.start(max(1, min(2_000_000_000, ceil((due - now) * 1000))))

    def discard(self, recording=None, *, source=None):
        with self._lock:
            for key in tuple(self._entries):
                if (recording is None or key[0] == recording) and (source is None or key[0].provider_id == source):
                    del self._entries[key]
        self._trim()

    def activate(self, cache):
        # Count the incoming device's full possible footprint. A newly verified
        # device will then share its pages, including the active one, in the LRU.
        if cache is None:
            self.discard()
            return
        identity = getattr(cache.source, "replay_identity", lambda: None)()
        if identity:
            with self._lock:
                self._entries.pop(identity[0], None)
        self._trim(RETAIN - min(cache.budget, cache.size))

    def remember(self, cache, lease):
        # Qt closes the prior device *before* emitting PlaybackTrackLoaded.
        # Take a shallow copy at verification, never at device teardown.
        if (not isinstance(cache, RangeCache) or cache.replay_saved or cache.size > RETAIN
                or not cache.verified or getattr(cache, "info", None) is None):
            return
        cache.replay_saved = True
        identity = getattr(cache.source, "replay_identity", lambda: None)()
        if not identity or identity[0][0] != lease.source:
            return
        key, owner, until = identity
        until = min(until, lease.expires_ms / 1000)
        with cache.condition:
            if (cache.cancel.is_set() or cache.failure or not cache.verified or until <= monotonic()
                    or cache.verified_at is None or cache.index != cache.count
                    or cache.used != cache.size or len(cache.pages) != cache.count):
                return
            row = _Pages(owner, until, cache.size, cache.pages.copy(), cache.info, cache.source.container)
        with self._lock:
            self._entries[key] = row
            self._entries.move_to_end(key)
        self._trim()

    def restore(self, cache):
        """Worker only. The caller already validated the new file and live rights."""
        if cache.size > RETAIN or cache.started or cache.pages or cache.cancel.is_set():
            return False
        identity = getattr(cache.source, "replay_identity", lambda: None)()
        if not identity:
            return False
        key, owner, until = identity
        with self._lock:
            row = self._entries.get(key)
            if (not row or row.size != cache.size or monotonic() >= min(row.until, until)
                    or (row.owner is None) != (owner is None)
                    or (owner is not None and (owner() is None or owner() is not row.owner()))):
                return False
        cache._adopt_verified(row.pages.copy(), row.info, row.container)
        return True
