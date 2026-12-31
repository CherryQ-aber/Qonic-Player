"""Fit an offline grid from observations, separating pulse from meter and visual rate."""
from dataclasses import asdict, dataclass, replace
from math import ceil, floor
from statistics import median
import time

import numpy as np

from .beat_timeline import BeatTimeline

VERSION = "0.2.1"
WINDOW = 10.0
MIN_PERIOD, MAX_PERIOD = .265, 1.15
MATCH = .055


@dataclass(frozen=True)
class Fit:
    origin: float
    period: float
    support: float
    count: int
    p50: float
    p95: float
    drift_ms_per_minute: float
    coverage: float
    periodicity: float

    def report(self):
        return {"resolved_bpm": 60 / self.period, "period_seconds": self.period,
                "phase_origin_seconds": self.origin, "phase_residual_p50_ms": self.p50,
                "phase_residual_p95_ms": self.p95, "estimated_phase_drift": self.drift_ms_per_minute,
                "supporting_beat_count": self.count, "observation_support": self.support,
                "slot_coverage": self.coverage, "dsp_periodicity": self.periodicity}


@dataclass(frozen=True)
class Point:
    timestamp_seconds: float
    beat_index: int
    origin: str
    reliability: float
    observation_seconds: float | None = None
    bar_index: int | None = None
    beat_in_bar: int | None = None


@dataclass(frozen=True)
class Grid:
    grid_type: str
    tempo_candidates: tuple
    tempo_segments: tuple
    phase_anchors: tuple
    metrical_levels: tuple
    beats: tuple[Point, ...]
    resolved_downbeats: tuple[float, ...]
    reliability_regions: tuple
    diagnostics: dict

    @property
    def timeline(self):
        return BeatTimeline(tuple(p.timestamp_seconds for p in self.beats), self.resolved_downbeats)

    def payload(self, audio_hash, model="final0", processor="dbn"):
        return {
            "schema_version": 1, "resolver_version": VERSION, "source_audio_sha256": audio_hash,
            "source_model": model, "source_postprocessor": processor, "grid_type": self.grid_type,
            "tempo_candidates": self.tempo_candidates, "tempo_segments": self.tempo_segments,
            "phase_anchors": self.phase_anchors, "metrical_levels": self.metrical_levels,
            "resolved_beats": [asdict(point) for point in self.beats],
            "resolved_downbeats": self.resolved_downbeats, "reliability_regions": self.reliability_regions,
            "diagnostics": self.diagnostics, "manual_overrides": None,
        }


def residual(times, origin, period):
    return (times - origin + period / 2) % period - period / 2


def fitted(times, origin, period, evidence):
    for _ in range(5):
        indices = np.rint((times - origin) / period)
        error = times - (origin + indices * period)
        mask = abs(error) <= min(.082, period * .18)
        if np.count_nonzero(mask) < 6 or np.ptp(indices[mask]) < 4:
            return None
        slope, intercept = np.polyfit(indices[mask], times[mask], 1)
        if not MIN_PERIOD <= slope <= MAX_PERIOD or abs(slope / period - 1) > .025:
            return None
        origin, period = float(intercept), float(slope)
    error = residual(times, origin, period)
    good = abs(error) <= min(MATCH, period * .14)
    if np.count_nonzero(good) < 6:
        return None
    indices = np.unique(np.rint((times[good] - origin) / period))
    p50, p95 = np.percentile(abs(error[good]) * 1000, (50, 95))
    # Drift uses separated block residual medians, on an already aligned integer grid.
    centers, offsets = [], []
    for block in np.array_split(np.flatnonzero(good), 8):
        if len(block) >= 3:
            centers.append(np.median(times[block]))
            offsets.append(np.median(error[block]))
    drift = np.polyfit(centers, offsets, 1)[0] * 60000 if len(centers) >= 3 else 0
    return Fit(origin % period, period, float(good.mean()), len(indices), float(p50), float(p95),
               float(drift), float(len(indices) / (indices[-1] - indices[0] + 1)),
               evidence.periodicity(period) if evidence is not None else 0.0)


