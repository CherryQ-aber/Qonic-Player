.pragma library

// One clock drives the insect, its shadow and the page. Only choose paths
// and strokes on landing so seeking or opening the lyrics never rerolls them.
function visit(previous, now) {
    const first = !previous
    const start = now + (first ? 3.25 : 20+Math.random()*16)
    const from = first ? [.858,.771,-.69] : previous.to
    const lane = first ? 0 : Math.random()-.5
    // A visit can stay near the book or leave the room. Alternate the exit
    // edge on longer trips, with at most two local visits in between.
    const local = !first && (previous.route!==0 || (previous.localCount<2 && Math.random()<.4))
    const route = first ? 1 : local ? 0 : -previous.lastSide
    const to = [.831+.056*Math.random(),.76+.021*Math.random(),
                (route>0 ? 1 : -1)*(.89+.4*Math.random())]
    const rightTime = first ? 4.35 : 3.88+1.18*Math.random()
    const leftTime = first ? 7.75 : 7.23+1.34*Math.random()
    const outTime = !route ? 9.4+2.4*Math.random() : route>0 ? rightTime : leftTime
    const gap = !route ? 0 : first ? 5.85 : 6+6*Math.random()
    const returnTime = !route ? 0 : route>0 ? leftTime : rightTime
    const duration = outTime+gap+returnTime
    const turnTime = route ? 4.34 : .44*duration
    const turnAt = start+(route ? outTime+(gap-turnTime)*.37 : .24*duration)

    // Each knot carries the ordinary path and, where different, a lane
    // around the lyric column. Both meet at the same spot on the paper.
    const right = [[route<0 ? .907 : .78+.07*lane,.604,.917,.602],
                   [(route<0 ? .851 : .751)+.085*lane,.391,.933,.404],
                   [(route<0 ? .921 : .846)+.04*lane,.272+.074*lane,.94,.25+.04*lane],
                   [1.035,(route<0 ? .21 : .286)+.088*lane,1.055,.192], [1.32,.197]]
    const left = [[.756+.058*lane,.694,.768,.736], [.648,.555+.052*lane,.648,.75],
                  [.523,.474+.088*lane,.503,.706], [.389,.57+.09*lane,.381,.646],
                  [.214,.681+.069*lane], [.017,.601+.104*lane], [-.32,.665]]
    const loop = [[.753+.088*lane,.602,.921,.60], [.621+.098*lane,.443,.934,.401],
                  [.654+.125*lane,.291-.06*lane,.889,.306],
                  [.795+.094*lane,.216+.022*lane,.882,.220],
                  [.91,.295+.078*lane,.929,.201+.015*lane],
                  [.873+.072*lane,.485,.939,.373], [.916,.625,.923,.586]]
    const outward = route>0 ? right : left
    const inbound = route>0 ? left : right
    return {
        index: first ? 0 : (previous.index+1)%4,
        route: route, lastSide: route || previous.lastSide,
        localCount: route ? 0 : previous.localCount+1,
        start: start, duration: duration, end: start+duration, from: from, to: to,
        turnAt: turnAt, turnTime: turnTime, returnAt: start+outTime+gap,
        away: leg(route ? [from].concat(outward) : [from].concat(loop,[to]), outTime, true, !route),
        back: route ? leg(inbound.reverse().concat([to]), returnTime, false, true) : null
    }
}

// A few quick closing strokes, then both wings stay spread through a glide.
// The first lift and the braking strokes at touchdown have their own timing.
function leg(path, duration, launch, land) {
    const strokes = []
    const limit = duration-(land ? .81 : .05)
    let at = launch ? 0 : .68
    while (at < limit-.38) {
        const lift = at===0
        const count = lift ? 4 : 2+Math.floor(3*Math.random())
        for (let i=0; i<count; ++i) {
            const time = .173+.066*Math.random()
            if (at+time>limit) break
            strokes.push([at,time,(lift ? .97 : .65+.19*Math.random())*(1-.08*i)])
            at += time
        }
        at += .42+.63*Math.random()
    }
    if (land) {
        for (let i=0; i<3; ++i)
            strokes.push([duration-.77+.211*i,.211,.8-.094*i])
    }
    return { path:path, duration:duration, launch:launch, land:land, strokes:strokes }
}

function ease(a,b,x) {
    const u = Math.min(1,Math.max(0,(x-a)/(b-a)))
    return u*u*(3-2*u)
}

// Catmull-Rom tangents also steer the thorax. Avoid a full turn at the
// angle wrap as the insect selects its final resting direction.
function curve(a,b,c,d,t) {
    const k = .5*(c-a)
    const h = .5*(d-b)
    const m = 3*(c-b)-2*k-h
    const n = 2*(b-c)+k+h
    // Soften steering through tight arcs by partly averaging the tangents.
    const tangent = k+t*(2*m+3*t*n)
    return [b+t*(k+t*(m+t*n)), .63*tangent+.37*(k+t*(h-k))]
}

function corner(a,b,c,aspect) {
    const x = (b[0]-a[0])*aspect, y = b[1]-a[1]
    const dx = (c[0]-b[0])*aspect, dy = c[1]-b[1]
    if ((!x && !y) || (!dx && !dy)) return 0
    return Math.atan2(x*dy-y*dx,x*dx+y*dy)
}

