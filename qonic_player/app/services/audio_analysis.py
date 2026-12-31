from __future__ import annotations

from collections import deque
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import logging
import math
import threading
import time
from typing import Protocol

from PySide6.QtCore import QObject, QTimer, Qt, Signal, Slot

from qonic_player.app.controllers.playback_controller import PlaybackController
from qonic_player.app.services.stateful_audio_analyzer import (
    AnalysisFunction,
    StatefulAudioAnalyzer,
    analyze_decoded_audio_frame,
)
from qonic_player.app.services.pcm_analysis_window import (
    DecodedPcmWindowAssembler,
    TimedDecodedAudioFrame,
    pcm_block_seconds,
)
from qonic_player.domain.audio.decoded_audio import DecodedAudioFrame
from qonic_player.domain.audio.visual_analysis import VisualAnalysisState
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.playback.events import (
    PlaybackErrorOccurred,
    PlaybackEvent,
    PlaybackFinished,
    PlaybackStateChanged,
    PlaybackTrackLoaded,
)
from qonic_player.playback.interfaces.decoded_audio_observation import (
    DecodedAudioObservationPort,
)

LOGGER = logging.getLogger("qonic_player.audio_analysis")
VisualAnalysisListener = Callable[[VisualAnalysisState], None]


class AudioAnalysisService(Protocol):
    @property
    def state(self) -> VisualAnalysisState: ...

    def add_listener(self, listener: VisualAnalysisListener) -> None: ...

    def remove_listener(self, listener: VisualAnalysisListener) -> None: ...

    def close(self) -> None: ...


