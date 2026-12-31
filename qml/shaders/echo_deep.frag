#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_caustic.glsl"

layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 breath;  // point of release, seconds since release, phase
    vec4 shadow;  // snout, apparent length and pitch
} u;
layout(binding=1) uniform sampler2D painting;

// Advect sparse suspended plankton at different depths. Positions and
// opacity remain continuous when a particle crosses a cell boundary.
float motes(vec2 p, float s, float density) {
    vec2 q = (p+vec2(.011*s+.018*sin(.43*s+5.*p.y),.015*s))*density;
    vec2 cell = floor(q);
    float id = grain(cell);
    vec2 v = fract(q) - .5 - .36*sin(vec2(291.,971.)*id+.4*s);
    float r = (.006+.012*id)*density/10.;
    float d = dot(v,v)/(r*r);
    float glow = .68/(1.+d*d)+.32/(1.+d);
    return glow*id*id*(.50+.50*sin(s*1.17+id*51.));
}

// The optical rim is darkest underneath with two small surface reflections.
vec3 bubble(vec2 q, float phase) {
    q.y *= 1.+.14*sin(phase);
    float d = dot(q,q);
    if (d > 2.25) return vec3(0.);
    float peak = dot(q-vec2(.38,-.63),q-vec2(.38,-.63));
    float point = dot(q+vec2(.35,-.77),q+vec2(.35,-.77));
    float rim = 1.-smoothstep(.0,.65,abs(d-.76));
    float spark = .93/(1.+14.*peak)+.42/(1.+19.*point);
    float haze = 1.-smoothstep(.93,1.46,d);
    return (vec3(.23,.68,.91)*rim*(.22+.27*abs(q.y)) + vec3(.84,1.,1.)*spark
           - vec3(.02,.066,.073)*(1.-rim))*haze;
}

vec3 air(vec2 p, float s, float size, float speed, float offset) {
    float y = p.y + speed*s;
    float row = floor(y*10.);
    float id = grain(vec2(row,speed*113.));
    float center = offset + .035*sin(6.*p.y+.61*s+id)
                         + .019*sin(11.*p.y-.45*s+id*6.)+.068*(id-.5);
    float radius = size*(.18+.82*id*id)*(1.09-.36*p.y);
    vec2 q = vec2(p.x-center, (fract(y*10.)-.31-.38*id)*.1)/radius;
    return bubble(q,s*4.+id*16.)*smoothstep(.14,.55,id);
}

vec3 exhale(vec2 p) {
    vec2 d = p-u.breath.xy;
    float age = u.breath.z;
    if (age < 0. || age > 8. || abs(d.x) > .235 || d.y > .04)
        return vec3(0.);
    vec3 sum = vec3(0.);
    for (int i=0; i<15; i++) {
        float r = grain(vec2(float(i)+.47,u.breath.w));
        float delay = float(i)*.044;
        float t = age-delay;
        float lift = (.084+.103*r)*t;
        float sway = .012*sin(3.1*t+15.*r)+(.038+.067*lift)*sin(46.*r);
        float x = .062*delay+.13*lift+sway*smoothstep(0.,.84,t);
        float radius = (.0016+.0071*r*r)*(1.+.32*lift);
        float fade = smoothstep(0.,.19,t)*(1.-smoothstep(.36,.64,lift));
        sum += bubble((d-vec2(x,-lift))/radius,7.*r+4.*t)*fade;
    }
    return sum;
}

// Project the broad rib cage away from the sun. The wake never occludes
// the water in front of the whale. The penumbra widens with distance.
float castShadow(vec2 p, float aspect) {
    if (u.shadow.z < .001 || p.y < u.shadow.y-.25) return 0.;
    vec2 d = p-u.shadow.xy;
    float slope = (.70-1.64*(p.x-.716*aspect))/(1.+1.64*p.y);
    float pitch = tan(u.shadow.w);
    float h = (d.y-.064*u.shadow.z-d.x*pitch)/max(.55,1.+slope*pitch);
    float along = abs((d.x+h*slope)/u.shadow.z+.32);
    return smoothstep(.0,.085,h)*(1.-smoothstep(.10,.72,h))
            *(1.-smoothstep(.16,.33+.33*max(0.,h),along));
}

void main() {
    vec2 uv = qt_TexCoord0;
    float aspect = u.scene.x/max(1.,u.scene.y);
    float s = u.scene.z;
    vec2 p = uv*vec2(aspect,1.);
    float shade = smoothstep(u.scene.w-.097,u.scene.w+.009,uv.x)
                * (1.-smoothstep(.731,.973,uv.x))*smoothstep(.02,.156,p.y);
    float crown = 1.-smoothstep(.0,.20,p.y);
    // The surface is seen from below. Refract only the rippling ceiling.
    vec2 v = uv;
    if (crown > 0.) {
        float wave = field(p*vec2(14.,27.) + vec2(.39,-.32)*s);
        v += vec2(.009*sin(47.*p.y+wave*4.+s*.71),.027*(wave-.5)*smoothstep(0.,.024,p.y))*crown;
    }
    vec3 base = texture(painting,clamp(v,.001,.999)).rgb;
    vec3 light = sunlight(p,aspect,s);
    float shadeBelow = castShadow(p,aspect);
    float haze = light.x, shafts = light.y*(1.-.81*shadeBelow);
    // Warm waterline, blue at depth. Light gathers both in the ripples and
    // along suspended particles within the refracted shafts.
    base *= .87+.205*haze;
    base += vec3(.006,.069,.094)*(.43+.57*light.z)*(1.-.46*p.y);
    base += vec3(.058,.126,.132)*haze + vec3(.294,.367,.312)*shafts;
    base *= 1.-.27*shadeBelow;
    if (crown > 0.) {
        vec2 delta = (p-vec2(.713*aspect+.015*sin(s*.34),.036))/vec2(.139,.034);
        float source = exp2(-dot(delta,delta));
        float foam = caustic(p*vec2(1.,2.8),s);
        base += vec3(.238,.166,.096)*source*(.84+.33*foam);
        base += vec3(.217,.267,.208)*crown*foam*(.28+.72*light.z);
    }
    float dust = .58*motes(p,s,10.)+.30*motes(p*1.35+3.2,s*.72,16.);
    base += vec3(.63,.91,1.)*dust*(.48+.42*haze+1.6*shafts);
    base += .51*air(p,s,.007,.069,aspect*.448)
          + .34*air(p,s,.0046,.042,aspect*.637)
          + .82*exhale(p);
    // The lyric lane keeps the shafts visible, with a soft shoulder under
    // the song title. No attenuation in the full artwork view.
    float title = exp2(-34.*(p.y-.184)*(p.y-.184));
    base *= 1.-shade*(vec3(.217,.157,.132)+title*vec3(.293,.264,.227));
    // Soft roll-off preserves the wavering surface within the sun patch.
    vec3 highlights = max(base-.62,vec3(0.));
    base = min(base,.62)+.38*(1.-exp2(-3.80*highlights));
    fragColor = vec4(base,1.)*u.qt_Opacity;
}