def candidate_periods(windows, evidence):
    seeds = []
    for part in windows:
        gaps = np.diff(part)
        if len(gaps) < 5:
            continue
        for width in (1, 4, 8):
            if len(part) <= width:
                continue
            values = (part[width:] - part[:-width]) / width
            seeds.append(float(np.median(values)))
    if evidence is not None:
        seeds.extend(evidence.tempo_seeds())
    reduced = []
    for seed in sorted(seeds):
        if all(abs(seed - x) > .013 * x for x in reduced):
            reduced.append(seed)
    return sorted({round(seed * multiple, 5) for seed in reduced for multiple in (.5, 1, 2)
                   if MIN_PERIOD <= seed * multiple <= MAX_PERIOD})


def period_fits(times, seeds, evidence, search=0.035):
    if len(times) < 7:
        return []
    fits = []
    span = float(np.ptp(times))
    for seed in seeds:
        hz = 1 / seed
        count = max(15, min(450, ceil(2 * search * hz * max(1, span) * 4)))
        frequencies = np.linspace(hz * (1-search), hz * (1+search), count)
        spectra = np.exp(2j * np.pi * np.outer(frequencies, times)).mean(axis=1)
        i = int(np.argmax(abs(spectra)))
        trial = 1 / frequencies[i]
        fit = fitted(times, np.angle(spectra[i]) * trial / (2*np.pi), trial, evidence)
        if fit is None or any(abs(fit.period - f.period) < .0025 * f.period for f in fits):
            continue
        fits.append(fit)
    return fits


def local_fit(times):
    gaps = np.diff(times)
    gaps = gaps[(gaps >= MIN_PERIOD) & (gaps <= MAX_PERIOD)]
    if len(gaps) < 6:
        return None
    seed = float(np.median(gaps))
    fits = period_fits(times, [seed], None, search=.045)
    return fits[0] if fits and fits[0].support >= .76 and fits[0].coverage >= .76 else None


def stable_runs(windows, evidence):
    runs = []
    for start, end, rows, fit in windows:
        if fit is None:
            continue
        if runs:
            previous = runs[-1]
            last = previous[-1][3]
            if (start == previous[-1][1] and abs(last.period / fit.period - 1) <= .008
                    and abs(residual(start - residual(start, fit.origin, fit.period),
                                     last.origin, last.period)) <= .078):
                previous.append((start, end, rows, fit))
                continue
        runs.append([(start, end, rows, fit)])
    result = []
    for run in runs:
        if len(run) < 2:
            continue
        selected = np.concatenate([piece[2] for piece in run])
        seed = median([piece[3].period for piece in run])
        fits = period_fits(selected, [seed], evidence, .014)
        if fits and fits[0].support >= .78:
            result.append((run[0][0], run[-1][1], fits[0]))
    return result


def observations_in_window(times, lo, hi):
    return times[(times >= lo) & (times < hi)]


