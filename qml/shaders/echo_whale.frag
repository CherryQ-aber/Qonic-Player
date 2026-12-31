#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_caustic.glsl"
layout(location=0) in vec2 atlas;
layout(location=1) in vec3 water;
layout(location=2) in vec3 form;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 pose;
    vec4 swim;
    float part;
} u;
layout(binding=1) uniform sampler2D skinMap;

void main() {
    vec4 pigment = texture(skinMap,atlas);
    if (pigment.a < .012) { fragColor = vec4(0.); return; }
    float s = u.scene.z;
    float aspect = u.scene.x/max(1.,u.scene.y);
    vec2 projected = water.xy + vec2(.15,-.31)*water.z;
    vec3 beam = sunlight(projected,aspect,s);
    float sun = .291+.46*beam.x+1.17*beam.y;
    float glint = caustic(projected,s);
    float facing = mix(1.-smoothstep(-.96,.54,form.x),.50,form.z);
    float mask = 1.;
    if (u.part != 0.) {
        // Feather the buried shoulder, not the outer edge of the flipper.
        mask = smoothstep(-.039,.078,form.y);
        facing = .52+.23*sin(u.swim.x*.67-.58*form.y);
    }
    float shade = smoothstep(u.scene.w-.074,u.scene.w+.073,water.x/aspect)
                * (1.-smoothstep(.68,.91,water.y));
    float depth = clamp(u.swim.w+.14*(water.y-.50)-.57*water.z,0.,1.);
    float light = (u.part<0. ? .52 : 1.)*(1.-depth*.48);
    vec3 skin = pigment.rgb/pigment.a;
    skin *= vec3(.68,.97,1.04)*(.85+.29*sun);
    skin += vec3(.56,.95,.88)*glint*facing*(.17+.73*sun);
    skin += vec3(.058,.187,.184)*facing*sun;
    skin += vec3(.036,.092,.117)*(.3+beam.x+beam.y);
    // Compress only the sunlit highlights under the words. This leaves
    // the eye, dark folds and silhouette legible throughout the crossing.
    skin *= light;
    float luma = dot(skin,vec3(.2126,.7152,.0722));
    skin *= 1.-vec3(.34,.243,.17)*shade;
    skin /= 1.+.97*shade*max(0.,luma-.185);
    // Blue extinction increases with distance and gives the far fin its silhouette.
    vec3 scatter = mix(vec3(.003,.130,.201),vec3(.001,.039,.086),smoothstep(.4,.92,water.y));
    skin = mix(skin,scatter,.09+.62*depth);
    skin = min(skin,.76)+.24*(1.-exp2(-6.*max(skin-.76,vec3(0.))));
    float alpha = pigment.a*mask*(1.-.36*depth);
    fragColor = vec4(min(vec3(1.),skin)*alpha,alpha)*u.qt_Opacity;
}
