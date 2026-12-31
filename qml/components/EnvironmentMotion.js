// One state per active Loader. Seconds are elapsed presentation time, never a beat clock.
function create() {
    return {history: [], tension: 0, time: 0, last: -1, lastHit: -10,
            valid: false, attack: 0, scope: "", serial: 0}
}

// Travel is retained outside the Loader. Only bounded phases reach the GPU.
// A marker can light a filament OR add forward velocity, never steer the camera.
function createFlight() {
    return {distance: 1.4, stars: 0, seconds: 0, age: 1, strength: 0, pulse: 0,
            velocity: 0, lastSerial: 0, emitted: 0}
}

function release(s) {
    s.age = 1
    s.velocity = s.pulse = s.strength = 0
}

function strike(s, serial, stars, response) {
    if (serial <= s.lastSerial || !(response > 0)) return
    s.lastSerial = serial
    s.emitted++
    if (stars) {
        s.velocity = Math.min(3.8, s.velocity + 1.9*unit(response))
    } else {
        s.age = 0
        s.strength = unit(response)
    }
}

function advance(s, dt, stars, speed) {
    if (!(dt > 0) || !isFinite(dt)) return
    if (dt > 0.65) {
        release(s)
        return
    }
    if (stars) {
        // Exact integral of v(t) = v0 exp(-11t). There is no return spring.
        const decay = Math.exp(-11*dt)
        s.stars += 0.2*unit(speed)*dt + 0.42*s.velocity*(1-decay)/11
        s.velocity *= decay
        s.seconds += dt
    } else {
        s.distance += 3.15*unit(speed)*dt
        s.age = Math.min(1, s.age+dt)
        s.pulse = s.age < 1 ? (1-Math.exp(-90*s.age))*Math.exp(-6.8*s.age)*s.strength : 0
        if (s.age === 1) s.strength = 0
    }
}

function unit(x) { return isFinite(x) ? Math.max(0, Math.min(1,x)) : 0 }

function releaseField(s) {
    s.history.length = 0
    s.tension = 0
    s.lastHit = -10
    s.valid = false
}

function step(s, dt, m) {
    if (!isFinite(dt) || dt <= 0) return
    s.time += dt
    const reset = s.scope !== m.scope || dt > 0.65
    if (reset || m.response <= 0) {
        releaseField(s)
        s.scope = m.scope
    }
    while (s.history.length && s.time - s.history[0].born >= 3.25)
        s.history.shift()
    const valid = m.playing && m.active && m.response > 0
    const low = unit(m.low), level = unit(m.level), transient = unit(m.transient)
    const strength = unit(1.15*low + 0.85*level)
    const target = valid ? strength * m.response : 0
    s.tension += (target-s.tension)*(1-Math.exp(-dt/(target>s.tension ? 2.5 : 4.6)))

    // Prime on a new timeline, pause, inactive signal or late frame. Never replay a gap.
    const index = m.rhythm ? m.beat : -1
    const beat = index >= 0 && index === s.last+1 && m.phase >= 0 && m.phase < 0.38
    const onset = !m.rhythm && s.last < 0 && transient > 0.24 && s.attack <= 0.24
    if (m.events && !m.reduced && valid && s.valid && strength > 0.018
            && s.time-s.lastHit > 0.30 && ((beat && s.last >= 0) || onset)) {
        const amplitude = unit(0.11 + 0.68*low + 0.33*level + 0.18*transient)*m.response
        // At >300 ms spacing, eleven slots cover the entire 3.25 s field decay.
        if (s.history.length >= (m.field ? 11 : 6)) s.history.shift()
        s.history.push({x:m.x, y:m.y, born:s.time, power:amplitude})
        s.serial++
        s.lastHit = s.time
    }
    s.valid = valid
    s.last = index
    s.attack = transient
}
