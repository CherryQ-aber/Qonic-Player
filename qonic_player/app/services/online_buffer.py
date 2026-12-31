"""Bounded session input. One producer, one seekable Qt consumer, no network in Qt."""
from collections import OrderedDict
import hashlib
from threading import BoundedSemaphore, Condition, Event, Lock, Thread, get_ident
from time import monotonic

from PySide6.QtCore import QIODevice

from .online_limits import MAX_ANALYSIS_BYTES, PAGE
from ...domain.media.managed import EncodedPages
from ...domain.media.provider import ResolutionError as Error
from ...domain.media.request_budget import RequestBudget, current_budget

RETAIN = MAX_ANALYSIS_BYTES
WINDOW = 8 * 1024**2
# A retired worker may still be unwinding a single bounded HTTP operation.
_FETCHERS = BoundedSemaphore(2)
_FIRST_RANGE = 12.
_LATER_RANGE = 15.
_PAGE_WAIT = 18.
_BACKOFF = .35


class RangeCache:
    def __init__(self, source):
        self.source = source
        self.size = source.size
        self.budget = RETAIN if self.size <= RETAIN else WINDOW
        self.pages = OrderedDict()
        self.count = (self.size + PAGE - 1) // PAGE
        self.condition = Condition()
        self.cancel = Event()
        self.network_budget = current_budget.get() or RequestBudget(int((monotonic() + 30) * 1000))
        self._producer = Lock()
        self._optional_budget = None
        self.failure = None
        self.verified = False
        self.verified_at = None
        self.replay_saved = False
        self.waiting = self.hint = None
        self.wait_for_pcm = False
        self.cursor = 0
        self.finishing = False
        self.index = self.fetched = self.used = self.peak = 0
        self.requests = self.retries = self.hits = self.misses = 0
        self._hash = hashlib.md5(usedforsecurity=False)
        self._tags = {}
        self.analysis = self.reference = self.match = None
        self.started = self.analysis_unavailable = self.withdrawn = False
        self.analysis_cancel = Event()
        self.analysis_started = False
        self.probe_deferred = False

    def metrics(self):
        with self.condition:
            return dict(bytes=self.fetched, peak=self.peak, held=self.used, ranges=self.requests,
                        hits=self.hits, misses=self.misses, retries=self.retries,
                        final=self.verified, error=self.failure)

    def reuse(self, previous):
        """Share only immutable, fully checked pages after a new grant for this file."""
        matches = getattr(self.source, "matches_cached", None)
        if previous is None or not matches or self.size > RETAIN:
            return False
        with previous.condition:
            if (not previous.verified or previous.cancel.is_set() or previous.failure
                    or previous.used != self.size or not matches(previous.source)):
                return False
            snapshot = previous.pages.copy(), previous.info, previous.source.container
        self._adopt_verified(*snapshot)
        return True

    def _adopt_verified(self, pages, info, container):
        """Adopt a private page map, never the original transport or live state."""
        self.pages = pages
        self.info = info
        self.source.container = container
        self.used = self.peak = self.size
        self.index = self.count
        self.hits = 1
        if getattr(self.source, "verify_before_play", False):
            # A new grant can still require preflight. Feed the normal complete
            # digest and confirmation path, without a second media transfer.
            for page in range(self.count):
                self._hash.update(self.pages[page])
            return
        self.verified_at = monotonic()
        self.verified = True

    def abort(self, error=None):
        with self.condition:
            if not self.cancel.is_set():
                self.failure = error
                self.cancel.set()
            self.analysis_cancel.set()
            self.pages.clear()
            self.verified = False
            self.used = 0
            self.analysis = self.reference = self.match = None
            self.condition.notify_all()

    def withdraw_analysis(self):
        with self.condition:
            self.withdrawn = True
            self.analysis_cancel.set()
            self.analysis = self.reference = self.match = None

    def resume_analysis(self):
        with self.condition:
            if self.cancel.is_set():
                return
            self.analysis_cancel = Event()
            self.withdrawn = self.analysis_started = self.analysis_unavailable = False

    def replace_reference(self, reference):
        """Invalidate only the old alignment job, retaining the verified media."""
        with self.condition:
            if self.cancel.is_set() or self.withdrawn:
                return
            self.analysis_cancel.set()
            self.analysis_cancel = Event()
            self.reference = reference
            self.match = self.analysis = None
            self.analysis_started = self.analysis_unavailable = False

    def _retry(self, operation, cancel, stage, *, optional=False):
        # A speculative alignment probe shares one small allowance across all
        # its pages. Regular preflight stays under the original play deadline.
        if optional:
            if self._optional_budget is None:
                self._optional_budget = self.network_budget.child(.8, cancel, detached=self.started)
            budget = self._optional_budget
        else:
            limit = _FIRST_RANGE if stage == "first_range" else _LATER_RANGE
            budget = self.network_budget.child(limit, cancel, detached=cancel is self.cancel)
        with budget.activate(), budget.stage(stage):
            for attempt in range(2):
                if self.cancel.is_set() or cancel.is_set():
                    return Error.CANCELLED
                if budget.expired:
                    if not optional:
                        budget.timeout(stage)
                    return Error.TIMEOUT
                started = monotonic()
                try:
                    result = operation()
                except TimeoutError:
                    result = Error.TIMEOUT
                except OSError:
                    result = Error.NETWORK
                if self.cancel.is_set() or cancel.is_set():
                    return Error.CANCELLED
                if isinstance(result, Error) and result not in (Error.NETWORK, Error.TIMEOUT):
                    return result
                if result == Error.TIMEOUT or budget.expired:
                    budget.timeout(stage, since=started)
                if budget.expired:
                    return Error.TIMEOUT
                if result not in (Error.NETWORK, Error.TIMEOUT) or optional or attempt:
                    return result
                if not budget.retry(_BACKOFF):
                    return Error.CANCELLED if cancel.is_set() else result
                self.retries += 1

    def _fetch(self, page, cancel, *, batch=False, optional=False):
        # A stale seek hint or late prefix reader can arrive during a transfer.
        # Serialize producers only, never the Qt reader or cancellation.
        with self._producer:
            if optional and self.started and (self.wait_for_pcm or self.waiting is not None
                                              or self.hint is not None or self.finishing
                                              or getattr(self.source, "renewal_due", False)):
                return
            if page not in self.pages and not self.cancel.is_set():
                self._transfer(page, cancel, batch=batch, optional=optional)

    def _transfer(self, page, cancel, *, batch, optional):
        # Speculative prefetch never reads through a sparse, already verified page.
        last = page
        if batch:
            while last + 1 < min(self.count, page + 4) and last + 1 not in self.pages:
                last += 1
        start, end = page * PAGE, min(self.size, (last + 1)*PAGE)
        first = True

        def transfer():
            nonlocal first, last, end
            if not first and last > page:
                # On weak links recover the leading page first. Return to
                # ordinary scheduling before asking for the rest of the batch.
                last, end = page, start + PAGE
            first = False
            self.requests += 1
            return self.source.read(start, end-1, cancel)

        stage = "first_range" if not page and not self.started else "later_range"
        block = self._retry(transfer, cancel, stage, optional=optional)
        if optional and block == Error.CANCELLED and cancel.is_set():
            return
        # Alignment can wait for the network. A required grant renewal cannot.
        if (optional and not getattr(self.source, "renewal_due", False)
                and (block in (Error.NETWORK, Error.TIMEOUT) or
                     (block == Error.SERVICE_UNAVAILABLE and not getattr(self.source, "cooling_down", False)))):
            self.probe_deferred = True
            return
        if isinstance(block, Error):
            self.abort(block)
            return
        if not isinstance(block, bytes) or len(block) != end - start:
            self.abort(Error.INVALID_MEDIA)
            return
        for number in range(page, last+1):
            offset = (number - page)*PAGE
            data = block[offset:offset+PAGE]
            tag = hashlib.sha256(data).digest()
            if self._tags.setdefault(number, tag) != tag:
                self.abort(Error.INTEGRITY)
                return
            with self.condition:
                if self.cancel.is_set() or cancel.is_set():
                    return
                while self.used + len(data) > self.budget:
                    victim = next(i for i in self.pages if i != self.waiting)
                    self.used -= len(self.pages.pop(victim))
                self.pages[number] = data
                self.fetched += len(data)
                self.used += len(data)
                self.peak = max(self.peak, self.used)
                self.condition.notify_all()
        # Feed the whole-object digest in file order, including after a seek.
        while self.index < self.count:
            with self.condition:
                part = self.pages.get(self.index)
            if part is None:
                break
            self._hash.update(part)
            self.index += 1

    def prime(self, page, cancel, *, optional=False):
        """Resolver prefix or a bounded post-PCM landmark read."""
        if page not in self.pages and not self.cancel.is_set() and (not self.started or optional):
            if optional and self.probe_deferred:
                return None
            self._fetch(page, cancel, optional=optional)
        return self.pages.get(page)

    def verify_before_playback(self, cancel):
        """Complete a bounded candidate in this cache on the resolver thread."""
        if self.size > self.budget:
            self.abort(Error.SIZE)
            return False
        with self.network_budget.stage("verify"):
            while self.index < self.count and not self.cancel.is_set() and not cancel.is_set():
                self._fetch(self.index, cancel, batch=True)
            return self._verify(cancel)

    def _verify(self, cancel):
        if self.cancel.is_set() or cancel.is_set():
            self.abort(Error.CANCELLED)
            return False
        if self.index != self.count or self._hash.hexdigest() != self.source.digest:
            self.abort(Error.INTEGRITY)
            return False
        confirm = getattr(self.source, "confirm_complete", self.source.recheck)
        check = self._retry(lambda: confirm(cancel), cancel, "verify")
        if check is not True:
            self.abort(check if isinstance(check, Error) else Error.DENIED)
            return False
        with self.condition:
            if self.cancel.is_set() or cancel.is_set():
                self.abort(Error.CANCELLED)
                return False
            self.verified_at = monotonic()
            self.verified = True
        return True

    def page_for_ms(self, position):
        duration = self.source.spec.duration
        return min(self.count - 1, max(0, self.size * position // duration // PAGE))

    def prioritize(self, position):
        with self.condition:
            self.hint = self.page_for_ms(position)
            self.condition.notify_all()

    def resume_prefetch(self):
        with self.condition:
            self.wait_for_pcm = False
            self.condition.notify_all()

    def finish(self):
        # Seeking near EOF can finish decoding before all skipped pages were verified.
        with self.condition:
            self.finishing = True
            self.condition.notify_all()

    def start(self, finalize):
        self.started = True
        if self.verified and self.size <= self.budget and finalize is None:
            return
        Thread(target=self._run, args=(finalize,), daemon=True, name="qonic-cache").start()

    def _run(self, finalize):
        with self.network_budget.stage("cache_wait"):
            until = monotonic() + _PAGE_WAIT
            while not _FETCHERS.acquire(timeout=.05):
                if self.cancel.is_set():
                    return
                if monotonic() >= until:
                    self.network_budget.timeout("cache_wait")
                    self.abort(Error.TIMEOUT)
                    return
        try:
            while not self.cancel.is_set():
                if self.index == self.count and (not self.verified or self.size <= RETAIN):
                    if not self.verified and not self._verify(self.cancel):
                        return
                    if self.size <= RETAIN and finalize is not None and not self.withdrawn:
                        try:
                            finalize(self)
                        except Exception:
                            # An unavailable optional analysis must never revoke valid playback.
                            self.analysis_unavailable = True
                    if self.size <= RETAIN:
                        return
                with self.condition:
                    demand = self.waiting
                    # A backward seek can land far behind the file digest cursor.
                    # Refill only the immediate neighborhood of the actual reader.
                    ahead = None
                    if self.size > RETAIN and not self.finishing and self.index > self.cursor + 1:
                        ahead = next((i for i in range(self.cursor, min(self.cursor + 4, self.index))
                                      if i not in self.pages), None)
                    if demand is not None and demand not in self.pages:
                        page = demand
                    elif self.hint is not None and self.hint not in self.pages:
                        page, self.hint = self.hint, None
                    elif self.wait_for_pcm and not self.finishing:
                        # FFmpeg may seek to the tail while opening. Don't make
                        # that read queue behind a speculative megabyte.
                        self.condition.wait(.5)
                        continue
                    elif ahead is not None:
                        page = ahead
                    elif (self.index < self.count and
                          (self.size <= RETAIN or self.finishing or
                           self.index < self.cursor + self.budget // (2 * PAGE))):
                        # Don't race to EOF and evict unplayed data from a rolling window.
                        page = self.index
                        self.hint = None
                    else:
                        self.hint = None
                        self.condition.wait(.5)
                        continue
                    batch = demand is None and not self.wait_for_pcm and page in (self.index, ahead)
                self._fetch(page, self.cancel, batch=batch)
        except Exception:
            self.abort(Error.INVALID_MEDIA)
        finally:
            _FETCHERS.release()

    def verified_pages(self):
        with self.condition:
            if not self.verified or self.cancel.is_set() or self.size > RETAIN:
                return None
            return EncodedPages(tuple(self.pages[i] for i in range(self.count)))

    def sha256(self):
        pages = self.verified_pages()
        return pages.hexdigest(hashlib.sha256()) if pages else None

    def complete_bytes(self):
        # Legacy offline checks only. Playback and analysis share the page objects.
        pages = self.verified_pages()
        return b"".join(pages.parts) if pages else None

    def read(self, start, count, owner):
        page, offset = divmod(start, PAGE)
        with self.condition:
            if self.cursor != page:
                self.cursor = page
                self.condition.notify_all()
            if page in self.pages:
                self.hits += 1
            elif owner:
                # Never block the GUI or represent GUI starvation as successful EOF.
                self.abort(Error.INVALID_MEDIA)
                return b""
            else:
                self.misses += 1
                self.waiting = page
                self.condition.notify_all()
                until = monotonic() + _PAGE_WAIT
                while page not in self.pages and not self.cancel.is_set():
                    if monotonic() >= until:
                        self.network_budget.timeout(self.network_budget.stage_name or "cache_wait")
                        self.abort(Error.TIMEOUT)
                        break
                    self.condition.wait(.1)
                self.waiting = None
            if self.cancel.is_set():
                return b""
            self.pages.move_to_end(page)
            return self.pages[page][offset:offset+count]


class CachedDevice(QIODevice):
    """Qt's FFmpeg reader can wait for a real page. Retirement wakes it immediately."""
    def __init__(self, cache):
        super().__init__()
        self.cache = cache
        self.owner = get_ident()
        self.cursor = 0
        if not self.open(QIODevice.ReadOnly):
            raise RuntimeError("Cannot open cached input")

    def size(self):
        return self.cache.size

    def atEnd(self):
        return self.cache.cancel.is_set() or super().atEnd()

    def seek(self, pos):
        if not 0 <= pos <= self.size() or self.cache.cancel.is_set() or not super().seek(pos):
            return False
        self.cursor = pos
        return True

    def readData(self, maxlen):
        if maxlen <= 0 or self.cursor >= self.size() or self.cache.cancel.is_set():
            return b""
        data = self.cache.read(self.cursor, min(maxlen, 65536), get_ident() == self.owner)
        self.cursor += len(data)
        return data

    def fail(self):
        self.cache.abort(Error.INVALID_MEDIA)

    def abort(self):
        self.cache.abort()

    def close(self):
        self.abort()
        super().close()
