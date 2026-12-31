.pragma library

// A front owns the radius at contact. Never consult a subsequent disc scale.
// Only presentation time advances here. All contacts come from EchoMotion.
const capacity = 12
const travelTime = 2.55

function create() {
    return {fronts: [], radii: new Float64Array(capacity), weights: new Float64Array(capacity)}
}

function clear(s) {
    s.fronts.length = 0
    s.radii.fill(0)
    s.weights.fill(0)
}

function launch(s, radius, strength) {
    if (!(radius > 0) || !Number.isFinite(radius) || !(strength > 0) || !Number.isFinite(strength))
        return false
    if (s.fronts.length === capacity) {
        // At extreme density retire the least visible tail. A young front
        // cannot be evicted before it has even had time to develop.
        let tail = 0
        for (let i = 1; i < capacity; ++i) {
            const f = s.fronts[i], old = s.fronts[tail]
            if (f.strength*(1-f.age) < old.strength*(1-old.age) && f.age > .25)
                tail = i
        }
        s.fronts.splice(tail, 1)
    }
    s.fronts.push({start: radius, age: 0, strength: Math.min(1, strength)})
    return true
}

function advance(s, dt, speed, diagonal) {
    if (!(dt >= 0) || !Number.isFinite(dt) || !(speed > 0) || !Number.isFinite(speed)
            || !(diagonal > 0) || !Number.isFinite(diagonal)) {
        clear(s)
        return
    }
    const step = dt * speed / travelTime
    let count = 0
    for (const f of s.fronts) {
        f.age += step
        const u = f.age
        if (u >= 1) continue
        // Nonzero terminal velocity. Extend travel past the opposite corner.
        const distance = Math.max(0, diagonal*1.08 - f.start)
        const onset = Math.min(1, u/.04)
        s.radii[count] = f.start + distance*u*(1.15-.15*u)
        s.weights[count] = f.strength*onset*onset*(3-2*onset)*(1-u)*(1-u*u)
        s.fronts[count++] = f
    }
    s.fronts.length = count
    s.radii.fill(0, count)
    s.weights.fill(0, count)
}
