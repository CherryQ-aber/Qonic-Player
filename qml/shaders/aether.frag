#version 440
#extension GL_GOOGLE_include_directive : require
layout(location=0) in vec4 light;
layout(location=1) in vec4 thread;
layout(location=2) in vec4 dust;
layout(location=0) out vec4 fragColor;
#include "filament.glsl"

float noiseAt(vec2 cell) {
    vec3 p = fract(vec3(cell.xyx)*vec3(.1031,.1030,.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}

float bell(float x) { return exp2(-x*x); }

void main() {
    // Keep every spark indexed to its own thread. No frame-local random data.
    float along = thread.y, pixel = thread.w;
    bool beads = u.dynamicsGain.w > .5;
    float sigma = sqrt(.24*dust.w*dust.w+.50*pixel*pixel);
    float silk = light.w*bell(1.18*thread.x/sigma)*dust.w/sigma;
    if (!beads && u.modulation.w >= 1.) {
        fragColor = vec4(light.rgb*silk,0.)*u.qt_Opacity;
        return;
    }
    float variance = dust.x, distance = along;
    if (!beads) {
        float id = floor(along+.5);
        variance = noiseAt(vec2(mod(id,dust.y),dust.x));
        float shift = .42*(variance-.5);
        float stepSize = max(.07,length(vec2(dFdx(along),dFdy(along))));
        distance = (along-id+shift)*pixel/stepSize;
    }
    float size = thread.z*(.5+.65*variance);
    float width = sqrt(size*size+pixel*pixel*.32);
    float r = length(vec2(thread.x,distance))/width;
    float intensity = (.24+1.04*variance*variance)*dust.z*min(1.,size/pixel);
    // The two draws partition one bead's energy. Treble only catches
    // occasional bright tips, without moving the curve or the whole field.
    intensity *= beads ? u.modulation.w : 1.-u.modulation.w;
    intensity *= 1.+.44*u.dynamicsGain.x*u.modulation.z*smoothstep(.89,.99,variance);
    float point = bell(1.28*r)+.32*u.gains.y*bell(.60*r);
    vec3 radiance = light.rgb*(silk+point*intensity*u.gains.x);
    fragColor = vec4(radiance,0.)*u.qt_Opacity;
}
