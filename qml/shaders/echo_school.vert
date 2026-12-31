#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_caustic.glsl"
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec3 fish;
layout(location=1) out vec4 optics;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 shoal;  // leader x, course y, seed, count
} u;

vec2 turn(vec2 v, float a) {
    return v*cos(a) + vec2(-v.y,v.x)*sin(a);
}

void main() {
    // Each fish spans four rows. The two extra rows collapse at either
    // end so that connecting triangles have zero area between neighbours.
    float row = floor(qt_MultiTexCoord0.y*(6.*u.shoal.w-1.)+.5);
    float id = floor(row/6.);
    float section = row-6.*id;
    bool join = section < .5 || section > 4.5;
    float rank = id/(u.shoal.w-1.);
    float s = u.scene.z;
    float aspect = u.scene.x/max(1.,u.scene.y);
    float seed = u.shoal.z;
    float scale = min(1.,aspect/1.56);
    float a = grain(vec2(id,seed+6.7));
    float b = grain(vec2(id+8.1,seed));
    float c = grain(vec2(seed+.6,id+.3));

    // A leader, loose middle and a few lagging fish. Turns propagate back
    // through the school, with individual depth, glide and stroke phases.
    float lag = .86*s-3.8*rank+seed;
    float lane = 2.*fract(.618034*id+.17*seed)-1.;
    float width = .379+.058*cos(.59*s+seed);
    float offset = rank*width+.024*(b-.5)+.028*step(3.5,id)+.039*step(u.shoal.w-2.5,id);
    offset += .012*sin(lag+6.28*c);
    float x = u.shoal.x*aspect + scale*offset;
    float course = 5.7*x/aspect+seed;
    float spread = (.046+.020*a)*sqrt(max(0.,4.*rank*(1.-rank)));
    float y = u.shoal.y + .022*sin(course)+.010*sin(lag)
            + spread*lane+.011*(a-.5)+.006*sin(.92*s+6.28*b);
    float pitch = .107*cos(course)-.076*cos(lag)+.083*sin(.97*s+5.32*c);
    float yaw = .18*sin(lag+.63*b)+.17*sin(.72*s+4.3*a);
    float stroke = (13.4+5.1*c)*s+6.28*b;
    float size = (.026+.019*a)*scale;
    vec2 uv = vec2(1.10*qt_MultiTexCoord0.x-.05,(section-2.5)*.137);
    fish = vec3(uv,join ? 0. : 1.);
    float tail = smoothstep(.38,1.,uv.x);
    float sweep = .147*tail*sin(stroke-4.1*uv.x);
    // The fork sweeps across the lateral plane. Project the resulting
    // changes in apparent length while keeping the head still.
    vec2 pt = vec2(uv.x-.32,uv.y+.025*tail*cos(stroke-3.4*uv.x));
    pt.x -= .076*tail*(.5+.5*cos(2.*stroke-2.7));
    vec2 side = turn(vec2(pt.x,sweep),yaw);
    pt.x = side.x;
    pt.y += .12*side.y;
    vec2 center = vec2(x,y);
    vec2 pos = center + (join ? vec2(0.) : size*turn(pt,pitch));
    vec3 sun = sunlight(center,aspect,s);
    float glint = smoothstep(.21,1.,cos(5.6*yaw+1.6*c+.13*sin(stroke)));
    float words = smoothstep(u.scene.w-.04,u.scene.w+.06,center.x/aspect)
                * (1.-smoothstep(.80,.92,center.x/aspect));
    optics = vec4(a, .53*sun.x+sun.y, glint, words);
    gl_Position = u.qt_Matrix*vec4(pos*u.scene.y,0.,1.);
}
