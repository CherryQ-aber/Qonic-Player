#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_study.glsl"
layout(location=0) in vec2 wingUV;
layout(location=1) in vec2 room;
layout(location=2) in vec4 silk;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 pose;
    vec4 wings;
    float bank;
    float shadowPass;
} u;
layout(binding=1) uniform sampler2D specimen;

void main() {
    float high=silk.x;
    if (u.shadowPass>.5) {
        // Seen edge-on from the window, a raised wing intercepts almost
        // no sunlight. Soften the shrinking footprint before it inverts.
        float grazing=(1.-smoothstep(.05,.39,abs(silk.y)))*silk.z
                       *(1.-smoothstep(.006,.115,u.pose.z));
        float alpha=textureLod(specimen,wingUV,clamp(1.6+24.*high+grazing,1.6,6.55)).a;
        vec2 edge=min(wingUV,1.-wingUV);
        float fade=smoothstep(0.,.021+.48*high,min(edge.x,edge.y));
        float shadow=alpha*.44*exp(-9.6*high)*fade*(1.-grazing);
        fragColor=vec4(vec3(.226,.096,.034)*shadow,shadow)*u.qt_Opacity;
        return;
    }
    // Across the transparent gap between feelers and forewings the mesh
    // can fold edge-on. Never bleed the coarsest whole-insect mip into it.
    float width=max(1.,u.scene.y*u.wings.w*mix(1.,max(.22,abs(silk.w)),silk.z));
    float lod=clamp(log2(768./width),0.,4.); // EchoStudy's decode width (including ES 2)
    vec4 wing=textureLod(specimen,wingUV,lod);
    float feeler=(1.-smoothstep(.26,.334,wingUV.y))*(1.-silk.z);
    float a=smoothstep(.012,mix(.975,.27,feeler),wing.a);
    vec3 pigment=wing.rgb/max(.014,wing.a);
    float sun=gardenLight(room+high*vec2(-.36,.47),u.scene.z);
    float facing=max(0.,silk.y);
    vec3 light=vec3(.74,.71,.67)+vec3(.31,.26,.22)*facing+.17*sun;
    float flash=pow(max(.0,silk.w),9.)*silk.z;
    vec3 iridescent=vec3(.046,.162,.212)*flash*max(0.,pigment.b-pigment.r);
    vec3 color=light*pigment+iridescent+vec3(.085,.055,.022)*facing;
    fragColor=vec4(min(color,1.)*a,a)*u.qt_Opacity;
}
