#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 frame;   // viewport and anchor in logical pixels
    vec4 stage;   // radius in pixels, club, lyric framing, spot azimuth
    vec4 lights;  // show time, dimmer, brightness setting, audio level
    vec4 cue;     // Festival: contact, bank, wave, gain. Club: flash, step, progress, unused.
    vec4 lead;    // Club fixtures: x fraction, edge, far wall x, colour
    vec4 partner; // Negative x means a single lamp
    float lift;   // Sustained musical energy, independent of flash timing
} u;
layout(binding=1) uniform sampler2D painting;
const float tau = 6.283185307;
const vec3 teal = vec3(.024,.80,1.);
const vec3 blue = vec3(.38,.27,1.);
const vec3 pink = vec3(1.,.046,.54);
float sq(float x) { return x*x; }
float bell(float d) { return exp2(-d*d); }
vec3 randomTile(vec2 cell) {
    vec3 p = fract(cell.xyx*vec3(.1031,.1030,.0973));
    p += dot(p,p.yxz+33.33);
    return fract((p.xxy+p.yzz)*p.zyx);
}

// Keep the painted glass and pin round. Vary the width of the clear central
// strip with the aspect ratio, never the physical scale of one prop axis.
vec2 paper(vec2 uv, float aspect) {
    float side = min(uv.x,1.-uv.x);
    float nativeRatio = aspect*941./1672.;
    float ratio = u.stage.y>.5 ? max(nativeRatio,.68) : clamp(nativeRatio,.68,2.1);
    float cut = .305/ratio;
    float x = side < cut ? side*ratio : mix(.305,.5,(side-cut)/(.5-cut));
    x = uv.x < .5 ? x : 1.-x;
    // Fit the corners by width in narrow Club windows. The empty space
    // between the rows of props sits slightly higher on the right.
    if (u.stage.y>.5 && nativeRatio<.68) {
        float fit = max(nativeRatio/.68,.001);
        vec2 gap = mix(vec2(.453,.596),vec2(.378,.487),smoothstep(.24,.76,x));
        float top = gap.x*fit, bottom = 1.-(1.-gap.y)*fit;
        if (uv.y<top) uv.y /= fit;
        else if (uv.y>bottom) uv.y = 1.-(1.-uv.y)/fit;
        else uv.y = mix(gap.x,gap.y,(uv.y-top)/(bottom-top));
    }
    return vec2(x,uv.y);
}

// Each bank has a soft cone, a pair of collimated shafts and a pool at the lens.
void bank(vec2 p, float bottom, float side, float t, inout vec3 rays, inout vec4 haze) {
    float y = mix(p.y,1.-p.y,bottom)+.018;
    float x = p.x*side;
    float spread = .42+.22*sin(t*.69+1.61*bottom+side*.51);
    float sway = .18*sin(t*.44+bottom*2.3);
    float group = bottom*2.+.5*side+.5;
    float pick = 1.-step(.5,abs(group-u.cue.y));
    float kick = u.cue.x*(.40+.60*pick);
    float warm = abs(bottom-.5-.5*side);
    vec3 hue = mix(teal,pink,warm);
    for (int i=0; i<3; ++i) {
        float j = float(i)-1.;
        float origin = (.595+.145*j-.105*bottom)*clamp(.5625*u.frame.x/u.frame.y,.70,1.4);
        float direction = spread+(.17+.11*u.lift)*j+side*sway;
        float a = x-origin+y*direction;
        float b = y*(1.+.33*direction*direction);
        float w = .008+(.076+.012*u.lift)*b;
        float edge = abs(a)-b*(.073+.029*sin(t*.8+bottom));
        float cone = bell(a/w);
        float shaft = bell(edge/(.0024+.008*b));
        float fade = sq(max(0.,1.-b*(1.05-.18*kick-.20*u.lift)));
        float lens = bell((x-origin)*11.)*bell(y*7.);
        float strength = .69+.27*sin(t*.65+group*1.7+j)+kick*.52;
        vec3 color = mix(hue,blue,(1.-abs(j))*.91)*strength;
        haze += vec4(color,1.)*(cone*fade);
        rays += color*(shaft*.57*fade+.25*lens);
    }
}

