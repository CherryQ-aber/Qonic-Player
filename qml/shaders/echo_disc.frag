#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_caustic.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 platter;
    vec4 axis;
    vec4 vinyl;
    vec4 reflection;
    vec4 edge;
    vec4 labelInk;
    vec4 daylight;
} u;
layout(binding=1) uniform sampler2D cover;

float band(float offset, float width) {
    float t = offset / width;
    return exp(-t*t);
}

// Polished patches and interrupted cuts belong to the pressing, not the lamp.
// Use whole angular periods so the negative-X seam never shows as the disc turns.
vec3 surface(vec2 local, float t, float groove, float aa, float lamp) {
    float b = atan(local.y,local.x);
    float lobes = sin(3.0*b+2.5*t)+.54*sin(5.0*b-3.2*t+.36);
    float sweep = .5+.5*cos(7.0*b+.95*lobes+1.1*t);
    float satin = sweep*sweep;
    float threads = .5+.5*sin(21.0*b+1.7*lobes+4.0*t);
    float patchLight = satin*(.50+.50*threads)+.18*threads;
    // Tangential variations in reflectance keep the groove radii unchanged.
    float trace = field(vec2(7.0*lobes+4.0*t, 93.0*t));
    float gleam = (.058+.10*lamp)*patchLight*(.67+.54*trace+.20*groove);
    vec3 ink = u.reflection.rgb;
    vec3 finish = ink*(gleam-.008);
    if (u.platter.z == 1.0) {
        // Fine mineral inclusions in the green pressing.
        vec2 p = vec2(local.x+.44*local.y, local.y-.44*local.x)*vec2(3.7,6.5);
        float mineral = field(p);
        vec2 silk = p+vec2(.65,1.8)*mineral;
        float layers = .57*mineral+.27*field(silk*2.4)
                     + .11*field(silk*5.5)+.05*field(p*17.0);
        float wisps = band(layers-.65,.063)*(.4+.6*trace);
        finish += vec3(.041,.086,.065)*(layers-.48+.50*wisps);
    } else if (u.platter.z == 2.0) {
        vec3 foil = mix(vec3(.49,.15,1.0),u.edge.rgb,.5+.5*sin(6.0*b+5.0*t));
        finish += foil*patchLight*(.083+.049*trace);
    } else {
        finish += u.edge.rgb*.026*trace*satin;
    }

    // Paired hairline etchings in the lead-in and the spaces between tracks.
    float outer = smoothstep(.52,.94,cos(9.0*b+.75*sin(4.0*b)));
    float inner = smoothstep(.62,.96,cos(7.0*b+2.4+1.1*sin(3.0*b)));
    float marks = outer*(band(t-.968, .0017+aa)+.53*band(t-.961,.0007+aa))
                + inner*(.77*band(t-.449,.0012+aa)+.46*band(t-.738,.0010+aa));
    return finish + u.edge.rgb*marks*(.27+.53*lamp);
}

