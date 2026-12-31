"""Qt owner-side handoff. Network workers see records and cancellation only."""
from concurrent.futures import Future
from contextlib import nullcontext
from dataclasses import dataclass, replace
from io import BytesIO
from threading import Event, Lock, Thread
from time import monotonic
from uuid import uuid4

from mutagen import MutagenError
from mutagen.aac import AAC
from mutagen.flac import FLAC
from mutagen.mp3 import MP3, MPEGInfo, HeaderNotFoundError
from mutagen.mp4 import AtomError, Atoms, MP4Info
from PySide6.QtCore import QObject, QTimer, Signal

from .async_provider_resolution import AsyncResolution, _now_ms
from .provider_resolution import ResolutionGate
from .online_rhythm import prepare
from .online_buffer import PAGE, RETAIN, WINDOW, RangeCache, CachedDevice
from .online_replay import VerifiedReplays
from .online_spec import PLAYBACK_ERRORS, RECHECK_ERRORS, delivery_details, delivery_message, stream_problem
from .online_alignment import landmarks, offset
from ...domain.media.managed import ManagedTrack, VerifiedAudio, stream_error
from ...providers.recording_resources import AnalysisMedia
from ...domain.media.provider import Capability, ResolutionError, ResolveReply, StreamLease
from ...domain.media.request_budget import RequestBudget, current_budget
from ...domain.media.track import Track
from ...domain.playback.state import PlaybackState
from ...errors.errors import PlaybackError, UnsupportedMediaError
from ...playback.events import PlaybackStateChanged, PlaybackTrackLoaded

CAPS = frozenset({Capability.STREAM, Capability.LIVE_PCM})

# Only faults confined to this encoding can advance the tier. A changed
# recording, refusal, trial, bad digest, cancellation or network error cannot.
_TIER_FAILURES = frozenset({
    ResolutionError.DELIVERY_FILE_UNCONFIRMED, ResolutionError.MP3_HEADER, ResolutionError.FLAC_HEADER,
    ResolutionError.FLAC_METADATA_SIZE, ResolutionError.HEADER_RATE, ResolutionError.CHANNELS,
    ResolutionError.BIT_DEPTH, ResolutionError.BITRATE_MISSING, ResolutionError.FORMAT,
    ResolutionError.ENCODING, ResolutionError.MP3_TYPE, ResolutionError.MEDIA_TYPE,
    ResolutionError.DELIVERY_SIZE_MISSING,
})


# One candidate preparation across all sources, plus the currently playing Qt device.
# Cancellation does not release the slot while a network worker still owns data.
_ACQUISITION = Lock()
_ANALYSIS_INPUT = Lock()
_MAX_AUDIO = 32 * 1024 * 1024
_PLAY_BUDGET_MS = 30_000
_PHASE_LABELS = {
    "queue": "等待播放任务", "identity": "核对账号", "catalog": "核对录音与权限",
    "delivery": "获取音源", "connect": "连接来源", "headers": "等待来源响应",
    "read": "读取数据", "first_range": "读取首段音频", "later_range": "缓冲音频",
    "parse": "解析音频", "verify": "核验完整音频", "renew": "更新音源地址",
    "retry_wait": "网络不稳定，稍后重试", "cache_wait": "等待音频分段",
    "qt": "等待首次音频解码",
}


@dataclass(frozen=True, eq=False)
class _Reference:
    key: tuple
    signature: object
    disabled: Event

    def matches(self, other):
        # Signatures contain arrays. Never use elementwise equality here.
        return (other is not None and not self.disabled.is_set()
                and self.disabled is other.disabled and self.key == other.key
                and self.signature is other.signature)


class _Header(BytesIO):
    # CBR without a Xing header needs the advertised length for Mutagen's estimate.
    def __init__(self, data, size, cache=None, cancel=None, *, mpeg=False):
        super().__init__(data)
        self.size = size
        self.cache = cache
        self.cancel = cancel
        self.mpeg = mpeg

    def read(self, size=-1):
        if self.cache is None:
            return super().read(size)
        position = self.tell()
        end = self.size if size < 0 else position + size
        if self.mpeg:
            end = min(end, self.size)
        if end > self.size:
            raise ValueError("Truncated audio metadata")
        if end <= position:
            return b""
        # Jump directly to an ID3 boundary or a tail moov atom. Bound the
        # pages actually touched, not the absolute position of a valid tag.
        parts = []
        if end - position > WINDOW:
            self._oversized()
        while position < end:
            page, offset = divmod(position, PAGE)
            if page not in self.cache.pages and len(self.cache.pages) >= WINDOW // PAGE:
                self._oversized()
            block = self.cache.prime(page, self.cancel)
            if not block or len(block) <= offset:
                raise ValueError("Incomplete audio metadata")
            piece = block[offset:offset + end - position]
            parts.append(piece)
            position += len(piece)
        super().seek(end)
        return b"".join(parts)

    def _oversized(self):
        self.cache.abort(ResolutionError.FORMAT if self.mpeg else ResolutionError.FLAC_METADATA_SIZE)
        raise ValueError("Oversized audio metadata")

    def seek(self, n, whence=0):
        return super().seek(self.size + n) if whence == 2 else super().seek(n, whence)


def _prepare_input(cache, provider, item, lease, cancel):
    try:
        _finalize(cache, provider, item, lease, cancel)
    except Exception:
        with cache.condition:
            if not cancel.is_set():
                cache.analysis_unavailable = True
    finally:
        _ANALYSIS_INPUT.release()


def _finalize(cache, provider, item, lease, cancel):
    if not provider.can_analyze(item) or cancel.is_set() or cache.match is not None:
        return
    reference = cache.reference
    if reference is not None:
        if reference.key[1] == cache.sha256():
            delay = 0.0
        else:
            signature = landmarks(cache, cache.info, cancel) if reference.signature else None
            delay = offset(reference.signature, signature)
        with cache.condition:
            if cancel.is_set() or cache.withdrawn:
                return
            if delay is not None:
                cache.match = (reference.key, delay)
            else:
                cache.analysis_unavailable = True
        return
    data = cache.verified_pages()
    if data is None or cancel.is_set():
        return
    media = provider.analysis_media(item, data)
    if (isinstance(media, AnalysisMedia) and media.grant.recording == lease.source
            and Capability.FULL_ANALYSIS in media.grant.allowed):
        source = prepare(lease, media, item.seconds, cache.metadata)
        signature = landmarks(cache, cache.info, cancel)
        with cache.condition:
            if not cancel.is_set() and not cache.withdrawn and provider.can_analyze(item):
                cache.analysis = replace(source, signature=signature)