def make_regions(windows, fitter, evidence, adaptive=False):
    result = []
    for lo, hi, rows, local in windows:
        fit = fitter((lo + hi)/2)
        scores = evidence.phase(fit.origin, fit.period, lo, hi) if fit and evidence is not None else None
        phase_support = float(np.mean(abs(residual(rows, fit.origin, fit.period)) <= MATCH)) if fit and len(rows) else 0.0
        half = float(np.mean(abs(residual(rows, fit.origin + fit.period / 2, fit.period)) <= MATCH)) if fit and len(rows) else 0.0
        competing = bool(scores and all(pair[1] > max(.14, pair[0] * 1.55) for pair in scores.values()))
        alternatives = half >= .32 and half >= phase_support * .70
        if fit:
            phase_quality = min(1.0, phase_support + .05)
            if competing or alternatives:
                phase_quality = min(.44, phase_quality)
            tempo_quality = max(.52, fit.support)
        elif not adaptive and len(rows) >= 7:
            gaps = np.diff(rows)
            tempo_quality = .72 if np.mean((gaps > .20) & (gaps < .85)) >= .88 else .38
            phase_quality = .72 if tempo_quality >= .7 else .34
        else:
            tempo_quality, phase_quality = .30, .30
        if len(rows) < 5:
            phase_quality = min(phase_quality, .30)
        observation_quality = phase_quality
        if fit:
            matched = rows[abs(residual(rows, fit.origin, fit.period)) <= MATCH]
            slots = len(np.unique(np.rint((matched - fit.origin) / fit.period)))
            observation_quality = min(phase_quality, slots * fit.period / (hi - lo))
        conflict = bool(fit and len(rows) >= 5 and (competing or alternatives))
        supported = observation_quality >= .55 and len(rows) >= 5
        state = "conflict" if conflict else "supported" if supported or (not fit and phase_quality >= .55) else "absent"
        if fit and not conflict:
            phase_quality = max(phase_quality, fit.support)
        result.append({
            "start_seconds": lo, "end_seconds": hi, "tempo_reliability": tempo_quality,
            "beat_phase_reliability": phase_quality, "metrical_level_reliability": None,
            "bar_phase_reliability": None, "observation_count": len(rows),
            "observation_reliability": observation_quality, "evidence_state": state,
            "grid_support": phase_support if fit else None, "half_phase_support": half if fit else None,
            "phase_candidates_seconds": [fit.origin, (fit.origin + fit.period / 2) % fit.period] if fit else [],
            "dsp_aligned_vs_half_offset": scores, "phase_conflict": bool(competing or alternatives),
            "observed_bpm": 60 / float(np.median(np.diff(rows))) if len(rows) > 2 else None,
        })
    return result


def region_at(regions, t):
    return regions[min(len(regions)-1, max(0, int(t / WINDOW)))] if regions else None


def match_index(values, t):
    i = int(np.searchsorted(values, t))
    if i == 0:
        return 0
    if i == len(values) or t - values[i-1] <= values[i] - t:
        return i - 1
    return i


def materialize(times, ranges, regions, duration):
    rows = []
    for lo, hi, fit in ranges:
        if fit is None:
            for t in observations_in_window(times, lo, hi):
                if not rows or t - rows[-1][0] >= .12:
                    q = region_at(regions, t)["beat_phase_reliability"]
                    rows.append((float(t), "observed" if q >= .55 else "uncertain", q, float(t)))
            continue
        first = ceil((lo - fit.origin) / fit.period)
        last = floor((min(hi - 1e-9, duration) - fit.origin) / fit.period)
        for i in range(first, last + 1):
            t = fit.origin + i * fit.period
            k = match_index(times, t)
            nearest = float(times[k])
            q = region_at(regions, t)["beat_phase_reliability"]
            matched = abs(nearest - t) <= MATCH
            provenance = ("observed" if abs(nearest-t) < 1e-7 else "aligned" if matched else "inferred")
            if rows and t - rows[-1][0] < .16:
                if rows[-1][1] in ("observed", "uncertain"):
                    rows.pop()
                else:
                    continue
            rows.append((t, provenance, q, nearest if matched else None))
    return tuple(Point(t, i, source, q, observed) for i, (t, source, q, observed) in enumerate(rows))


