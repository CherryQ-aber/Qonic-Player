.pragma library

// The lower exit must clear the tallest raised shore plus the entire animal.
var maxShoreLift = .12

// Local coordinates on the lower beach, before the whole shore is shifted
// above the dock. The lower shore has no headland (see echo_shore.glsl).
function contour(y) {
    const u = Math.max(0, Math.min(1, (y-.70)/.26))
    return .590 - .34*y - .014*u*u*(3-2*u)
         + .009*Math.sin(12.3*y+.15) - .007*Math.sin(18.2*y+2.1) + .003*Math.sin(40*y+1.4)
}

function shorePoint(x, y) {
    return {s: .75*y-.76*x, dist: (x-contour(y))*1.386}
}

function fract(x) { return x - Math.floor(x) }

function hash(x, y) {
    const a = fract(x*.1031), b = fract(y*.11369), c = fract(x*.13787)
    const d = a*(b+19.19) + b*(c+19.19) + c*(a+19.19)
    return fract((a+b+2*d)*(c+d))
}

function swell(x, y) {
    const i = Math.floor(x), j = Math.floor(y)
    const dx = x-i, dy = y-j
    const u = dx*dx*(3-2*dx), v = dy*dy*(3-2*dy)
    const a = (1-u)*hash(i,j) + u*hash(i+1,j)
    const b = (1-u)*hash(i,j+1) + u*hash(i+1,j+1)
    return (1-v)*a + v*b - .5
}

function water(t, point) {
    const s = point.s
    const phase = .731*t + .46*Math.sin(5.4*s+.63*t) + .24*Math.sin(11*s+.37*t)
    const reach = (.061+.009*Math.sin(7.3*s+.32*t)) * (Math.sin(phase)+.092*Math.sin(2*phase+.8))
    const foam = .029*swell(23*s,.4*t) + .012*swell(53*s,-.66*t)
               + .006*swell(121*s,.93*t) + .003*swell(290*s,-1.4*t)
    return reach + foam - point.dist
}

// A fresh trip is drawn once per visit, never from a size or clock binding.
// Plan each side of the stop independently, walking outwards from the find.
function journey(first, previous, random) {
    function roll(a, b) { return a + (b-a)*random() }
    // Three independent choices. Exclude the last combination without retrying.
    let kind = Math.floor(random()*(previous < 0 ? 8 : 7))
    if (previous >= 0 && kind >= previous) ++kind
    const fromRight = (kind & 1) !== 0, toRight = (kind & 2) !== 0
    const tide = (kind & 4) !== 0
    const y = tide ? roll(.827,.869) : roll(.787,.872)
    let x = tide ? contour(y)+roll(.020,.024) : roll(.416,.583)
    if (first && tide) {
        // The first wave always arrives at 7.59 s. Shift the find along it.
        const edge = water(7.59, shorePoint(x-.0165,y-.026))
        x += (edge-.009)/1.386
    }
    const find = [x, y]
    const claw = shorePoint(x-.0165, y-.026)
    const shell = shorePoint(x,y)

    function leg(right, outbound) {
        const left = !right && !tide && x > .479 && random() < .72
        const dir = left ? -1 : 1
        const endX = left ? roll(.388,.474) : roll(Math.min(x+.145,.582),.665)
        const nearX = x + dir*roll(.039, tide ? .073 : .055)
        const path = [[nearX, y+roll(-.021,.021)]]
        // A check back towards the find, only on some excursions.
        if (random() < (outbound ? .24 : .43))
            path.push([nearX-dir*roll(.028,.052), roll(.795,.883)])
        if (right) {
            if (x < .476) path.push([roll(x+.113,.569), roll(.768,.879)])
            // Keep the crossing above the shell and the starfish.
            path.push([roll(.633,.676), roll(.753,.784)],
                      [roll(.773,.803), roll(.698,.707)], [1.074,roll(.694,.704)])
        } else {
            const lane = left ? Math.max(.398,nearX-roll(.022,.091))
                              : Math.min(.642,nearX+roll(.025,.125))
            path.push([lane,roll(.856,.904)], [endX,1 + maxShoreLift + .12])
        }
        return path
    }

    const incoming = leg(fromRight, false).reverse()
    const stops = incoming.concat([find],leg(toRight, true))
    const points = [[stops[0][0], stops[0][1], 0, 1]]
    const bouts = []
    let contact = 0
    for (let i = 1; i < stops.length; ++i) {
        const a = stops[i-1], b = stops[i]
        const dx = (b[0]-a[0])*16/9, dy = b[1]-a[1]
        const length = Math.hypot(dx,dy)
        // Tarsal reach is shorter fore-and-aft than sideways.
        const steps = Math.ceil((length+.38*Math.abs(dy))/.037)
        const crossing = a[0] > .70 || b[0] > .70
        const bow = roll(-1,1)*Math.min(length*.117,crossing ? .005 : .023)
        const start = points.length-1
        for (let j = 1; j <= steps; ++j) {
            const f = j/steps, arc = bow*Math.sin(Math.PI*f)/length
            const px = a[0]+(dx*f-dy*arc)*9/16
            const py = a[1]+dy*f+dx*arc
            const p = [px, py, 0, j === steps ? 1 : 0]
            points.push(p)
        }
        const last = i === incoming.length
        const fleeing = i === incoming.length+1
        const pause = last ? 0 : (random()<.38 ? roll(.045,.14) : roll(.23,.54))
        const speed = last ? roll(3.2,4.4) : fleeing ? roll(7.3,9.1) : roll(5.88,7.65)
        bouts.push({start: start, steps: steps, rest: pause, travel: steps/speed,
                    accel: roll(.16,.29), brake: roll(.17,.34)})
        if (last) contact = points.length-1
    }
    // Turn the shell with the sideways gait, easing into sharp reversals.
    for (let i = 1; i < points.length; ++i) {
        const a = points[i-1], b = points[i]
        const dx = (b[0]-a[0])*16/9
        const heading = Math.atan2((b[1]-a[1])*(dx<0 ? -1 : 1), Math.abs(dx))
        b[2] = Math.max(-1.32,Math.min(1.32,heading))
    }
    points[0][2] = points[1][2]
    points[contact][2] = tide ? -.29 : roll(-.27,.21)
    for (let side = -1; side <= 1; side += 2) {
        for (let i = contact+side; i >= 0 && i < points.length; i += side) {
            const yaw = points[i-side][2]
            points[i][2] = yaw + Math.max(-.143,Math.min(.143,points[i][2]-yaw))
        }
    }

    const delay = roll(.06,.27)
    const arrival = incoming.length-1
    let before = delay, after = 0
    for (let i = 0; i < bouts.length; ++i) {
        const b = bouts[i]
        if (i <= arrival) before += b.travel+b.rest
        else after += b.travel+(i === bouts.length-1 ? 0 : b.rest)
    }
    const touch = first && tide ? 7.59 : Math.min(8.18,Math.max(5.12,before+.68))
    const leave = touch + (tide ? .13 : roll(.18,.59))
    const approach = (touch-.68)/before
    const retreat = Math.max(9.13-leave,Math.min(14.1-leave,after))/after
    let time = approach*delay
    let glance = -1, inspect = -1
    for (let i = 0; i < bouts.length; ++i) {
        const b = bouts[i]
        const factor = i <= arrival ? approach : retreat
        b.begin = time
        b.end = time + b.travel*factor
        time = b.end + b.rest*factor
        if (i === 0) glance = b.end
        else if (i < arrival && b.rest*factor > .31) inspect = (b.end+time)*.5
        if (i === arrival) time = leave
    }
    return {kind:kind, tide:tide, points:points, bouts:bouts, claw:claw, shell:shell,
            touch:touch, glance:glance, inspect:inspect, duration:bouts[bouts.length-1].end+.38}
}

