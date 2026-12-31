"""Revocable, passive transport observation for an authorized activity stream."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from time import monotonic_ns

from qonic_extension_api.transport import Transport
from qonic_player.domain.media.track import Track
from qonic_player.domain.playback.state import PlaybackState
from qonic_player.playback.events import (
    AudioOutputDevicesChanged, PlaybackErrorOccurred, PlaybackFinished,
    PlaybackPositionChanged, PlaybackStateChanged, PlaybackTrackLoaded,
)


# Position observations are inexpensive. Only dispatch a checkpoint or a transition.
_CHECKPOINT_MS = 1_000
_FRESH_MS = 500
_MAX_COALESCED_MS = 1_500
_REORDER_MS = 180
_SAMPLE_BYTES = {"UInt8": 1, "Int16": 2, "Int32": 4, "Float": 4}


def _now() -> int:
    return monotonic_ns() // 1_000_000


def _wall() -> tuple[int, int]:
    clock = datetime.now(timezone.utc)
    offset = clock.astimezone().utcoffset()
    return int(clock.timestamp() * 1000), int(offset.total_seconds() // 60)


class TransportActivity:
    """Qt owner only. The observer never controls a player or waits for a consumer.

    The controller filters stale generations and emits a verified natural end
    *before* queue progression. Commands only erect barriers. They are never
    used as evidence for a start, resume, seek completion or natural end.
    """

    def __init__(self, controller, backend, emit: Callable[[Track, Transport], None]):
        self._controller = controller
        self._backend = backend
        self._emit = emit
        self._running = self._flow = self._finished = False
        self._gap_pending = False
        self._generation = self._seq = self._mark = 0
        self._last_position = self._position_time = self._sample_position = 0
        self._rate = 1_000
        self._onset = self._proof = self._target = None
        self._waiting = None
        self._decoded = False
        self._decoded_us = 0

    def start(self) -> None:
        if self._running:
            return
        self._running = True
        owner = self._controller
        try:
            owner.add_listener(self._observe)
            owner.add_seek_listener(self._accepted)
            owner.commands.add_listener(self._command)
            if hasattr(self._backend, "add_decoded_audio_listener"):
                self._backend.add_decoded_audio_listener(self._frame)
            self._bind()
            if owner.state is PlaybackState.PLAYING:
                self._begin("adopt")
        except BaseException:
            self.close()
            raise

    def close(self) -> None:
        if not self._running:
            return
        try:
            self.flush()
        finally:
            self._running = self._flow = False
            self._generation = 0
            self._target = self._proof = None
            owner = self._controller
            owner.remove_listener(self._observe)
            owner.remove_seek_listener(self._accepted)
            owner.commands.remove_listener(self._command)
            if hasattr(self._backend, "remove_decoded_audio_listener"):
                self._backend.remove_decoded_audio_listener(self._frame)

    def _bind(self) -> None:
        generation = self._controller.current_source_generation or 0
        if generation != self._generation:
            self._generation = generation
            self._flow = self._finished = self._gap_pending = False
            self._target = self._proof = None

    def current(self) -> Track | None:
        owner = self._controller
        now = _now()
        if (self._running and self._flow and self._proof is not None and self._waiting is None
                and now - self._proof <= _FRESH_MS and self._recent_position(now)
                and owner.state is PlaybackState.PLAYING
                and self._generation == owner.current_source_generation):
            return owner.current_track
        return None

    def _frame(self, frame) -> None:
        # Read only the shape of the buffer the existing visual pipeline receives.
        # No PCM, player method, transport dispatch or I/O on this callback.
        if self._flow and self._running and frame.source_generation == self._generation:
            now = _now()
            if self._proof is None:
                self._onset = now
            self._proof = now
            self._decoded = True
            stride = _SAMPLE_BYTES.get(frame.sample_format, 0) * frame.channel_count
            if stride and frame.sample_rate_hz > 0:
                self._decoded_us += len(frame.pcm) * 1_000_000 // (stride * frame.sample_rate_hz)

    def _speed(self) -> int:
        rate = getattr(self._backend, "get_playback_rate", None)
        return round(rate() * 1_000) if rate is not None else 1_000

    def _recent_position(self, now: int) -> bool:
        age = now - self._position_time
        # At 0.25x a valid first position may arrive after two decoded blocks
        # and ~800 ms. Permit sparse updates only with fresh independent proof.
        return (age <= _FRESH_MS or self._decoded and now - self._proof <= _FRESH_MS
                and age <= max(_FRESH_MS, min(1_500, 300_000 // self._rate)))

    def _send(self, action: str, now: int) -> None:
        owner = self._controller
        if (not self._running or not self._generation or owner.current_track is None
                or self._generation != owner.current_source_generation):
            return
        wall, offset = _wall()
        onset_delay = max(0, (self._onset or self._mark) - self._mark)
        self._onset = None
        self._mark = now
        self._sample_position = owner.position_ms
        self._seq += 1
        sample = Transport(action, now, wall, offset, self._generation,
                           owner.position_ms, owner.duration_ms, self._rate, self._seq,
                           self._decoded, self._decoded_us, onset_delay_ms=onset_delay)
        self._decoded, self._decoded_us = False, 0
        self._gap_pending = action == "gap"
        self._emit(owner.current_track, sample)

    def _begin(self, action: str = "play") -> None:
        owner = self._controller
        if (not self._running or self._flow or not self._generation
                or owner.state is not PlaybackState.PLAYING or self._target is not None):
            return
        self._rate = self._speed()
        if not 1 <= self._rate <= 32_000:
            return
        self._flow = True
        self._waiting = None
        self._finished = self._decoded = False
        self._proof = self._onset = None
        self._decoded_us = 0
        self._last_position = owner.position_ms
        self._position_time = _now()
        self._send(action, self._position_time)

    def _end(self, action: str) -> None:
        if not self._flow:
            return
        self._flow = False
        now = _now()
        if action != "gap" and (self._waiting is not None
                                or self._proof is not None and now - self._proof > _FRESH_MS):
            self._send("gap", now)
        self._waiting = None
        self._send(action, now)
        self._proof = None

    def flush(self) -> None:
        """Seal a checkpoint, for example before a confirmed scene change."""
        if self._flow:
            now = _now()
            if self._waiting is not None or self._proof is not None and now - self._proof > _FRESH_MS:
                self._end("gap")
            elif (self._proof is not None and self._proof > self._mark and now > self._mark
                  and self._controller.position_ms > self._sample_position):
                self._send("tick", now)

    def _command(self, command) -> None:
        if not self._running or command.source_generation != self._generation:
            return
        if command.action == "seek":
            self._target = command.position_ms
            self._end("seek")
        elif command.action == "stop":
            self._target = None
            self._finished = True
            self._end("stop")

    def _accepted(self, generation: int, _serial: int) -> None:
        if self._running and generation == self._generation:
            self._target = self._controller.accepted_seek_target_ms
            self._resume_seek()

    def _resume_seek(self, position_changed=False) -> None:
        # Qt can confirm synchronously inside setPosition or on a later update.
        tolerance = 500 if position_changed else 0
        if self._target is not None and abs(self._target - self._controller.position_ms) <= tolerance:
            self._target = None
            self._begin()

    def _coalesced(self, now, position, rate) -> bool | None:
        # After a busy GUI interval Qt can deliver a position first and then
        # the queued decoded blocks. Defer once, without pumping or blocking.
        # Never extend a gap on elapsed clock time or a final position alone.
        age = now - self._position_time
        distance = position - self._last_position
        if (rate != self._rate or not self._decoded_us or age > _MAX_COALESCED_MS
                or distance <= 0 or abs(distance * 1_000 - age * rate) > 125_000
                or self._waiting is not None and now - self._waiting > _REORDER_MS):
            return False
        moved = (position - self._sample_position) * 1_000
        if now - self._proof <= _REORDER_MS and abs(moved - self._decoded_us) <= 125_000:
            return True
        if self._waiting is None:
            self._waiting = now
        return None

    def _position(self) -> None:
        owner = self._controller
        if self._target is not None:
            self._resume_seek(position_changed=True)
            return
        if not self._flow:
            if not self._finished:
                self._begin()
            return
        now = _now()
        position = owner.position_ms
        rate = self._speed()
        step = position - self._last_position
        reachable = (now - self._position_time) * max(rate, self._rate) // 1_000 + 250
        verified = 0 <= step <= reachable
        if verified and (self._waiting is not None or not self._recent_position(now)):
            verified = self._coalesced(now, position, rate)
            if verified is None:
                return
        self._waiting = None
        if not verified:
            # A stale position can arrive after the current seek was already
            # confirmed. Isolate both edges before coalescing the next span.
            self._flow = False
            self._send("gap", now)
            self._begin()
            return
        if position > self._last_position:
            if self._proof is None:
                self._onset = now
            self._last_position = position
            self._position_time = self._proof = now
        if rate != self._rate:
            if not 1 <= rate <= 32_000:
                self._end("gap")
                return
            self._rate = rate
            self._send("rate", now)
        elif now - self._mark >= _CHECKPOINT_MS:
            self._send("tick", now)

    def _observe(self, event) -> None:
        if not self._running:
            return
        if isinstance(event, (PlaybackStateChanged, PlaybackTrackLoaded)):
            self._bind()
        if not self._generation:
            return
        if isinstance(event, PlaybackPositionChanged):
            self._position()
        elif isinstance(event, PlaybackFinished):
            if event.source_generation == self._generation and not self._finished:
                if self._waiting is not None:
                    # Seal the gap and the observed halt separately before
                    # confirming an end with no trustworthy tail coverage.
                    self._end("halt")
                if self._gap_pending:
                    # A scene flush may already have sealed the gap. Only a
                    # verified end can retire it, without adding tail coverage.
                    self._send("halt", _now())
                self._flow = False
                self._finished = True
                self._target = None
                self._send("finish", _now())
        elif isinstance(event, PlaybackErrorOccurred):
            if event.source_generation == self._generation:
                self._finished = True
                self._end("error")
        elif isinstance(event, AudioOutputDevicesChanged):
            self._end("device")
            self._begin()
        elif isinstance(event, PlaybackTrackLoaded):
            self._begin()
        elif isinstance(event, PlaybackStateChanged):
            state = event.current_state
            if state is PlaybackState.PLAYING:
                self._begin()
            elif state is PlaybackState.PAUSED:
                self._end("pause")
            elif state in (PlaybackState.BUFFERING, PlaybackState.LOADING):
                self._end("buffer")
            elif state is PlaybackState.ERROR:
                self._finished = True
                self._end("error")
            else:
                self._end("halt")
