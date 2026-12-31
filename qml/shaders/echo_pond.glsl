// Coordinates in stage heights. A single surface bends the reflected
// foliage and the light reaching a swimmer at a shallower depth.
const vec2 leafLanding=vec2(.829, .346);
float leafClock(float t) { return mod(t+2.58,11.7); }
const float landingTime=4.54;

// Radial slope of a dispersing packet. Its wavelengths and footprint grow
// with age. The leading crest is narrower than the trailing capillary waves.
vec3 impactSlope(vec2 delta, float age, vec2 drift) {
    if (age<=0. || age>=3.55) return vec3(0.);
    delta.y*=1.17;
    float r=length(delta);
    float front=.113*age+.015*(1.-exp(-6.*age));
    float pitch=.014+.008*age;
    if (abs(r-front)>3.75*pitch) return vec3(0.);
    vec2 dir=delta/max(.0001,r);
    // Refraction by the existing swell perturbs the wavefront gradually.
    float x=(r-front+dot(dir,drift)*min(r,.105)*.068)/pitch;
    float amp=smoothstep(.0,.061,age)*smoothstep(.0,.015,r)
              *(1.-smoothstep(1.38,3.55,age))/(1.+.78*age);
    float envelope=exp2(-x*x*(x>0. ? 4.4 : .51));
    float phase=6.2831853*x*(.90-.061*x);
    return vec3(dir*sin(phase+.43),cos(phase+.43))*envelope*amp;
}

// A few isolated drops over open water. Successive landings stay put after
// contact. The next location changes only after the previous wave has died.
vec3 pondSlope(vec2 p, float aspect, float t) {
    vec2 scale=vec2(aspect,1.);
    vec2 q=p*scale;
    vec2 drift=vec2(sin(dot(q,vec2(19.,13.))-.78*t),sin(dot(q,vec2(-12.,23.))+.54*t));
    vec3 phase=vec3(dot(q,vec2(16.,53.)),dot(q,vec2(-43.,32.)),dot(q,vec2(60.,71.)));
    phase+=vec3(-1.34,.87,-1.76)*t+drift.xyx*vec3(1.22,.84,1.54);
    vec3 c=cos(phase);
    vec2 wind=vec2(.34*c.x-.85*c.y+.36*c.z,c.x+.54*c.y+.45*c.z);
    vec3 slope=vec3(.09*wind+.06*drift,0.);
    float hit=leafClock(t)-landingTime;
    vec2 landing=(p-leafLanding)*scale;
    slope+=impactSlope(landing,hit,drift);
    // A much smaller wave when the short rebound falls back in.
    if(hit>.28 && hit<1.58) {
        slope+=.24*(1.-smoothstep(.65,1.58,hit))
               *impactSlope((landing+vec2(.002,0.))*1.18,hit-.28,drift);
    }
    float cycle=(t+.22)/5.85;
    float id=floor(cycle);
    vec2 site=vec2(.68+.234*grain(vec2(id,6.3)),.552+.31*grain(vec2(11.8,id)));
    float age=fract(cycle)*5.85-.4-.85*grain(vec2(3.9,id));
    slope+=.37*impactSlope((p-site)*scale,age,drift);
    float other=mod(t+5.2,8.17);
    slope+=.45*impactSlope((p-vec2(.34,.856))*scale,other,drift);
    return slope;
}
