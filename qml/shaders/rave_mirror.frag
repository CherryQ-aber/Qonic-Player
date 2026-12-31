#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 globe;       // yaw, club, live accent, framing
    vec4 lamps;       // moving highlights, side balance, glint, lighting
    float spark;      // Club flash envelope, zero between beats
} u;

const float pi = 3.141592654;
const float tau = 6.283185307;
vec2 turn(vec2 p, float theta) {
    float s = sin(theta), c = cos(theta);
    return vec2(c*p.x-s*p.y, s*p.x+c*p.y);
}
float square(float a) { return a*a; }
vec3 hash3(vec2 cell) {
    vec3 p = fract(cell.xyx * vec3(.1031,.1030,.0973));
    p += dot(p,p.yxz + 33.33);
    return fract((p.xxy+p.yzz)*p.zyx);
}
float hotspot(vec3 n, vec2 xy, float sharpness) {
    vec2 d = n.xy-xy;
    return exp2(-sharpness*dot(d,d));
}
float flare(vec2 p, float r) {
    vec2 a = abs(turn(p,.23))/r;
    // Broad diffraction spikes taper to a narrow, softly antialiased line.
    float d = dot(a,a);
    float crossLight = exp2(-68.0*a.x*a.y-2.2*d);
    return crossLight + .74*exp2(-32.0*d) + .23*exp2(-5.0*d);
}

