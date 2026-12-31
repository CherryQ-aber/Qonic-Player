"""Sample the scale curve at playback time."""
from dataclasses import dataclass

from .beat_timeline import BeatTimeline
from .beat_grid_resolver import region_at
from .motion_curve import MotionParameters, sample
from .visual_beat_projection import project, shift_source, visual_position


# Playback uses a calibrated amplitude. The default curve is also available.
OSU_REFERENCE_PARAMETERS = MotionParameters(primary=0.020, impact=0.018)
ENHANCED_PARAMETERS = MotionParameters()


@dataclass(frozen=True)
class VisualCalibration:
    rate: float = 1.0
    parity: int = 0
    phase_ms: int = 0
    av_ms: int = 0

    def __post_init__(self):
        if (type(self.rate) not in (int, float) or self.rate not in (.5, 1, 2)
                or type(self.parity) is not int or self.parity not in (0, 1)
                or type(self.phase_ms) is not int or not -500 <= self.phase_ms <= 500
                or type(self.av_ms) is not int or not -300 <= self.av_ms <= 300):
            raise ValueError("Invalid visual calibration")


class MotionProjection:
    def __init__(self, timeline, *, rate=1.0, parity=0, phase_ms=0, av_ms=0,
                 parameters: MotionParameters = OSU_REFERENCE_PARAMETERS):
        self.calibration = VisualCalibration(rate, parity, phase_ms, av_ms)
        self.parameters = parameters
        self.duration = timeline.timeline_duration_seconds
        self.phase_ms = phase_ms
        self.av_ms = av_ms
        projected = project(shift_source(BeatTimeline(timeline.beat_times_seconds, ()), phase_ms),
                            rate, parity).timeline
        # Select parity before clipping markers outside the effective audio range.
        # Do not calibrate the reference curve twice.
        self.timeline = (projected if self.calibration == VisualCalibration() else
                         BeatTimeline(tuple(t for t in projected.beats
                                            if 0 <= t + av_ms / 1000 < self.duration), ()))
        self.regions = timeline.resolved_grid["reliability_regions"]
        self.adaptive_grid = timeline.resolved_grid.get("grid_type") == "adaptive"

    def clock_position(self, position):
        return visual_position(position, self.av_ms)

    def project_clock(self, clock, position):
        return clock.project_markers(self.timeline.beats, self.clock_position(position))

    def scale(self, position, active):
        if not active or not 0 <= position < self.duration:
            return 1.0
        visual_time = self.clock_position(position)
        source_time = visual_time - self.phase_ms / 1000
        a = region_at(self.regions, source_time - .10)
        b = region_at(self.regions, source_time + .10)

        def level(region):
            quality = min(region["tempo_reliability"], region["beat_phase_reliability"])
            # Adaptive means the fixed/segmented fit was withheld, not that
            # all observed beat timestamps are unusable. Reuse the existing
            # weak gain; sample() still rejects missing/invalid beat intervals.
            return 1.0 if quality >= .55 else .32 if quality >= .32 or self.adaptive_grid else 0.0

        gain = level(a)
        if a is not b:
            u = min(1.0, max(0.0, (source_time - b["start_seconds"] + .10) / .20))
            gain += (level(b) - gain) * (u*u*(3-2*u))
        return sample(self.timeline, visual_time, parameters=self.parameters, gain=gain).scale
