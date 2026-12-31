#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
} u;
float pad(vec2 d) {
    vec2 p=d*vec2(1.02,d.y<0.?1.10:1.)+vec2(.11*d.y,.034*d.x);
    float heel=length((p+vec2(.32,0.))*vec2(1.19,.97))-.376;
    float toes=length((vec2(p.x,abs(p.y))-vec2(.343,.186))*vec2(.72,1.))-.174;
    float sides=length((vec2(p.x,abs(p.y))-vec2(.098,.536))*vec2(.79,1.))-.157;
    return min(min(heel,toes),sides);
}
void main() {
    vec2 p=qt_TexCoord0*2.-1.;
    float d=pad(p);
    float sun=pad(p+vec2(.061,-.114));
    float shadow=(1.-smoothstep(-.09,.057,d));
    float lip=(1.-smoothstep(-.04,.092,sun))*(1.-shadow);
    vec3 color=mix(vec3(.28,.425,.64),vec3(.65,.79,.93),smoothstep(-.2,.09,sun));
    fragColor=vec4(color*shadow+.88*lip,shadow+.88*lip)*u.qt_Opacity;
}
