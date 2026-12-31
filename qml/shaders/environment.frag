#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 params; // aspect, ambient seconds, tension, brightness
    vec4 primary;
    vec4 secondary;
    float fieldMix;
    vec4 wave0;
    vec4 wave1;
    vec4 wave2;
    vec4 wave3;
    vec4 wave4;
    vec4 wave5;
    vec4 wave6;
    vec4 wave7;
    vec4 wave8;
    vec4 wave9;
    vec4 wave10;
    int motif;
    float veil;
    float coverMix;
    vec4 nw;
    vec4 ne;
    vec4 sw;
    vec4 se;
} u;

float bell(float x) { return exp2(-x*x); }
float pool(vec2 p) { return exp2(-dot(p,p)); }

// A soft leading edge and a longer wake. Each pulse keeps its launch point.
vec2 front(vec4 wave, vec2 uv, vec2 metric, float fold, float grain) {
    if (wave.w <= 0.0) return vec2(0.0);
    vec2 d = (uv-wave.xy)*metric;
    float r = length(d);
    vec2 dir = d / max(r,0.05);
    float dist = r * (1.0 + 0.155*dir.x*dir.y + 0.13*fold)
               + min(r,0.26) * (0.085*grain + 0.14*dir.y*fold);
    float age = wave.z;
    float span = 0.40 + 0.19*wave.w;
    float x = dist - age*span;
    float life = wave.w * smoothstep(0.0,0.12,age) * (1.0-smoothstep(0.3,3.25,age));
    float crest = bell(x/(0.029+0.031*r));
    float wake = bell((x+0.095)/(0.12+0.09*r));
    float arc = 0.14 + 0.86*smoothstep(-0.65,0.92,grain + 0.36*dir.x - 0.32*dir.y);
    return life * arc * vec2(crest,wake);
}

// Aurora: a folded sheet with a bright hem and a longer translucent falloff.
// Nearby rays shear more than the distant layer as the ribbons open.
vec3 curtain(vec2 p, float t, float energy, vec3 a, vec3 b) {
    float x = p.x + 0.065*sin(5.0*p.y + t*0.27) + 0.36*p.y;
    float bend = sin(3.9*x + 0.41*t) + 0.46*sin(7.1*x - 0.26*t);
    x += (0.06+0.03*energy)*bend;
    float crest = 0.18*sin(4.4*x+0.19*t) + 0.085*sin(8.0*x-0.4*t);
    float pleats = sin(17.0*x + 2.0*sin(6.0*x+t*0.22) + t*0.27);
    float y = p.y - crest - 0.038*pleats;
    float beam = max(0.0,-y);
    float rib = 0.5+0.5*sin(131.0*x+7.0*pleats+6.0*beam-0.56*t);
    float grain = 0.5+0.5*sin(237.0*x+1.4*pleats+0.3*t);
    float width = 0.155 + 0.18*energy;
    float veil = smoothstep(-0.04,0.045,-y)*bell(y/width);
    float edge = bell(y/(0.017+0.018*energy)) + 0.28*bell((y+0.035)/0.084);
    float focus = 0.58 + 0.34*cos(8.2*x+0.46*t) + 0.08*pleats;
    vec3 tint = mix(a,b,clamp(0.18 + 0.72*beam/width + 0.19*sin(4.2*x+t*.3),0.0,1.0));
    return tint*focus*(0.40*edge + veil*(0.32+0.095*rib+0.042*grain));
}

vec3 aurora(vec2 p, float t, float e, vec3 a, vec3 b) {
    vec2 q = p*vec2(1.0,1.05-0.23*e);
    vec3 light = curtain(q-vec2(0.0,0.02),t,e,a,b);
    light += 0.68*curtain(vec2(-q.x*.81+.4,q.y+.15),t*.64+8.0,e,b,a);
    light += 0.42*curtain(vec2(q.x*1.21-.16,q.y-.24),t*.87+5.2,e,mix(a,b,.35),b);
    return (0.83+0.53*e)*light + 0.08*mix(a,b,0.5)*bell(p.y*2.5);
}

