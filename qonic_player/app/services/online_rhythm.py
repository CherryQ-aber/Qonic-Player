"""Lease-bound input for the beat analysis worker."""
from dataclasses import dataclass, field
import json
from time import monotonic

from PySide6.QtCore import QProcess

from ...runtime import worker
from .online_limits import MAX_ANALYSIS_SECONDS, PAGE
from .rhythm_backend import RhythmAnalysisError
from .rhythm_phase12.backend import timeline_from_payload
from .rhythm_phase12.beat_timeline import MODEL_SHA
from ...domain.audio.rhythm import RHYTHM_ANALYSIS_VERSION
from ...domain.media.provider import StreamLease
from ...domain.media.managed import EncodedPages
from ...providers.recording_resources import ResourceGrant, verify_analysis


@dataclass(frozen=True, slots=True)
class OnlineAudioInput:
    lease: StreamLease = field(repr=False)
    grant: ResourceGrant
    seconds: int
    data: bytes | EncodedPages = field(repr=False)
    digest: str = field(repr=False)
    rate: int
    channels: int
    codec: str = "MP3"
    depth: int = 0
    signature: object = field(default=None, repr=False, compare=False)

    def identity(self, backend):
        return (self.lease.source, self.digest, self.seconds, self.rate, self.channels,
                self.codec, self.depth, "soundfile-f32-source-seconds-v2", MODEL_SHA["final0"],
                backend.backend_id, RHYTHM_ANALYSIS_VERSION)


def prepare(lease, delivery, seconds, metadata):
    return OnlineAudioInput(lease, delivery.grant, seconds, delivery.data, delivery.expected_sha256,
                            metadata["sample_rate_hz"], metadata["channels"],
                            metadata.get("codec", "MP3"), metadata.get("bit_depth", 0))


def verify(source):
    if not 0 < source.seconds <= MAX_ANALYSIS_SECONDS:
        raise ValueError("Invalid duration")
    verify_analysis(source.lease.source, source.grant, source.data, source.digest)


def analyze(backend, source, cancel):
    """Runs only on the full worker. Keep stdin open as a control channel."""
    verify(source)
    if cancel.is_set():
        raise RhythmAnalysisError("Analysis cancelled")
    started = monotonic()
    child = QProcess()
    child.setStandardErrorFile(QProcess.nullDevice())
    script = worker(__file__, "online_rhythm_worker")
    child.start(str(backend.interpreter), ["-I", "-B", str(script), str(backend.checkpoint),
                                           str(len(source.data)), str(source.seconds), "--pages"])
    result = bytearray()
    try:
        if not child.waitForStarted(5000):
            raise RhythmAnalysisError("Analysis worker unavailable")
        size = len(source.data)
        decoding = True
        while child.state() != QProcess.NotRunning:
            if cancel.is_set() or monotonic() - started > 300:
                raise RhythmAnalysisError("Analysis cancelled or timed out")
            if child.bytesToWrite():
                child.waitForBytesWritten(50)
            else:
                # PySide's waitForReadyRead holds the GIL here, starving the Qt
                # thread and access reviews. waitForFinished services both pipes.
                child.waitForFinished(4 if decoding else 50)
            result.extend(child.readAllStandardOutput().data())
            if len(result) > 4 * 1024**2:
                raise RhythmAnalysisError("Excessive analysis output")
            # The isolated decoder asks for one immutable page at a time. Once
            # its input closes, stdout contains only the ordinary JSON result.
            if decoding and result.startswith(b"@done\n"):
                del result[:6]
                decoding = False
            if decoding and result.startswith(b"@") and b"\n" in result:
                if len(result) > 8 or not result[1:-1].isdigit():
                    raise RhythmAnalysisError("Invalid analysis page")
                index = int(result[1:-1])
                start = index * PAGE
                if start >= size:
                    raise RhythmAnalysisError("Invalid analysis page")
                block = (source.data.parts[index] if isinstance(source.data, EncodedPages)
                         else source.data[start:start + PAGE])
                if len(block) != min(PAGE, size - start) or child.write(block) != len(block):
                    raise RhythmAnalysisError("Analysis pipe unavailable")
                result.clear()
        if child.exitCode() or decoding or not result or cancel.is_set():
            raise RhythmAnalysisError("Incomplete analysis")
    finally:
        if child.state() != QProcess.NotRunning:
            child.closeWriteChannel()
            if cancel.is_set():
                child.kill()
            if not child.waitForFinished(2500):
                child.kill()
                child.waitForFinished(2500)
    reply = json.loads(result)
    grid = reply["grid"]
    if (grid["source_audio_sha256"] != source.digest or reply["rate"] != source.rate
            or reply["channels"] != source.channels or reply["codec"] != source.codec
            or reply["depth"] != source.depth
            or abs(grid["audio_duration_seconds"] - source.seconds) > 1.1):
        raise RhythmAnalysisError("Decoded recording mismatch")
    timeline = timeline_from_payload(source.lease.source.queue_id, grid, monotonic()-started)
    return timeline, {name: reply[name] for name in ("cpu", "rate", "channels", "pcm_bytes")}
