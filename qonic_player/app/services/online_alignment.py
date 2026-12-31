"""Session-only audio landmarks. The original timeline and media digest are immutable."""
from dataclasses import dataclass, field
from io import BytesIO

import numpy as np
from mutagen import MutagenError
from mutagen.mp3 import MPEGFrame
import soundfile as sf

from .online_buffer import PAGE

RATE = 6000
MARGIN = RATE // 12


@dataclass(frozen=True, repr=False)
class Landmarks:
    duration: float
    windows: tuple = field(repr=False)


class _Samples:
    """Virtual input for libsndfile. Candidate probes are strictly page-limited."""
    def __init__(self, cache, cancel, disabled):
        self.cache, self.cancel, self.disabled = cache, cancel, disabled
        self.offset = 0
        self.extra = set()

    def tell(self):
        return self.offset

    def seek(self, offset, whence=0):
        self.offset = (0, self.offset, self.cache.size)[whence] + offset
        return self.offset

    def read(self, count):
        result = bytearray()
        while count > 0 and 0 <= self.offset < self.cache.size and not self.cancel.is_set():
            if self.disabled and self.disabled.is_set():
                break
            index, start = divmod(self.offset, PAGE)
            if index not in self.cache.pages:
                if index in self.extra or len(self.extra) >= 7:
                    break
                self.extra.add(index)
            data = self.cache.prime(index, self.cancel, optional=True)
            if not data:
                break
            piece = data[start:start+count]
            result.extend(piece)
            count -= len(piece)
            self.offset += len(piece)
        return bytes(result)


def _window(pcm, rate, start):
    mono = pcm.mean(axis=1)
    t = start + np.arange(RATE, dtype=np.float64)*rate/RATE
    if start < 0 or t[-1] >= len(mono) - 1:
        raise ValueError("Incomplete landmark")
    return np.interp(t, np.arange(len(mono)), mono).astype(np.float32)


def _cbr_sample(file, info, when):
    # MPEG-1 Layer III uses 1152 samples per frame. Start before the window
    # to fill the bit reservoir. Padding can move the sync byte by a few bytes.
    rate = info.sample_rate
    frame = int((when - .35) * rate / 1152)
    predicted = info.frame_offset + round(frame * 144 * info.bitrate / rate)
    file.seek(predicted - 8)
    raw = file.read(int(info.bitrate * 1.55 / 8))
    for pos in range(17):
        if len(raw) < pos+4 or raw[pos] != 255 or raw[pos+1] & 254 != 250:
            continue
        part = BytesIO(raw[pos:])
        header = MPEGFrame(part)
        if header.sample_rate != rate or header.bitrate != info.bitrate:
            continue
        part.seek(0)
        with sf.SoundFile(part) as clip:
            pcm = clip.read(int(1.45*rate), dtype="float32", always_2d=True)
        return _window(pcm, rate, when*rate - frame*1152)
    raise ValueError("No stable frame mapping")


def landmarks(cache, info, cancel, disabled=None):
    """Measure three distant sections. Never issue an analysis-only full fetch."""
    try:
        file = _Samples(cache, cancel, disabled)
        with sf.SoundFile(file) as audio:
            rate = audio.samplerate
            duration = audio.frames / rate
            if (duration < 12 or abs(duration - cache.source.spec.duration/1000) > .12
                    or rate != info.sample_rate or audio.channels != info.channels):
                return None
            clip = audio.read(4*rate, dtype="float32", always_2d=True)
            samples = [_window(clip, rate, 2*rate)]
            times = [int(duration * ratio) for ratio in (.4, .82)]
            if audio.format == "FLAC":
                for t in times:
                    audio.seek(t * rate)
                    samples.append(_window(audio.read(rate+1, dtype="float32", always_2d=True), rate, 0))
            elif audio.format == "MP3" and info.version == 1 and info.layer == 3:
                for t in times:
                    samples.append(_cbr_sample(file, info, t))
            else:
                return None
        return Landmarks(duration, tuple(samples))
    except (MutagenError, ValueError, RuntimeError, OSError, AttributeError, IndexError, EOFError):
        return None


def offset(reference, target):
    """Signed media delay in seconds. Ambiguous, drifting or silent matches fail closed."""
    if reference is None or target is None or abs(reference.duration - target.duration) > .085:
        return None
    shifts = []
    for a, b in zip(reference.windows, target.windows):
        a = a[MARGIN:-MARGIN].astype(np.float64)
        b = b.astype(np.float64)
        a -= a.mean()
        b -= b.mean()
        energy = np.r_[0., np.cumsum(b*b)]
        power = np.maximum(energy[len(a):] - energy[:-len(a)], 0.)
        if a @ a < .0001 or power.max() < .0001:
            return None
        scores = np.correlate(b, a, "valid") / np.sqrt(np.maximum((a @ a)*power, 1e-20))
        top = int(scores.argmax())
        others = scores[np.abs(np.arange(len(scores))-top) > RATE*.008]
        if not np.isfinite(scores).all() or scores[top] < .84 or scores[top] - others.max() < .035:
            return None
        shifts.append((top-MARGIN) / RATE)
    if len(shifts) != 3 or max(shifts)-min(shifts) > .003:
        return None
    return float(np.median(shifts))