class _Resolver:
    @property
    def capabilities(self):
        return CAPS.intersection(self.provider.playback_capabilities)

    def __init__(self, source, provider, replays=None):
        self.provider_id = source
        self.provider = provider
        self.replays = replays
        self.enabled = False
        self.account = None
        self.items = {}
        self.ready = {}
        self.choice = None

    def delivery(self, item):
        binding = getattr(self.provider, "binding", None)
        if binding and binding.retired.is_set():
            return None
        scope = item.recording.scope
        if not scope:
            return self.provider if getattr(self.provider, "available", True) else None
        account = self.account
        if not account or scope[:32] != account[0]:
            return None
        live = getattr(account[1], "session_live", None)
        return account[1] if live is None or live(item) else None

    def resolve(self, request, cancelled):
        choice = self.choice
        if cancelled.is_set() or (choice and choice[0] != request.intent_generation):
            return ResolveReply(request, ResolutionError.CANCELLED)
        item = (choice[1] if choice and choice[0] == request.intent_generation
                else self.items.get(request.target.queue_id))
        if not item or item.recording != request.target:
            return ResolveReply(request, ResolutionError.DENIED)
        report = getattr(item, "report", None)
        adaptive = choice and choice[0] == request.intent_generation and choice[2]
        while True:
            if cancelled.is_set():
                return ResolveReply(request, ResolutionError.CANCELLED)
            if _now_ms() >= request.deadline_ms:
                return ResolveReply(request, ResolutionError.TIMEOUT)
            previous = report.last if report else None
            reply = self._resolve_one(request, cancelled, choice, item)
            if not report or report.last is previous or not isinstance(reply.result, ResolutionError):
                return reply
            report.last.reason = reply.result
            lower = report.lower()
            # A size mismatch on an initial receipt can exclude that tier, never
            # override a changed object during reconfirmation or a pinned renewal.
            receipt = report.last.receipt
            tier_size = (reply.result == ResolutionError.DELIVERY_SIZE and receipt.get("size")
                         and not receipt.get("rechecked") and not item.active_digest)
            if not (adaptive and lower and (reply.result in _TIER_FAILURES or tier_size or report.last.retry_lower)
                    and not cancelled.is_set()):
                return reply
            # Reuse the evaluated candidate list, but check the live scope and
            # require a new receipt for each lower file.
            item = replace(item, requested=lower)

    def _resolve_one(self, request, cancelled, choice, item):
        budget = current_budget.get()
        acquired = transferred = False
        stream = None
        try:
            if cancelled.is_set():
                return ResolveReply(request, ResolutionError.CANCELLED)
            provider = self.delivery(item)
            if not provider:
                report = getattr(item, "report", None)
                if report is not None and hasattr(report, "catalog_checks"):
                    report.catalog_checks.append((item.requested, "source_generation", "match", "mismatch"))
                return ResolveReply(request, ResolutionError.AUTH_REQUIRED)
            spec = None
            attempt = None
            ranges = None
            if (choice and choice[0] == request.intent_generation and hasattr(provider, "open_ranges")
                    and (not hasattr(provider, "uses_ranges") or provider.uses_ranges(item))):
                adaptive, position, previous = choice[2:]
                prepare_ranges = getattr(provider, "prepare_playback_ranges", provider.open_ranges)
                ranges = prepare_ranges(item, cancelled, adaptive)
                if isinstance(ranges, ResolutionError):
                    return ResolveReply(request, ranges)
                if issue := stream_error(ranges, request.target):
                    return ResolveReply(request, issue)
                item, spec = ranges.item, ranges.spec
            prepared = None
            if hasattr(provider, "prepare_music"):
                # Third-party callbacks must never monopolize the shared Qt handoff slot.
                prepared = provider.prepare_music(item, cancelled)
                if isinstance(prepared, ResolutionError):
                    return ResolveReply(request, prepared)
            # Metadata needs no media reservation. A superseding click can check
            # its own grant while the cancelled reader releases its last page.
            with budget.stage("queue") if budget else nullcontext():
                while not cancelled.is_set() and _now_ms() < request.deadline_ms:
                    if _ACQUISITION.acquire(timeout=.025):
                        acquired = True
                        break
            if cancelled.is_set():
                return ResolveReply(request, ResolutionError.CANCELLED)
            if not acquired or _now_ms() >= request.deadline_ms:
                if budget:
                    budget.timeout("queue")
                return ResolveReply(request, ResolutionError.TIMEOUT)
            if ranges is not None:
                stream = RangeCache(ranges)
                attempt = getattr(ranges, "attempt", None)
                if not stream.reuse(previous) and self.replays is not None:
                    self.replays.restore(stream)
                reply = stream.prime(0, cancelled)
                if not reply:
                    return ResolveReply(request, stream.failure or ResolutionError.CANCELLED)
            elif prepared:
                item, reply = prepared
            else:
                reply = provider.media(item, cancelled)
            if isinstance(reply, VerifiedAudio):
                item, spec, reply = reply.item, reply.spec, reply.data
                if item.recording != request.target or spec.level != item.requested:
                    return ResolveReply(request, ResolutionError.VERSION_MISMATCH)
            needs_confirmation = not stream and isinstance(reply, bytes) and callable(getattr(provider, "analysis_media", None))
            if needs_confirmation:
                reply = provider.analysis_media(item, reply)
            data = reply.data if isinstance(reply, AnalysisMedia) else reply
            if not isinstance(data, bytes):
                return ResolveReply(request, data)
            if not 0 < len(data) <= _MAX_AUDIO:
                return ResolveReply(request, ResolutionError.INVALID_MEDIA)
            total = stream.size if stream else len(data)
            if attempt:
                attempt.stage = "parse"
            try:
                codec = spec.codec.upper() if spec else "MP3"
                container = getattr(stream.source, "container", "") if stream else ""
                if prepared:
                    from mutagen.wave import WAVE
                    info = WAVE(BytesIO(data)).info
                    codec, container = "PCM", "wav"
                elif stream and stream.verified:
                    info = stream.info
                    codec = "AAC" if container in ("m4a", "aac") else container.upper()
                    if codec.lower() != spec.codec:
                        item = replace(item, parsed_codec=codec.lower())
                elif container in ("m4a", "aac"):
                    codec = "AAC"
                    with budget.stage("parse") if budget else nullcontext():
                        header = _Header(data, total, stream, cancelled, mpeg=True)
                        if container == "m4a":
                            info = MP4Info()
                            info.load(Atoms(header), header)
                            if not (info.codec or "").startswith("mp4a.40."):
                                return ResolveReply(request, ResolutionError.FORMAT)
                        else:
                            info = AAC(header).info
                    item = replace(item, parsed_codec="aac")
                elif container == "flac" or codec == "FLAC":
                    codec = "FLAC"
                    with budget.stage("parse") if budget else nullcontext():
                        info = FLAC(_Header(data, total, stream, cancelled)).info
                    if spec and spec.codec != "flac":
                        item = replace(item, parsed_codec="flac")
                elif stream and data.startswith(b"ID3") and len(data) < total:
                    # Embedded artwork can cover the entire initial page. Skip
                    # tags and fetch just the frame prefix via the existing cache.
                    with budget.stage("parse") if budget else nullcontext():
                        info = MPEGInfo(_Header(data, total, stream, cancelled, mpeg=True))
                else:
                    with budget.stage("parse") if budget else nullcontext():
                        info = MP3(_Header(data, total)).info
            except (MutagenError, AtomError, HeaderNotFoundError, ValueError, OSError, TypeError, IndexError,
                    ArithmeticError, RecursionError):
                if stream and stream.failure:
                    return ResolveReply(request, stream.failure)
                if codec == "FLAC":
                    return ResolveReply(request, ResolutionError.FLAC_HEADER)
                if codec == "AAC":
                    return ResolveReply(request, ResolutionError.FORMAT)
                return ResolveReply(request, ResolutionError.MP3_HEADER if spec else ResolutionError.INVALID_MEDIA)
            depth = info.bits_per_sample if codec in ("FLAC", "PCM") else 0
            bitrate = getattr(info, "bitrate", 0) or 0
            if spec:
                if attempt:
                    attempt.header = codec if not container else container.upper()
                    attempt.parsed = dict(container=container or codec.lower(), codec=codec.lower(),
                                          sr=info.sample_rate, br=bitrate or None,
                                          channels=info.channels, bitDepth=depth or None,
                                          time=round(info.length * 1000) if info.length else None)
                    for name, expected in (("sr", spec.rate), ("br", spec.bitrate), ("time", spec.duration),
                                           ("channels", None), ("bitDepth", None)):
                        actual, declared = attempt.parsed[name], attempt.receipt.get(name)
                        for label, value in (("header_", expected), ("delivery_" if expected is not None else "header_",
                                                                     declared if declared != expected else None)):
                            if value is not None and value != actual:
                                attempt.note(label + name, str(value), str(actual or ""))
                    for name, actual in (("container", attempt.parsed["container"]), ("codec", codec.lower())):
                        declared = (attempt.receipt.get(name) or "").lower()
                        if declared and declared != actual:
                            attempt.note("delivery_" + name, declared, actual)
                problem = stream_problem(info, spec, total, parsed_stream=bool(stream), actual_codec=codec)
                if problem:
                    return ResolveReply(request, problem)
            metadata = dict(format_name=(container.upper() if container else codec), codec=codec, bitrate_bps=bitrate,
                            bit_depth=depth, sample_rate_hz=info.sample_rate,
                            channels=info.channels, file_size_bytes=total)
            if stream:
                stream.info = info
                stream.metadata = metadata
                if attempt:
                    attempt.stage = "read"
                # A tiny file can already be complete after parsing its header.
                # Reject known damage now without fetching any extra pages.
                if ((getattr(ranges, "verify_before_play", False) or stream.index == stream.count)
                        and not stream.verified
                        and not stream.verify_before_playback(cancelled)):
                    return ResolveReply(request, stream.failure or ResolutionError.CANCELLED)
                if position:
                    stream.prime(stream.page_for_ms(position), cancelled)
                if stream.failure or cancelled.is_set():
                    return ResolveReply(request, stream.failure or ResolutionError.CANCELLED)
                data = stream
            token = "memory:" + uuid4().hex
            lease = StreamLease(request.target, _now_ms() + (item.seconds + 600)*1000, token)
            source = None
            # Ordinary bytes remain playback only. The adapter must also be able
            # to withdraw analysis independently during subsequent access checks.
            if (isinstance(reply, AnalysisMedia) and reply.grant.recording == request.target
                    and Capability.FULL_ANALYSIS in reply.grant.allowed
                    and callable(getattr(provider, "review_access", None))):
                source = prepare(lease, reply, item.seconds, metadata)
            self.ready[cancelled] = (token, data, metadata, source, needs_confirmation, item)
            transferred = True
            if cancelled.is_set():
                if self.ready.pop(cancelled, None) is not None:
                    transferred = False
                return ResolveReply(request, ResolutionError.CANCELLED)
            return ResolveReply(request, lease)
        finally:
            if not transferred:
                if stream:
                    stream.abort()
                if acquired:
                    _ACQUISITION.release()


