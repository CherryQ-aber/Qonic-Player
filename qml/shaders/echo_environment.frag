#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene; // canvas DIP, active playback seconds, style
} u;
layout(binding=1) uniform sampler2D painting;

float bell(float x) { return exp2(-x*x); }

// Use the brush silhouettes to cast a soft second shadow. The original
// painting, including its fibre detail, is always sampled at the fixed UV.
float leaves(vec2 p, float breeze) {
    bool upper = p.x > .68 && p.y < .34;
    if (!upper && (p.x > .53 || p.y < .50)) return 0.0;
    vec2 pivot = upper ? vec2(1,0) : vec2(0,1);
    vec2 v = p-pivot;
    float swing = (upper ? .065 : .026)*breeze;
    vec2 q = pivot + (v + vec2(-v.y,v.x)*swing)*(upper ? .76 : .93);
    q += upper ? vec2(.006,-.022) : vec2(-.019,.008);
    float mask = upper ? 1.0-smoothstep(.20,.28,q.y) : 1.0-smoothstep(.72,.81,q.y);
    vec2 d = vec2(.0014,.0022);
    float value = texture(painting,q).g * .32;
    value += .17 * (texture(painting,q+d).g + texture(painting,q-d).g
                 + texture(painting,q+vec2(d.x,-d.y)).g + texture(painting,q+vec2(-d.x,d.y)).g);
    return mask*(1.0-smoothstep(upper ? .54 : .31,.94,value));
}

vec3 valley(vec3 base, vec2 p, float s) {
    float breeze = .72*sin(.68*s)+.28*sin(1.17*s+1.4);
    float shade = leaves(p,breeze);
    vec3 color = base * (1.0-vec3(.22,.19,.20)*shade);
    // A sun patch behind the paper, much quieter in the reading column.
    float daylight = field(p*vec2(3.8,2.3)+vec2(-.12*s,.026*s));
    color += vec3(.048,.038,.022)*(daylight-.42);
    if (p.y < .55) return color;

    // Slow air follows the low valley, with a faster thin foreground layer.
    vec2 flow = vec2(p.x*4.3 - .10*s, p.y*16.0 + .022*s);
    float bank = field(flow);
    float height = p.y + .034*(bank-.5);
    float veil = field(flow*vec2(2.3,3.4)+vec2(-.12*s,bank));
    float fog = bell((height-.876)/.092)*smoothstep(.24,.82,.70*bank+.30*veil);
    float thread = field(vec2(p.x*9.0-.44*s, height*50.0+bank));
    float mist = bell((height-.93)/.058)*smoothstep(.37,.87,thread);
    // Keep the near-black bamboo in front of the mist.
    float far = smoothstep(.21,.62,base.g);
    color = mix(color, vec3(1.0,.994,.947), far*(.55*fog+.29*mist));
    return color - vec3(.069,.047,.042)*far*(1.0-bank)*bell((height-.826)/.064);
}

// A sparse field of defocused dust or stars, advected as a layer. Each
// cell has one inset seed, so no temporal noise or particle pool is needed.
float motes(vec2 p, float s, float size) {
    vec2 cell = floor(p);
    float id = grain(cell);
    vec2 q = fract(p)-.5-.66*(vec2(id, grain(cell+17.7))-.5);
    float pulse = .63+.37*sin(29.0*id+s*(.68+id));
    float scale = size*(.48+.52*id);
    float r2 = dot(q,q)/(scale*scale);
    return pulse*(exp2(-r2)+.13*exp2(-r2*.065))*smoothstep(.46,.83,id);
}

