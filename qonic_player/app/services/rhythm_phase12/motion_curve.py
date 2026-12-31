"""Scale curve and interval safety policy."""
from dataclasses import dataclass
import math

MIN_PERIOD = 0.120
MAX_PERIOD = 1.800
EDGE_FADE = 0.060


@dataclass(frozen=True)
class MotionParameters:
    strength: float = 1.0
    pre_ms: float = 60.0
    primary: float = 0.062
    impact: float = 0.023
    impulse_ms: float = 90.0
    recovery_beats: float = 2.0


@dataclass(frozen=True)
class MotionSample:
    scale: float
    previous: float | None
    following: float | None
    period: float | None
    phase: float | None
    guarded: bool


def reference_scale(elapsed_ms, period_ms, parameters=MotionParameters(), gain=1.0, *, pre_only=False):
    """Use the specified local period and exact v1 equation inside valid spans."""
    lead = period_ms - elapsed_ms
    q = 1 - lead / parameters.pre_ms if parameters.pre_ms > 0 else 0.0
    prep = 1 - (1 - min(1.0, q)) ** 2 if q > 0 else 0.0
    p = elapsed_ms / period_ms
    recovery = 0.0 if pre_only else max(0.0, 1.0 - p / parameters.recovery_beats) ** 5
    impulse = 0.0 if pre_only else math.exp(-elapsed_ms / parameters.impulse_ms)
    return 1 - parameters.strength * gain * (
        parameters.primary * max(prep, recovery) + parameters.impact * impulse)


def valid(period):
    return MIN_PERIOD <= period <= MAX_PERIOD


def sample(timeline, time, parameters=MotionParameters(), gain=1.0):
    pair = timeline.at(time)
    previous, following, index = pair.previous, pair.following, pair.index
    beats = timeline.beats
    if len(beats) < 2:
        return MotionSample(1.0, previous, following, None, None, True)
    if previous is None:
        period = beats[1] - beats[0]
        if not valid(period):
            return MotionSample(1.0, previous, following, period, None, True)
        progress = max(0.0, period - (following - time))
        scale = reference_scale(progress * 1000, period * 1000, parameters, gain, pre_only=True)
        return MotionSample(scale, previous, following, period, None, False)
    if following is None:
        period = beats[-1] - beats[-2]
        elapsed = time - previous
        if not valid(period):
            return MotionSample(1.0, previous, following, period, None, True)
        # Allow the last real beat to settle without planning a synthetic next beat.
        recovery = max(0.0, 1.0 - elapsed / (period * parameters.recovery_beats)) ** 5
        impulse = math.exp(-elapsed * 1000 / parameters.impulse_ms)
        scale = 1 - parameters.strength * gain * (parameters.primary * recovery + parameters.impact * impulse)
        return MotionSample(scale, previous, following, period, None, False)
    period = following - previous
    elapsed = time - previous
    if not valid(period):
        return MotionSample(1.0, previous, following, period, elapsed / period, True)
    if index > 0 and not valid(previous - beats[index - 1]):
        gain *= min(1.0, elapsed / EDGE_FADE)
    if index + 2 < len(beats) and not valid(beats[index + 2] - following):
        gain *= min(1.0, (following - time) / EDGE_FADE)
    return MotionSample(reference_scale(elapsed * 1000, period * 1000, parameters, gain),
                        previous, following, period, elapsed / period, False)


class FallbackGain:
    """Interpolate only the manual intensity, independently of musical position."""
    LEVELS = (1.0, 0.32, 0.0)
    duration = 0.2

    def __init__(self):
        self.previous = self.target = 1.0
        self.started = 0.0

    def at(self, now):
        u = max(0.0, min(1.0, (now - self.started) / self.duration))
        eased = u * u * (3 - 2 * u)
        return self.previous + (self.target - self.previous) * eased

    def set(self, mode, now):
        self.previous = self.at(now)
        self.target = self.LEVELS[mode]
        self.started = now