class InactiveAudioAnalysisService:
    """Neutral fallback used only where decoded observation is unavailable."""

    def __init__(self) -> None:
        self._state = VisualAnalysisState()
        self._listeners: list[VisualAnalysisListener] = []

    @property
    def state(self) -> VisualAnalysisState:
        return self._state

    def add_listener(self, listener: VisualAnalysisListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: VisualAnalysisListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def close(self) -> None:
        self._listeners.clear()


@dataclass(frozen=True, slots=True)
class _WorkerResult:
    analysis_generation: int
    source_generation: int
    state: VisualAnalysisState


class RealtimeAudioAnalysisService(QObject):
    """Session-owned decoded-PCM observer with bounded worker publication.

    A single worker processes consecutive PCM windows. Pace completed windows
    separately so a burst from a large decoder block survives until the next one.
    """

    _MAX_PLAYOUT_SECONDS = 0.100
    _PCM_GRACE_SECONDS = 0.500
    _worker_result_ready = Signal(object)

    def __init__(
        self,
        observation_port: DecodedAudioObservationPort,
        controller: PlaybackController,
        *,
        publish_hz: int = 60,
        analysis_window_samples: int = 4096,
        analysis_hop_seconds: float = 1.0 / 60.0,
        pending_window_limit: int = 16,
        analysis_function: AnalysisFunction = analyze_decoded_audio_frame,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        if publish_hz <= 0:
            raise ValueError("publish_hz must be positive")
        if pending_window_limit <= 0:
            raise ValueError("pending_window_limit must be positive")
        self._observation_port = observation_port
        self._controller = controller
        self._analysis_function = analysis_function
        self._publish_interval_seconds = 1.0 / publish_hz
        self._state = VisualAnalysisState()
        self._listeners: list[VisualAnalysisListener] = []
        self._lock = threading.Lock()
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qonic-analysis")
        self._window_assembler = DecodedPcmWindowAssembler(
            window_samples=analysis_window_samples,
            target_hop_seconds=analysis_hop_seconds,
        )
        self._pending_windows: deque[TimedDecodedAudioFrame] = deque()
        self._pending_window_limit = int(pending_window_limit)
        self._dropped_analysis_windows = 0
        self._maximum_pending_frame_count = 0
        self._decoded_callback_intervals: deque[float] = deque(maxlen=256)
        self._publish_intervals: deque[float] = deque(maxlen=256)
        self._last_decoded_callback_at: float | None = None
        self._last_visual_publish_at: float | None = None
        self._worker_in_flight = False
        self._analysis_generation = 0
        self._active_source_generation: int | None = controller.current_source_generation
        self._accepting_audio = controller.state in {
            PlaybackState.PLAYING,
            PlaybackState.BUFFERING,
        }
        self._analyzer = StatefulAudioAnalyzer(
            analysis_function,
            source_generation=self._active_source_generation,
        )
        # One 4608-sample block at 44.1 kHz yields six or seven 60 Hz windows.
        # Bound both memory and time independently of the worker's input queue.
        capacity = min(pending_window_limit, max(1, int(publish_hz * self._MAX_PLAYOUT_SECONDS)))
        self._pending_publish: deque[tuple[float, _WorkerResult]] = deque(maxlen=capacity)
        self._batch_limit = 1
        self._publish_timer = QTimer(self)
        self._publish_timer.setSingleShot(True)
        self._publish_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._publish_timer.timeout.connect(self._flush_publish)
        self._pcm_deadline: float | None = None
        self._pcm_timer = QTimer(self)
        self._pcm_timer.setSingleShot(True)
        self._pcm_timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._pcm_timer.timeout.connect(self._check_pcm_gap)
        self._next_publish_at = 0.0
        self._closed = False
        self._worker_result_ready.connect(
            self._on_worker_result, Qt.ConnectionType.QueuedConnection
        )
        observation_port.add_decoded_audio_listener(self._on_decoded_audio_frame)
        controller.add_listener(self._on_playback_event)
        controller.add_seek_listener(self._on_seek_accepted)

    @property
    def state(self) -> VisualAnalysisState:
        return self._state

    @property
    def diagnostic_snapshot(self) -> dict[str, int | float | bool]:
        with self._lock:
            decoded_median = _percentile(tuple(self._decoded_callback_intervals), 0.50)
            publish_median = _percentile(tuple(self._publish_intervals), 0.50)
            return {
                "worker_count": 1,
                "worker_in_flight": self._worker_in_flight,
                "pending_frame_count": len(self._pending_windows),
                "maximum_pending_frame_count": self._maximum_pending_frame_count,
                "pending_publish_count": len(self._pending_publish),
                "analysis_generation": self._analysis_generation,
                "dropped_analysis_windows": self._dropped_analysis_windows,
                "decoded_callback_hz": 1.0 / decoded_median if decoded_median else 0.0,
                "decoded_callback_interval_p50_ms": decoded_median * 1000.0,
                "decoded_callback_interval_p95_ms": _percentile(
                    tuple(self._decoded_callback_intervals), 0.95
                )
                * 1000.0,
                "visual_publish_effective_hz": (
                    1.0 / publish_median if publish_median else 0.0
                ),
                "visual_publish_interval_p50_ms": publish_median * 1000.0,
                "visual_publish_interval_p95_ms": _percentile(
                    tuple(self._publish_intervals), 0.95
                )
                * 1000.0,
                **self._window_assembler.diagnostic_snapshot,
            }

    def add_listener(self, listener: VisualAnalysisListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def remove_listener(self, listener: VisualAnalysisListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._clear_publication()
        self._controller.remove_listener(self._on_playback_event)
        self._controller.remove_seek_listener(self._on_seek_accepted)
        self._observation_port.remove_decoded_audio_listener(self._on_decoded_audio_frame)
        with self._lock:
            self._pending_windows.clear()
            self._window_assembler.reset()
            self._analysis_generation += 1
        self._listeners.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def _on_playback_event(self, event: PlaybackEvent) -> None:
        if self._closed:
            return
        if isinstance(event, PlaybackTrackLoaded):
            self._active_source_generation = event.source_generation
            self._reset_lifecycle(accepting_audio=False)
            return
        if isinstance(event, PlaybackStateChanged):
            if event.current_state in {PlaybackState.PLAYING, PlaybackState.BUFFERING}:
                self._accepting_audio = self._active_source_generation is not None
            elif event.current_state in {
                PlaybackState.PAUSED,
                PlaybackState.STOPPED,
                PlaybackState.ERROR,
            }:
                self._reset_lifecycle(accepting_audio=False)
            return
        if isinstance(event, PlaybackFinished):
            if event.source_generation == self._active_source_generation:
                self._reset_lifecycle(accepting_audio=False)
            return
        if isinstance(event, PlaybackErrorOccurred):
            if event.source_generation == self._active_source_generation:
                self._reset_lifecycle(accepting_audio=False)

    def _on_seek_accepted(self, source_generation: int, _seek_generation: int) -> None:
        if self._closed or source_generation != self._active_source_generation:
            return
        self._reset_lifecycle(
            accepting_audio=self._controller.state
            in {PlaybackState.PLAYING, PlaybackState.BUFFERING}
        )

    def _reset_lifecycle(self, *, accepting_audio: bool) -> None:
        self._accepting_audio = accepting_audio
        with self._lock:
            self._analysis_generation += 1
            self._pending_windows.clear()
            self._window_assembler.reset()
            self._analyzer = StatefulAudioAnalyzer(
                self._analysis_function,
                source_generation=self._active_source_generation,
            )
        self._clear_publication()
        self._publish_state(
            VisualAnalysisState.neutral(
                analysis_generation=self._analysis_generation,
                source_generation=self._active_source_generation,
            )
        )

    def _check_pcm_gap(self) -> None:
        if self._pcm_deadline is None or self._closed:
            return
        remaining = self._pcm_deadline - time.perf_counter()
        if remaining <= 0:
            # Qt can remain PLAYING during starvation. Invalidate analysis only,
            # including old worker output and samples straddling the gap.
            self._reset_lifecycle(accepting_audio=self._accepting_audio)
        elif not self._pcm_timer.isActive():
            self._pcm_timer.start(math.ceil(remaining * 1000))

    def _on_decoded_audio_frame(self, frame: DecodedAudioFrame) -> None:
        if (
            self._closed
            or not self._accepting_audio
            or frame.source_generation != self._active_source_generation
        ):
            return
        duration = pcm_block_seconds(frame)
        if duration <= 0:
            return
        # The first new input may arrive ahead of a delayed timer event.
        self._check_pcm_gap()
        callback_at = time.perf_counter()
        grace = max(self._PCM_GRACE_SECONDS, min(1.0, duration + 0.250))
        self._pcm_deadline = callback_at + grace
        if not self._pcm_timer.isActive() or self._pcm_timer.remainingTime() > math.ceil(grace * 1000):
            self._pcm_timer.start(math.ceil(grace * 1000))
        with self._lock:
            if self._last_decoded_callback_at is not None:
                self._decoded_callback_intervals.append(
                    callback_at - self._last_decoded_callback_at
                )
            self._last_decoded_callback_at = callback_at
            windows = self._window_assembler.feed(frame)
            if not windows:
                return
            # Small decoder blocks should never inherit a full large-block backlog.
            self._batch_limit = max(2, len(windows))
            for window in windows:
                if len(self._pending_windows) >= self._pending_window_limit:
                    self._pending_windows.popleft()
                    self._dropped_analysis_windows += 1
                self._pending_windows.append(window)
                self._maximum_pending_frame_count = max(
                    self._maximum_pending_frame_count,
                    len(self._pending_windows),
                )
            if self._worker_in_flight:
                return
            self._worker_in_flight = True
        self._executor.submit(self._process_latest_frame)

    def _process_latest_frame(self) -> None:
        with self._lock:
            timed_frame = self._pending_windows.popleft() if self._pending_windows else None
            analysis_generation = self._analysis_generation
            analyzer = self._analyzer
        if timed_frame is None:
            self._worker_result_ready.emit(None)
            return
        frame = timed_frame.frame
        try:
            state = analyzer.analyze(
                frame,
                analysis_generation=analysis_generation,
                timestamp_seconds=timed_frame.timestamp_seconds,
            )
        except Exception:
            LOGGER.exception("Decoded audio analysis failed; publishing neutral state")
            state = VisualAnalysisState.neutral(
                analysis_generation=analysis_generation,
                source_generation=frame.source_generation,
            )
        self._worker_result_ready.emit(
            _WorkerResult(analysis_generation, frame.source_generation, state)
        )

    @Slot(object)
    def _on_worker_result(self, result: object) -> None:
        if self._closed:
            return
        self._check_pcm_gap()
        with self._lock:
            self._worker_in_flight = False
        if isinstance(result, _WorkerResult) and (
            result.analysis_generation == self._analysis_generation
            and result.source_generation == self._active_source_generation
            and self._accepting_audio
        ):
            self._queue_publish(result)
        self._start_pending_worker_if_needed()

    def _start_pending_worker_if_needed(self) -> None:
        with self._lock:
            if self._closed or self._worker_in_flight or not self._pending_windows:
                return
            self._worker_in_flight = True
        self._executor.submit(self._process_latest_frame)

    def _clear_publication(self) -> None:
        self._pcm_timer.stop()
        self._pcm_deadline = None
        self._last_decoded_callback_at = None
        self._publish_timer.stop()
        self._pending_publish.clear()
        self._next_publish_at = 0.0

    def _queue_publish(self, result: _WorkerResult) -> None:
        # CPython 3.12 on Windows can quantize monotonic() to 15.625 ms.
        # Use the high-resolution monotonic clock for both pacing and diagnostics.
        now = time.perf_counter()
        self._pending_publish.append((now, result))
        while len(self._pending_publish) > self._batch_limit:
            self._pending_publish.popleft()
        if not self._publish_timer.isActive():
            if now >= self._next_publish_at:
                self._flush_publish()
            else:
                self._schedule_publish()

    def _schedule_publish(self) -> None:
        if self._pending_publish:
            delay = self._next_publish_at - time.perf_counter()
            self._publish_timer.start(max(1, math.ceil(delay * 1000)))

    def _flush_publish(self) -> None:
        self._check_pcm_gap()
        now = time.perf_counter()
        interval = self._publish_interval_seconds
        # Skip missed slots on a stalled GUI rather than replaying a burst.
        late = max(0.0, now - self._next_publish_at)
        missed = min(len(self._pending_publish) - 1, int(late / interval))
        for _ in range(missed):
            self._pending_publish.popleft()
        while self._pending_publish:
            queued, result = self._pending_publish.popleft()
            if now - queued > max(interval * 1.5, self._MAX_PLAYOUT_SECONDS):
                continue
            if (
                self._closed
                or result.analysis_generation != self._analysis_generation
                or result.source_generation != self._active_source_generation
                or not self._accepting_audio
            ):
                continue
            # Absolute deadlines avoid accumulating timer rounding on every frame.
            correction = min(late, interval * 0.5) if late < interval else 0.0
            self._next_publish_at = now + interval - correction
            self._publish_state(result.state)
            break
        self._schedule_publish()

    def _publish_state(self, state: VisualAnalysisState) -> None:
        if self._closed or state == self._state:
            return
        if state.analysis_active:
            published_at = time.perf_counter()
            with self._lock:
                if self._last_visual_publish_at is not None:
                    self._publish_intervals.append(
                        published_at - self._last_visual_publish_at
                    )
                self._last_visual_publish_at = published_at
        self._state = state
        for listener in tuple(self._listeners):
            try:
                listener(state)
            except (RuntimeError, TypeError, ValueError):
                LOGGER.exception("Visual-analysis listener failed")


def _percentile(values: tuple[float, ...], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, round((len(ordered) - 1) * fraction))
    return ordered[index]
