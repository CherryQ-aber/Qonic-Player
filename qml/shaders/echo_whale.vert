#version 440
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec2 atlas;
layout(location=1) out vec3 water;
layout(location=2) out vec3 form;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;  // viewport, ambient seconds, left edge of the words
    vec4 pose;   // snout in stage heights, length, pitch
    vec4 swim;   // stroke, roll, yaw, optical depth
    float part;  // -1 far fin, 0 trunk, 1 near fin
} u;

vec2 turn(vec2 v, float a) {
    return v*cos(a) + vec2(-v.y,v.x)*sin(a);
}

// Integrate the spine from the rigid rib cage towards the horizontal flukes.
// Motion propagates tailward. The flukes feather around the peduncle on
// each reversal instead of continuing the whole trunk's angle.
vec3 trunk(vec2 rest, float stroke) {
    float l = -rest.x;
    float line = .045 + .022*smoothstep(.12,.34,l)-.022*smoothstep(.64,.86,l);
    float halfDepth = .092-.065*smoothstep(.53,.88,l);
    float side = (rest.y-line)/halfDepth;
    float z = .084*max(0.,1.-side*side*.84)*smoothstep(.0,.18,l)*(1.-smoothstep(.52,.88,l));
    float blade = smoothstep(.66,.865,l);
    z += blade*(line-rest.y)*.86;
    form = vec3(side,l,blade);
    float tail = max(0.,l-.39);
    vec2 spine = vec2(-min(l,.39),line);
    float theta = 0., skinAngle = 0.;
    for (int j=0;j<5;++j) {
        float joint = float(j)*.096;
        float bend = (.042+.375*joint)*sin(stroke-5.6*joint);
        theta += bend;
        skinAngle += bend*smoothstep(joint-.05,joint+.05,tail);
        spine += turn(vec2(-clamp(tail-joint,0.,.096),0.),theta);
    }
    // The two flukes share a rigid final joint. Blending their tips along
    // the spine would fold one blade through itself when the whale turns.
    float flap = .22*sin(stroke-2.7)-.235*sin(stroke-1.95);
    spine += turn(vec2(-max(0.,tail-.48),0.),theta+flap);
    spine += turn(vec2(0.,rest.y-line),skinAngle+smoothstep(.75,.88,l)*flap);
    return vec3(spine,z);
}

vec3 flipper(vec2 uv, float stroke) {
    vec2 leaf = (uv-vec2(1261.,676.))/828.;
    float span = -leaf.x;
    float phase = .67*stroke-.51*span+(u.part<0. ? 1.21 : 0.);
    float spread = .39+.31*cos(phase);
    float dip = .18+.19*sin(phase)+.05*span*span;
    if (u.part<0.) {
        // Allow for the body's yaw. At a grazing angle the far flipper
        // would project to a black filament under the belly.
        spread = .52+.14*cos(phase)-.52*u.swim.z;
        dip += .28;
    }
    // Abduction exposes a different length of fin to the viewer. The outer
    // taper lags the shoulder and twists about its own long axis.
    vec3 arm = vec3(.327*leaf.x, .297*leaf.y, 0.);
    float twist = u.part < 0. ? .20 : .49;
    arm.yz = turn(arm.yz,twist*sin(phase-.38*span));
    arm.xy = turn(arm.xy,-dip);
    arm.xz = turn(arm.xz,-u.part*spread);
    form = vec3(leaf.y,span,0.);
    return arm + vec3(-.302,.062,.076*u.part);
}

void main() {
    vec2 grid = qt_MultiTexCoord0;
    vec2 texel;
    vec3 p;
    if (u.part == 0.) {
        texel = mix(vec2(4.,112.),vec2(1770.,529.),grid);
        p = trunk((texel-vec2(1746.,218.))/1720.,u.swim.x);
    } else {
        texel = mix(vec2(414.,583.),vec2(1321.,817.),grid);
        p = flipper(texel,u.swim.x);
    }
    atlas = texel/vec2(1774.,887.);
    p.yz = turn(p.yz,u.swim.y);
    p.xz = turn(p.xz,u.swim.z);
    p.xy = turn(p.xy,u.pose.w);
    water = vec3(u.pose.xy + p.xy*u.pose.z/(1.-.22*p.z),p.z);
    gl_Position = u.qt_Matrix*vec4(water.xy*u.scene.y,0.,1.);
}