// Overhead stage wash. The full aperture fans out from the fixture.
vec3 clubLamp(vec2 p, vec4 lamp) {
    float progress = u.cue.z;
    // Measure travel from wall to wall. A diagonal must cover the full height
    // even on ultra-wide displays. Only the beat envelope cuts off the beam.
    float aspect = u.frame.x/u.frame.y;
    float z = mix(p.y,1.-p.y,lamp.y);
    float sweep = sin((u.cue.y+progress)*tau/16.+lamp.x*8.+lamp.y*4.);
    float target = lamp.z + .105*(progress-.13)*sweep;
    float start = (lamp.x-.5)*aspect;
    float endX = (target-.5)*aspect;
    float x = (p.x-mix(start,endX,z))*inversesqrt(1.+sq(endX-start));
    float radius = .030 + z*(.192+.024*sweep+.066*u.lift);
    float q = x/radius;
    // A filled cone with a penumbra and broad, slowly drifting patches of haze.
    float field = 1.-smoothstep(.42,1.27,abs(q));
    float veil = bell(q*.59);
    float haze = .91+.09*sin(q*3.6+z*6.+u.lights.x*.63+lamp.x*9.);
    float falloff = .41+.59*sq(1.-z);
    vec3 hue = mix(vec3(.16,.60,1.),vec3(.49,.23,1.),lamp.w);
    vec3 tint = mix(hue,vec3(.73,.84,1.),.28*field*(1.-z));
    vec3 cone = tint*(.42*field+.22*bell(q)+.19*veil)*haze*falloff;
    // Only the fixture is bright. The opposite wall catches a wide pool of colour.
    float mouth = sq((p.x-start)/.044)+sq(z/.032);
    float bloom = sq((p.x-start)/.139)+sq(z/.116);
    float pool = sq((p.x-endX)/.218)+sq((1.-z)/.112);
    return cone + hue*(.31*exp2(-bloom)+(.32+.20*u.lift)*exp2(-pool))
                + vec3(.62,.77,1.)*(.57*exp2(-mouth));
}

// One polar lookup, independent of the number of reflected mirror facets.
vec3 caustics(vec2 delta, float d, float radius, float club, float t) {
    float ring = (d-radius-.034)/.105;
    if (ring < 0.) return vec3(0.);
    float row = floor(ring);
    float count = 24.+3.*row;
    float angle = atan(delta.y,delta.x+.000001);
    float s = ((angle-u.stage.w)/tau+fract(row*.61803))*count;
    vec3 h = randomTile(vec2(mod(floor(s),count),row));
    float pulse = club*sq(u.cue.x)*(.48+.85*u.lift);
    vec2 local = vec2((fract(ring)-.5)*.105,(fract(s)-.5)*tau*d/count);
    local -= (h.xy-.5)*vec2(.047,.018);
    vec2 q = local/((.009+.011*h.z)*(1.+.22*pulse));
    float shaft = exp2(-1.36*dot(q,q));
    vec2 box = abs(q)-vec2(.54,.28);
    float streak = 1.-smoothstep(-.075,.095,max(box.x,box.y));
    float sweep = .5+.5*cos(angle*4.+row*.58-t*.19);
    float gain = (.19+.81*sq(sq(sweep)))*(.39+.53*h.x);
    vec3 tint = mix(teal,blue,smoothstep(-.1,.2,sin(2.*angle)));
    tint = mix(tint,pink,smoothstep(.35,.7,cos(3.*angle+.18*row)));
    if (club > .5) {
        // The turning facets cast small, sharp rectangles inside the soft pools.
        float sparkle = pulse*(.38+.62*smoothstep(.18,.86,h.y));
        return mix(tint,vec3(.52,.59,1.),.58)
             *((shaft*.44+streak*.14)*gain*.67
               + (shaft*.74+streak*1.24)*sparkle*(.19+1.21*gain));
    }
    return mix(tint,vec3(.52,.59,1.),.23)*(shaft*.44+streak*.56)*gain;
}

// The pools of light slide across the material, without moving the painted props.
vec3 highlights(vec2 uv, vec3 albedo, float t, float club) {
    if (uv.x>.28 && uv.x<.70) return vec3(0.);
    float gleam = dot(albedo,vec3(.25,.6,.15));
    float band = bell((uv.x-.35*uv.y-.39-.051*sin(t*.61))*18.);
    if (club>.5) {
        vec2 vinyl = (uv-vec2(.020,.047))*vec2(1.777,1.);
        float strike = bell((vinyl.x-.74*vinyl.y-.09*sin(t*.76))*14.);
        float glaze = strike*(1.-smoothstep(.41,.44,length(vinyl)));
        vec2 glass = (uv-vec2(.855,.627))*vec2(1.777,1.);
        float rim = bell((length(glass)-.135)*120.);
        float sparkle = bell((glass.x+.56*glass.y-.135*cos(t*.83))*40.);
        float wet = (rim*.42+gleam*.22)*sparkle;
        return vec3(.26,.84,1.)*(glaze*gleam*.54)+vec3(1.,.78,.93)*wet
              + vec3(.54,.75,1.)*gleam*.37*bell((uv.x+.43*uv.y-.97-.096*sin(t*.84))*50.);
    }
    // Holographic ticket and foil confetti.
    float foil = bell((uv.x+.34*uv.y-.955-.147*sin(t*.79))*37.);
    vec3 colour = mix(vec3(.55,.91,1.),vec3(1.,.53,.92),.5+.5*sin(74.*uv.x+2.*t));
    return colour*(.52*foil+.18*band)*gleam + .15*albedo*gleam*sin(uv.x*9.+uv.y*6.-t);
}