vec3 listeningRoom(vec3 base, vec2 p, float s) {
    // Raking sunlight passes over the grain. Keep most of its travel
    // at the ends of the table, with a softer penumbra behind the lyrics.
    vec2 world = p*vec2(u.scene.x/max(1.0,u.scene.y),1.0);
    float margin = max(smoothstep(.21,.44,abs(p.y-.47)), smoothstep(.14,.28,abs(p.x-.73)));
    float drift = .14*sin(.32*s)+.044*sin(.69*s+1.6);
    float sun = p.x+.48*p.y+drift;
    float beam = bell((sun-.815)/.112)+.58*bell((sun-.64)/.052)
               + .86*bell((sun-1.34)/.15)+.36*bell((sun-1.074)/.055);
    float shaft = .72*bell((sun-.70)/.018) + bell((sun-1.235)/.028);

    // Broad shadows from the treetop and finer gaps between the leaves
    // travel at different speeds, both independent of the beat clock.
    vec2 branch = vec2(world.x+.32*p.y, p.y-.21*world.x)*vec2(4.4,6.2);
    branch += vec2(.35*sin(.54*s+2.8*p.y)-.20*s, .29*cos(.43*s)+.11*s);
    float crown = field(branch);
    float gaps = field(branch*2.65+vec2(.41*s,1.8*crown));
    float openSky = smoothstep(.27,.74,.64*crown+.36*gaps);
    float light = (beam+.32*shaft)*(.29+1.13*openSky)*(.46+.64*margin);
    vec3 amber = vec3(1.0,.675,.37);
    vec3 lit = base*(.84+.15*openSky+light*amber*1.15) + amber*light*.092;

    // Fine suspended dust, then a handful of out-of-focus flecks closer to the eye.
    vec2 air = world + vec2(.012*sin(5.1*p.y+.79*s),.009*cos(4.2*p.x+.53*s));
    float dust = motes(air*10.5+vec2(-.095*s,.13*s),s,.017);
    dust += .48*motes(air*5.6+vec2(.077*s,.11*s),s,.024);
    dust += .13*motes(air*3.1+vec2(-.061*s,.095*s),s,.033);
    return lit + vec3(1.0,.78,.49)*dust*(.10+.46*light)*(.38+.62*margin);
}

vec3 deepSky(vec3 base, vec2 p, float s) {
    vec2 world = p*vec2(u.scene.x/max(1.0,u.scene.y),1.0);
    float border = smoothstep(.52,1.0,max(p.y,p.x));
    float glints = motes(world*14.0+vec2(.033*s,.022*s),s,.012)
                 + .68*motes(world*7.0-vec2(.047*s,.029*s),s,.010);
    vec3 color = base + vec3(.60,.83,1.0)*glints*(.10+.54*border);
    if (p.y < .46) return color;
    // A luminous sheet seen edge-on. Broad slow folds move independently
    // from the finer filaments along the far edge of the nebula.
    float flow = field(vec2(3.2*p.x-.20*s,.094*s));
    float fold = field(vec2(8.0*p.x+.18*s,3.2*p.y+.06*s));
    float altitude = p.y - (1.075-.39*p.x*p.x) + .15*(flow-.5) + .039*(fold-.5);
    float strands = field(vec2(12.0*p.x-.43*s,altitude*54.0));
    float sheet = .36*bell(altitude/.111) + .40*bell(altitude/.038);
    float silk = bell((altitude+.012*(strands-.5))/.009)*(.19+.43*fold);
    float violet = bell((altitude-.089-.037*fold)/.055);
    vec3 tint = mix(vec3(.27,.13,.95),vec3(.04,.69,1.0),smoothstep(.18,.80,flow));
    float power = (.13+.28*strands)*smoothstep(.47,.72,p.y);
    return color + power*((sheet+silk)*tint + vec3(.22,.056,.53)*violet);
}

void main() {
    vec2 p = qt_TexCoord0;
    vec3 base = texture(painting,p).rgb;
    float s = u.scene.z;
    vec3 color;
    if (u.scene.w == 1.0) color = valley(base,p,s);
    else if (u.scene.w == 2.0) color = deepSky(base,p,s);
    else color = listeningRoom(base,p,s);
    fragColor = vec4(clamp(color,0.0,1.0),1.0)*u.qt_Opacity;
}
