.pragma library

// Times are in seconds of the shared scenery clock. Paths are laid out in
// screen space, then measured in stage heights so a change of aspect ratio
// cannot stretch a visitor. Random choices are made once per visit.
function clamp(x) { return Math.min(1, Math.max(0, x)) }
function ease(a, b, t) {
    const u = clamp((t-a)/(b-a))
    return u*u*(3-2*u)
}
function mix(x, y, t) { return x+(y-x)*t }

function trip(kind, first) {
    const a = Math.random(), b = Math.random(), c = Math.random()
    const span = kind === "koi" ? 13+4*a : kind === "fox" ? 9+3*a : 7+3*a
    const pause = 1.6+1.7*b
    const once = span + pause
    const returns = kind === "fox" && (first || c < .4)
    return {
        kind: kind, a:a, b:b, c:c, span:span, pause:pause,
        mirrored: !first && Math.random() < .5,
        companion: kind === "koi" && !first && b > .49,
        peek: kind === "koi" && !first && b < .24,
        retry: kind === "paw" && (first || c < .58),
        stop: .38+.22*c, back: returns ? once+6+3*b : -1,
        duration: returns ? 2*once+6+3*b : kind === "fox" ? once : span,
        // The first paused frame also gives a true preview in the picker.
        initial: first ? span*(kind === "koi" ? .17 : kind === "fox" ? .40 : .32) : 0,
        gap: 28+12*Math.random()
    }
}

// A short deceleration spans both sides of the stop. Integrate a linear
// speed ramp so distance, feet and tempo all freeze at the same position.
function travel(time, stop, pause) {
    const d = .46, x = time-stop
    if (x <= -d) return time
    if (x < d) return stop-(d-x)*(d-x)/(4*d)
    if (x <= pause-d) return stop
    if (x < pause+d) return stop+(x-pause+d)*(x-pause+d)/(4*d)
    return time-pause
}

function snowY(p, x, floor) {
    const y = floor - .108 - .025*p.b
            + .044*Math.sin(6.1*x+p.a*1.1) + .014*Math.sin(13*x+p.c*2.2)
    // Keep the winding trail below the last readable line in daily mode.
    const underText = ease(.36,.56,x)*(1-ease(.84,1,floor))
    return mix(y, floor-.074 + .017*Math.sin(9*x+p.c), underText)
}

function fox(p, t, aspect, floor, steps) {
    const back = p.back > 0 && t >= p.back
    const reverse = p.mirrored !== back
    const s = back ? t-p.back : t
    const at = p.span*(back ? 1-p.stop : p.stop)
    const d = travel(s,at,p.pause)
    const speed = (travel(s+.01,at,p.pause)-travel(s-.01,at,p.pause))*50
    const r = clamp(d/p.span)
    const x = (reverse ? 1-r : r)*1.38-.19
    const sign = reverse ? -1 : 1
    const slope = (snowY(p,x+.002,floor)-snowY(p,x-.002,floor))/(.004*aspect)
    const turn = ease(at-.26,at+.64,s)*(1-ease(at+p.pause-.67,at+p.pause+.18,s))
    const heading = Math.atan(slope) + (reverse ? Math.PI : 0)
    // One unit of stride corresponds to one diagonal pair of legs.
    const stride = (x*steps)*(reverse ? -1 : 1)
    return { x:x*aspect, y:snowY(p,x,floor), angle:heading, size:aspect/steps/.19,
        phase:stride, effort:speed, look:turn*sign*(-.68+.08*Math.sin(t*4)), bend:slope,
        alpha:1, lift:0, spotX:0, spotY:0, glow:0 }
}

function paw(p,t,aspect,floor,radius) {
    const s = t/p.span
    const reach = ease(.065,.296,s) - ease(.68,.91,s)
    const tip = ease(.21,.295,s) - ease(.419,.50,s)
    const tap = p.retry ? ease(.50,.56,s)-ease(.63,.72,s) : 0
    const seek = Math.max(tip,tap)
    const slip = ease(.363,.485,s)
    const side = p.mirrored ? -1 : 1
    const ty = floor-.136-.045*p.a
    const tx = Math.max(Math.sqrt(Math.max(0,radius*radius-ty*ty))+.082,
                        Math.min(.445*aspect,(.34+.07*p.b)*aspect))
    const retry = p.retry ? ease(.48,.56,s) : 0
    const x = tx + side*(.025*Math.sin(4*t)*(1-reach) + .081*retry-.12*(1-reach))
    const y = mix(1.12,ty+.052,reach) - .044*seek - .013*retry
    const angle = -Math.PI/2+side*(.54+.095*Math.cos(t*1.36)+.14*retry)
    // The pad rises before it reaches out and settles on contact.
    const h = .11*reach*(1-seek)+.14*Math.sin(Math.PI*reach)
    return {x:x,y:y,angle:angle,size:.65,phase:seek,effort:reach,look:side*(.22*seek-.14*retry),
        bend:side,alpha:1,lift:h,spotX:tx+side*(.014*Math.sin(2*t)+.091*slip+.08*ease(.62,.76,s)),
        spotY:ty-.026+.011*Math.cos(2.4*t)-.014*slip,
        glow:ease(0,.09,s)*(1-ease(.71,.96,s)) }
}

function koi(p,t,aspect,floor,radius,second) {
    const s = clamp(t/p.span)
    const v = second ? clamp((s-.083)*1.12) : s
    const length = Math.min(aspect*.168,.30)*(second ? .71 : 1)
    const startX = .36*radius, startY = .59*radius
    const x1 = Math.min(.57*aspect,radius*.83+.21)
    const endX = p.peek ? .44*aspect : aspect*(.72+.23*p.c)
    const lane = floor - (second ? .218 : .102) - .028*p.b
    // An initially steep ascent from beneath the record, then a shallow
    // winding glide along the foot of the reading column before diving.
    function point(k) {
        const q = 1-k
        const x = q*q*startX + 2*q*k*x1+k*k*endX
        const y = mix(startY,lane,1-Math.pow(q,5)) +
                (.036+.031*p.a)*Math.sin(k*8+p.b*2)*(1-q*q)
        // Leave room for the two sets of fins and the bow waves when the
        // tracks flatten into the bottom of the reading column.
        const clearance = second ? .161+.009*Math.sin(k*5+p.c*3) : .079
        const margin = floor-clearance + .014*Math.sin(k*9+2*p.b)
        return [x,mix(y,margin,ease(.32,.50,x/aspect))]
    }
    const u = v + .027*Math.sin(10*v)
    const pos = point(u), left = point(u-.018), right = point(u+.018)
    const yaw = Math.atan2(right[1]-left[1],right[0]-left[0])
    const heading = Math.atan2(pos[1]-left[1],pos[0]-left[0])
    const wake = ease(.015,.16,v)*(1-ease(p.peek ? .43 : .74,p.peek ? .66 : .982,v))
    return {x:pos[0],y:pos[1],angle:yaw,size:length,
        phase:t*(second ? 5.8 : 4.65)+.55*Math.sin(t*1.47),effort:.62+.28*Math.cos(v*10),
        look:second ? 1 : 0,bend:Math.max(-.45,Math.min(.45,(yaw-heading)*12)),
        alpha:wake,lift:0,spotX:0,spotY:0,glow:0}
}