void main() {
    vec2 p = (qt_TexCoord0-.5)*2.72;
    float r = length(p);
    float aa = max(.0002,fwidth(r));
    float yaw = u.globe.x, club = u.globe.y, accent = u.globe.z;
    float top = u.globe.w;
    float sweep = u.lamps.x, balance = u.lamps.y, shine = u.lamps.z;
    vec3 ice = mix(vec3(.055,.83,1.),vec3(.12,.55,1.),club);
    vec3 rose = mix(vec3(1.,.12,.68),vec3(.64,.36,1.),club);
    vec3 lilac = vec3(.57,.53,1.);
    float shadow = .77*(1.-smoothstep(.94,1.36,length(p-vec2(.008,.067))));
    float outer = exp2(-65.*square(max(0.,r-1.)));
    vec3 halo = mix(ice,rose,smoothstep(-.75,.8,p.x))*.095*outer*(1.-.22*club);

    // Intersect the view ray with the ball, then move into the tilted spindle frame.
    vec3 surface = vec3(p,sqrt(max(0.,1.-dot(p,p))));
    vec3 local = surface;
    local.xy = turn(local.xy,.205);
    local.yz = turn(local.yz,-.22);
    float latitude = asin(clamp(local.y,-1.,1.));
    float longitude = atan(local.x,local.z+.00001) - yaw;
    // Change the number of mirrors at each latitude so the glass stays square.
    float rows = 32.;
    float v = (latitude/pi+.5)*rows;
    float row = clamp(floor(v),0.,rows-1.);
    float mid = ((row+.5)/rows-.5)*pi;
    float columns = max(3.,floor(2.*rows*cos(mid)+.5));
    float shift = .5*mod(row,2.);
    float s = longitude*columns/tau + shift;
    float col = floor(s);
    vec3 h = hash3(vec2(mod(col,columns),row));
    vec2 uv = vec2(fract(s),fract(v))-.5;
    float pitch = pi/rows;
    vec2 fw = min(vec2(.65),vec2(fwidth(longitude)*columns/tau,fwidth(v))) + .001;
    vec2 gap = .5-abs(uv);
    vec2 seam = clamp((gap-.041)/fw+.5,0.,1.);
    float mirror = seam.x*seam.y;
    float bevel = (1.-smoothstep(.032,.100+fw.x*.28,min(gap.x,gap.y)))*mirror;

    if (r > 1.+aa) {
        fragColor = vec4(halo,shadow)*u.qt_Opacity;
        return;
    }

    // A single normal per facet, with a small, permanent mounting error. The
    // silver environment and three light banks stay in world space as it turns.
    float lon = (col+.5-shift)*tau/columns+yaw;
    float lat = mid+(h.x-.5)*pitch*.96 + uv.y*.014;
    lon += ((h.y-.5)*pitch*.96+uv.x*.014)/max(.06,cos(mid));
    vec3 n = vec3(sin(lon)*cos(lat),sin(lat),cos(lon)*cos(lat));
    n.yz = turn(n.yz,.22);
    n.xy = turn(n.xy,-.205);
    vec3 ray = reflect(vec3(0.,0.,-1.),n);
    float wall = ray.y+.28*ray.x-.19*ray.z;
    float strip = sin(9.5*wall + 2.5*ray.x-.9*sweep);
    float ribbon = exp2(-14.*square(strip-.32));
    float bank = exp2(-17.*square(ray.x+.50*ray.z+.16*balance));
    float reflection = .5+.5*sin(8.4*ray.x+5.*ray.y+2.*ray.z+2.6*h.x);
    float rim = square(1.-surface.z);
    vec2 a = vec2(-.46+.08*sweep, mix(-.39,.29,top)+balance*.07);
    vec2 b = vec2(.58+.065*balance, mix(-.13,.29,top)-sweep*.08);
    vec2 c = vec2(-.14+.08*balance,.67+.055*sweep);
    float left = hotspot(n,a,18.);
    float right = hotspot(n,b,20.);
    float low = hotspot(n,c,25.);
    float energy = .29+1.24*h.z;
    float silver = .038+.12*reflection + .5*square(square(reflection)) + .25*ribbon
                   + .14*bank+.28*rim;
    vec3 tint = mix(ice,rose,.5+.5*ray.x);
    vec3 light = vec3(.014,.018,.055) + energy*silver*mix(vec3(.73,.82,1.),tint,.28);
    light += energy*(left*ice*1.2+right*rose*1.34+low*lilac*.95);
    light += (left+right+low)*(.16+square(h.x)*.47)*vec3(.78,.9,1.);
    light += .07*(left*ice+right*rose+low*lilac);
    // Cross-light from the far side of the room catches individual silvered tiles.
    float stripe = ray.y-.53*ray.x+.29*balance;
    float key = exp2(-125.*square(stripe+.14*ray.z));
    float reflectionEdge = max(0.,.22+uv.x*.52-uv.y*.44);
    light += key*vec3(.32,.46,.69)*(.3+h.z)*(.42+reflectionEdge);
    light += energy*reflectionEdge*(.052+.12*ribbon)*vec3(.6,.8,1.);
    light *= (.93+accent*.17)*(.73+.27*u.lamps.w);
    // Dark grout and a thin bright glass bevel on the light-facing edges.
    light = mix(vec3(.009,.012,.045),light,mirror);
    light += (.08+.17*h.x)*bevel*vec3(.70,.85,1.)*smoothstep(-.42,.45,uv.y-uv.x);
    light += vec3(.11,.16,.27)*smoothstep(.973,1.,r);
    light += .12*(ice*hotspot(surface,a,11.)+rose*hotspot(surface,b,12.));
    // A bright reflection within a facet leaves a short, oriented star. The
    // sparkle's colour follows that facet's light bank, not the cover artwork.
    float glint = smoothstep(.74,1.23,h.z*(.61+reflection*.32+left+right+low));
    float edges = 1.-smoothstep(.59,.98,r);
    light += mix(tint,vec3(1.),.65)*glint*edges*flare(uv,.43)*(.42+.31*u.lamps.w);
    light += mix(ice,vec3(1.),.6)*flare(p-a,.21+.078*shine);
    light += mix(rose,vec3(1.),.6)*flare(p-b,.24-.067*shine);
    light += vec3(.72,.86,1.)*flare(p-c,.10+.04*balance);
    light += vec3(.65,.80,1.)*flare(p-vec2(.34,-.68),.084+.046*shine);
    if (club > .5) {
        // Catch scattered facets as they turn through the light. Keep the grout dark.
        float pulse = u.spark*u.lamps.w;
        float catchLight = smoothstep(.64,.96,h.x)*(.34+.66*reflection);
        light += mix(tint,vec3(1.),.52)*pulse*catchLight*edges*mirror
                 *(.68+2.2*flare(uv,.88));
        light += pulse*(ice*flare(p-a,.39)+rose*flare(p-b,.42)+lilac*flare(p-c,.32));
        // Roll off the hottest tiles gently so the glints retain their hue.
        light *= .84;
        vec3 excess = max(vec3(0.),light-.70);
        light += excess/(1.+3.3*excess)-excess;
    }
    float inside = 1.-smoothstep(1.-aa,1.+aa,r);
    fragColor = mix(vec4(halo,shadow),vec4(min(light,vec3(1.)),1.),inside)*u.qt_Opacity;
}