// Lamps and cast shadows live in the room, separate from the rigid grooves.
// The material passes share only the ambient clock, never the beat envelope.
vec3 worldLight(vec3 face, vec2 p, float t, float a, float groove) {
    float s=u.daylight.x;
    float sweep=u.daylight.y;
    float cuts=.85+.15*groove;
    float rim=band(t-.975,.034);
    if (u.platter.z==3.) {
        vec2 v=vec2(p.x+.48*p.y,p.y-.27*p.x);
        float d=field(v*6.+vec2(-.14*s,.084*s));
        float gaps=field(v*15.+vec2(.21*s,.18*s)+d);
        float dapples=smoothstep(.43,.87,d*.57+gaps*.43);
        float beam=band(a-.49,.18)+.69*band(a-1.27,.27);
        face*=vec3(.65,.79,.75)+.21*d;
        face+=vec3(.46,.46,.205)*dapples*(.18+beam)*cuts;
        face+=vec3(.013,.088,.057)*rim;
    } else if (u.platter.z==4.) {
        float sky=u.daylight.z;
        float lamp=.31+.39*sweep;
        float glow=band(a-lamp,.073)+.48*band(a-lamp,.21);
        face*=.57+.3*sky;
        face+=vec3(.93,.52,.20)*glow*cuts*band(t-.88,.205)*(.16+.49*sky);
        face+=vec3(.062,.13,.23)*band(a-1.14-.06*sweep,.15)*cuts;
    } else if (u.platter.z==5.) {
        float ray=a-.87-.061*sin(.87*s);
        float mask=field(p*6.+vec2(.12*s,.078*s));
        float honey=.77*band(ray,.21)+.34*band(ray-.16,.059)+.64*band(a-.16,.145);
        face*=.74+.32*mask;
        face+=vec3(.62,.43,.13)*honey*cuts*(.32+.87*mask);
        face+=vec3(.24,.12,.022)*rim;
    } else if (u.platter.z==8.) {
        // Sun from the study window skims the grooves through moving leaves.
        float shaft=a-.42-.031*sin(.42*s);
        float dapples=field(p*5.9+vec2(.28*sin(.49*s),.17*cos(.61*s)));
        float beam=band(shaft,.059)+.33*band(shaft-.063,.32)+.49*band(a-1.19,.18);
        face*=vec3(.49,.714,.74)+.123*dapples;
        face+=vec3(.686,.553,.23)*beam*cuts*(.19+.53*dapples+.088*sweep);
        face+=vec3(.029,.073,.044)*rim;
    } else if (u.platter.z==7.) {
        // The reflected surface is stationary relative to the sea while
        // the fine pressing marks continue to turn underneath it.
        vec2 ocean = p*u.daylight.z;
        vec3 sun = sunlight(ocean,u.daylight.y,s);
        float beam = band(a-.29-.058*sin(.41*s),.24) + .83*band(a-1.24,.24);
        float net = caustic(ocean*1.04,s)*(.14+.86*beam);
        face *= vec3(.628,.811,.894)+.22*sun.x;
        face += vec3(.038,.454,.461)*cuts*(net*.71+.205*beam);
        face += (vec3(.039,.195,.215)*sun.x+vec3(.246,.474,.433)*sun.y)*cuts;
        face += vec3(.012,.083,.135)*rim;
    } else {
        float vein=field(p*vec2(5.,8.)+vec2(.04*s,0.));
        float crystal=band(a-.86-.038*sin(.62*s),.245);
        face=face*(.81+.15*vein)+vec3(.23,.21,.15)*crystal*cuts;
        face+=vec3(.16,.18,.22)*rim*(.49+.46*vein);
    }
    return face;
}

