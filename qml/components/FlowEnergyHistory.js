// Smooth and transport the stereo energy history.
// Presentation-only. Input/output use the existing 96-position ring
// (right ascending, left descending). Each channel is processed separately.
.pragma library

var stepSeconds = 1 / 60

function zeros(n) {
    return Array(n).fill(0)
}
function state() {
    return {offset: 0, trail: [zeros(48), zeros(48)]}
}
function unit(v) {
    const n = Number(v)
    return Number.isFinite(n) ? Math.max(0, Math.min(1, n)) : 0
}
function ringIndex(channel, i) {
    return channel === 0 ? 95 - i : i
}
function wrap(i) {
    return (i % 48 + 48) % 48
}
function step(s, fast, slow, dt) {
    if (!Number.isFinite(dt) || dt <= 0 || dt > 0.25
            || fast.length !== 96 || slow.length !== 96)
        return zeros(96)
    s.offset = (s.offset + dt * 18) % 48
    const n = Math.floor(s.offset)
    const t = s.offset - n
    const release = Math.exp(-dt / 0.21)
    const result = zeros(96)
    for (let c = 0; c < 2; ++c) {
        const detail = zeros(48)
        for (let i = 0; i < 48; ++i) {
            const k = ringIndex(c, i)
            detail[i] = Math.max(0, unit(fast[k]) - unit(slow[k]))
        }
        const trail = s.trail[c]
        for (let i = 0; i < 48; ++i) {
            // Use the fractional np.roll direction.
            const shifted = detail[wrap(i - n)] * (1 - t)
                + detail[wrap(i - n - 1)] * t
            trail[i] = Math.max(shifted, (trail[i] + 0.028) * release - 0.028, 0)
        }
        for (let i = 1; i < 47; ++i) {
            const value = trail[i] * 0.5
                + 0.25 * (trail[wrap(i - 1)] + trail[wrap(i + 1)])
            result[ringIndex(c, i)] = value * (i === 1 || i === 46 ? 0.5 : 1)
        }
    }
    return result
}

// Bounded fixed-step integration, independent of the screen refresh rate.
// A live renderer can only reuse the latest available analysis snapshot;
// intervening PCM observations are unavailable.
function advance(s, remainder, dt, fast, slow) {
    if (!Number.isFinite(dt) || dt < 0 || dt > 0.25)
        return {reset: true, remainder: 0, art: []}
    if (fast.length !== 96 || slow.length !== 96)
        return {reset: true, remainder: 0, art: []}
    let time = remainder + dt
    let art = null
    let count = 0
    while (time + 1e-9 >= stepSeconds && count < 15) {
        art = step(s, fast, slow, stepSeconds)
        time -= stepSeconds
        ++count
    }
    return {reset: false, remainder: Math.max(0, time), art: art}
}
