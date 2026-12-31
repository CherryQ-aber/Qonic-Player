from __future__ import annotations

from collections import OrderedDict
from collections.abc import Callable
from dataclasses import asdict
import logging
import threading
import time

from PySide6.QtCore import QObject, QTimer, Qt, Signal, Slot

from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.services.rhythm_backend import RhythmBackend, RhythmAnalysisError
from qonic_player.app.services import online_rhythm
from qonic_player.app.services.rhythm_phase12.backend import ResolvedRhythmBackend
from qonic_player.app.services.rhythm_cache import RhythmAnalysisCache, content_backend
from qonic_player.app.services.rhythm_clock import RhythmClock
from qonic_player.app.services.rhythm_phase12.motion_adapter import MotionProjection, VisualCalibration
from qonic_player.app.services.rhythm_phase12.source_identity import delivery_matches, probe_source
from qonic_player.app.services.rhythm_export import AnalysisSnapshot
from qonic_player.app.services.rhythm_tempo_diagnostics import (
    RhythmTempoDiagnostic,
    derive_tempo_diagnostic,
)
from qonic_player.domain.audio.rhythm import BeatTimeline, RhythmPlaybackState
from qonic_player.domain.media.track import Track
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.playback.events import (
    PlaybackErrorOccurred,
    PlaybackEvent,
    PlaybackFinished,
    PlaybackPositionChanged,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
)

LOGGER = logging.getLogger("qonic_player.rhythm_analysis")
RhythmStateListener = Callable[[RhythmPlaybackState], None]
# Qt's seek acknowledgement uses the same half-second position tolerance.
_VISUAL_SEEK_TOLERANCE_MS = 500


class _RhythmTaskWorker:
    """One daemon worker with one overwriteable pending newest-track task."""

    def __init__(self, *, thread_name: str = "qonic-rhythm") -> None:
        self._condition = threading.Condition()
        self._pending: (
            tuple[
                Callable[[], BeatTimeline],
                Callable[[BeatTimeline | None, str], None],
            ]
            | None
        ) = None
        self._closed = False
        self._running = False
        self._pending_replacements = 0
        self._maximum_pending = 0
        self._thread = threading.Thread(target=self._run, name=thread_name, daemon=True)
        self._thread.start()

    @property
    def diagnostic_snapshot(self) -> dict[str, int]:
        with self._condition:
            return {
                "rhythm_pending_jobs": int(self._pending is not None),
                "rhythm_pending_replacements": self._pending_replacements,
                "rhythm_maximum_pending_jobs": self._maximum_pending,
            }

    @property
    def busy(self) -> bool:
        with self._condition:
            return self._running or self._pending is not None

    def submit(
        self,
        job: Callable[[], BeatTimeline],
        completed: Callable[[BeatTimeline | None, str], None],
    ) -> None:
        with self._condition:
            if self._closed:
                return
            if self._pending is not None:
                self._pending_replacements += 1
            self._pending = (job, completed)
            self._maximum_pending = max(self._maximum_pending, 1)
            self._condition.notify()

    def discard_pending(self) -> None:
        with self._condition:
            self._pending = None

    def close(self) -> None:
        with self._condition:
            if self._closed:
                return
            self._closed = True
            self._pending = None
            self._condition.notify()

    def _run(self) -> None:
        while True:
            with self._condition:
                while self._pending is None and not self._closed:
                    self._condition.wait()
                if self._closed and self._pending is None:
                    return
                task = self._pending
                self._running = task is not None
                self._pending = None
            if task is None:
                continue
            job, completed = task
            try:
                completed(job(), "")
            except Exception as error:
                completed(None, str(error))
            finally:
                # Release captures, notably the encoded media, before waiting again.
                del task, job, completed
                with self._condition:
                    self._running = False


