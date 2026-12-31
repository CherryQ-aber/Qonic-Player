.pragma library

// Only the parameters of a new crossing are random. The first pose doubles
// as the still frame. All displacements are measured in stage heights.
function crossing(first) {
    return {
        duration: first ? 57 : 48 + 17*Math.random(),
        gap: 6 + 8*Math.random(),
        depth: first ? 0 : .24*Math.random(),
        lift: first ? .146 : .09 + .1*Math.random(),
        crest: first ? .78 : .58 + .32*Math.random(),
        stroke: first ? .24 : 6.28*Math.random(),
        period: first ? 6.9 : 5.7 + 2.1*Math.random(),
        initial: first ? .356 : 0,
        release: first ? .335 : .31 + .103*Math.random()
    }
}

// Keep the leader outside the right edge at birth. The last follower
// clears even a narrow stage before we choose the next group.
function school(previous) {
    const first = !previous
    return {
        duration: first ? 24 : 22 + 6*Math.random(),
        gap: 5 + 8*Math.random(),
        count: first ? 14 : 9 + Math.floor(8*Math.random()),
        seed: first ? 1.7 : 6.28*Math.random(),
        band: first ? .306 : .274 + .054*Math.random()
    }
}

function leader(progress) {
    return 1.066 - 1.566*progress
}

function ease(a,b,t) {
    const f = Math.min(1,Math.max(0,(t-a)/(b-a)))
    return f*f*(3-2*f)
}

function vent(route, aspect, floor) {
    // Position on the ridge of the skull at the instant bubbles break free.
    const a = pose(route,route.release,aspect,floor)
    const dx = -.137*Math.cos(a.yaw)
    const dy = -.027
    return {
        x: a.x + (dx*Math.cos(a.pitch)-dy*Math.sin(a.pitch))*a.size,
        y: a.y + (dx*Math.sin(a.pitch)+dy*Math.cos(a.pitch))*a.size
    }
}

function pose(route, progress, aspect, floor) {
    const elapsed = (progress-route.initial)*route.duration
    const beat = route.stroke + 6.2831853*elapsed/route.period
    const stroke = beat + .17*Math.sin(beat*.29)
    // The head coasts between tail strokes. No sudden turns at the edge of the disc.
    const u = -.10 + 1.98*progress + .004*Math.sin(2*stroke-.7)
    const arch = 3.25*(u-route.crest)
    const away = ease(.60,1.28,u)
    const depth = route.depth + (.73-route.depth)*away
    const y = .681 - route.lift*Math.cos(arch) - .29*(.95-floor)
            + .010*Math.sin(stroke+.4) + .045*route.depth
    const pitch = Math.atan(3.25*route.lift*Math.sin(arch)/aspect) + .024*Math.sin(stroke)
    const size = Math.min(1.45,.81*aspect)*(1-.32*depth)
    return {
        x: u*aspect, y:y, size:size, pitch:pitch, stroke:stroke,
        roll: .09*Math.sin(.48*beat+.42) + .09*away,
        yaw: .12 + .48*depth + .06*Math.cos(.32*beat),
        depth:depth
    }
}
