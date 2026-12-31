.pragma library

// Nexus uses the existing 48 log bands. Centres 4..13 span 38..140 Hz
// (edges ~36..150 Hz). Undo the fixed -60..0 dB display transfer before
// averaging power. The fast-spectrum fallback has no absolute calibration.
function spectrum(s, time, data, fixed, flux, mid, high, pan) {
    let bass = 0, shoulder = 0
    for (let i=4; i<26; ++i) {
        const v = Math.min(1, Math.max(0, Number(data[i]) || 0))
        if (!v) continue
        const power = fixed ? Math.exp(13.815510558*(v-1)) : .09*v*v*v*v
        if (i < 14) bass += power
        else shoulder += power
    }
    // A sharp low-mid attack leaks into adjacent bands for one FFT window.
    // Reject that skirt only when the neighbouring band dominates the bass.
    const spill = bass > 0 ? Math.max(0,shoulder/bass-1) : 0
    read(s,time,Math.sqrt(bass*.1),flux,mid,high,pan,1/(1+.42*spill*spill))
}

function follow(x, goal, dt, attack, release) {
    return goal+(x-goal)*Math.exp(-dt/(goal>x ? attack : release))
}

function controls(options) {
    return {
        response: options.nexusResponse*.01,
        bass: options.nexusBass/50,
        pulse: options.nexusPulse*.01,
        recovery: .300-.002*options.nexusRecovery,
        propagation: options.nexusPropagation*.01,
        local: options.nexusLocal*.01,
        detail: options.nexusDetail/30,
        stereo: options.nexusStereo/50
    }
}

function create() {
    const s = { serial: 0, output: new Float64Array(24) }
    reset(s,false)
    return s
}

// Only the visible radius may coast across a seek. No trigger history,
// beat window or pulse energy is shared between two playback positions.
function reset(s, coast) {
    s.tail = coast ? s.radial : 0
    s.radial = s.tail
    s.output.fill(s.radial)
    s.measured = s.accepted = s.low = s.reference = s.fast = s.slow = s.trough = 0
    s.mid = s.high = s.pan = s.support = s.body = s.curve = s.spark = s.balance = 0
    s.leading = s.middle = s.trailing = s.pulse = s.echo = 0
    s.time = s.anchor = s.hitTime = s.candidateTime = -1
    s.peak = s.candidate = s.crest = s.valley = 0
    s.armed = true
    s.active = coast
}

function strike(s, strength) {
    const age = s.time-s.hitTime
    if (age < .044) {
        // Several analyses of one onset can raise its peak, never restart it.
        if (strength <= s.peak) return
    } else {
        if (!s.armed) return
        s.armed = false
        s.hitTime = s.time
        s.candidateTime = -1
        s.crest = s.valley = s.low
        s.peak = 0
        ++s.serial
    }
    const extra = strength-s.peak
    // The three decays give a single positive lobe with zero initial slope.
    // A new attack adds only its own contribution to the existing tail.
    s.leading += extra
    s.middle += extra
    s.trailing += extra
    s.peak = strength
}

// A reliable marker can promote an actual near-threshold bass edge, on
// either side of the analysis frame. It cannot supply energy by itself.
function mark(s) {
    if (s.time < 0 || s.time-s.hitTime < .044) return
    s.anchor = s.time
    if (s.candidateTime-s.hitTime >= .044 && s.time-s.candidateTime < .055)
        strike(s,s.candidate)
}

// Called once per fresh PCM analysis timestamp, independently of display Hz.
function read(s, time, measured, flux, mid, high, pan, confidence = 1) {
    if (!Number.isFinite(time) || time === s.time) return
    if (s.time >= 0 && (time < s.time || time-s.time > .22)) reset(s,true)
    const prime = s.time < 0
    const dt = Math.min(.06,time-s.time)
    s.time = time
    s.active = true
    s.mid = mid
    s.high = high
    s.pan = pan
    // Mask only *new* energy. Ducking a sustained bass note under a snare
    // would trigger a false attack when the snare fades.
    const change = measured-s.measured
    const raw = Math.min(measured,Math.max(s.accepted,measured*confidence))
    s.measured = measured
    s.accepted = raw
    // Limit the influence of programme level. The fixed floor preserves
    // absolute quiet/loud differences even after a long quiet passage.
    s.reference = prime ? raw : follow(s.reference,raw,dt,.17,2.7)
    const scale = .128+.45*s.reference
    const input = Math.max(0,raw-.0015)
    const level = input/Math.sqrt(input*input+scale*scale)
    const rise = level-s.low
    s.low = level
    if (prime) {
        s.fast = s.slow = s.trough = level
        return
    }
    s.fast = follow(s.fast,level,dt,.013,.052)
    s.slow = follow(s.slow,level,dt,.130,.180)
    s.trough = follow(s.trough,level,dt,.115,.012)
    // The short valley also exposes a kick over heavily compressed bass.
    // Positive flux may corroborate it but cannot replace a low-band rise.
    const edge = Math.max(0,s.fast-s.slow,.84*(s.fast-s.trough))
    const age = time-s.hitTime
    if (age < .044 && level > s.crest) s.crest = s.valley = level
    else s.valley = Math.min(s.valley,level)
    if (edge < .034 || rise < -.065) s.armed = true
    if (change < .009*scale || rise < .009 || edge < .042 || level < .075) return
    const evidence = edge*(.94+.16*flux)
    // Judge a second edge at its analysis timestamp, before it can become
    // a beat candidate. A late marker cannot upgrade a rejected tail.
    if (age >= .044 && age < .112) {
        const drop = s.crest-s.valley
        const recovery = level-s.valley
        const sharp = flux > .22 || (evidence >= .14 && rise >= .12)
        if (age < .065 || drop < Math.max(.10,.30*s.crest)
                || recovery < Math.max(.075,.24*drop) || rise < .04 || !sharp) return
    }
    const strength = evidence/(evidence+.16)*Math.min(1,level*2.7)
    if (evidence >= .052 && flux > .22) {
        s.candidateTime = time
        s.candidate = strength
    }
    if (evidence >= .092 || (s.time-s.anchor < .065 && s.candidateTime === time))
        strike(s,strength)
}

