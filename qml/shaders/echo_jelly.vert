#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_caustic.glsl"
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec2 tissueUV;
layout(location=1) out vec3 optics;
layout(location=2) out vec2 light;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 drift;
    float seed;
} u;

vec2 turn(vec2 v, float a) {
    return v*cos(a) + vec2(-v.y,v.x)*sin(a);
}

void main() {
    float s = u.scene.z;
    float aspect = u.scene.x/max(1.,u.scene.y);
    float k = u.seed;
    float size = u.drift.z;
    float freq = 1.81+.30*sin(37.1*k)-.71*size;
    float phase = freq*s+4.67*k;
    float current = sin(.29*s+5.4*k);
    // Integrate one jet per contraction. The bell coasts as it refills.
    float margin = .46*size+.033;
    float period = 1.+margin+2.23*size;
    // Keep the three near bells separated over long sessions. Smaller
    // bells travel a shorter path, and all have distinct pulse cadences.
    float rate = k<2.5 ? period/85. : .009+.041*size;
    float lift = rate*(s+.78*sin(phase-.48)/freq);
    float y = 1.+margin-mod(1.+margin-u.drift.y+lift,period);
    float x = u.drift.x*aspect + .021*sin(.18*s+2.3*k)+.009*current;
    float tilt = u.drift.w+.08*current+.093*sin(.42*s+k);

    tissueUV = qt_MultiTexCoord0;
    vec2 p = (tissueUV*vec2(992.,1586.)-vec2(496.,257.))/790.;
    float arc = length(vec2(p.x*1.85,(p.y-.21)*2.23));
    float rim = smoothstep(.24,1.,arc);
    float arm = smoothstep(.15,.55,p.y);
    float drag = max(0.,p.y-.21);
    float beat = .5+.5*cos(phase-.4*rim-3.4*drag);
    float pulse = beat*beat;
    // The dome thickens as the rim closes. Arms are carried by the delayed
    // wake. Each filament inherits a slightly different phase along its length.
    float z = .32*sqrt(max(0.,1.-arc*arc))*(1.-arm);
    p.x *= 1.-pulse*(.085+.133*rim)*(1.-.57*arm);
    p.y += pulse*((p.y-.14)*.19-.048*rim)*(1.-arm);
    p.y += .074*drag*sin(phase-3.3*drag+2.7*p.x);
    p.x += drag*(.120*sin(.99*s+3.*drag+3.5*k)+.101*sin(.67*s-4.*drag+k))
         + arm*.031*sin(11.*p.x+1.44*s+5.*drag+k);
    p.x *= 1.-.067*arm*sin(phase-4.9*drag);
    vec2 yz = turn(vec2(p.y,z),.11*sin(.83*s+1.7*k));
    vec2 point = turn(vec2(p.x,yz.x)/(1.-.25*yz.y),tilt);
    vec2 pos = vec2(x,y)+point*size;
    optics = vec3(pos.x/aspect,.12*rim+.42*yz.y+.11*pulse,size);
    // The bell faces the same surface opening as the whale. Fresnel at
    // the rim and light transmitted through thin arms respond separately.
    vec3 column = sunlight(pos,aspect,s);
    vec2 ray = normalize(vec2(.716*aspect,-.06)-pos);
    vec2 normal = turn(vec2(1.85*p.x,2.23*(yz.x-.21)),tilt);
    float facing = smoothstep(-.4,.92,dot(normalize(normal+.0001),ray));
    float crown = facing*(.18+.94*rim);
    float silk = .14+.26*(.5+.5*sin(8.*p.x+5.*drag+phase));
    float power = .10+.72*column.x+1.65*column.y
                + .36*exp2(-3.8*length(vec2(.716*aspect,.0)-pos));
    light = vec2(power*mix(crown,silk,arm),power);
    gl_Position = u.qt_Matrix*vec4(pos*u.scene.y,0.,1.);
}