float hash21(vec2 p) {
    vec3 h = fract(p.xyx * vec3(.1031,.1030,.0973));
    h += dot(h,h.yzx+33.33);
    return fract((h.x+h.y)*h.z);
}
float noise2(vec2 p) {
    vec2 cell = floor(p), f = fract(p);
    f = f*f*(3.0-2.0*f);
    return mix(mix(hash21(cell),hash21(cell+vec2(1,0)),f.x),
               mix(hash21(cell+vec2(0,1)),hash21(cell+vec2(1,1)),f.x),f.y);
}
float fog(vec2 p) {
    mat2 rot = mat2(1.68,1.26,-1.26,1.68);
    float n = 0.0, amount = .55;
    for (int i=0; i<4; ++i) {
        n += amount*noise2(p);
        p = rot*p+5.37;
        amount *= .50;
    }
    return n;
}
// One candidate per cell; the partial edge cells fade to zero. No particle buffers.
float motes(vec2 p,float radius) {
    vec2 cell = floor(p);
    vec2 v = fract(p)-.21-.58*vec2(hash21(cell),hash21(cell+77.0));
    float power = hash21(cell+41.0);
    float d = length(v)/radius;
    return power*power*(bell(d)+.10*bell(.23*d));
}
vec3 nebula(vec2 p, float t, float e, vec3 a, vec3 b) {
    vec2 q = p+vec2(.03*sin(t*.13),.021*cos(t*.1));
    float deep = fog(q*2.9 + t*vec2(.014,-.009));
    float wisp = fog(q*5.4+vec2(deep*2.9-t*.041,deep*.86+t*.018));
    float nearFog = fog(q*8.3+vec2(t*.046,wisp*1.6-t*.021));
    float arc = p.y+.34*p.x+.49*(deep-.53)+.17*(wisp-.48);
    float hollow = smoothstep(.10,.42,length(p+vec2(.12,-.04)));
    float band = bell(arc/(.185+.085*e))*(.42+.58*hollow);
    float cloud = smoothstep(.18,.83,wisp+.20*deep);
    float dust = smoothstep(.33,.81,nearFog);
    vec3 mist = mix(b,a,smoothstep(.28,.72,deep+.33*p.x));
    vec3 light = b*(.025+.16*deep*deep) + mist*band*cloud*(.54+.46*e);
    light += mix(a,mist,.36)*band*bell((wisp-.63)*8.0)*(.16+.12*e);
    light *= 1.0-.75*dust*bell((arc+.02)*5.0);
    vec2 sky = p*24.0+vec2(t*.002,.1);
    float phase = hash21(floor(sky)+13.0);
    float stars = motes(sky,.034)*(.33+.09*sin(t*(.46+.5*phase)+phase*6.28));
    stars *= (1.0-.81*cloud*band)*(1.0-.53*dust);
    // Stellar temperature is stable per cell, independent of twinkle and beat.
    vec3 starlight = mix(vec3(.64,.75,.91),vec3(.92,.78,.63),hash21(floor(sky)+53.0));
    vec3 farLight = mix(starlight,mist,.12)*stars;
    vec3 pigment = mix(a,b,.28);
    vec3 dustLight = mix(vec3(.50,.61,.74),pigment,.44)
                   * .54*motes(p*10.0+vec2(-t*.061,t*.027),.022)
                   + mix(vec3(.72,.56,.43),pigment,.38)
                   * .25*motes(p*3.6+vec2(t*.074,t*.043),.016);
    return light + farLight + dustLight*(.72+.36*e);
}

// Artwork: a moving stack of contour-cut laminae. The spatial source is the
// decoded sleeve's four quadrant means, including their luminance relationship.
vec3 sleeve(vec2 p, float t, float e, vec3 a, vec3 b) {
    vec3 luma = vec3(.2126,.7152,.0722);
    vec2 slope = vec2(dot(u.ne.rgb+u.se.rgb-u.nw.rgb-u.sw.rgb,luma),
                      dot(u.sw.rgb+u.se.rgb-u.ne.rgb-u.nw.rgb,luma));
    float tilt = -.38+.59*slope.x+.08*sin(.17*t);
    vec2 q = mat2(cos(tilt),-sin(tilt),sin(tilt),cos(tilt))*p;
    vec2 uv = smoothstep(vec2(-.62,-.48),vec2(.62,.48),p+.046*sin(q.yx*5.0+t*.21));
    vec3 pigment = mix(mix(u.nw.rgb,u.ne.rgb,uv.x),mix(u.sw.rgb,u.se.rgb,uv.x),uv.y);
    float tone = dot(pigment,luma);
    float curve = q.y+.13*sin(3.9*q.x+t*.25+slope.y*2.0)+.15*slope.y
                + (.04+.062*e)*sin(7.0*q.x-3.7*q.y-t*.16);
    float stratum = 6.6*curve+1.9*tone+.25*sin(.29*t);
    float cut = fract(stratum);
    float edge = .58+.42*sin(3.4*q.x+floor(stratum)*1.63+.22*t);
    float relief = .16+.21*cut+.29*bell(cut*5.8)+.16*bell((cut-.92)*19.0)*edge;
    float penumbra = .50+.50*bell((curve-.14)*3.4);
    vec3 ink = mix(a,b,smoothstep(-.43,.43,curve+.15*sin(4.4*q.x+t*.17)));
    vec3 color = mix(ink,(pigment+.12*ink)/(.64+.48*tone),u.coverMix);
    float fibre = .028*(hash21(floor(p*680.0))-.5);
    float foil = edge * bell((cut-.82)*48.0) * (.15+.16*e);
    return color*(relief+fibre)*penumbra*(.87+.64*e)
         + ink*(.040+.09*bell(curve*7.0)+.055*bell((curve+.29)*8.0)+foil);
}