def assign_bars(points, downbeats, evidence=None):
    t = np.asarray([p.timestamp_seconds for p in points])
    if len(t) < 8:
        return points, (), {"meter": None, "offset": None, "score": 0.0, "candidates": []}
    votes = []
    for beat in downbeats:
        i = match_index(t, beat)
        if abs(t[i] - beat) <= .067 and points[i].reliability >= .55:
            votes.append(i)
    votes = np.unique(votes)
    if len(votes) < 8:
        return points, (), {"meter": None, "offset": None, "score": 0.0, "candidates": []}
    consecutive = np.diff(votes)
    candidates = []
    for meter in (2, 3, 4, 5, 6, 7):
        counts = np.bincount(votes % meter, minlength=meter)
        for offset, count in enumerate(counts):
            agreement = count / len(votes)
            step_support = np.mean(consecutive == meter)
            score = .65 * agreement + .35 * step_support
            accent = 0.0
            if evidence is not None and meter in (3,4,5,6,7) and len(evidence.low):
                is_bar = np.arange(len(t)) % meter == offset
                envelope_time = np.arange(len(evidence.low)) * evidence.step
                energy = np.max(np.interp(t[:, None] + [-.02, 0, .02], envelope_time, evidence.low), axis=1)
                accent = float(np.mean(energy[is_bar]) - np.mean(energy[~is_bar]))
                score = min(1.0, score + .04 * max(0, min(1, accent)))
            candidates.append({"meter": meter, "offset": offset, "score": float(score),
                               "agreement": float(agreement), "step_support": float(step_support),
                               "low_accent_difference": accent})
    candidates.sort(key=lambda row: row["score"], reverse=True)
    best = candidates[0]
    margin = best["score"] - candidates[1]["score"]
    report = {**best, "margin": margin, "votes": len(votes), "candidates": candidates}
    if best["agreement"] < .70 or best["score"] < .62 or margin < .075:
        return points, (), {**report, "meter": None, "offset": None}
    meter, offset = best["meter"], best["offset"]
    bad_ranges = set()
    for window in np.unique(np.floor(t[votes] / WINDOW)):
        local = votes[np.floor(t[votes] / WINDOW) == window]
        if len(local) >= 3:
            # Downbeats on every second bar do not identify which intervening beat is a bar head.
            on_phase = np.mean(local % meter == offset)
            direct_stride = np.mean(np.diff(local) == meter)
            if on_phase < .6 or direct_stride < .5:
                bad_ranges.add(int(window))
    typed = tuple(replace(p, bar_index=(i-offset)//meter, beat_in_bar=(i-offset)%meter + 1)
                  if p.reliability >= .55 and int(p.timestamp_seconds / WINDOW) not in bad_ranges else p
                  for i,p in enumerate(points))
    return typed, tuple(p.timestamp_seconds for p in typed if p.beat_in_bar == 1), {
        **report, "withheld_windows": sorted(bad_ranges)}


def terminal_change(rows, fit, evidence):
    """Require persistent incompatible pulse spacing or independent phase confirmation."""
    if len(rows) < 7:
        return False
    gaps = np.diff(rows)
    # Metrical multiples and isolated boundary outliers do not establish a new tempo.
    ratio = gaps / fit.period
    multiples = np.array([.5, 1., 2., 3., 4.])
    incompatible = np.min(abs(ratio[:, None] / multiples - 1), axis=1) > .075
    for start in range(len(gaps) - 5):
        block = gaps[start:start+6]
        if incompatible[start:start+6].all() and np.ptp(block) < .18 * np.median(block):
            return True
    other = local_fit(rows)
    if other and evidence is not None:
        scores = evidence.phase(other.origin, other.period, rows[0], rows[-1])
        shifted = abs(residual(rows[-1] - residual(rows[-1], other.origin, other.period),
                               fit.origin, fit.period)) > MATCH * 2
        return shifted and bool(scores) and all(a > max(.14, b * 1.55) for a,b in scores.values())
    return False


def prefer_slower_triplet(candidates):
    """Break a near tie only when both occupancy and audio favor the slower pulse."""
    if len(candidates) < 2:
        return False
    fast, slow = candidates[:2]
    return (
        fast["slot_coverage"] < .45 and slow["slot_coverage"] >= .80
        and slow["observation_support"] >= .80 and slow["supported_window_fraction"] >= .80
        and abs(fast["resolved_bpm"] - 3 * slow["resolved_bpm"]) <= .015 * slow["resolved_bpm"]
        and 0 <= fast["score"] - slow["score"] <= .01
        and slow["dsp_periodicity"] >= .15
        and slow["dsp_periodicity"] - fast["dsp_periodicity"] >= .10
    )


def resolve(raw, duration, evidence=None):
    start = time.perf_counter()
    times = np.asarray(raw.beats)
    windows = []
    for lo in np.arange(0, duration, WINDOW):
        hi = min(float(lo + WINDOW), duration)
        part = observations_in_window(times, lo, hi)
        windows.append((float(lo), hi, part, local_fit(part)))
    seeds = candidate_periods([w[2] for w in windows], evidence)
    fits = period_fits(times, seeds, evidence)
    ranked = []
    for f in fits:
        eligible = [w[2] for w in windows if len(w[2]) >= 5]
        fraction = (sum(np.mean(abs(residual(w, f.origin, f.period)) < MATCH) >= .65 for w in eligible)
                    / max(1, len(eligible)))
        # Coverage penalizes always doubling an otherwise equally compatible pulse.
        score = .66*f.support + .26*fraction + .075*f.coverage + .045*f.periodicity
        ranked.append((score, fraction, f))
    ranked.sort(key=lambda item: item[0], reverse=True)
    best = ranked[0][2] if ranked else None
    runs = stable_runs(windows, evidence)
    structure = []
    for (lo, hi, left), (next_lo, next_hi, right) in zip(runs, runs[1:]):
        ratio = left.period / right.period
        boundary = (hi + next_lo) / 2
        nearest_on_left = boundary - residual(boundary, left.origin, left.period)
        left_rows = observations_in_window(times, lo, hi)
        right_rows = observations_in_window(times, next_lo, next_hi)
        shared_support = (min(float(np.mean(abs(residual(part, best.origin, best.period)) <= MATCH))
                              for part in (left_rows, right_rows)) if best else 0.0)
        shift = float(residual(nearest_on_left, right.origin, right.period))
        tempo_change = min(abs(ratio-x) for x in (.5,1,2)) > .028 and shared_support < .80
        phase_reset = abs(ratio-1) <= .008 and abs(shift) > .13 and shared_support < .80
        if tempo_change or phase_reset:
            structure.append({"type": "tempo_change" if tempo_change else "phase_reset_candidate",
                              "boundary_range_seconds": [hi, next_lo],
                              "period_ratio": ratio, "shared_fixed_grid_support": shared_support,
                              "anchor_delta_seconds_at_boundary": shift,
                              "left_dsp_periodicity": left.periodicity,
                              "right_dsp_periodicity": right.periodicity})

    kind = "adaptive"
    ranges = [(0, duration, None)]
    if best and best.support >= .70 and ranked[0][1] >= .76 and not structure and len([w for w in windows if len(w[2]) >= 5]) >= 2:
        ranges = [(0, duration, best)]
        kind = "fixed"
    elif len(runs) >= 2 and structure:
        kind = "segmented"
        ranges = []
        cursor = 0.0
        for lo, hi, f in runs:
            if lo > cursor:
                ranges.append((cursor, lo, None))
            ranges.append((lo, hi, f))
            cursor = hi
        if cursor < duration:
            ranges.append((cursor, duration, None))

    if kind == "segmented":
        for i, (lo, hi, fit) in enumerate(ranges[1:-1], 1):
            left, right = ranges[i-1][2], ranges[i+1][2]
            if fit or not left or not right:
                continue
            # Bridge a dropout only when both fits predict the same slots at both edges.
            if abs(left.period / right.period - 1) < .008 and all(
                abs(residual(t - residual(t, right.origin, right.period), left.origin, left.period)) < MATCH
                for t in (lo, hi)
            ) and not terminal_change(observations_in_window(times, lo, hi), left, evidence):
                ranges[i] = (lo, hi, left)
    if kind == "segmented" and ranges[-1][2] is None:
        lo, hi, fit = ranges[-2]
        if fit and not terminal_change(observations_in_window(times, hi, duration), fit, evidence):
            ranges[-2:] = [(lo, duration, fit)]
    elif kind == "fixed" and runs:
        # A short but coherent new tempo may not span two complete analysis windows.
        lo, hi, fit = runs[-1]
        if hi < duration and terminal_change(observations_in_window(times, hi, duration), fit, evidence):
            kind = "segmented"
            ranges = [(0, hi, fit), (hi, duration, None)]

    candidates = tuple({**f.report(), "score": score, "supported_window_fraction": fraction}
                       for score, fraction, f in ranked[:12])
    # Preserve structural decisions and raw scores. Only replace a final fixed grid.
    if kind == "fixed" and prefer_slower_triplet(candidates):
        best = ranked[1][2]
        ranges = [(0, duration, best)]
        candidates = (candidates[1], candidates[0], *candidates[2:])

    def fitter(t):
        return next((f for lo, hi, f in ranges if lo <= t < hi), None)

    regions = make_regions(windows, fitter, evidence, adaptive=kind == "adaptive")
    points = materialize(times, ranges, regions, duration) if len(times) >= 2 else ()
    points, down, meter = assign_bars(points, raw.downbeats, evidence) if kind != "adaptive" else (
        points, (), {"meter": None, "offset": None, "score": 0.0, "candidates": []})
    segments, anchors = [], []
    for lo, hi, f in ranges:
        segment = {"start_seconds": lo, "end_seconds": hi,
                   "type": "fixed" if f else "observed_transition" if kind=="segmented" else "adaptive"}
        if f:
            segment.update(f.report())
            first = f.origin + ceil((lo-f.origin)/f.period)*f.period
            anchors.append({"timestamp_seconds": first, "origin_seconds": f.origin,
                            "period_seconds": f.period})
        else:
            knots = [p.timestamp_seconds for p in points if lo <= p.timestamp_seconds < hi]
            # Elapsed BPM measured over real adjacent markers; no assumed ramp.
            segment["tempo_knots"] = [[(a+b)/2, 60/(b-a)] for a,b in zip(knots, knots[1:])]
        segments.append(segment)

    distribution = {}
    for region in regions:
        f = fitter((region["start_seconds"] + region["end_seconds"])/2)
        observed = region["observed_bpm"]
        if f and observed:
            ratio = observed / (60/f.period)
            level = min((.5, 2/3, 1, 1.5, 2), key=lambda x: abs(np.log(ratio/x)))
            if abs(ratio / level - 1) <= .085 and (region["grid_support"] or 0) >= .55:
                region["metrical_level"] = level
                distribution[level] = distribution.get(level, 0) + (
                    region["end_seconds"] - region["start_seconds"])
                region["metrical_level_reliability"] = min(.93, region["grid_support"])
        region["bar_phase_reliability"] = (
            meter["score"] if meter["meter"] and int(region["start_seconds"]/WINDOW)
            not in meter.get("withheld_windows", ()) and region["beat_phase_reliability"] >= .55 else 0.0
        )
    levels = tuple({"ratio": level, "supporting_window_seconds": duration}
                   for level, duration in sorted(distribution.items()))
    matched = {p.observation_seconds for p in points if p.observation_seconds is not None}
    diagnostics = {
        "raw_beats": len(raw.beats), "raw_downbeats": len(raw.downbeats), "grid_beats": len(points),
        "inferred": sum(p.origin == "inferred" for p in points),
        "uncertain": sum(p.origin == "uncertain" for p in points),
        "rejected_observations": len(times)-len(matched), "bar": meter,
        "base_tempo": 60/best.period if kind=="fixed" else None,
        "base_layer_is_production_tempo_certified": False, "selected_visual_level": 1,
        "metrical_ambiguity": any(s["ratio"] != 1 for s in levels),
        "structural_events": structure,
        "analysis_seconds": time.perf_counter() - start,
    }
    return Grid(kind, candidates, tuple(segments), tuple(anchors), levels, points, down, tuple(regions), diagnostics)


def manual_grid(grid, duration, bpm, lock, bar_shift, meter_override=0):
    automatic = grid.timeline
    beats = automatic.beats
    if lock and beats and 30 <= bpm <= 300:
        period = 60 / bpm
        # Keep the automatic anchor, or the first available beat for an adaptive input.
        anchor = beats[0]
        beats = tuple(anchor + i * period for i in range(floor((beats[-1]-anchor)/period) + 1)
                      if anchor + i*period <= duration)
    bar = grid.diagnostics["bar"]
    meter = meter_override or bar["meter"]
    if not meter:
        return BeatTimeline(beats, ())
    offset = ((bar["offset"] or 0) + bar_shift) % meter
    return BeatTimeline(beats, tuple(t for i, t in enumerate(beats) if i % meter == offset))
