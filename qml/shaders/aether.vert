#version 440
#extension GL_GOOGLE_include_directive : require
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec4 light;
layout(location=1) out vec4 thread;
layout(location=2) out vec4 dust;
#include "filament.glsl"

const float STRIDE = 195.0;

mat2 rotate2(float a) {
    float c = cos(a), s = sin(a);
    return mat2(c,s,-s,c);
}

// Advection along the sphere. Each neighbouring line in a veil samples
// the same smooth folds at a slightly different latitude and longitude.
vec4 surface(float a, float v, float sheet, float t) {
    float width = .34+1.07*u.form.x;
    float depth = .28+1.03*u.form.y;
    float wave = .12+1.35*u.form.w;
    float k = v*width;
    float turn = t*(sheet == 3.0 ? -.47 : .24);
    float p = a+turn+.8*sheet;
    float eddy = sin(3.0*p-.92*t+.85*k)+.62*sin(5.0*p+t-1.17*k);
    float curl = sin(7.0*p+.83*t+3.65*k+.73*eddy);
    float ripple = cos(11.0*p-t+4.03*k);
    float longitude = a+turn;
    float latitude, stretch;
    if (sheet == 0.0) {
        // Grazing paths are the soft, blue-violet silhouette.
        latitude = .5*k+.095*wave*(eddy+.37*curl);
        longitude += .055*eddy+.1*k;
        stretch = 1.0+wave*(.009*eddy+.006*curl+.003*ripple);
    } else if (sheet == 1.0) {
        // The front folds bunch, twist past one another and open again.
        latitude = .64+.285*k+wave*(.126*eddy+.092*curl+.029*ripple);
        longitude += .19*k+.084*wave*eddy+.034*curl;
        stretch = .987+.019*k+.033*wave*curl;
    } else if (sheet == 2.0) {
        // An open sweep crossing the front, turning away at its edges.
        latitude = .98+.255*k+wave*(.26*sin(2.0*p+.85*k-t)+.13*eddy+.065*curl);
        longitude += -.35*k+.16*wave*eddy;
        stretch = .95+.032*wave*eddy;
    } else {
        latitude = -.62+.29*k+wave*(.15*eddy+.07*curl);
        longitude += .23*k-.12*wave*eddy;
        stretch = .968+.028*wave*curl;
    }
    latitude *= depth;
    // Neighbouring longitudes bunch up at the moving pole. Carry their
    // spacing through the tilt so the fade follows the fold, not the screen.
    float spacing = cos(latitude);
    vec3 pos = vec3(vec2(cos(longitude),sin(longitude))*spacing, sin(latitude));
    pos.xz = rotate2(.16*sin(.76*t+.34)) * pos.xz;
    pos.yz = rotate2(.14*sin(.58*t-.71)) * pos.yz;
    float gain = stretch;
    if (gain > 1.10) gain = 1.10+.083*(1.0-exp(-(gain-1.10)/.083));
    return vec4(pos*gain, abs(spacing));
}