void main() {
    vec2 uv = qt_TexCoord0;
    float aspect = u.params.x, t = u.params.y, energy = u.params.z;
    vec2 p = uv-0.5;
    vec2 metric = vec2(aspect,1.0);
    vec2 q = p * vec2(min(aspect,2.2),1.0);
    vec3 a = u.primary.rgb;
    vec3 b = u.secondary.rgb;
    vec3 base = vec3(0.021,0.032,0.064);
    vec3 light;
    if (u.motif == 1) light = aurora(q,t,energy,a,b);
    else if (u.motif == 3) light = nebula(q,t,energy,a,b);
    else if (u.motif == 4) light = sleeve(q,t,energy,a,b);
    else {
        float drift = sin(0.137*t+1.7*q.x) + 0.58*cos(t*0.091-3.4*q.y);
        float fold = sin(3.3*q.x+2.7*q.y+drift) * cos(3.6*q.y-0.073*t);
        float seam = q.y+0.23*q.x+0.21*fold+0.092*drift;
        float lift = 0.76+0.69*energy;
        float distanceLight = pool((p-vec2(-0.38+0.14*drift,-0.32+0.12*fold))*vec2(2.4,2.7)/lift);
        float nearLight = pool((p-vec2(0.39+0.12*fold,0.24-0.14*drift))*vec2(2.8,2.45)/lift);
        light = a*(0.31*distanceLight+0.09*bell((seam+0.28)*3.3))
                   + b*(0.34*nearLight+0.083*bell((seam-0.31)*4.1));
        light *= (0.72+0.75*energy)*(0.62+0.38*smoothstep(0.03,0.45,length(q)));
        if (u.fieldMix > 0.001) {
            // Oblique laminae bend the advancing wave and catch its afterglow.
            float grain = sin(9.7*seam + 4.2*q.x - t*0.34 + 1.45*fold);
            grain += 0.43*cos(13.3*q.x - 11.8*q.y + 2.2*grain + t*0.216);
            vec2 f = front(u.wave0,uv,metric,fold,grain)+front(u.wave1,uv,metric,fold,grain)
                   + front(u.wave2,uv,metric,fold,grain)+front(u.wave3,uv,metric,fold,grain)
                   + front(u.wave4,uv,metric,fold,grain)+front(u.wave5,uv,metric,fold,grain)
                   + front(u.wave6,uv,metric,fold,grain)
                   + front(u.wave7,uv,metric,fold,grain)
                   + front(u.wave8,uv,metric,fold,grain)
                   + front(u.wave9,uv,metric,fold,grain)
                   + front(u.wave10,uv,metric,fold,grain);
            f = f/(1.0+0.72*f);
            // Advect only material coordinates. The wave metric above stays in stage space.
            float x = q.x - 0.088*t;
            float farX = q.x - 0.054*t;
            float pleat = sin(3.3*x + 2.7*q.y + 0.34*sin(0.22*t))
                        * cos(3.6*q.y - 0.073*t);
            float ribbon = q.y + 0.20*sin(1.34*farX) + 0.19*pleat + 0.076*drift;
            grain = sin(9.7*ribbon + 4.2*x + 1.45*pleat)
                  + 0.43*cos(13.3*x - 11.8*q.y + 2.2*sin(5.0*farX+q.y));
            float sheet = ribbon + 0.062*grain + 0.24*f.y - 0.048*f.x;
            float thread = sin(21.0*sheet - 1.9*grain + 2.2*pleat);
            float silk = bell((thread-0.82)*3.1) * (0.25+0.75*bell(sheet*2.8));
            vec3 tint = mix(b,a,0.5+0.5*sin(5.7*ribbon + 0.85*grain));
            vec3 flare = mix(tint,vec3(0.8,0.96,1.0),0.28);
            float vein = 27.0*sheet + 1.7*grain + 0.8*sin(16.0*x + 0.21*pleat);
            float caustic = bell(3.2*sin(vein)) * bell(2.9*sheet);
            vec3 threads = (0.035+0.6*f.y+0.34*f.x) * caustic * flare;
            light += u.fieldMix*threads;
            light += u.fieldMix*(tint*(0.024+0.034*silk+0.28*f.y)
                   + flare*(0.30+0.61*silk)*f.x + a*0.16*f.y*thread);
        }
    }
    float edge = 1.0-0.38*smoothstep(0.26,0.75,length(p));
    // Compress the brightest overlapping fronts without clipping their hue.
    vec3 exposed = edge*light*u.params.w*u.veil;
    vec3 rgb = base + exposed/(1.0+0.48*exposed);
    fragColor = vec4(rgb,1.0)*u.qt_Opacity;
}