void main() {
    vec2 p = qt_TexCoord0 * u.platter.x;
    float r = length(p);
    float radius = max(1.0,u.platter.y);
    float t = r / radius;
    float aa = max(.36, .58*fwidth(r));
    vec2 n = p/max(r,.001);
    bool neon = u.platter.z == 2.0;
    bool jade = u.platter.z == 1.0;
    vec3 rim = u.edge.rgb;
    vec3 light = u.reflection.rgb;
    float outside = r-radius;
    vec4 shadow = vec4(0.0);
    if (outside > -aa) {
        float shade = .32*band(t-1.0,.048) + .22*band(t-1.0,.008);
        vec3 shadeColor = vec3(.015,.019,.018);
        if (neon) {
            shade = .22*band(t-1.0,.051) + .55*band(t-1.0,.006);
            shadeColor = mix(vec3(.22,.14,.88),rim,band(t-1.0,.012));
        }
        shadow = vec4(shadeColor*shade,shade);
        if (outside >= aa) {
            fragColor = shadow*u.qt_Opacity;
            return;
        }
    }

    // The softbox stays fixed. The printed label and the surface below it
    // use one rigid inverse rotation, even during beat contraction.
    vec2 local = vec2(dot(p,u.axis.xy),dot(p,vec2(-u.axis.y,u.axis.x)))/radius;
    float a = atan(n.y,n.x);
    float gleam = .105*band(a-.355,.195) + .07*band(a-1.31,.195)
                + .105*band(a-.464,.059) + .041*band(a-1.206,.04);
    float polish = .72 + .20*t + .065*cos(5.0*local.x-4.0*local.y);
    float lead = smoothstep(.333,.350,t) * (1.0-smoothstep(.970,.98,t));
    // All grooves are radial. Fade the carrier before it aliases at small sizes.
    float pitch = max(2.75, radius/242.0);
    float phase = r*(6.2831853/pitch);
    float groove = sin(phase+.26*sin(r*.079)) * (1.0-smoothstep(.26,.50, fwidth(r)/pitch));
    float land = band(t-.449,.004) + band(t-.577,.0055)
               + band(t-.738,.004) + band(t-.872,.0045);
    float cut = .53 + .27*sin(r*.159) + .20*sin(r*.372);
    vec3 grooveLight = light*(.023+.19*gleam);
    vec3 face = u.vinyl.rgb + light*(gleam*polish + .029*band(t-.86,.44));
    face += lead*(grooveLight*groove + light*.019*cut);
    face *= 1.0 - land*.38;
    if (lead > 0.0)
        face += lead*surface(local,t,groove,aa/radius,gleam);
    if (u.platter.z >= 3.0 && t > .32)
        face = worldLight(face, p/radius, t, a, groove);
    face += light*.083*band(t-.324,.0018);
    face += rim*.11*band(t-.983,.0021);
    face *= 1.0 - .50*band(t-.991,.0045);
    if (jade) {
        face += vec3(.016,.046,.037)*band(t-.961,.042);
        face += rim*.11*band(t-.344,.002);
    } else if (neon) {
        vec3 violet = vec3(.41,.23,1.0);
        vec3 foil = mix(violet,rim,.5+.5*cos(8.0*a+3.0*t));
        face += foil*(.17*band(t-.97,.05) + .28*band(t-.977,.002)
                    + .19*band(t-.353,.003) + .12*land);
        face += foil*lead*gleam*(.58+.36*cos(30.0*t+10.0*a));
    }

    float bevel = 1.0-smoothstep(1.55-aa,1.55+aa,abs(outside+1.6));
    face = mix(face,rim*(.65+1.4*gleam+.22*band(a-.72,.6)),bevel);
    face += rim*(neon ? .54 : .22)*band(outside+2.0,.90);
    // Artwork is sampled in the original RGB space and cropped once. No
    // trim, tint or glass reflection can wash across the real image.
    if (t < .322) {
        vec2 q = local/.301;
        vec3 label = u.labelInk.rgb;
        if (u.platter.w > .5) {
            label = texture(cover,.5+.5*q*u.axis.zw).rgb;
        } else if (u.platter.z==8.) {
            float fiber=.47*field(q*71.)+.34*field(q*176.)+.19*field(q*339.);
            float fern=0.;
            if (u.platter.w<-.5) {
                vec2 v=vec2(-q.x+.31*q.y,-q.y-.31*q.x);
                fern=1.-texture(cover,vec2(.75,.25)+.228*v).r;
            }
            label=mix(label,vec3(.24,.17,.071),smoothstep(.03,.86,fern));
            label+=.195*(fiber-.5);
            label*=1.-.41*band(length(q)-.923,.006)-.28*band(length(q)-.90,.0035);
        } else if (u.platter.z==7.) {
            // A small two-ink breaking wave is printed only on the blank
            // spindle label. A real cover is always sampled unchanged.
            vec2 c = q-vec2(.28,.16);
            float curl = .23 + 3.1*exp(-2.26*dot(c,c));
            vec2 v = c*cos(curl)+vec2(-c.y,c.x)*sin(curl);
            vec2 pulp = v*vec2(4.7,9.3);
            float strand = .52*field(pulp)+.31*field(pulp*2.74)+.17*field(pulp*8.9);
            float fleck = field(q*107.);
            float surf = v.y+.32*v.x+.47*(strand-.5)+.057*sin(12.*v.x);
            float tide = .53+.45*sin(15.*surf+3.3*strand);
            label = mix(u.vinyl.rgb,vec3(.017,.49,.59),smoothstep(-.46,.07,surf));
            label *= .80+.60*strand+.17*fleck;
            label += vec3(.026,.141,.122)*tide;
            float foam = band(surf-.08,.084)+.58*band(surf+.35,.022);
            foam += .60*band(surf-.30,.18)*smoothstep(.59,.72,strand);
            label = mix(label*.77,vec3(.87,.817,.671),smoothstep(.35,1.,foam+.28*fleck));
        } else {
            float print = smoothstep(-.03,.03,q.y+.39*q.x-.08);
            label = mix(label, u.vinyl.rgb, .42*print);
            label = mix(label,rim,.57*(1.0-smoothstep(.222,.229,length(q-vec2(.52,.12)))));
            label += light*.12*band(length(q)-.89,.008);
        }
        face *= .63;
        face += rim*.28*band(t-.313,.0018);
        face = mix(face,label,1.0-smoothstep(-aa,aa,r-.301*radius));
        float hub = 1.0-smoothstep(-aa,aa,r-.026*radius);
        vec3 steel = mix(vec3(.18,.2,.19),light,.29+.59*band(a-.6,.44));
        steel *= 1.0-.54*band(t-.023,.002);
        steel = mix(steel,vec3(.025,.029,.029),1.0-smoothstep(-aa,aa,r-.012*radius));
        face = mix(face,steel,hub);
    }
    // Blend both sides of the bevel in premultiplied space, including its
    // contact shadow. A hard colour boundary here aliases on moving arcs.
    fragColor = mix(vec4(clamp(face,0.0,1.0),1.0),shadow,smoothstep(-aa,aa,outside))*u.qt_Opacity;
}