void main() {
    vec2 uv = qt_TexCoord0;
    float aspect = u.frame.x/u.frame.y;
    vec2 tc = paper(uv,aspect);
    vec3 base = texture(painting,tc).rgb;
    float t = u.lights.x, dim = u.lights.y, level = u.lights.z;
    float club = u.stage.y, radius = u.stage.x/u.frame.y;
    vec2 p = vec2((uv.x-.5)*aspect,uv.y);
    vec2 delta = (uv*u.frame.xy-u.frame.zw)/u.frame.y;
    float d = length(delta);
    // Local reflections, with clear headroom for the player's central lyrics.
    float words = 1.-smoothstep(.09+.07*club,.36+.10*club,abs(delta.x));
    words *= u.stage.z*smoothstep(.16,.39,uv.y);
    float lane = 1.-words*mix(.80,.68*(1.-smoothstep(.8,.97,uv.y)),club);
    float bounce = dim*(.76+.28*u.lights.w+.20*u.cue.x*(1.-club));
    vec3 edge = teal*bell((tc.x-.14)*4.)*bell((tc.y-.39-.14*sin(t*.42))*2.5)
              + pink*bell((tc.x-.86)*4.)*bell((tc.y-.57+.14*cos(t*.39))*2.5);
    float intensity = .14+.86*bounce;
    vec3 wash = .12*edge+.085*blue*bell((d-radius)*3.1);
    vec3 spots = caustics(delta,d,radius,club,t);
    vec3 rays = vec3(0.);
    if (bounce > .001 && level > .0) {
        if (club < .5) {
            // Limit overlapping halos without softening the edges of crossing beams.
            vec4 haze = vec4(0.);
            bank(p,0.,-1.,t,rays,haze);
            bank(p,0., 1.,t,rays,haze);
            bank(p,1.,-1.,t,rays,haze);
            bank(p,1., 1.,t,rays,haze);
            rays += haze.rgb*mix(.68,.38,smoothstep(.55,1.65,haze.a));
        } else if (u.cue.x > .0) {
            rays = clubLamp(p,u.lead);
            if (u.partner.x >= 0.) rays += clubLamp(p,u.partner);
            // Pull back only the Club fixtures in quieter passages. Leave peaks intact.
            rays *= u.cue.x*mix(.64,1.,smoothstep(.20,.74,u.lift));
        }
    }
    // A confirmed Festival downbeat sends one thin band away from the ball.
    float wave = (d-radius-u.cue.z)*95.;
    vec3 echo = vec3(.33,.59,1.)*(bell(wave)*.17+bell(wave*.28)*.047)*u.cue.w;
    float reflective = max(max(base.r,base.g),base.b);
    // Open the sides of the stage. Keep the extra light away from the text
    // and leave Club's dark intervals to the existing lamp envelope.
    float show = mix(.70,1.52,u.lift) * (1.-.32*words*u.lift);
    vec3 light = intensity*(wash+spots)*(1.-.38*club)
               + show*(bounce*rays*(.78+.54*club)+echo);
    // Material glints survive the gaps, with an extra catch under a passing beam.
    light += bounce*highlights(tc,base,t,club)*mix(1.,.57+.77*u.cue.x,club);
    light *= level*lane;
    // Roll off only bright overlaps behind long lines, without darkening the painting.
    float reading = u.stage.z*smoothstep(.24,.46,uv.y)*(1.-smoothstep(.65,.85,uv.y));
    reading *= 1.-smoothstep(.24,.34,abs(delta.x)/aspect);
    float excess = max(0.,dot(light,vec3(.213,.715,.072))-.19);
    light *= 1.-reading*excess/(.36+excess);
    base *= (1.-.21*words)*mix(.76+.10*dim,.70+.13*dim,club);
    vec3 rgb = base+(1.-.73*base)*light;
    rgb += base*min(1.,reflective*1.6)*light*.42;
    fragColor = vec4(clamp(rgb,0.,1.),1.)*u.qt_Opacity;
}
