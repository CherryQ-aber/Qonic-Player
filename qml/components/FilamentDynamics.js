.pragma library
.import "NexusMotion.js" as Detector

// Only the PCM edge detector is shared. No ring step, sector pressure or
// integrated velocities. Each accepted edge owns one clock for all beads.
function create() {
    return { input: Detector.create(), events: [], serial: 0,
             support: 0, curve: 0, spark: 0, blend: 0 }
}

function reset(s, coast) {
    Detector.reset(s.input,false)
    if (coast) return
    s.events.length = 0
    s.support = s.curve = s.spark = s.blend = 0
}

function capture(s, energy) {
    const d = s.input
    if (d.serial !== s.serial) {
        s.serial = d.serial
        s.events.unshift({ age: 0, power: 0, pan: d.pan, mid: d.mid })
        if (s.events.length > 6) s.events.pop()
    }
    // Adjacent analysis windows can refine this peak, never restart it.
    if (!s.events.length || d.hitTime < 0 || d.time-d.hitTime >= .044) return
    const hit = s.events[0]
    const power = Math.min(1,d.peak*(.84+.34*d.low+.30*energy))
    if (power > hit.power) {
        hit.power = power
        hit.pan = d.pan
        hit.mid = d.mid
    }
    // Nexus accumulates three lobes for its own integrator. We consume
    // just the peak, so no lobe can accumulate across a long session.
    d.leading = d.middle = d.trailing = 0
}

function spectrum(s, time, data, fixed, flux, mid, high, pan, energy) {
    const d = s.input
    if (d.time >= 0 && (time < d.time || time-d.time > .22)) reset(s,false)
    const previous = d.low
    Detector.spectrum(d,time,data,fixed,flux,mid,high,pan)
    // Overlapping kicks can descend in several small steps, without a
    // single deep down-step. Require both a resolved valley and a fresh
    // low-band attack. Only the recovered part can launch another pulse.
    const age = d.time-d.hitTime, drop = d.crest-d.valley, rise = d.low-d.valley
    if (age >= .080 && age < .20 && flux > .50 && d.low-previous > .027
            && d.fast > d.slow && drop > Math.max(.115,.18*d.crest)
            && rise > Math.max(.08,.32*drop)) {
        d.armed = true
        Detector.strike(d,Math.min(.70,rise/(rise+.115)))
    }
    capture(s,energy)
}

function mark(s, energy) {
    Detector.mark(s.input)
    capture(s,energy)
}

function advance(s, recovery, live, dt) {
    const d = s.input
    if (!live && d.time >= 0) reset(s,true)
    if (!live && !s.events.length && !s.spark && !s.support && !s.curve && !s.blend) return false
    s.support = Detector.follow(s.support,.105*d.low,dt,.065,.095)
    s.curve = Detector.follow(s.curve,d.mid,dt,.065,.155)
    s.spark = Detector.follow(s.spark,d.high,dt,.033,.115)
    if (s.support < .0001) s.support = 0
    if (s.curve < .0001) s.curve = 0
    if (s.spark < .0001) s.spark = 0

    // At rest the original phase shader draws every bead. Hand over its
    // energy to quads before the delayed attack, back only on a faint tail.
    let weight = s.support
    for (let i=s.events.length-1; i>=0; --i) {
        const hit = s.events[i]
        hit.age += dt
        const tail = hit.power*Math.exp(-Math.max(0,hit.age-.097)*3.2/(1.24*recovery))
        if (tail < .001) s.events.splice(i,1)
        else weight += tail
    }
    const target = Math.min(1,Math.max(0,(weight-.001)*55))
    s.blend = target > s.blend ? Math.min(target,s.blend+dt/.018) : target
    return true
}