_REVIEW_INTERVAL = 15
# A successful live range grant permits one early review and one delayed
# recovery within this local window. No failure extends the window.
_VERIFIED_REVIEW_AFTER = 40
_VERIFIED_REVIEW_LIMIT = 60
_REVIEW_BUDGET_MS = 12_000
_REVIEW_EXTENSION_MS = 600_000


def _probe(provider, item, budget, future):
    # The account and anonymous transports share one retry budget here.
    # A service refusal may imply cooldown. Only retry transport failures.
    status, allowed = ResolutionError.UNAVAILABLE, False
    try:
        with budget.activate(), budget.stage("review"):
            review = getattr(provider, "review_access", None)
            for attempt in range(2):
                if budget.is_set() or budget.expired:
                    status = ResolutionError.CANCELLED if budget.is_set() else ResolutionError.TIMEOUT
                    break
                try:
                    check = review if callable(review) else provider.check_access
                    reply = check(item, budget.cancelled)
                except TimeoutError:
                    reply = ResolutionError.TIMEOUT
                except OSError:
                    reply = ResolutionError.NETWORK
                status, allowed = reply if isinstance(reply, tuple) and len(reply) == 2 else (reply, False)
                if (attempt or not callable(review)
                        or not (status is ResolutionError.NETWORK or status is ResolutionError.TIMEOUT)
                        or not budget.retry(.25)):
                    break
    except Exception:
        status, allowed = ResolutionError.UNAVAILABLE, False
    if status is not True and not isinstance(status, ResolutionError):
        status = ResolutionError.UNAVAILABLE
    future.set_result((status, allowed is True))