// Distance is measured in strides. A rest always happens on an integer
// stride so the planted toes and their prints stay in the same sand.
function distance(trip, age) {
    const bouts = trip.bouts
    for (let i = 0; i < bouts.length; ++i) {
        const b = bouts[i]
        if (age >= b.end) continue
        if (age <= b.begin) return b.start
        const x = (age-b.begin)/(b.end-b.begin)
        const y = Math.min(x,b.accel), z = Math.max(0,x-1+b.brake)
        const d = .5*y*y/b.accel + Math.max(0,x-b.accel) - .5*z*z/b.brake
        return b.start + b.steps*d/(1-.5*(b.accel+b.brake))
    }
    return trip.points.length-1
}

// Remember only the last entrance, including a new visit after a style switch.
var lastKind = -1
function arrive(forecast) {
    const trip = forecast ? forecast.trip : journey(true, lastKind, Math.random)
    lastKind = trip.kind
    return trip
}

function forecast(departure, kind) {
    const trip = journey(false, kind, Math.random)
    return {trip: trip, earliest: departure + 30 + (trip.tide ? 0 : Math.random()*10),
            best: Infinity, chosen: 0, index: 0}
}

// A dry outing gets a random slot. For a wave, search the same 30–40 s
// window after departure in 50 ms steps, ten candidates per frame.
function scan(plan) {
    const trip = plan.trip
    if (!trip.tide) return plan.earliest
    const end = plan.index + 10
    for (; plan.index < end; ++plan.index) {
        const start = plan.earliest + plan.index*.05
        const t = start + trip.touch
        const touch = water(t, trip.claw)
        const miss = Math.abs(touch-.009) + 3*Math.max(0,.004-touch)
        if (miss >= plan.best) continue
        const approach = water(t-.68, trip.claw)
        const back = water(t+.15, trip.shell)
        const error = miss + .35*Math.abs(approach+.03) + .45*Math.abs(back+.023)
                    + 2*Math.max(0,approach+.012) + 2*Math.max(0,back+.011)
        if (error < plan.best) {
            plan.best = error
            plan.chosen = start
        }
    }
    return plan.index >= 200 ? plan.chosen : 0
}
