#version 440
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec4 light; // colour and primitive type
layout(location=1) out vec4 shape; // transverse coordinates and soft edge parameters
layout(location=2) out vec2 screen;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 params;    // existing brightness in w
    vec4 primary;
    vec4 secondary;
    int motif;
    float veil;
    vec4 view;      // logical width, height, last column, texture scale
    vec4 flight;    // path, star depth, scintillation phase, impulse velocity
    vec4 depths;    // ring position, ring index, mote phase, tracer phase
    vec4 energy;    // impact age, strength, envelope, studio colours
} u;

const float TAU = 6.283185307;
const float BEND = .65;
float span;
vec2 eye;
vec2 tangent;
float bank;

float hash(float i) {
    vec3 p = fract(i * vec3(.1031,.1030,.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
vec2 axis(float a) { return vec2(cos(a),sin(a)); }
vec2 perpendicular(vec2 v) { return vec2(-v.y,v.x); }
vec2 path(float x) {
    return vec2(2.5*sin(.37*x)+.66*sin(.61*x+.8),
                .64*sin(.32*x+1.2)+.24*cos(.55*x));
}
vec2 slope(float x) {
    return vec2(.925*cos(.37*x)+.4026*cos(.61*x+.8),
                .2048*cos(.32*x+1.2)-.132*sin(.55*x));
}

// Project every slice relative to the local tangent. Only cruise distance
// enters the centreline, bank, filaments and vanishing point.
vec2 centre(float z) {
    float d = 7.5*(1.0-2.0/(1.0+exp(2.0*z/7.5)));
    return span*.78*BEND*.69*((path(u.flight.x+d)-eye)/d-tangent);
}
vec2 project(float z, float angle, float radius) {
    float twist = bank+.042*sin((u.flight.x+z)*.43);
    return centre(z)+axis(angle+twist)*(span*.78*radius/z);
}
float wave(float z) {
    float d = (u.energy.x*29.0-(12.0-z))/2.6;
    return exp(-d*d)*u.energy.y;
}
vec3 ice() {
    return mix(mix(u.primary.rgb,vec3(1.0),.44),vec3(.43,.91,1.0),u.energy.w);
}
vec2 strand(float z, float angle, float phase, float drift, float radius, bool broad) {
    float w = z+u.flight.x;
    return project(z,angle+drift*sin(w*(broad ? .66 : .72)+phase),
                   radius+(broad ? 0.0 : .023*sin(w*1.1+phase)));
}

// Collapse the first and last column so adjacent strips are linked only
// by zero-area triangles, even when the two objects are far apart.
vec2 strip(float column, float count) {
    float local = mod(column,count);
    float side = (local < .5 || local > count-1.5) ? 0.0 : qt_MultiTexCoord0.y;
    return vec2(clamp(local-1.0,0.0,count-3.0),2.0*side-1.0);
}

vec2 filament(float column) {
    float id = floor(column/93.0);
    vec2 p = strip(column,93.0);
    float z = .28+p.x*.17;
    bool broad = id < 18.0;
    float j = broad ? id : id-18.0;
    float q = j*11.0+1.0;
    float phase = broad ? j*.8 : TAU*hash(q+1.0);
    float angle = broad ? j*TAU/18.0 : (j+.55*hash(q))*TAU/104.0;
    float radius = broad ? 1.0 : .92+.15*hash(q+2.0);
    float drift = broad ? .075 : .055*hash(q+3.0);
    vec2 pos = strand(z,angle,phase,drift,radius,broad);
    vec2 dir = strand(z+.025,angle,phase,drift,radius,broad)-pos;
    vec2 normal = perpendicular(dir)*inversesqrt(max(.000001,dot(dir,dir)));
    float c = broad ? (mod(j,5.0)<.5 ? 1.0 : 0.0) : hash(q+4.0);
    vec3 tint = c > .82 ? u.secondary.rgb : c > .56 ? ice() : u.primary.rgb;
    float glow = u.energy.z;
    float fade = 1.0-smoothstep(7.0,15.58,z);
    if (broad) {
        light = vec4(tint*(.041+.063*glow)*fade,1.0);
        shape = vec4(p.y,0.0,0.0,0.0);
        return pos+normal*p.y*span*.046;
    }
    float width = .38+1.3*pow(hash(q+5.0),3.0);
    float base = (.18+.8*pow(hash(q+6.0),2.0))*(.53+.85*glow);
    float run = mod(z-.4+u.depths.w-phase*3.3,4.8);
    float dash = mod(j,2.0)<.5 ? smoothstep(0.0,.09,run)
        *(1.0-smoothstep(.18+.19*width,.33+.19*width,run)) : 0.0;
    vec3 accent = ice()*dash*(.24+.39*glow);
    light = vec4((tint*(base+.12*wave(z))+accent)*fade,2.0);
    float extent = max(2.0/u.view.w,width*(3.4+1.6*glow));
    shape = vec4(p.y*extent,width,extent,.16);
    return pos+normal*p.y*extent;
}

vec2 contour(float column, bool arc) {
    float count = arc ? 23.0 : 163.0;
    float index = floor(column/count);
    float j = mod(index,4.0);
    float ring = arc ? floor(index/4.0) : index;
    float id = mod(ring+u.depths.y,1500.0);
    float z = .35+(ring+1.0)*.83-u.depths.x;
    vec2 p = strip(column,count);
    float angle = arc ? id*1.37+j*1.57+.12*sin(id+j)+p.x*(.31+.2*sin(id*.7+j))/20.0
                      : TAU*p.x/160.0;
    float r = span*.78/z;
    float width = arc ? max(.6,r*.004) : max(.4,r*.003);
    float extent = max(2.0/u.view.w,r*(arc ? .009 : .017));
    float value = arc ? .15+u.energy.z*.19+wave(z)*.38 : .055+u.energy.z*.12+wave(z)*.25;
    float pick = arc ? mod(id+j,3.0) : (mod(id,5.0)<.5 ? 2.0 : 0.0);
    vec3 tint = pick > 1.5 ? u.secondary.rgb : pick > .5 ? ice() : u.primary.rgb;
    float fade = (1.0-smoothstep(6.5,14.45,z))*smoothstep(.35,.58,z);
    light = vec4(tint*value*fade,2.0);
    shape = vec4(p.y*extent,width,extent,arc ? .08 : .24);
    return centre(z)+axis(angle)*(r*(arc ? .98+.025*sin(j+id) : 1.0)+p.y*extent);
}

vec2 particle(float column, bool stars) {
    vec2 corner = strip(column,4.0);
    float id = floor(column/4.0);
    float q = id*9.0+1.0;
    float pixel = 1.0/u.view.w;
    float c = hash(q+4.0);
    float size = hash(q+3.0);
    vec2 pos;
    float r, alpha, trail = 0.0;
    vec3 tint;
    if (!stars) {
        float z = .3+mod(hash(q)*14.0-u.depths.z,14.0);
        pos = project(z,TAU*hash(q+1.0),.64+.43*hash(q+2.0));
        r = min(2.8,(.25+size*.95)*(.48+1.1/z));
        alpha = (.4+.48*u.energy.z+.22*wave(z))*smoothstep(0.0,3.0,14.3-z)*smoothstep(.3,.5,z);
        tint = c < .22 ? u.secondary.rgb : ice();
    } else if (id >= 4800.0) {
        // Infinitely distant dust remains fixed through every impulse.
        pos = (vec2(hash(q),hash(q+1.0))-.5)*u.view.xy;
        r = .32+size*.25;
        alpha = .11+.23*c;
        tint = mix(u.primary.rgb,vec3(1.0),.45);
    } else {
        vec2 xy = (vec2(hash(q),hash(q+1.0))-.5)*3.8;
        float z = .12+mod(hash(q+2.0)*3.8-u.flight.y,3.8);
        pos = xy*(max(u.view.x,u.view.y)*.83/z);
        r = min(3.4,(.25+pow(size,4.0)*1.45)*(.43+1.12/z));
        alpha = (.25+.75*hash(q+5.0))*(.86+.14*sin(u.flight.z+TAU*hash(q+6.0)))
              * min(1.0,(3.92-z)*3.0)*smoothstep(.12,.21,z);
        vec3 studio = c < .12 ? vec3(1.0,.843,.69)
                    : c < .42 ? vec3(.584,.741,1.0) : vec3(.835,.906,1.0);
        vec3 custom = mix(mix(u.primary.rgb,u.secondary.rgb,c),vec3(1.0),.23+.38*size);
        tint = mix(custom,studio,u.energy.w);
        float dz = min(.12,u.flight.w*.027);
        trail = length(pos)*dz/(z+dz);
    }
    float halo = stars ? smoothstep(1.0,1.25,r) : 0.0;
    float bound = max(r+pixel,r*5.0*halo);
    vec2 radial = pos*inversesqrt(max(.000001,dot(pos,pos)));
    vec2 offset = vec2(mix(-bound-trail,bound,corner.x),corner.y*bound);
    shape = vec4(offset,r,trail);
    light = vec4(tint*alpha,3.0+halo);
    return pos+radial*offset.x+perpendicular(radial)*offset.y;
}

void main() {
    span = min(u.view.x,u.view.y);
    bool stars = u.motif == 5;
    float column = floor(qt_MultiTexCoord0.x*u.view.z+.5);
    if (!stars) {
        eye = path(u.flight.x);
        tangent = slope(u.flight.x);
        bank = -.12*(slope(u.flight.x+1.7).x-tangent.x)*BEND;
    }
    vec2 pos;
    if (column < 4.0) {
        vec2 p = strip(column,4.0);
        pos = u.view.xy*vec2(p.x-.5,p.y*.5);
        light = vec4(0.0);
        shape = vec4(stars ? vec2(0.0) : centre(15.58)/span,0.0,0.0);
    } else {
        float i = column-4.0;
        const float rings = 122.0*93.0;
        const float arcs = rings+18.0*163.0;
        const float motes = arcs+72.0*23.0;
        if (stars) pos = particle(i,true);
        else if (i < rings) pos = filament(i);
        else if (i < arcs) pos = contour(i-rings,false);
        else if (i < motes) pos = contour(i-arcs,true);
        else pos = particle(i-motes,false);
    }
    screen = pos/span;
    gl_Position = u.qt_Matrix*vec4(pos+.5*u.view.xy,0.0,1.0);
}
