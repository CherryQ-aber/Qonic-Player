#version 440
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec2 wingUV;
layout(location=1) out vec2 room;
layout(location=2) out vec4 silk;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 pose; // thorax, clearance, heading
    vec4 wings; // fold, trailing flex, body pitch, span
    float bank;
    float shadowPass;
} u;
vec2 rotatePair(vec2 v,float a) {
    return v*cos(a)+vec2(-v.y,v.x)*sin(a);
}
void main() {
    wingUV=qt_MultiTexCoord0;
    vec2 q=(wingUV-vec2(.5,.406))*vec2(1.,.666667);
    float side=sign(q.x);
    float radius=abs(q.x);
    // The central strip contains the abdomen, head and both antennae.
    // Both wing pairs hinge on the thorax. Hindwings lag the leading edge.
    float body=.021+.121*(1.-smoothstep(.018,.36,wingUV.y));
    float panel=smoothstep(body,body+.015,radius);
    float axis=max(0.,radius-.025);
    float aft=smoothstep(.395,.744,wingUV.y);
    float slope=panel*clamp(u.wings.x+u.wings.y*(.74*aft+axis)-.042*aft,.026,1.26);
    vec3 point=vec3(side*(radius-axis*(1.-cos(slope))),q.y,axis*sin(slope));
    point.z+=.025*(1.-panel)+.020*panel*sin(6.75*axis);
    point.y+=.058*axis*sin(slope)*panel;
    point.xz=rotatePair(point.xz,-u.bank);
    point.yz=rotatePair(point.yz,-u.wings.z);
    point.xy=rotatePair(point.xy,u.pose.w);
    float altitude=max(.001,u.pose.z+(point.z+.030)*u.wings.w);
    vec2 xy=point.xy*u.wings.w/(1.-.42*altitude);
    if (u.shadowPass>.5) {
        // Near the book each wing casts its own outline. At a distance the
        // penumbra merges the two lobes. Project one smooth footprint so a
        // folded wing cannot leave a sharp, double-dark seam on the wood.
        float soft=smoothstep(.006,.115,u.pose.z);
        float arch=u.wings.x;
        float center=u.pose.z+(.032+.124*sin(arch))*u.wings.w;
        vec2 patchUV=q*vec2(.36+.64*cos(.93*arch),.97);
        xy=mix(xy,rotatePair(patchUV,u.pose.w)*u.wings.w,soft);
        altitude=mix(altitude,center,soft);
        xy+=vec2(-.84,.57)*altitude;
    }
    room=u.pose.xy+xy*vec2(u.scene.y/max(1.,u.scene.x),1.);
    vec3 normal=vec3(-side*sin(slope),0.,cos(slope));
    normal.xz=rotatePair(normal.xz,-u.bank);
    normal.yz=rotatePair(normal.yz,-u.wings.z);
    normal.xy=rotatePair(normal.xy,u.pose.w);
    silk=vec4(altitude,dot(normal,vec3(.61,-.39,.69)),panel,normal.z);
    gl_Position=u.qt_Matrix*vec4(room*u.scene.xy,0.,1.);
}