// Same lane and wrapped phase cell as the original fragment beads.
float noiseAt(vec2 cell) {
    vec3 p = fract(vec3(cell.xyx)*vec3(.1031,.1030,.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

// A strike carries age in seconds, strength, stereo balance and mid energy.
// Positive lobes share the remaining headroom instead of adding radii.
float strike(vec4 hit, float delay, float decay, vec2 accent) {
    if (hit.y <= 0.) return 1.;
    float age = max(0.,hit.x-delay);
    float envelope = (1.-exp(-age/.015))*exp(-max(0.,age-.035)*decay);
    return 1.-min(1.,hit.y*envelope*(1.+dot(hit.zw,accent)));
}

vec2 scatter(vec2 cell, vec2 pos, float relative, float a, float v, float t) {
    float rank = noiseAt(cell+vec2(7.,43.));
    float delay = .038*min(1.,relative)+.024*noiseAt(cell+vec2(19.,3.));
    float lifetime = .76+.48*noiseAt(cell+vec2(31.,9.));
    float decay = 3.2/(u.dynamicsGain.z*lifetime);
    float eddy = sin(3.*a+.7*v-.92*t);
    float density = .5+.5*sin(4.*a+2.3*v-.7*t+.4*eddy);
    vec2 accent = vec2(.20*pos.x,.22*(density-.5));
    float remaining = strike(u.wave0,delay,decay,accent)*strike(u.wave1,delay,decay,accent)
                    * strike(u.wave2,delay,decay,accent)*strike(u.wave3,delay,decay,accent)
                    * strike(u.wave4,delay,decay,accent)*strike(u.wave5,delay,decay,accent);
    float support = u.modulation.x*(1.+u.modulation.y*accent.y);
    float energy = 1.-(1.-support)*remaining;
    // Keep the dense veil close. The upper 20.5% spread and the last
    // 9.5% can escape the silhouette. All weights belong to moving beads.
    float weight = noiseAt(cell+vec2(2.,23.));
    float spread = rank < .70 ? .055*rank*rank
                 : rank < .905 ? .115+.13*(rank-.70)/.205 : .245+.19*weight;
    float travel = u.dynamicsGain.x*energy*(.018+.027*density+u.dynamicsGain.y*spread);
    if (travel > .113) travel = .113+.047*(1.-exp(-((travel-.113)/.047)));
    float side = .33*(2.*noiseAt(cell+vec2(61.,17.))-1.);
    return (pos+side*vec2(-pos.y,pos.x))*(travel/max(.46,relative));
}

void main() {
    bool beads = u.dynamicsGain.w > .5;
    float stride = beads ? 4.*277. : STRIDE;
    float column = floor(qt_MultiTexCoord0.x*u.viewport.y+.5);
    float index = floor(column/stride);
    float lane = u.viewport.z+index;
    float slot = column-index*stride;
    float side = slot < .5 || slot > 193.5 ? -1.0 : 2.0*qt_MultiTexCoord0.y-1.0;
    float arc = clamp((slot-1.0)/192.0,0.0,1.0);
    float q = (lane+.5)/u.gains.w;
    float sheet = q<.27 ? 0.0 : q<.61 ? 1.0 : q<.84 ? 2.0 : 3.0;
    float v = sheet==0.0 ? q/.27 : sheet==1.0 ? (q-.27)/.34
            : sheet==2.0 ? (q-.61)/.23 : (q-.84)/.16;
    v = 2.0*v-1.0;
    float t = u.clockData.y*1.9;
    float period = sheet==0.0 ? 219.0 : sheet==1.0 ? 277.0 : sheet==2.0 ? 197.0 : 237.0;
    float drift = 3.8*v+t*(sheet==3.0 ? -8. : 9.5);
    float id = floor(slot*.25);
    float variance = 0., shift = 0.;
    if (beads) {
        // Collapse unused cells, including the entire mesh during a rest.
        if (u.modulation.w <= 0. || id >= period) {
            light = thread = dust = vec4(0.);
            gl_Position = vec4(0.,0.,0.,1.);
            return;
        }
        float corner = slot-4.*id;
        side = corner == 0. || corner == 3. ? -1. : 2.*qt_MultiTexCoord0.y-1.;
        variance = noiseAt(vec2(id,lane));
        shift = .42*(variance-.5);
        // Invert phase + jitter at the CURRENT time. The maximum slope
        // of this fixed-point iteration is 4*pi/197, including the seam.
        float origin = fract((id-shift-drift)/period);
        float phi = 4.*v+t;
        arc = origin-sin(phi+2.*TAU*origin)/period;
        arc = origin-sin(phi+2.*TAU*arc)/period;
        arc = fract(origin-sin(phi+2.*TAU*arc)/period);
    }
    float a = TAU*arc;
    vec4 samplePoint = surface(a,v,sheet,t);
    vec3 p = samplePoint.xyz;
    vec2 tangent = surface(a+.006,v,sheet,t).xy-p.xy;
    vec2 normal = vec2(-tangent.y,tangent.x)*inversesqrt(max(.00000001,dot(tangent,tangent)));
    float radius = u.clockData.w;
    float front = smoothstep(-.32,.78,p.z);
    float edge = 1.0-smoothstep(.03,.36,abs(p.z));
    float shimmer = .5+.5*sin(3.0*a+2.3*v+sheet+t+.9*sin(2.0*a-t));
    float spark = .5+.5*cos(7.0*a-3.7*v+2.2*sheet-1.4*t);
    float pearl = pow(shimmer*spark,3.0);
    // Colour travels with the folds. Each veil crosses the others at its
    // own depth and a different phase, including at the luminous rim.
    float dye = a+.38*v+.38*sheet+.32*sin(3.0*a+.66*t+v);
    float stream = .87*sin(2.0*dye-1.72*t+.84*p.z)
                 + .72*cos(a+1.24*t-1.18*v-.43*sheet)
                 + .39*sin(3.0*a+.91*t+2.2*v+1.34*p.z);
    float mixColor = smoothstep(-.62,.62,stream);
    vec3 ink = mix(u.firstColor.rgb,u.lastColor.rgb,mixColor);
    vec3 rim = mix(vec3(.13,.50,1.0),vec3(.59,.41,1.),mixColor);
    ink = mix(ink,rim,.63*edge*u.clockData.z);
    ink = mix(ink,vec3(1.0),.055+.53*pearl+.095*edge);
    float relative = length(p.xy);
    float veil = (.35+.65*front)*(.42+.58*shimmer)*(.64+.36*spark);
    veil *= (1.0-.45*pow(abs(v),3.0))*smoothstep(.06,.44,relative);
    veil *= mix(.14,1.,smoothstep(.008,.20,samplePoint.w));
    float weight = sheet==0.0 ? .43 : sheet==1.0 ? 1. : sheet==2.0 ? .68 : .77;
    float density = pow(155.0/u.gains.w,.62);
    veil *= weight*density*mix(u.form.z*1.72,1.,smoothstep(.4,.87,relative));
    float glint = exp2(-56.0*v*v)*(.45+1.2*shimmer);
    float filament = sheet==1.0 ? .079+.29*glint : sheet==0.0 ? .006 : .021+.042*glint;
    float pixel = u.viewport.w;
    float scale = max(.62*pixel,radius/300.);
    float size = (.53+.40*front+.25*shimmer+.26*edge)*scale;
    float span = max(1.7*pixel,3.2*size);
    vec2 center = p.xy*radius;
    float phase = period*arc + 3.8*v + sin(v*4.+a*2.+t) + t*(sheet==3.0 ? -8. : 9.5);
    if (beads) {
        center += radius*scatter(vec2(id,lane),p.xy,relative,a,v,t);
        // Match the phase cell's two edges, including foreshortening.
        // This also stops many overlapping halos at a moving pole.
        float slope = period+2.*TAU*cos(v*4.+a*2.+t);
        float pitch = min(pixel/.07,length(tangent)*radius*TAU/(.006*slope));
        phase = clamp(((slot-4.*id < 2. ? -.5 : .5)+shift)*pitch,-span,span);
        center += phase*vec2(normal.y,-normal.x);
        filament = 0.;
    }
    light = vec4(ink*veil,filament);
    thread = vec4(side*span,phase,size,pixel);
    dust = vec4(beads ? variance : lane,period,.97+.67*pearl,scale);
    gl_Position = u.qt_Matrix*vec4(center+side*span*normal+.5*u.viewport.xx,0.0,1.0);
}
