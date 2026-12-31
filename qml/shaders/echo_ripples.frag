#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_shore.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 viewport;
    vec4 radii0;
    vec4 radii1;
    vec4 radii2;
    vec4 power0;
    vec4 power1;
    vec4 power2;
    vec4 pigment;
    vec4 crest;
    vec4 halo;
    float beachSeconds;
    float shoreLift;
    vec2 maskScale;
} u;
layout(binding=1) uniform sampler2D foliage;

// Only a scalar radial distance reaches the pigments. All three profiles
// share a single radius, including the faint wash behind the leading edge.
vec2 density(vec4 x, vec4 weight, float spread) {
    vec4 square = x*x;
    float line = dot(weight, exp2(-square * .96));
    vec4 scaled = square / (spread*spread);
    float bleed = dot(weight, exp2(-scaled * .0178));
    vec4 trail = mix(vec4(.0024), vec4(.00105), step(x, vec4(0.0)));
    float wash = dot(weight, exp2(-scaled * trail));
    return vec2(line, .133*bleed + .046*wash);
}

void main() {
    float distanceDip = length(qt_TexCoord0 * u.viewport);
    float unitDip = max(.68, u.viewport.y / 1080.0);
    float spread = .5 + u.pigment.y;
    vec2 ink = density((distanceDip - u.radii0) / unitDip, u.power0, spread);
    if (u.pigment.w > 4.0)
        ink += density((distanceDip - u.radii1) / unitDip, u.power1, spread);
    if (u.pigment.w > 8.0)
        ink += density((distanceDip - u.radii2) / unitDip, u.power2, spread);

    bool paper = u.pigment.z == 1.0 || u.pigment.z >= 5.0;
    bool neon = u.pigment.z == 2.0;
    ink *= vec2(paper ? .51 : (neon ? .86 : .64), neon ? 1.34 : 1.0) * u.pigment.x;
    float total = ink.x + ink.y;
    // Optical density saturates gently where fronts overlap.
    float limit = paper ? .66 : .83;
    float alpha = limit * (1.0-exp(-total/limit));
    vec3 color = (u.crest.rgb*ink.x + u.halo.rgb*ink.y) / max(.00001,total);
    if (u.beachSeconds >= 0.) {
        vec2 shore = qt_TexCoord0 + vec2(0.,u.shoreLift);
        float water = smoothstep(-.018, .023, beach(shore, u.beachSeconds).x);
        color = mix(vec3(.34,.188,.078), vec3(.975,.995,1.), water);
        alpha = min(.76, alpha*mix(.80,2.07,water));
    }
    if (u.pigment.z == 3.) {
        vec2 uv = (qt_TexCoord0 - vec2(1.,0.)) * u.maskScale + vec2(1.,0.);
        if (uv.x >= 0. && uv.y <= 1.) alpha *= 1. - textureLod(foliage,uv,0.).a;
    }
    fragColor = vec4(color * alpha, alpha) * u.qt_Opacity;
}
