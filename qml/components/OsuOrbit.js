// Adapted from ppy/osu LogoVisualisation (MIT). See docs/osu/LICENCE.
.pragma library

function state() {
    const s = { offset: 0, until: 0, bars: [], x: [], y: [] }
    for (let i = 0; i < 200; ++i) {
        s.bars.push(0)
        s.x.push(Math.cos(i * Math.PI / 100))
        s.y.push(Math.sin(i * Math.PI / 100))
    }
    return s
}

function advance(s, dt, bins, enhanced) {
    dt = Math.max(0, Math.min(100, Number(dt) || 0))
    s.until -= dt
    if (s.until <= 0) {
        s.until = 50 + s.until % 50
        // Consume a genuine linear projection only; never reconstruct it
        // from 48 adaptive/perceptual display bands.
        if (bins.length >= 200) {
            for (let i = 0; i < 200; ++i) {
                const value = Number(bins[(i + s.offset) % 200])
                const v = Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0
                s.bars[i] = Math.max(s.bars[i], v * (enhanced ? 1 : 0.5))
            }
        }
        s.offset = (s.offset + 5) % 200
    }
    for (let i = 0; i < 200; ++i)
        s.bars[i] = Math.max(0, s.bars[i] - dt * 0.0024 * (s.bars[i] + 0.03))
}
