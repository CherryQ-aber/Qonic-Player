#version 440
#extension GL_GOOGLE_include_directive : require
layout(location=0) in vec4 emission;
layout(location=1) in vec4 local;
layout(location=0) out vec4 fragColor;
#include "filament.glsl"

float bell(float x) { return exp2(-x*x); }

void main() {
    float size = local.z;
    float pixel = local.w;
    float power;
    if (emission.w > .5) {
        float r = length(local.xy);
        float point = (1.0-smoothstep(size-.54*pixel,size+.54*pixel,r))*min(1.0,1.75*size/pixel);
        power = point+.36*u.gains.y*bell(.64*r/size);
    } else {
        float width = sqrt(size*size+pixel*pixel*.72);
        float core = 1.02*bell(2.1*local.x/width)*size/width;
        float haze = .50*u.gains.y*bell(2.15*local.x/local.y)*size/local.y;
        power = core+haze;
    }
    // Add light to the existing scene without making an opaque layer.
    fragColor = vec4(emission.rgb*power,0.0)*u.qt_Opacity;
}