function harmonics() {
    const a = new Float64Array(120)
    for (let i=0; i<24; ++i) {
        const t = i*Math.PI/12
        a.set([Math.cos(t),Math.cos(2*t),Math.sin(2*t),Math.cos(3*t),Math.sin(3*t)],5*i)
    }
    return a
}
const basis = harmonics()

// Three zero-mean angular components. The delayed third harmonic is the
// only travelling echo, so propagation=0 removes it at every sample.
function shape(s, c, seconds) {
    const side = .060*c.stereo*s.balance
    const bend = .65*c.local*s.curve
    const wave = .44*c.propagation*s.echo*Math.min(1,c.pulse/.30)
    const extent = Math.abs(side)+bend+wave
    const limit = s.radial/Math.sqrt(1+12*extent*extent)
    const a = .76*seconds, b = 3.6*seconds+1.2*s.balance
    const x = Math.cos(a)*bend, y = Math.sin(a)*bend
    const u = Math.cos(b)*wave, v = Math.sin(b)*wave
    for (let i=0; i<24; ++i) {
        const p = i*5
        s.output[i] = s.radial+limit*(side*basis[p]+x*basis[p+1]+y*basis[p+2]
                                   +u*basis[p+3]+v*basis[p+4])
    }
}

// All filters below have closed-form time steps. No frame-count based
// damping and no catch-up after a long paint stall.
function step(s, c, seconds, live, elapsed) {
    if (!s.active) return false
    const dt = Math.max(0,Math.min(.05,elapsed))
    if (!dt) return false
    if (!live && s.time >= 0) reset(s,true)
    // Exact two-pole envelope for a held analysis sample. It rounds off a
    // sharp edge without a frame of lookahead or a second overshoot.
    const tau = s.low > s.support ? .017 : c.recovery*.47
    const decay = Math.exp(-dt/tau), roll = Math.exp(-dt/.009)
    const slope = (s.support-s.low)*tau/(tau-.009)
    s.body = s.low+(s.body-s.low)*roll+slope*(decay-roll)
    s.support = s.low+(s.support-s.low)*decay
    s.balance = follow(s.balance,s.pan,dt,.095,.095)
    s.curve = follow(s.curve,s.mid,dt,.068,.155)
    s.spark = follow(s.spark,s.high,dt,.041,.115)
    // exp(-t/d) * (1-exp(-t/a))², additive across distinct onsets.
    const fade = Math.exp(-dt/(.42*c.recovery)), edge = Math.exp(-dt/.013)
    s.trailing *= fade
    s.middle *= fade*edge
    s.leading *= fade*edge*edge
    const impulse = Math.max(0,s.trailing-2*s.middle+s.leading)*1.82
    s.pulse = impulse/Math.sqrt(1+.42*impulse*impulse)
    s.echo = follow(s.echo,s.pulse,dt,.062,.105)

    // Sustain owns 70% of the range. The pulse borrows only the available
    // headroom, rather than counting the bass twice. Keep peaks soft.
    const support = .70*s.body*c.bass/Math.sqrt(1+Math.max(0,c.bass*c.bass-1)*s.body*s.body)
    const kick = c.pulse*s.pulse*(1-.6*support)
    const drive = .34*c.response*(support+kick)
    s.tail *= c.response > 0 ? Math.exp(-dt/(live && s.low > 0 ? .026 : .085)) : 0
    s.radial = drive < .125 ? drive : .125+.05*(1-Math.exp(-20*(drive-.125)))
    s.radial += s.tail*(1-s.radial/.175)
    shape(s,c,seconds)
    if (!live && s.radial < .00005) reset(s,false)
    return true
}

function thickness(expansion) {
    const x = Math.min(1,Math.max(0,expansion/.097))
    return 1-.30*x*x*(3-2*x)
}