function waypoint(path, i, reading, floor) {
    const p = path[Math.max(0,Math.min(path.length-1,i))]
    const x = p.length>3 ? p[0]+reading*(p[2]-p[0]) : p[0]
    const y = p.length>3 ? p[1]+reading*(p[3]-p[1]) : p[1]
    // Keep the landing and low passes clear of the transport.
    return [x,y-Math.max(0,.878-floor)*.90*ease(.59,.773,y)]
}

function flutter(strokes, t) {
    for (let i=0; i<strokes.length; ++i) {
        const stroke = strokes[i]
        if (t<stroke[0]) break
        if (t>=stroke[0]+stroke[1]) continue
        const u = (t-stroke[0])/stroke[1]
        // Fold towards the back, then open more quickly for lift. The
        // flexible tip and hindwing trail the leading edge by a few degrees.
        const phase = Math.PI*(u<.59 ? u/.59 : 1+(u-.59)/.41)
        return [.5*stroke[2]*(1-Math.cos(phase)), -.137*stroke[2]*Math.sin(phase)]
    }
    return [0,0]
}

function pose(plan, seconds, aspect, floor, reading) {
    if (plan.route && seconds>=plan.start+plan.away.duration && seconds<plan.returnAt)
        return {hidden:true,x:plan.route>0 ? 1.32 : -.32,y:.56,z:.14,yaw:0,
                fold:.16,lag:0,pitch:0,bank:0,span:.15,flight:1}

    const returning = plan.route!==0 && seconds>=plan.returnAt
    const leg = returning ? plan.back : plan.away
    const t = seconds-(returning ? plan.returnAt : plan.start)
    const left = leg.duration-t
    const flight = (leg.launch ? ease(0,.68,t) : 1)*(leg.land ? ease(0,.81,left) : 1)
    const path = leg.path
    // Ease out of the perch and coast to a stop, without slowing at an edge.
    const rise = leg.launch ? Math.max(0,.49-Math.max(0,t)) : 0
    const brake = leg.land ? Math.max(0,.76-Math.max(0,left)) : 0
    const elapsed = Math.max(0,Math.min(leg.duration,t))
    const arc = elapsed*(1-rise*rise/(.49*.49)) + (leg.duration-elapsed)*brake*brake/(.76*.76)
    const phase = (path.length-1)*arc/leg.duration
    const i = Math.max(0,Math.min(path.length-2,Math.floor(phase)))
    const a=waypoint(path,i-1,reading,floor), b=waypoint(path,i,reading,floor)
    const c=waypoint(path,i+1,reading,floor), d=waypoint(path,i+2,reading,floor)
    const h=curve(a[0],b[0],c[0],d[0],phase-i)
    const v=curve(a[1],b[1],c[1],d[1],phase-i)
    const dx=h[1]*aspect, dy=v[1]
    // Blend the two adjacent bends to bank through each waypoint. The
    // instantaneous second derivative would snap at every spline join.
    const turnRate=(path.length-1)/leg.duration*
            (corner(a,b,c,aspect)*(1-phase+i)+corner(b,c,d,aspect)*(phase-i))
    const landing = leg.land && left<.92
    const perch = landing ? plan.to[2] : plan.from[2]
    // Use downward as the centre of the angle range when alighting, so
    // switching lyric lanes cannot trigger a full spin at the ±pi seam.
    const heading = landing ? Math.atan2(-dx,dy)+Math.sign(perch)*Math.PI : Math.atan2(dx,-dy)
    const steering = (leg.launch ? ease(-.51,.43,t) : 1)*(leg.land ? ease(0,.92,left) : 1)
    const s = seconds
    const drift = .009*Math.sin(2.82*s)+.006*Math.cos(4.01*s)
    const lift = flight*(.14+.036*Math.sin(2.16*s)+.016*Math.sin(3.57*s))
    const rest = .53+.105*Math.sin(.61*s)+.28*Math.pow(.5+.5*Math.cos(1.32*s+Math.sin(.45*s)),5)
    const open = (leg.launch ? ease(-.45,0,t) : 1)*(leg.land ? ease(0,.27,left) : 1)
    const stroke = flutter(leg.strokes,t)
    const glide = .17+.041*Math.sin(3.36*s)+.026*Math.cos(4.29*s)
    return {
        hidden:false, x:h[0]+flight*drift*(1-.72*reading)/aspect,
        y:v[0]+flight*(.012*Math.cos(2.33*s)+.006*Math.sin(4.18*s)), z:lift,
        yaw:perch+(heading-perch)*steering+.062*Math.sin(2.94*s)*flight,
        bank:flight*(.21*Math.tanh(.72*turnRate)+.042*Math.sin(3.08*s)),
        fold:rest+open*(glide+stroke[0]-rest), lag:stroke[1],
        pitch:.08+flight*(.126+.046*Math.cos(2.16*s)),
        span:.165*Math.min(1,aspect/1.53)*(1-.09*flight-.10*reading*flight),
        flight:flight
    }
}

function spread(plan, seconds) {
    const u = Math.min(1,Math.max(0,(seconds-plan.turnAt)/plan.turnTime))
    return { turn:u, index:(plan.index+(u>=1 ? 1 : 0))%4 }
}
