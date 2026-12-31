from __future__ import annotations

from dataclasses import dataclass
from statistics import median

from qonic_player.domain.audio.decoded_audio import DecodedAudioFrame


_BYTES_PER_SAMPLE = {
    "UInt8": 1,
    "Int16": 2,
    "Int32": 4,
    "Float": 4,
}


def pcm_block_seconds(frame: DecodedAudioFrame) -> float:
    """Only complete, supported PCM samples can extend the freshness deadline."""
    width = _BYTES_PER_SAMPLE.get(frame.sample_format, 0) * frame.channel_count
    if width <= 0 or frame.sample_rate_hz <= 0:
        return 0.0
    return (len(frame.pcm) // width) / frame.sample_rate_hz


@dataclass(frozen=True, slots=True)
class TimedDecodedAudioFrame:
    frame: DecodedAudioFrame
    timestamp_seconds: float


class DecodedPcmWindowAssembler:
    """Turn arbitrary decoder chunks into fixed overlapping analysis windows."""

    def __init__(
        self,
        *,
        window_samples: int = 4096,
        target_hop_seconds: float = 1.0 / 60.0,
        diagnostic_history_limit: int = 256,
    ) -> None:
        if window_samples < 8:
            raise ValueError("window_samples must be at least 8")
        if target_hop_seconds <= 0.0:
            raise ValueError("target_hop_seconds must be positive")
        self.window_samples = int(window_samples)
        self.target_hop_seconds = float(target_hop_seconds)
        self._diagnostic_history_limit = max(1, int(diagnostic_history_limit))
        self.reset()

    def reset(self) -> None:
        self._configuration: tuple[int, int, str, int] | None = None
        self._buffer = bytearray()
        self._hop_samples = 0
        self._next_window_end_sample = 0
        self._decoded_callback_count = 0
        self._analysis_window_count = 0
        self._decoded_frame_history: list[int] = []

    @property
    def diagnostic_snapshot(self) -> dict[str, int | float]:
        history = self._decoded_frame_history
        sample_rate = self._configuration[0] if self._configuration else 0
        channel_count = self._configuration[1] if self._configuration else 0
        return {
            "decoded_callback_count": self._decoded_callback_count,
            "decoded_buffer_frames_min": min(history) if history else 0,
            "decoded_buffer_frames_median": int(median(history)) if history else 0,
            "decoded_buffer_frames_max": max(history) if history else 0,
            "analysis_window_samples": self.window_samples,
            "analysis_hop_samples": self._hop_samples,
            "analysis_hop_ms": (
                self._hop_samples * 1000.0 / sample_rate if sample_rate else 0.0
            ),
            "analysis_effective_hz": (
                sample_rate / self._hop_samples if self._hop_samples else 0.0
            ),
            "analysis_window_count": self._analysis_window_count,
            "sample_rate_hz": sample_rate,
            "channel_count": channel_count,
        }

    def feed(self, frame: DecodedAudioFrame) -> tuple[TimedDecodedAudioFrame, ...]:
        bytes_per_sample = _BYTES_PER_SAMPLE.get(frame.sample_format)
        if (
            bytes_per_sample is None
            or frame.sample_rate_hz <= 0
            or frame.channel_count <= 0
            or not frame.pcm
        ):
            return ()
        bytes_per_frame = bytes_per_sample * frame.channel_count
        usable_bytes = len(frame.pcm) - (len(frame.pcm) % bytes_per_frame)
        if usable_bytes <= 0:
            return ()
        configuration = (
            frame.sample_rate_hz,
            frame.channel_count,
            frame.sample_format,
            frame.source_generation,
        )
        if configuration != self._configuration:
            self._configuration = configuration
            self._buffer.clear()
            self._hop_samples = max(
                1, round(frame.sample_rate_hz * self.target_hop_seconds)
            )
            self._next_window_end_sample = self.window_samples

        decoded_frames = usable_bytes // bytes_per_frame
        self._decoded_callback_count += 1
        self._decoded_frame_history.append(decoded_frames)
        del self._decoded_frame_history[: -self._diagnostic_history_limit]
        self._buffer.extend(frame.pcm[:usable_bytes])

        window_bytes = self.window_samples * bytes_per_frame
        hop_bytes = self._hop_samples * bytes_per_frame
        windows: list[TimedDecodedAudioFrame] = []
        while len(self._buffer) >= window_bytes:
            pcm = bytes(self._buffer[:window_bytes])
            windows.append(
                TimedDecodedAudioFrame(
                    DecodedAudioFrame(
                        pcm=pcm,
                        sample_rate_hz=frame.sample_rate_hz,
                        channel_count=frame.channel_count,
                        sample_format=frame.sample_format,
                        source_generation=frame.source_generation,
                    ),
                    self._next_window_end_sample / frame.sample_rate_hz,
                )
            )
            del self._buffer[:hop_bytes]
            self._next_window_end_sample += self._hop_samples
        self._analysis_window_count += len(windows)
        return tuple(windows)
