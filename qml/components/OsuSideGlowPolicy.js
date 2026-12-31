// Qonic comfort adaptation of osu! MenuSideFlashes; see docs/osu/LICENCE.
.pragma library

function minimumBeatGap(intervalSeconds, enhanced) {
    const interval = Number(intervalSeconds)
    const base = enhanced ? 8 : 16
    // At faster tempos increase the beat gap in four-beat increments.
    return Number.isFinite(interval) && interval > 0
        ? Math.max(base, Math.ceil(7 / interval / 4) * 4) : base
}

function eligible(beat, previousBeat, intervalSeconds, enhanced) {
    if (!Number.isInteger(beat) || beat < 0 || beat % 4 !== 0) return false
    if (previousBeat < 0) return beat % (enhanced ? 8 : 16) === 0
    return beat - previousBeat >= minimumBeatGap(intervalSeconds, enhanced)
}

function peak(amplitude) {
    const a = Number(amplitude)
    if (!Number.isFinite(a)) return 0
    // No mandatory flash floor: quiet or silent channels stay dark.
    return 0.18 * Math.max(0, Math.min(1, (a - 0.25) / 0.75))
}

function envelope(age, peakValue, releaseMs) {
    const t = Math.max(0, Math.min(1, age / 200))
    if (age < 200) return peakValue * t * t * (3 - 2 * t)
    const p = Math.max(0, Math.min(1, (age - 200) / releaseMs))
    return peakValue * (1 - p * p * (3 - 2 * p))
}
