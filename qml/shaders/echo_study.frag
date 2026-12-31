#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_study.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
} u;
layout(binding=1) uniform sampler2D painting;

vec2 seed(vec2 p) {
    vec3 v=fract(p.xyx*vec3(.1271,.1823,.1151));
    v+=dot(v,v.yzx+23.41);
    return fract((v.xx+v.yz)*v.zy);
}
float dust(vec2 p, float t, float freq, float radius) {
    vec2 q=p*freq+vec2(.117*t,-.062*t);
    vec2 cell=floor(q);
    vec2 noise=seed(cell);
    vec2 off=fract(q)-.23-.54*noise
            -.145*vec2(sin(.84*t+noise.y*17.),cos(.47*t+noise.x*36.));
    float size=radius*(.63+.8*noise.y);
    float spot=dot(off,off)/(size*size);
    return (exp2(-spot)+.13*exp2(-.11*spot))*smoothstep(.0,.88,noise.x)
           *(.61+.39*sin(1.43*t+24.*noise.y));
}

void main() {
    vec2 p=qt_TexCoord0;
    float t=u.scene.z;
    float wind=sin(.68*t+.7*sin(1.29*t));
    vec3 wood=texture(painting,p).rgb;
    // A shifting penumbra crosses the still grain below the spectacles.
    float side=smoothstep(.84,.986,p.x)*smoothstep(.19,.27,p.y)*(1.-smoothstep(.48,.55,p.y));
    float bough=smoothstep(.427,.515,p.x)*(1.-smoothstep(.586,.709,p.x))*(1.-smoothstep(.067,.16,p.y));
    if (side+bough>.002) {
        vec2 offset=vec2(.010*wind+.004*sin(1.37*t+8.*p.y),.009*sin(.92*t+18.*p.x));
        vec2 uv=p+offset*(side+.38*bough)*smoothstep(0.,.034,min(p.y,1.-p.x));
        vec3 leaf=texture(painting,uv).rgb;
        wood=mix(wood,leaf,clamp(1.25*side+.83*bough,0.,1.));
    }
    vec3 color=morning(wood,p,t,0.,u.scene.w);
    if (p.x>.78 && p.y<.222) {
        vec2 g=(p-vec2(.864,.046))*vec2(1.777,1.);
        g=vec2(.874*g.x+.486*g.y,-.486*g.x+.874*g.y);
        vec2 lens=g-vec2(g.x>.104 ? .209 : 0.,0.);
        float r=length(lens/vec2(.085,.049));
        float glint=studySpot(lens.x+.42*lens.y-.049*sin(.47*t+.55),.009);
        color+=vec3(1.,.85,.53)*glint*(.092*(1.-smoothstep(.69,1.,r))+.24*studySpot(r-1.,.08));
    }
    // The two depths of airborne flecks follow slow, independent currents.
    vec2 at=p*vec2(u.scene.x/max(u.scene.y,1.),1.);
    float shaft=studySpot(p.x+.66*p.y-.81,.18)+.63*studySpot(p.x+.71*p.y-1.088,.17);
    float particles=dust(at,t,8.,.011)+.76*dust(at+2.78,t*.63,14.,.012);
    color+=vec3(.63,.59,.46)*particles*shaft*(1.-.63*u.scene.w)*(1.-smoothstep(.54,.80,p.y));
    fragColor=vec4(color,1.)*u.qt_Opacity;
}