class OnlinePlayback(QObject):
    changed = Signal()
    # Owner-side lifecycle. A candidate can be cancelled or fail before any
    # backend generation exists. Reports contain no resource addresses.
    resolutionStarted = Signal(object, str, bool)  # track, requested level, manual
    resolutionProgress = Signal(str, object, object)  # phase, delivery report, reason
    qualityResult = Signal(str, str, str)
    sourceDisabled = Signal(str)
    sourcesChanged = Signal()
    sourceNotice = Signal(str)
    sessionEnded = Signal(object)
    accountResourcesReleased = Signal(str)
    analysisReady = Signal(object)
    timelineMatched = Signal(object, object, float)
    analysisRevoked = Signal(object)
    analysisCleared = Signal()

    def __init__(self, controller, backend, providers):
        super().__init__()
        self.controller = controller
        self.backend = backend
        self.default_quality = "standard"
        self.analysis_enabled = True
        self._analysis_disabled = Event()
        self.active_item = self.switch_from = None
        self.last_request = ""
        self.replacing_quality = False
        self.stream = None
        self.retired_generation = None
        self.reference_for = self.use_timeline = None
        self._matched = self._withdrawn = False
        self._buffer_state = None
        self.candidates = ()
        self.intent = 1
        self._scope = self._session_owner = None
        self.pending = self.active = self.probe = None
        self._review_stats = {}
        self._review_until = self._reviewed_at = 0.
        self._review_deferred = False
        self.message = ""
        self.message_target = ""
        self.playlists = None
        self.loading_slot = ""
        self._slot_autoplay = False
        self.row_outcomes = {}
        self._advance = None
        self.diagnostics = self.delivery_note = ""
        self._decoder_candidate = self._resume = None
        self.replays = VerifiedReplays(self)
        self.sources = {}
        for provider in providers:
            self.register(provider)
        self.timer = QTimer(self)
        self.timer.setInterval(80)
        self.timer.timeout.connect(self._poll)
        self._progress_timer = QTimer(self)
        self._progress_timer.setInterval(1000)
        self._progress_timer.timeout.connect(self._show_wait)
        self._candidate_deadline = 0
        self._pcm_due = 0
        self._pcm_notice = ""
        controller.online = self
        controller.add_listener(self._event)

    def register(self, provider):
        source = provider.provider_id
        if source in self.sources:
            raise ValueError("Duplicate provider")
        adapter = _Resolver(source, provider, self.replays)
        gate = ResolutionGate(source, CAPS, lambda ref: ref.queue_id in adapter.items,
                              lambda lease: lease.url.startswith("memory:"))
        host = AsyncResolution(gate, lambda: (self.controller.current_source_generation, self.intent),
                               self, staged=True)
        host.finished.connect(self._finish)
        host.revoked.connect(self._revoke)
        self.sources[source] = adapter, host

    @property
    def reserved_bytes(self):
        # Application payload reservation only. Qt, decoder and allocation overhead are separate.
        active = _MAX_AUDIO if self.active else self.replays.held
        if self.stream is not None:
            active = RETAIN
        candidate = max(RETAIN, 2 * _MAX_AUDIO) if _ACQUISITION.locked() else 0
        return active + candidate

    def enable(self, source):
        adapter, host = self.sources[source]
        host.bind(adapter)
        adapter.enabled = True
        self.sourcesChanged.emit()

    def retire_stream(self, provider):
        """A withdrawn source is a user stop, never a failed row to skip."""
        entry = self.sources.get(provider.provider_id)
        if (entry and entry[0].provider is provider and self.active
                and self.active.source.provider_id == provider.provider_id):
            entry[1].revoke(self.active, ResolutionError.SOURCE_UNAVAILABLE)

    def disable(self, source):
        adapter, host = self.sources[source]
        adapter.enabled = False
        self.replays.discard(source=source)
        if getattr(adapter.provider, "binding", None):
            self.retire_stream(adapter.provider)
        if source == self._session_owner:
            self.end_session(self._scope)
        if withdraw := getattr(adapter.provider, "withdraw", None):
            withdraw(self)
        self.row_outcomes = {key: value for key, value in self.row_outcomes.items()
                             if not key.startswith(f"provider:{source}:")}
        if self.pending and self.pending[0].request.target.provider_id == source:
            self.cancel()
        if callable(getattr(adapter.provider, "clear_use", None)):
            adapter.provider.clear_use()
        adapter.choice = None
        if self.message_target.startswith(f"provider:{source}:"):
            self.message_target = ""
            self.message = self.diagnostics = self.delivery_note = ""
        adapter.items.clear()
        host.bind(None)
        self.sourceDisabled.emit(source)
        self.sourcesChanged.emit()
        # A worker publishing after cancellation releases its own reservation.

    def unregister(self, provider):
        source = provider.provider_id
        entry = self.sources.get(source)
        if entry and entry[0].provider is provider:
            self.disable(source)
            entry[1].close()
            entry[1].deleteLater()
            del self.sources[source]
            self.sourcesChanged.emit()

    @property
    def seekable(self):
        if not self.active:
            return True
        entry = self.sources.get(self.active.source.provider_id)
        return bool(entry and getattr(entry[0].provider, "seekable", True))

    def source_available(self, track):
        if isinstance(track, ManagedTrack):
            source = track.track_id.split(":")[1]
            entry = self.sources.get(source)
            if not entry or not entry[0].enabled or not entry[0].capabilities >= CAPS:
                return False
            binding = getattr(entry[0].provider, "binding", None)
            if binding and binding.retired.is_set():
                return False
            live = self.item_for(track.track_id)
            if live:
                # This is the source's availability, never a cached playback grant.
                # A changed account must reach the worker's authoritative denial.
                return True
            if self.playlists and self.playlists.find(track.track_id)[1] >= 0:
                return True
            return bool(track.recording and not track.recording.scope and
                        callable(getattr(entry[0].provider, "restore", None)))
        if not getattr(track, "source_item", None):
            return True
        entry = self.sources.get(track.source_item.key.provider)
        return bool(entry and entry[0].enabled and entry[0].capabilities >= CAPS
                    and entry[0].delivery(track.source_item))

    def bind_session(self, scope, delivery, *, source=None):
        if source is None and len(self.sources) == 1:
            source = next(iter(self.sources))
        if source not in self.sources or hasattr(self.sources[source][0].provider, "prepare_music"):
            raise ValueError("Account session requires an explicit managed source")
        if self._scope:
            self.end_session(self._scope)
        self._scope, self._session_owner = scope, source
        self.sources[source][0].account = (scope, delivery)

    def end_session(self, scope):
        if not scope or self._scope != scope:
            return
        source = self._session_owner
        self.replays.discard(source=source)
        self._scope = self._session_owner = None
        adapter, host = self.sources[source]
        adapter.account = None
        ids = {key for key, item in adapter.items.items() if item.recording.scope.startswith(scope)}
        if self.playlists:
            ids.update(self.playlists.discard(scope))
        self.row_outcomes = {key: value for key, value in self.row_outcomes.items() if key not in ids}
        if self.pending:
            task, _, _, context = self.pending
            if task.request.target.queue_id in ids or (context and any(t.track_id in ids for t in context)):
                self.cancel()
        if self.active and self.active.source.queue_id in ids:
            host.revoke(self.active, ResolutionError.AUTH_REQUIRED)
        if self.message_target in ids:
            self.message_target = ""
            self.message = self.diagnostics = self.delivery_note = ""
        for key in ids:
            adapter.items.pop(key, None)
        self.accountResourcesReleased.emit(source)
        self.sessionEnded.emit(ids)
        self.controller.discard_session(ids)
        self.changed.emit()

    def analysis_eligible(self, item):
        if not self.analysis_enabled or self._withdrawn or item is None:
            return False
        # Playback can use Qt's wider channel support. The existing whole-track
        # worker still accepts only its supported mono / stereo inputs.
        if self.stream and getattr(self.stream, "metadata", {}).get("channels", 2) not in (1, 2):
            return False
        delivery = self.sources[item.key.provider][0].delivery(item)
        try:
            return bool(callable(getattr(delivery, "can_analyze", None)) and delivery.can_analyze(item))
        except Exception:
            # Optional analysis capability failures do not invalidate playback.
            return False

    def set_analysis_enabled(self, enabled):
        if self.analysis_enabled == enabled:
            return
        self.analysis_enabled = enabled
        if not enabled:
            self._analysis_disabled.set()
            self._matched = False
            if self.stream:
                self.stream.withdraw_analysis()
            self.analysisCleared.emit()
        else:
            self._analysis_disabled = Event()
            if self.stream and not self._withdrawn:
                self.stream.resume_analysis()
        self.changed.emit()

    def _withdraw_analysis(self, lease):
        self._withdrawn = True
        self._matched = False
        if self.stream:
            self.stream.withdraw_analysis()
        self.analysisRevoked.emit(lease)

    def track(self, item):
        if item.recording and item.recording.scope and item.recording.scope[:32] != self._scope:
            raise ValueError("Expired login")
        if not item.checkable or item.key.provider not in self.sources:
            raise ValueError("Unavailable recording")
        key = item.recording.queue_id
        if hasattr(item, "queue_track"):
            return item.queue_track()
        resolver = self.sources[item.key.provider][0]
        resolver.items[key] = item
        if hasattr(resolver.provider, "restore"):
            return ManagedTrack(key, "", item.title, item.artist, item.album,
                                item.seconds*1000, recording=item.recording)
        return Track(key, "", item.title, item.artist, item.album, item.seconds*1000)

    def handles(self, track):
        return (not track.file_path and (isinstance(track, ManagedTrack) or getattr(track, "source_item", None) is not None
                or any(track.track_id.startswith(f"provider:{s}:") for s in self.sources)))

    def cancel(self):
        self._decoder_candidate = self._resume = None
        self._advance = None
        if self.playlists:
            self.playlists.cancel()
        if self.loading_slot:
            self.loading_slot = self.message = ""
            self.intent += 1
            self.resolutionProgress.emit("cancelled", None, ResolutionError.CANCELLED)
            self.changed.emit()
        if self.pending:
            task = self.pending[0]
            choice = self.sources[task.request.target.provider_id][0].choice
            report = getattr(choice[1], "report", None) if choice else None
            self._progress_timer.stop()
            self._network_summary(task, ResolutionError.CANCELLED)
            self.pending = self.switch_from = None
            self.intent += 1
            self.sources[task.request.target.provider_id][1].cancel(task)
            self.resolutionProgress.emit("cancelled", report, ResolutionError.CANCELLED)
            self.message = ""
            self.diagnostics = self.delivery_note = ""
            self.changed.emit()

    @property
    def resolving(self):
        return bool(self.loading_slot or self.pending)

    @property
    def pending_autoplay(self) -> bool:
        """A queue handoff can outlive the previous transport's stopped event."""
        if self.loading_slot:
            return self._slot_autoplay
        if not self.pending:
            return False
        # A quality change follows a pause or resume made during resolution.
        if self.switch_from is not None:
            return self.controller.desired_playing
        return bool(self.pending[2])

    @property
    def awaiting_pcm(self):
        return bool(self._pcm_due)

    @property
    def message_title(self):
        # Retrieve the display title only while this source and session still own it.
        if not self.message or self.resolving or not self.message_target:
            return ""
        for adapter, _ in self.sources.values():
            item = adapter.items.get(self.message_target)
            if item:
                return item.title
        return ""

    def change_quality(self, level):
        item = self.active_item
        if self.loading_slot:
            return False
        if not self.active or not item or not getattr(item, "variants", ()):
            return False
        if self.pending:
            if self.switch_from is not self.active:
                return False
            self.cancel()
        self.last_request = level
        self.message_target = item.recording.queue_id
        if level not in {v.level for v in item.variants}:
            self.resolutionStarted.emit(self.controller.current_track, level, True)
            self.resolutionProgress.emit("failed", None, ResolutionError.QUALITY)
            self.message = "当前录音没有通过该档音质核验，保留原音源"
            self.qualityResult.emit(level, item.requested, self.message)
            self.changed.emit()
            return False
        if level == item.requested:
            self.message = ""
            self.changed.emit()
            return True
        return self.request(self.controller.current_track, self.controller.desired_playing, quality=level)

    def _reference(self, item):
        if not self.analysis_enabled or not self.reference_for or not item:
            return None
        entry = self.reference_for(item.recording)
        if entry and entry[0][0] == item.recording:
            return _Reference(*entry, self._analysis_disabled)
        return None

    def _refresh_reference(self, cache, item, provider):
        # Resolution may span an off/on cycle, eviction or a new grid for another variant.
        current = self._reference(item)
        if current and not provider.can_analyze(item):
            current = None
        previous, match = cache.reference, cache.match
        if previous is not None and previous.matches(current) and (not match or match[0] == current.key):
            return
        if previous is not None or current is not None or match:
            cache.replace_reference(current)

    def item_for(self, key):
        if not key.startswith("provider:"):
            return None
        source = self.sources.get(key.split(":", 2)[1])
        item = source[0].items.get(key) if source else None
        if source and hasattr(source[0].provider, "prepare_music"):
            return item
        return item or (self.playlists.item(key) if self.playlists else None)

    def continue_queue(self, track):
        return self.request(track, True, skipped=())

    def request(self, track, autoplay, context=None, *, quality=None, skipped=None):
        source = track.track_id.split(":")[1]
        if source not in self.sources or not self.source_available(track):
            self.cancel()
            self.message_target = track.track_id
            self.message = "来源暂不可用，请安装或启用对应扩展"
            self.sourceNotice.emit(self.message)
            self.diagnostics = self.delivery_note = ""
            self.changed.emit()
            return False
        adapter, _ = self.sources[source]
        history = getattr(track, "source_item", None)
        if history is not None:
            # Rehydrate only the original recording. A fresh access check and
            # digest match are still mandatory in the new activation.
            if history.recording.queue_id != track.track_id or history.key.provider != source:
                return False
            # Extension queues already retain public metadata. Bound the live
            # resolver to the confirmed recording and the latest candidate.
            active_key = self.active.source.queue_id if self.active else None
            for key in tuple(adapter.items):
                if key != active_key:
                    adapter.items.pop(key)
            item = adapter.items[track.track_id] = history
        else:
            item = self.item_for(track.track_id)
            if not item and isinstance(track, ManagedTrack) and track.recording:
                # Only detached metadata enters the new adapter. Playback still
                # requires fresh resolution, format and full recording checks.
                item = adapter.provider.restore(track)
                if not item or item.recording != track.recording:
                    return False
                adapter.items[track.track_id] = item
        if (self.pending and hasattr(adapter.provider, "open_ranges") and quality is None and not self._resume
                and self.switch_from is None and self.last_request == self.default_quality
                and self.pending[1:] == (track, autoplay, context) and item
                and self.pending[0].request.target == item.recording
                and not self.pending[0].cancelled.is_set() and _now_ms() < self._candidate_deadline):
            # Reuse the request, but honour the most recent explicit intent.
            # A direct selection must never inherit Play All's skip policy.
            self._advance = (skipped, context) if skipped is not None else None
            return True
        self.cancel()
        self._candidate_deadline = _now_ms() + _PLAY_BUDGET_MS
        self.intent += 1
        self.message_target = track.track_id
        self.row_outcomes.pop(track.track_id, None)
        if skipped is not None:
            self._advance = skipped, context
        self.diagnostics = self.delivery_note = ""
        self.switch_from = self.active if quality else None
        if quality:
            item = self.active_item
        if not item and self.playlists:
            entry, pos = self.playlists.find(track.track_id)
            if pos >= 0:
                self.loading_slot = track.track_id
                self._slot_autoplay = bool(autoplay)
                self.last_request = self.default_quality
                self.message = "正在读取歌曲 · " + track.title
                self.playlists.defer(entry, pos, track, autoplay, context)
                self.resolutionStarted.emit(track, self.default_quality, False)
                self.changed.emit()
                return True
        if item and not quality and self.playlists:
            index, pos = self.playlists.find(track.track_id)
            if pos >= 0:
                adapter.items[track.track_id] = item
                track = index.track(pos)
        if hasattr(item, "requested"):
            self.last_request = quality or self.default_quality
            item = (item.for_delivery(self.last_request) if hasattr(item, "for_delivery")
                    else replace(item, requested=self.last_request, active_digest=""))
        self.resolutionStarted.emit(track, quality or self.default_quality, quality is not None)
        return self._begin(track, autoplay, context, item, quality is None,
                           self.controller.position_ms if quality else 0)

    def playlist_ready(self, track, autoplay, context, item, error):
        if track.track_id != self.loading_slot:
            return
        self.loading_slot = ""
        if not item or error:
            self._failed(track, error or ResolutionError.MISSING)
            return
        self.track(item)
        self._begin(track, autoplay, context, item.for_delivery(self.last_request), True, 0)

    def _begin(self, track, autoplay, context, item, adaptive, position):
        adapter, host = self.sources[track.track_id.split(":")[1]]
        previous = self.stream if self.active and item and self.active.source == item.recording else None
        self.candidates = tuple(v.level for v in getattr(item, "variants", ()))
        adapter.choice = (self.intent, item, adaptive, position, previous)
        task = host.begin(item.recording, self._candidate_deadline - _now_ms()) if item else ResolutionError.DENIED
        if isinstance(task, ResolutionError):
            adapter.choice = None
            self._failed(track, task, getattr(item, "report", None))
            return False
        self.pending = task, track, autoplay, context
        self._progress_timer.start()
        skipped = len(self._advance[0]) if self._advance else 0
        self.message = (f"跳过 {skipped} 首不可用歌曲 · " if skipped else "") + "正在缓冲 · " + track.title
        self.changed.emit()
        return True

    def _show_wait(self):
        if not self.pending:
            self._progress_timer.stop()
            return
        task, track = self.pending[:2]
        phase = task.budget.stage_name
        if not phase and "queue_ms" not in task.budget.snapshot():
            phase = "queue"
        label = _PHASE_LABELS.get(phase, "准备播放")
        message = f"{label} · 可取消或切歌 · {track.title}"
        if message != self.message:
            self.message = message
            self.changed.emit()

    def _network_summary(self, task, result):
        budget = task.budget
        timing = budget.snapshot()
        if "queue_ms" not in timing:
            timing["queue_ms"] = round((monotonic() - task.submitted) * 1000, 2)
            if result is ResolutionError.TIMEOUT:
                timing.update(timeout_stage="queue", timeout_scope="queue")
        if result is ResolutionError.TIMEOUT:
            if phase := budget.stage_name:
                timing.update(budget.timeout_fields(phase))
            elif "timeout_stage" not in timing:
                timing.update(timeout_stage="deadline", timeout_scope="deadline")
        if result is ResolutionError.EXPIRED:
            timing["expiry_object"] = "address"
        self.resolutionProgress.emit("network_summary", None, timing)
        return timing

    def _failed(self, track, error, report=None, timing=None):
        self.resolutionProgress.emit("failed", report, error)
        self._resume = None
        self.diagnostics = delivery_details(report)
        self.message = delivery_message(error, report) or PLAYBACK_ERRORS.get(error, "在线音源暂不可用")
        # Generic denial, missing details and UNAVAILABLE (including HTTP 429)
        # don't establish a recording-level restriction.
        definitive = error in (ResolutionError.TRIAL, ResolutionError.CATALOG_ACCESS, ResolutionError.PURCHASE_REQUIRED,
                               ResolutionError.CATALOG_RESTRICTED)
        if definitive and self.switch_from is None:
            self.row_outcomes[track.track_id] = "试听" if error is ResolutionError.TRIAL else "不可用"
            if len(self.row_outcomes) > 128:
                self.row_outcomes.pop(next(iter(self.row_outcomes)))
        advance, self._advance = self._advance, None
        if definitive and advance is not None and self.switch_from is None:
            skipped, context = advance
            skipped += (track.track_id,)
            if len(skipped) < 5:
                if context is not None:
                    following = next((t for t in context if t.track_id not in skipped), None)
                else:
                    following = self.controller.next_untried(set(skipped))
                if following:
                    if self.handles(following):
                        self.request(following, True, context, skipped=skipped)
                    else:
                        self.controller._request_track(following, play_after_load=True)
                    return
            self.message = f"连续 {len(skipped)} 首不可用，已停止自动切换 · " + self.message
        if error is ResolutionError.TIMEOUT and timing:
            phase = _PHASE_LABELS.get(timing.get("timeout_stage"), "准备播放")
            self.message = f"{phase}超时，请检查网络后重试或切歌"
        if self.switch_from is None:
            self.controller._request_track(track, resolved=PlaybackError(self.message))
        elif self.active is self.switch_from and self.active_item:
            self.qualityResult.emit(self.last_request, self.active_item.requested, self.message)
        self.switch_from = None
        self.changed.emit()

    def _finish(self, task, result):
        adapter, host = self.sources[task.request.target.provider_id]
        task.cancelled.set()
        prepared = adapter.ready.pop(task.cancelled, None)
        report = None
        if adapter.choice and adapter.choice[0] == task.request.intent_generation:
            report = getattr(adapter.choice[1], "report", None)
            adapter.choice = None
        try:
            self._deliver(task, result, prepared, host, report)
        finally:
            if prepared is not None:
                if isinstance(prepared[1], RangeCache) and self.stream is not prepared[1]:
                    prepared[1].abort()
                _ACQUISITION.release()

    def _deliver(self, task, result, prepared, host, report=None):
        if not self.pending or self.pending[0] is not task:
            return
        self._progress_timer.stop()
        timing = self._network_summary(task, result)
        _, track, autoplay, context = self.pending
        self.pending = None
        if isinstance(result, ResolutionError):
            self.replays.discard(task.request.target)
            self._failed(track, result, report, timing)
            return
        if not prepared or prepared[0] != result.url or not host.offered(result):
            self._failed(track, ResolutionError.STALE)
            return
        item = prepared[5]
        provider = self.sources[result.source.provider_id][0].delivery(item)
        if provider is None:
            self.replays.discard(task.request.target)
            self._failed(track, ResolutionError.AUTH_REQUIRED, report)
            return
        switching = self.switch_from
        self.switch_from = None
        previous = self.active_item if switching else None
        recovery, self._resume = self._resume, None
        if switching and self.active is not switching:
            self.resolutionProgress.emit("cancelled", report, ResolutionError.STALE)
            return
        if switching:
            position = self.controller.position_ms
            autoplay = self.controller.desired_playing
        generation = self.controller.current_source_generation
        track = replace(track, **prepared[2])
        self.replacing_quality = bool(switching)
        cache = prepared[1] if isinstance(prepared[1], RangeCache) else None
        requested = self.last_request
        if cache:
            if cache.failure:
                self.replacing_quality = False
                self.resolutionProgress.emit("failed", report, cache.failure)
                self.message = "候选音源已失效"
                if switching and self.active_item:
                    self.qualityResult.emit(requested, self.active_item.requested, self.message)
                self.changed.emit()
                return
            if not self.analysis_enabled:
                cache.withdraw_analysis()
            cache.wait_for_pcm = autoplay and hasattr(self.backend, "decoded_generation")
            device = CachedDevice(cache)
            if switching:
                cache.prioritize(position)
            cache.start(None)
        self.resolutionProgress.emit("prepared", report, None)
        self.backend.prepared_online = (track.track_id, device if cache else prepared[1])
        try:
            if context and self.playlists:
                context = self.playlists.hydrate(context)
            self.controller.commit_online(track, autoplay, context)
        finally:
            self.backend.prepared_online = None
            self.replacing_quality = False
        if (self.controller.current_source_generation == generation
                or self.controller.current_track != track):
            self.resolutionProgress.emit("failed", report, ResolutionError.DECODE)
            self.message = "新音源载入失败"
        elif host.accept(result):
            self._advance = None
            self.active = result
            self.active_item = prepared[5]
            self._publish_state()
            self.stream = cache
            self.replays.activate(cache)
            if autoplay and getattr(self.backend, "decoded_audio_output_attached", False):
                self._pcm_due = task.request.deadline_ms
            elif cache:
                cache.resume_prefetch()
            self.resolutionProgress.emit("restored" if recovery and recovery[1] else "accepted", report, None)
            if report and report.last:
                report.last.stage = "qt"
                self.diagnostics = delivery_details(report)
                self.delivery_note = "" if recovery and recovery[1] else delivery_message(
                    None, report, preferred=requested if not switching and not recovery else None)
            self._matched = self._withdrawn = False
            self.candidates = tuple(v.level for v in getattr(self.active_item, "variants", ()))
            self.last_request = requested
            if switching or recovery:
                if not autoplay:
                    self.controller.pause()
                self.controller.seek(recovery[0] if recovery else position,
                                     expected_source_generation=self.controller.current_source_generation)
            if report and report.last and not (recovery and recovery[1]):
                self._decoder_candidate = (report, previous, position if switching else 0)
            self._review_stats = dict(review_count=0, review_retries=0, review_ms=0, lease_renewals=0)
            self._schedule_review(getattr(cache.source, "checked_at", 0.) if cache else 0.)
            self.timer.start()
            adapter = self.sources[result.source.provider_id][0]
            item = self.active_item
            delivery = adapter.delivery(item) if item else None
            if (self.analysis_enabled and prepared[3] is not None and delivery
                    and (not prepared[4] or delivery.can_analyze(item))):
                # AsyncResolution deliberately renews object identity before acceptance.
                self.analysisReady.emit(replace(prepared[3], lease=result))
            self.message = ""
            if recovery and recovery[1]:
                self.message = PLAYBACK_ERRORS[ResolutionError.DECODE] + "，已恢复原音质"
                self.qualityResult.emit(requested, self.active_item.requested, self.message)
            if cache:
                self._drain_cache(result)
        else:
            self.resolutionProgress.emit("failed", report, ResolutionError.STALE)
            self.backend.revoke_online(track.track_id)
        if switching and self.active_item and self.active_item.recording == task.request.target:
            self.qualityResult.emit(requested, self.active_item.requested, self.message)
        self.changed.emit()

    def recover_decode(self, event):
        """Only retry a decoder failure owned by this confirmed online generation."""
        if (not self._decoder_candidate or self.resolving or not self.active or not self.stream
                or event.source_generation != self.controller.current_source_generation
                or self.controller.current_track.track_id != self.active.source.queue_id):
            return False
        if self.stream.failure not in (None, ResolutionError.INVALID_MEDIA):
            return False
        if not (isinstance(event.error, UnsupportedMediaError)
                or getattr(event.error, "code", None) == "PLAYBACK_MEDIA_RESOURCE_FAILURE"):
            return False
        report, previous, position = self._decoder_candidate
        self.replays.discard(self.active.source)
        self._decoder_candidate = None
        self.delivery_note = ""
        report.last.reason = ResolutionError.DECODE
        self.resolutionProgress.emit("decode_error", report, ResolutionError.DECODE)
        self.diagnostics = delivery_details(report)
        track = self.controller.current_track
        current, lease = self.active_item, self.active
        autoplay = self.controller.desired_playing
        if not previous or self.controller.position_ms > 0:
            position = self.controller.position_ms
        intent = self.intent
        self._detach()
        self.analysisRevoked.emit(lease)
        if self.intent != intent or self.resolving or self.controller.current_track != track:
            return False
        if not previous and not report.lower():
            self.message = delivery_message(ResolutionError.DECODE, report)
            self.changed.emit()
            return False
        # Roll back a failed manual change to the pinned file. Ordinary play
        # can only descend and always retains the original UI intent and queue.
        item = (replace(previous, report=report) if previous else
                replace(current, active_digest="", active_size=0, parsed_codec="", requested=report.lower(), report=report))
        self._resume = (position, previous is not None)
        self.resolutionProgress.emit("rollback" if previous else "retry", report, None)
        return self._begin(track, autoplay, None, item, previous is None, position)

    def stop_streaming(self):
        cache, lease = self.stream, self.active
        if not cache or not lease or (cache.verified and cache.size <= cache.budget):
            return False
        if not self.backend.stop_streaming(cache):
            return False
        self.retired_generation = self.controller.current_source_generation
        self._detach()
        self.analysisRevoked.emit(lease)
        self.message = ""
        self.changed.emit()
        return True

    def _publish_state(self, *, idle=False):
        if self.active:
            provider = self.sources[self.active.source.provider_id][0].provider
            if hasattr(provider, "prepare_music"):
                provider.binding.status.state = "idle" if idle else self.controller.state.value

    def _detach(self):
        self._publish_state(idle=True)
        old = self.active
        self._pcm_due = 0
        self._pcm_notice = ""
        self._decoder_candidate = None
        self._matched = False
        self.active = self.active_item = None
        if self.stream:
            self.stream.abort()
            self.stream = None
        self.timer.stop()
        if self.probe:
            self.probe[1].set()
            self.probe = None
        self.sources[old.source.provider_id][1].revoke(old, ResolutionError.CANCELLED)

    def _event(self, event):
        if isinstance(event, PlaybackStateChanged):
            self._publish_state()
        if not isinstance(event, PlaybackTrackLoaded):
            return
        # Clear ownership before notifying resource observers of the new generation.
        if self.active:
            self._detach()
        if not self.resolving and not self.replacing_quality:
            self.last_request = ""
            self.message = self.diagnostics = self.delivery_note = ""
            self.changed.emit()

    def _drain_cache(self, lease):
        cache = self.stream
        if cache.failure:
            self.sources[lease.source.provider_id][1].revoke(lease, cache.failure)
            return
        self.replays.remember(cache, lease)
        if cache.verified and cache.finishing:
            self.backend.complete_verified_end(cache)
            if self.active is not lease:
                return
        state = (cache.waiting is not None, cache.verified, cache.analysis_unavailable)
        if state != self._buffer_state:
            self._buffer_state = state
            self.changed.emit()
            if self.active is not lease:
                return
        if self._pcm_due or self.resolving or self._matched or not self.analysis_eligible(self.active_item):
            return
        try:
            self._drain_analysis(cache, lease)
        except Exception:
            cache.analysis_unavailable = True
            cache.withdraw_analysis()

    def _drain_analysis(self, cache, lease):
        if cache.withdrawn:
            return
        provider = self.sources[lease.source.provider_id][0].delivery(self.active_item)
        if not cache.analysis_started or cache.reference or cache.match:
            self._refresh_reference(cache, self.active_item, provider)
        match = cache.match
        if match:
            # Only a synchronous binding to this exact lease can acknowledge a hit.
            if (self.use_timeline and self.use_timeline(lease, *match)
                    and self.active is lease and cache.match is match and self.analysis_enabled):
                self._matched = True
                self.timelineMatched.emit(lease, *match)
        elif (not cache.analysis_started and self.reference_for
              and ((cache.verified and cache.size <= cache.budget)
                   or (cache.size > cache.budget and cache.reference and cache.reference.signature
                       and cache.waiting is None and cache.index >= min(cache.count, cache.cursor + 3)))
              and _ANALYSIS_INPUT.acquire(False)):
            # Re-enabling analysis can consume the current verified cache without a second fetch.
            cache.analysis_started = True
            try:
                Thread(target=_prepare_input, daemon=True, name="qonic-analysis-input",
                       args=(cache, provider, self.active_item, lease, cache.analysis_cancel)).start()
            except RuntimeError:
                _ANALYSIS_INPUT.release()
                cache.analysis_unavailable = True
        elif cache.analysis and cache.verified:
            source, cache.analysis = cache.analysis, None
            if source is not None:
                self.analysisReady.emit(source)

    def _schedule_review(self, confirmed):
        self._review_deferred = False
        self._reviewed_at = confirmed
        self._review_until = confirmed + _VERIFIED_REVIEW_LIMIT if confirmed else 0.
        self.next_check = confirmed + _VERIFIED_REVIEW_AFTER if confirmed else monotonic() + _REVIEW_INTERVAL

    def _finish_review(self, lease, host):
        future, budget = self.probe
        self.probe = None
        budget.set()
        status, allowed = future.result() if future.done() else (ResolutionError.TIMEOUT, False)
        if budget.expired and status in (True, ResolutionError.NETWORK, ResolutionError.CANCELLED):
            status = ResolutionError.TIMEOUT
        facts = budget.snapshot()
        stats = self._review_stats
        stats["review_count"] += 1
        stats["review_retries"] += facts.get("retries", 0)
        stats["review_requests"] = stats.get("review_requests", 0) + facts.get("requests", 0)
        stats["review_retry_wait_ms"] = round(stats.get("review_retry_wait_ms", 0) + facts.get("retry_wait_ms", 0), 2)
        stats["review_ms"] = round(stats["review_ms"] + facts.get("review_ms", 0), 2)
        stats["review_result"] = "verified" if status is True else status.value
        if status is not True:
            stats["review_gate"] = facts.get("review_gate", "source_review")
        else:
            stats.pop("review_gate", None)
        if status is ResolutionError.TIMEOUT:
            stats["timeout_stage"] = budget.stage_name or facts.get("timeout_stage", "review")
            stats["timeout_scope"] = "review"
        if status is ResolutionError.EXPIRED:
            # A fresh provider receipt expired during its own delivery.
            stats["expiry_object"] = "address"
        if status is not True:
            if (status in (ResolutionError.NETWORK, ResolutionError.TIMEOUT)
                    and not self._review_deferred and monotonic() + 3 < self._review_until
                    and self.stream and not self.stream.failure
                    and (self.stream.verified or not self.stream.source.renewal_due)):
                self._review_deferred = True
                self.next_check = monotonic() + 3
                self.resolutionProgress.emit("review_summary", None, stats.copy())
                return
            host.revoke(lease, status)
            return
        self._extend_active(lease, host)
        if not host.is_current(lease):
            host.revoke(lease, ResolutionError.EXPIRED)
            return
        self._schedule_review(monotonic() if self._review_until else 0.)
        # A playback-only reply cannot renew an independent analysis grant.
        if not allowed:
            self._withdraw_analysis(lease)
        if lease is self.active:
            self.resolutionProgress.emit("review_summary", None, stats.copy())
            self.resolutionProgress.emit("reviewed", None, allowed)

    def _extend_active(self, lease, host):
        # A stopped, retained input can still be replayed without a reload.
        # Keep checking it, but do not keep its lifetime advancing while idle.
        if (self.controller.state in (PlaybackState.PLAYING, PlaybackState.PAUSED,
                                      PlaybackState.BUFFERING, PlaybackState.LOADING)
                and host.renew(lease, _REVIEW_EXTENSION_MS)):
            self._review_stats["lease_renewals"] += 1

    def _wait_for_pcm(self, lease, host):
        # A Qt handoff is not a first frame. Only timed autoplay shares the
        # candidate deadline. A user pause or stop ends that start attempt.
        if (not self.controller.desired_playing
                or self.backend.decoded_generation == self.controller.current_source_generation):
            self._pcm_due = 0
            if self.stream:
                self.stream.resume_prefetch()
            if self._pcm_notice and self.message == self._pcm_notice:
                self.message = ""
            self._pcm_notice = ""
            self.changed.emit()
            return
        remaining = self._pcm_due - _now_ms()
        waiting = self.stream and self.stream.waiting is not None
        if remaining <= 0:
            if waiting:
                budget = self.stream.network_budget
                budget.timeout(budget.stage_name or "cache_wait")
                self.stream.abort(ResolutionError.TIMEOUT)
            else:
                self._review_stats.update(timeout_stage="qt", timeout_scope="qt")
            host.revoke(lease, ResolutionError.TIMEOUT)
        elif (remaining <= _PLAY_BUDGET_MS - 3000 and not self.resolving
              and (not self.message or self.message == self._pcm_notice)):
            stage = self.stream.network_budget.stage_name if waiting else "qt"
            label = _PHASE_LABELS.get(stage, _PHASE_LABELS["cache_wait"])
            notice = label + " · 可暂停或切歌"
            if notice != self.message:
                self.message = self._pcm_notice = notice
                self.changed.emit()

    def _poll(self):
        lease = self.active
        if not lease:
            return
        adapter, host = self.sources[lease.source.provider_id]
        if not host.is_current(lease):
            host.revoke(lease, ResolutionError.EXPIRED)
            return
        if not getattr(adapter.provider, "available", True):
            host.revoke(lease, ResolutionError.SOURCE_UNAVAILABLE)
            return
        if lease.source.scope and (not self.active_item or adapter.delivery(self.active_item) is None):
            host.revoke(lease, ResolutionError.AUTH_REQUIRED)
            return
        if self._review_until:
            # Locator renewal already obtained current rights for this exact
            # file. It can postpone a redundant probe, never revive a lease.
            stamp = self.stream.source.checked_at
            if not self.probe and stamp > self._reviewed_at:
                self._extend_active(lease, host)
                self._schedule_review(stamp)
            if self._review_deferred and monotonic() >= self._review_until:
                host.revoke(lease, ResolutionError.TIMEOUT)
                return
        if self.probe and (self.probe[0].done() or self.probe[1].expired):
            self._finish_review(lease, host)
            if self.active is not lease:
                return
        if self.stream:
            self._drain_cache(lease)
            if self.active is not lease:
                return
        if self._pcm_due:
            self._wait_for_pcm(lease, host)
            if self.active is not lease:
                return
        if self.probe or monotonic() < self.next_check:
            return
        item = self.active_item or adapter.items.get(lease.source.queue_id)
        if not item or item.recording != lease.source:
            host.revoke(lease)
            return
        delivery = adapter.delivery(item)
        if not delivery:
            host.revoke(lease, ResolutionError.AUTH_REQUIRED)
            return
        # The previous timer may have been delayed in the background. Count
        # the actual probe, including thread dispatch, against a fresh budget.
        deadline = _now_ms() + _REVIEW_BUDGET_MS
        # A delayed event loop owes a fresh check, not an artificial expiry.
        # Only recovery after an actual failure consumes the remaining grace.
        if self._review_deferred:
            deadline = min(deadline, int(self._review_until * 1000))
        future, budget = self.probe = Future(), RequestBudget(deadline)
        try:
            Thread(target=_probe, args=(delivery, item, budget, future),
                   name="qonic-access", daemon=True).start()
        except RuntimeError:
            host.revoke(lease, ResolutionError.UNAVAILABLE)

    def _revoke(self, lease, reason):
        if self.active is not lease:
            return
        self.replays.discard(source=lease.source.provider_id)
        reading = bool(self.stream and self.stream.failure is reason)
        self._pcm_due = 0
        self._pcm_notice = ""
        report = self._decoder_candidate[0] if self._decoder_candidate else None
        # A manual change shares the active diagnostic attempt. Record its
        # cancellation before the revocation closes that attempt.
        if self.switch_from is lease:
            self.cancel()
        if reason is ResolutionError.EXPIRED:
            self._review_stats.setdefault("expiry_object", "address" if reading else "lease")
        if self._review_stats:
            self.resolutionProgress.emit("review_summary", None, self._review_stats.copy())
        self.resolutionProgress.emit("revoked", report, reason)
        if report and not self.resolving:
            report.last.stage = "read" if reading else "review"
            report.last.reason = reason
            self.diagnostics = delivery_details(report)
            self.delivery_note = ""
        self._decoder_candidate = None
        if self.stream:
            self.stream.abort()
        self._publish_state(idle=True)
        self.active = self.active_item = self.stream = None
        self._matched = False
        self.analysisRevoked.emit(lease)
        self.timer.stop()
        if self.probe:
            self.probe[1].set()
            self.probe = None
        # Revoking the previous stream must not replace a new selection's status.
        if not self.resolving:
            self.message_target = lease.source.queue_id
            if (reason in (ResolutionError.DENIED, ResolutionError.SOURCE_UNAVAILABLE)
                    and getattr(self.sources[lease.source.provider_id][0].provider, "binding", None)):
                self.message = "当前来源或播放资格已失效，已停止播放"
            elif reason in (ResolutionError.TIMEOUT, ResolutionError.NETWORK):
                stage = "读取音频" if reading else "复核音源"
                if reason is ResolutionError.TIMEOUT and self._review_stats.get("timeout_stage") == "qt":
                    stage = _PHASE_LABELS["qt"]
                fault = "超时" if reason is ResolutionError.TIMEOUT else "时网络中断"
                self.message = f"{stage}{fault}，请检查网络后重试或切歌"
            elif reason is ResolutionError.EXPIRED:
                self.message = (PLAYBACK_ERRORS[reason] if self._review_stats.get("expiry_object") == "address"
                                else RECHECK_ERRORS[reason] + "，请重新选择")
            else:
                self.message = RECHECK_ERRORS.get(reason, "音源复核失败")
        if (reason is ResolutionError.SOURCE_UNAVAILABLE or
                hasattr(self.sources[lease.source.provider_id][0].provider, "prepare_music")):
            self.retired_generation = self.controller.current_source_generation
            self.controller.withdraw_online(lease.source.queue_id)
            if not self.resolving:
                self.sourceNotice.emit(self.message)
        else:
            self.backend.revoke_online(lease.source.queue_id, reason)
        self.changed.emit()

    def close(self):
        self.cancel()
        self.controller.remove_listener(self._event)
        for source, (_, host) in self.sources.items():
            self.disable(source)
            host.close()
        if self.playlists:
            self.playlists.close()