class InactiveRhythmAnalysisService:
    """Neutral fallback projection with the same read-only service surface."""

    def __init__(self) -> None:
        self._state = RhythmPlaybackState()
        self._tempo_diagnostic = RhythmTempoDiagnostic()
        self._listeners: list[RhythmStateListener] = []

    @property
    def state(self) -> RhythmPlaybackState:
        return self._state

    @property
    def tempo_diagnostic(self) -> RhythmTempoDiagnostic:
        return self._tempo_diagnostic

    def add_listener(self, listener: RhythmStateListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: RhythmStateListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def close(self) -> None:
        self._listeners.clear()


class RhythmAnalysisService(QObject):
    """Owns timeline acquisition and playback-position rhythm projection."""

    _analysis_ready = Signal(object)
    # Low-frequency observations, independent of the 16 ms presentation loop.
    # A consumer must still match the generation before using a worker event.
    analysisProgress = Signal(int, str, object)

    def __init__(
        self,
        controller: PlaybackController,
        backend: RhythmBackend,
        cache: RhythmAnalysisCache,
        *,
        clock: Callable[[], float] = time.monotonic,
        tick_interval_ms: int = 16,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._controller = controller
        self._backend = backend
        self._cache = cache
        self._online = self._online_lease = self._waiting_input = None
        self._session_grids = OrderedDict()
        self._signatures = {}
        self._signature = None
        self._media_delay = 0.0
        self.online_metrics = {}
        self._verify_in_worker = (content_backend(backend.backend_id)
                                  or getattr(backend, "verify_cache_in_worker", False))
        self._monotonic_clock = clock
        self._rhythm_clock = RhythmClock()
        self._state = RhythmPlaybackState()
        self._tempo_diagnostic = RhythmTempoDiagnostic()
        self._listeners: list[RhythmStateListener] = []
        # Lightweight acquisition must never queue behind a stale Librosa job.
        # Each lane independently keeps only its newest pending task.
        self._fast_worker = _RhythmTaskWorker(thread_name="qonic-rhythm-fast")
        self._full_worker = _RhythmTaskWorker(thread_name="qonic-rhythm-full")
        self._analysis_ready.connect(self._on_analysis_ready, Qt.ConnectionType.QueuedConnection)
        self._timer = QTimer(self)
        self._timer.setInterval(max(8, int(tick_interval_ms)))
        self._timer.timeout.connect(self._tick)
        self._timer.start()
        self._timeline: BeatTimeline | None = None
        self._motion_projection: MotionProjection | None = None
        self._visual_position_seconds: float | None = None
        self._visual_seek_target_ms: int | None = None
        self._visual_seek_generation = 0
        self._visual_projection_generation = 0
        self._track: Track | None = None
        self._source_generation = 0
        self._request_token = 0
        self._analysis_cancel_event = threading.Event()
        self._anchor_position_seconds = max(0.0, controller.position_ms / 1000.0)
        self._anchor_clock_seconds = self._monotonic_clock()
        self._awaiting_seek_position = False
        self._analysis_requests = 0
        self._analysis_failures = 0
        self._provisional_requests = 0
        self._provisional_failures = 0
        self._final_corrections = 0
        self._analysis_started_at: float | None = None
        self._time_to_first_rhythm_seconds = 0.0
        self._time_to_provisional_rhythm_seconds: float | None = None
        self._time_to_final_rhythm_seconds: float | None = None
        self._closed = False
        controller.add_listener(self._on_playback_event)
        controller.add_seek_listener(self._on_seek_accepted)

    @property
    def state(self) -> RhythmPlaybackState:
        return self._state

    @property
    def tempo_diagnostic(self) -> RhythmTempoDiagnostic:
        return self._tempo_diagnostic

    @property
    def update_busy(self) -> bool:
        return self._fast_worker.busy or self._full_worker.busy

    @property
    def diagnostic_snapshot(self) -> dict[str, object]:
        fast_worker = self._fast_worker.diagnostic_snapshot
        full_worker = self._full_worker.diagnostic_snapshot
        return {
            "backend_id": self._backend.backend_id,
            "track_id": self._state.track_id,
            "source_generation": self._source_generation,
            "timeline_available": self._state.available,
            "beat_count": self._state.beat_count,
            "average_tempo_bpm": self._state.average_tempo_bpm,
            "local_tempo_bpm": self._state.local_tempo_bpm,
            "local_beat_interval_seconds": self._state.local_beat_interval_seconds,
            "stable_tempo_bpm": self._state.stable_tempo_bpm,
            "stable_beat_interval_seconds": self._state.stable_beat_interval_seconds,
            "phase_origin_seconds": self._state.phase_origin_seconds,
            "rhythm_active_from_seconds": self._state.rhythm_active_from_seconds,
            "confidence": self._state.confidence,
            "provisional": self._state.provisional,
            "analysis_version": self._state.analysis_version,
            "time_to_first_rhythm_seconds": self._time_to_first_rhythm_seconds,
            "time_to_provisional_rhythm_ms": self._latency_ms(
                self._time_to_provisional_rhythm_seconds
            ),
            "time_to_final_rhythm_ms": self._latency_ms(
                self._time_to_final_rhythm_seconds
            ),
            "cache_status": self._state.cache_status,
            "analysis_requests": self._analysis_requests,
            "analysis_failures": self._analysis_failures,
            "provisional_requests": self._provisional_requests,
            "provisional_failures": self._provisional_failures,
            "final_corrections": self._final_corrections,
            "awaiting_seek_position": self._awaiting_seek_position,
            "rhythm_pending_jobs": (
                fast_worker["rhythm_pending_jobs"]
                + full_worker["rhythm_pending_jobs"]
            ),
            "rhythm_pending_replacements": (
                fast_worker["rhythm_pending_replacements"]
                + full_worker["rhythm_pending_replacements"]
            ),
            "rhythm_maximum_pending_jobs": max(
                fast_worker["rhythm_maximum_pending_jobs"],
                full_worker["rhythm_maximum_pending_jobs"],
            ),
            "fast_rhythm_pending_jobs": fast_worker["rhythm_pending_jobs"],
            "fast_rhythm_pending_replacements": fast_worker[
                "rhythm_pending_replacements"
            ],
            "fast_rhythm_maximum_pending_jobs": fast_worker[
                "rhythm_maximum_pending_jobs"
            ],
            "full_rhythm_pending_jobs": full_worker["rhythm_pending_jobs"],
            "full_rhythm_pending_replacements": full_worker[
                "rhythm_pending_replacements"
            ],
            "full_rhythm_maximum_pending_jobs": full_worker[
                "rhythm_maximum_pending_jobs"
            ],
            **self._cache.diagnostic_snapshot,
        }

    @staticmethod
    def _latency_ms(value_seconds: float | None) -> float | None:
        return None if value_seconds is None else round(value_seconds * 1000.0, 3)

    def add_listener(self, listener: RhythmStateListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: RhythmStateListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._timer.stop()
        self._session_grids.clear()
        self._signatures.clear()
        self._signature = None
        if self._online:
            self._online.reference_for = self._online.use_timeline = None
        self._online_lease = self._waiting_input = None
        self._controller.remove_listener(self._on_playback_event)
        self._controller.remove_seek_listener(self._on_seek_accepted)
        self._request_token += 1
        self._analysis_cancel_event.set()
        self._listeners.clear()
        self._fast_worker.close()
        self._full_worker.close()

    def bind_online(self, online):
        if not isinstance(self._backend, ResolvedRhythmBackend):
            return
        self._online = online
        online.analysisReady.connect(self._queue_online)
        online.reference_for = self._reference_for
        online.use_timeline = self._use_timeline
        online.analysisRevoked.connect(self._revoke_online)
        online.analysisCleared.connect(self._clear_online)
        online.sourceDisabled.connect(self._forget_provider)
        online.sessionEnded.connect(self._forget_session)

    def _clear_online(self):
        self._session_grids.clear()
        self._signatures.clear()
        if self._online_lease is not None:
            self._revoke_online(self._online_lease)

    def _reference_for(self, ref):
        for key in reversed(self._session_grids):
            if key[0] == ref and key[-2] == self._backend.backend_id:
                return key, self._signatures.get(key)
        return None

    def _use_timeline(self, lease, key, delay) -> bool:
        if (not self._current_online(lease) or key[0] != lease.source
                or key not in self._session_grids or key[-2] != self._backend.backend_id):
            return False
        self._online_lease = lease
        self._media_delay = delay
        self.online_metrics = {"reused": True, "delay_seconds": delay}
        self._session_grids.move_to_end(key)
        timeline = self._session_grids[key]
        self._activate_timeline(timeline, cache_status="hit")
        # Publishing may synchronously disable analysis or change tracks.
        return self._online_lease is lease and self._timeline is timeline and self._current_online(lease)

    def _forget_provider(self, provider):
        for key in tuple(self._session_grids):
            if key[0].provider_id == provider:
                self._session_grids.pop(key)
                self._signatures.pop(key, None)

    def _forget_session(self, ids):
        for key in tuple(self._session_grids):
            if key[0].queue_id in ids:
                self._session_grids.pop(key)
                self._signatures.pop(key, None)

    def _revoke_online(self, lease):
        for key in tuple(self._session_grids):
            if key[0] == lease.source:
                self._session_grids.pop(key)
                self._signatures.pop(key, None)
        if self._closed or lease is not self._online_lease:
            return
        self._request_token += 1
        self._analysis_cancel_event.set()
        self._full_worker.discard_pending()
        self.online_metrics = {}
        self._online_lease = self._waiting_input = None
        self._signature = None
        self._motion_projection = self._timeline = None
        self._tempo_diagnostic = RhythmTempoDiagnostic()
        self._publish(RhythmPlaybackState(track_id=lease.source.queue_id, source_generation=self._source_generation,
                                          cache_status="failed", backend_id=self._backend.backend_id))

    def _current_online(self, lease):
        return (not self._closed and self._online is not None and self._online.analysis_enabled
                and self._online.active is lease
                and self._track is not None and not self._track.file_path
                and lease.source.queue_id == self._track.track_id
                and self._source_generation == self._controller.current_source_generation
                and self._online.sources[lease.source.provider_id][1].is_current(lease))

    def _queue_online(self, source):
        if self._current_online(source.lease):
            self.analysisProgress.emit(self._source_generation, "input_ready", None)
            if self._analysis_cancel_event.is_set():
                self._analysis_cancel_event = threading.Event()
            self._online_lease = source.lease
            self._waiting_input = source
            self._signature = source.signature
            self._start_online()

    def _start_online(self):
        source = self._waiting_input
        if source is None or self._controller.state is not PlaybackState.PLAYING:
            return
        self._waiting_input = None
        if not self._current_online(source.lease):
            return
        token, cancel = self._request_token, self._analysis_cancel_event
        key = source.identity(self._backend)
        cached = self._session_grids.get(key)
        self._analysis_requests += 1
        self._analysis_started_at = self._monotonic_clock()
        self._tempo_diagnostic = RhythmTempoDiagnostic.analyzing()
        self._publish(self._project(cache_status="miss-acquiring"))
        metrics = {}
        generation = self._source_generation
        self.analysisProgress.emit(generation, "scheduled", self._backend.backend_id)

        def job():
            if cancel.is_set():
                raise RhythmAnalysisError("Cancelled")
            if cached is not None:
                online_rhythm.verify(source)
                return cached
            self.analysisProgress.emit(generation, "started", time.monotonic())
            result, stats = online_rhythm.analyze(self._backend, source, cancel)
            metrics.update(stats)
            return result

        def completed(result, error):
            if not self._closed and not cancel.is_set():
                # Never send a worker message, user path or media locator to observers.
                reason = {
                    "Decoded recording mismatch": "source_mismatch",
                    "Invalid duration": "unavailable_input",
                    "Analysis cancelled": "worker_cancelled",
                    "Analysis cancelled or timed out": "worker_timeout",
                    "Analysis worker unavailable": "worker_unavailable",
                    "Analysis pipe unavailable": "worker_unavailable",
                }.get(error, "engine_failed") if error else ""
                self._analysis_ready.emit((token, key[0].queue_id, (key, cached is not None, metrics),
                                           result, reason))

        self._full_worker.submit(job, completed)

    def _on_playback_event(self, event: PlaybackEvent) -> None:
        if self._closed:
            return
        if isinstance(event, PlaybackTrackLoaded):
            self._load_track(event.track, event.source_generation)
            return
        if isinstance(event, PlaybackPositionChanged):
            self._anchor_position_seconds = max(0.0, event.position_ms / 1000.0)
            self._anchor_clock_seconds = self._monotonic_clock()
            self._awaiting_seek_position = False
            if (self._visual_seek_target_ms is not None
                    and abs(event.position_ms - self._visual_seek_target_ms) <= _VISUAL_SEEK_TOLERANCE_MS):
                self._visual_seek_target_ms = None
            self._tick()
            return
        if isinstance(event, PlaybackStateChanged):
            self._start_online()
            if event.current_state is PlaybackState.STOPPED:
                self._visual_position_seconds = None
                self._visual_seek_target_ms = None
            self._anchor_position_seconds = max(0.0, self._controller.position_ms / 1000.0)
            self._anchor_clock_seconds = self._monotonic_clock()
            self._tick()
            return
        if isinstance(event, (PlaybackFinished, PlaybackErrorOccurred)):
            if event.source_generation == self._source_generation:
                if isinstance(event, PlaybackErrorOccurred) and self._online_lease is not None:
                    self._revoke_online(self._online_lease)
                self._publish(self._project(active=False))

    def _on_seek_accepted(self, source_generation: int, seek_generation: int) -> None:
        if self._closed or source_generation != self._source_generation:
            return
        self._awaiting_seek_position = True
        self._visual_position_seconds = None
        self._visual_seek_target_ms = getattr(self._controller, "accepted_seek_target_ms", None)
        self._visual_seek_generation = seek_generation
        self._publish(self._project(active=False))

    def _load_track(self, track: Track, source_generation: int) -> None:
        self._request_token += 1
        self._analysis_cancel_event.set()
        if self._online_lease is not None:
            self._full_worker.discard_pending()
        self._analysis_cancel_event = threading.Event()
        token = self._request_token
        self._online_lease = self._waiting_input = None
        self.online_metrics = {}
        self._track = track
        self._source_generation = source_generation
        self._media_delay = 0.0
        self._signature = None
        self._timeline = None
        self._motion_projection = None
        self._visual_position_seconds = None
        self._visual_seek_target_ms = None
        self._tempo_diagnostic = RhythmTempoDiagnostic.analyzing()
        self._awaiting_seek_position = False
        self._anchor_position_seconds = max(0.0, self._controller.position_ms / 1000.0)
        self._anchor_clock_seconds = self._monotonic_clock()
        self._analysis_started_at = None
        self._time_to_first_rhythm_seconds = 0.0
        self._time_to_provisional_rhythm_seconds = None
        self._time_to_final_rhythm_seconds = None
        if not track.file_path:
            # Cross-quality alignment runs after the new generation has PCM.
            self._tempo_diagnostic = RhythmTempoDiagnostic()
            self._publish(RhythmPlaybackState(track_id=track.track_id, source_generation=source_generation,
                                              cache_status="failed", backend_id=self._backend.backend_id))
            return
        # Full-content verification must not block the Qt playback/UI thread.
        cached = (None if self._verify_in_worker
                  else self._cache.load(track, backend_id=self._backend.backend_id))
        if cached is not None:
            self._activate_timeline(cached, cache_status="hit")
            return
        self._publish(
            RhythmPlaybackState(
                track_id=track.track_id,
                source_generation=source_generation,
                cache_status="miss-acquiring",
                backend_id=self._backend.backend_id,
            )
        )
        self._analysis_requests += 1
        self._analysis_started_at = self._monotonic_clock()
        if callable(getattr(self._backend, "analyze_provisional", None)):
            self._submit_provisional(token, track)
        self._submit_full(token, track)

    def _submit_provisional(self, token: int, track: Track) -> None:
        self._provisional_requests += 1

        def completed(result: BeatTimeline | None, error: str) -> None:
            if not self._closed:
                self._analysis_ready.emit((token, track.track_id, "provisional", result, error))

        self._fast_worker.submit(
            lambda: self._backend.analyze_provisional(track), completed
        )

    def _submit_full(self, token: int, track: Track) -> None:
        cancel_event = self._analysis_cancel_event
        generation = self._source_generation
        self.analysisProgress.emit(generation, "scheduled", self._backend.backend_id)

        kind = "final"

        def job() -> BeatTimeline:
            nonlocal kind
            if cancel_event.is_set():
                raise RhythmAnalysisError("Rhythm analysis cancelled")
            if self._verify_in_worker:
                cached = self._cache.load(track, backend_id=self._backend.backend_id)
                if cancel_event.is_set():
                    raise RhythmAnalysisError("Rhythm analysis cancelled")
                if cached is not None:
                    kind = "cache-hit"
                    return cached
            self.analysisProgress.emit(generation, "started", time.monotonic())
            return self._analyze_and_cache(track, cancel_event)

        def completed(result: BeatTimeline | None, error: str) -> None:
            if not self._closed:
                self._analysis_ready.emit((token, track.track_id, kind, result, error))

        self._full_worker.submit(job, completed)

    def _analyze_and_cache(
        self,
        track: Track,
        cancel_event: threading.Event,
    ) -> BeatTimeline:
        before = probe_source(track.file_path) if content_backend(self._backend.backend_id) else None
        result = self._backend.analyze(track, cancel_event)
        if not cancel_event.is_set():
            if result.resolved_grid is not None:
                verified = self._cache.store_for_delivery(track, result)
                if verified is None:
                    raise RhythmAnalysisError("Resolved rhythm source changed before cache commit")
                result = verified
            elif content_backend(result.backend_id):
                if before is None:
                    raise RhythmAnalysisError("Could not verify analysis source")
                result = self._cache.store_for_delivery(track, result, expected_source=before)
                if result is None:
                    raise RhythmAnalysisError("Rhythm source changed during analysis")
            else:
                self._cache.store(track, result)
        return result

    @Slot(object)
    def _on_analysis_ready(self, payload: object) -> None:
        if self._closed or not isinstance(payload, tuple) or len(payload) != 5:
            return
        token, track_id, kind, result, error = payload
        if token != self._request_token or self._track is None or track_id != self._track.track_id:
            return
        if kind == "provisional":
            if isinstance(result, BeatTimeline):
                # Full evidence may win the parallel race. A late provisional
                # result must never downgrade the current authoritative result.
                if self._timeline is None or self._timeline.provisional:
                    self._activate_timeline(result, cache_status="provisional")
            else:
                self._provisional_failures += 1
                if error:
                    LOGGER.info("Provisional rhythm unavailable for %s: %s", track_id, error)
            return
        if isinstance(kind, tuple):
            key, hit, metrics = kind
            lease = self._online_lease
            if lease is None or not self._current_online(lease) or key[0] != lease.source:
                return
            if isinstance(result, BeatTimeline):
                if (result.track_id != track_id or not result.resolved_grid
                        or result.resolved_grid["source_audio_sha256"] != key[1]):
                    self.analysisProgress.emit(self._source_generation, "failed", "source_mismatch")
                    return
                self._session_grids[key] = result
                if self._signature is not None:
                    self._signatures[key] = self._signature
                self._session_grids.move_to_end(key)
                while len(self._session_grids) > 4:
                    evicted, _ = self._session_grids.popitem(last=False)
                    self._signatures.pop(evicted, None)
                self.online_metrics = metrics
                self._activate_timeline(result, cache_status="hit" if hit else "analyzed")
                return
            LOGGER.info("Session rhythm unavailable")
            online_reason = error
            error = ""
        elif (isinstance(result, BeatTimeline)
                and (result.resolved_grid is not None or content_backend(result.backend_id))
                and not delivery_matches(self._track.file_path, result.verified_source)):
            # The file may have been replaced while this result was queued.
            # The current QMediaPlayer source might still be the old open file,
            # so do not analyze the replacement under the same generation.
            # A subsequent track reload starts fresh verification.
            result = None
            error = "Resolved rhythm source changed before Qt delivery; reload track"
        if not isinstance(result, BeatTimeline):
            if isinstance(kind, tuple):
                reason = online_reason or "analysis_unavailable"
            else:
                reason = "source_changed" if "source changed" in error.lower() else "analysis_unavailable"
            self.analysisProgress.emit(self._source_generation, "failed", reason)
            self._analysis_failures += 1
            if error:
                LOGGER.warning("Rhythm analysis unavailable for %s: %s", track_id, error)
            if self._timeline is not None and self._timeline.provisional:
                self._publish(self._project(cache_status="provisional-final-failed"))
            else:
                self._tempo_diagnostic = RhythmTempoDiagnostic()
                self._publish(
                    RhythmPlaybackState(
                        track_id=track_id,
                        source_generation=self._source_generation,
                        cache_status="failed",
                        backend_id=self._backend.backend_id,
                    )
                )
            return
        if self._timeline is not None and self._timeline.provisional:
            self._final_corrections += 1
        # Final detector timestamps own the origin immediately. They are never
        # shifted to preserve provisional phase.
        self._activate_timeline(result, cache_status="hit" if kind == "cache-hit" else "analyzed")

    def _activate_timeline(self, timeline: BeatTimeline, *, cache_status: str) -> None:
        self._timeline = timeline
        self._motion_projection = None
        if timeline.resolved_grid:
            calibration = (VisualCalibration() if self._online_lease is not None
                           else self._cache.calibration(timeline))
            try:
                projection = MotionProjection(timeline, **asdict(calibration))
                if len(projection.timeline.beats) < 2:
                    raise ValueError("Not enough visual markers")
            except ValueError:
                projection = MotionProjection(timeline)
            self._motion_projection = projection
        self._tempo_diagnostic = derive_tempo_diagnostic(timeline)
        elapsed = self._ready_latency_seconds() if timeline.available else None
        if timeline.provisional:
            if elapsed is not None and self._time_to_provisional_rhythm_seconds is None:
                self._time_to_provisional_rhythm_seconds = elapsed
        elif elapsed is not None and self._time_to_final_rhythm_seconds is None:
            self._time_to_final_rhythm_seconds = elapsed
        if self._time_to_first_rhythm_seconds <= 0.0 and timeline.available:
            self._time_to_first_rhythm_seconds = elapsed or 0.0
        self._publish(self._project(cache_status=cache_status))
        if self._timeline is timeline:
            self.analysisProgress.emit(self._source_generation, cache_status,
                                       (timeline, self._motion_projection, self.online_metrics.copy()))

    def set_visual_calibration(self, rate: float, parity: int, phase_ms: int,
                               av_ms: int, source_generation: int) -> bool:
        """Bind user corrections to verified audio, without changing the raw grid."""
        if (self._closed or self._online_lease is not None or source_generation != self._source_generation
                or self._timeline is None or self._motion_projection is None):
            return False
        try:
            calibration = VisualCalibration(rate, parity, phase_ms, av_ms)
            if calibration == self._motion_projection.calibration:
                return True
            candidate = MotionProjection(self._timeline, rate=rate, parity=parity,
                                         phase_ms=phase_ms, av_ms=av_ms)
        except (TypeError, ValueError):
            return False
        if len(candidate.timeline.beats) < 2:
            return False
        if self._timeline.verified_source is not None:
            if (self._track is None
                    or not delivery_matches(self._track.file_path, self._timeline.verified_source)
                    or not self._cache.save_calibration(self._timeline, calibration)):
                return False
        previous = self._motion_projection
        self._motion_projection = candidate
        self.analysisProgress.emit(source_generation, "calibrated", (self._timeline, previous, candidate))
        # A projection epoch primes ripple presentation without resetting the
        # monotonic playback position or accepted-seek barrier.
        self._visual_projection_generation += 1
        self._tick()
        return True

    @property
    def can_export(self):
        return bool(not self._closed and self._track and self._timeline
                    and self._timeline.track_id == self._track.track_id
                    and self._timeline.available and not self._timeline.provisional
                    and self._timeline.verified_source is not None
                    and self._state.cache_status in ("hit", "analyzed"))

    def current_result(self, generation):
        """Read the already active result. Never start work or expose an expired source."""
        if (self._closed or generation != self._source_generation
                or generation != self._controller.current_source_generation
                or not self._track or not self._timeline or not self._timeline.available
                or self._timeline.track_id != self._track.track_id or self._timeline.provisional):
            return None
        if not self._track.file_path and (self._online_lease is None or not self._current_online(self._online_lease)):
            return None
        return self._timeline, self._motion_projection, self.online_metrics.copy()

    def analysis_snapshot(self, generation):
        if not self.can_export or generation != self._source_generation:
            return None
        return AnalysisSnapshot(
            self._track, self._timeline, self._state, self._tempo_diagnostic,
            self._motion_projection.calibration if self._motion_projection else None,
            self._analysis_cancel_event,
        )

    def _ready_latency_seconds(self) -> float:
        started = self._analysis_started_at
        return max(0.0, self._monotonic_clock() - started) if started is not None else 0.0

    @Slot()
    def _tick(self) -> None:
        if self._closed:
            return
        active = (
            not self._awaiting_seek_position
            and self._controller.state is PlaybackState.PLAYING
            and self._timeline is not None
            and self._timeline.available
        )
        position = self._estimated_position_seconds() if active else self._anchor_position_seconds
        self._publish(self._project(position_seconds=position, active=active))

    def _estimated_position_seconds(self) -> float:
        if self._controller.state is not PlaybackState.PLAYING:
            return self._anchor_position_seconds
        return max(
            0.0,
            self._anchor_position_seconds
            + self._monotonic_clock()
            - self._anchor_clock_seconds,
        )

    def _project(
        self,
        *,
        position_seconds: float | None = None,
        active: bool | None = None,
        cache_status: str | None = None,
    ) -> RhythmPlaybackState:
        timeline = self._timeline
        position = self._anchor_position_seconds if position_seconds is None else position_seconds
        if self._online_lease is not None:
            position = max(0.0, position - self._media_delay)
        is_active = active if active is not None else (
            timeline is not None
            and timeline.available
            and not self._awaiting_seek_position
            and self._controller.state is PlaybackState.PLAYING
        )
        motion_scale = 1.0
        if self._motion_projection is not None:
            is_active = is_active and self._visual_seek_target_ms is None
            if is_active:
                # Backend anchors may correct interpolation backwards. Both visual consumers
                # hold the last presented time until the audio clock catches up.
                if self._visual_position_seconds is not None:
                    position = max(position, self._visual_position_seconds)
                self._visual_position_seconds = position
        motion = self._motion_projection
        projection = (motion.project_clock(self._rhythm_clock, position) if motion is not None
                      else self._rhythm_clock.project(timeline, position))
        if timeline is not None:
            is_active = is_active and position >= timeline.rhythm_active_from_seconds
        if motion is not None:
            is_active = is_active and position < motion.duration
            motion_scale = motion.scale(position, is_active)
        calibration = motion.calibration if motion is not None else VisualCalibration()
        return RhythmPlaybackState(
            track_id=self._track.track_id if self._track is not None else "",
            source_generation=self._source_generation,
            available=timeline.available if timeline is not None else False,
            active=is_active,
            beat_count=len(timeline.beat_times_seconds) if timeline is not None else 0,
            beat_index=projection.beat_index,
            current_beat_phase=projection.phase,
            time_to_next_beat_seconds=projection.time_to_next_beat_seconds,
            local_beat_interval_seconds=projection.local_beat_interval_seconds,
            local_tempo_bpm=projection.local_tempo_bpm,
            stable_beat_interval_seconds=projection.stable_beat_interval_seconds,
            stable_tempo_bpm=projection.stable_tempo_bpm,
            average_tempo_bpm=(timeline.average_tempo_bpm if timeline is not None else 0.0),
            phase_origin_seconds=(timeline.phase_origin_seconds if timeline is not None else 0.0),
            rhythm_active_from_seconds=(
                timeline.rhythm_active_from_seconds if timeline is not None else 0.0
            ),
            confidence=timeline.confidence if timeline is not None else 0.0,
            provisional=timeline.provisional if timeline is not None else False,
            backend_id=timeline.backend_id if timeline is not None else self._backend.backend_id,
            cache_status=cache_status or self._state.cache_status,
            motion_v1_scale=motion_scale,
            visual_position_seconds=position,
            visual_seek_generation=self._visual_seek_generation,
            visual_projection_generation=self._visual_projection_generation,
            visual_calibration_available=motion is not None and self._online_lease is None,
            visual_rate=calibration.rate,
            visual_parity=calibration.parity,
            beat_phase_offset_ms=calibration.phase_ms,
            av_sync_offset_ms=calibration.av_ms,
            analysis_version=timeline.analysis_version if timeline is not None else self._state.analysis_version,
        )

    def _publish(self, state: RhythmPlaybackState) -> None:
        if self._closed or state == self._state:
            return
        self._state = state
        for listener in tuple(self._listeners):
            try:
                listener(state)
            except (RuntimeError, TypeError, ValueError):
                LOGGER.exception("Rhythm-analysis listener failed")
