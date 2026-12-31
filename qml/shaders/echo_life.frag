#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_pond.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 rig;   // forward vector, species, viewport in body lengths
    vec4 gait;  // phase, effort, glance, curvature
    vec4 air;   // age, lift, depth visibility, scenery time
    vec4 swimmer; // body origin, length, aspect ratio
} u;
layout(binding=1) uniform sampler2D fur;

const float TAU=6.2831853;
float sat(float t) { return clamp(t,0.,1.); }
float sq(float x) { return x*x; }
float bell(float x) { return exp2(-x*x); }
vec2 rot(vec2 p,float a) { return vec2(cos(a)*p.x-sin(a)*p.y,sin(a)*p.x+cos(a)*p.y); }
vec4 over(vec4 a,vec4 b) { return a+b*(1.-a.a); }
vec4 ink(vec3 color, float alpha) { return vec4(color*alpha,alpha); }
float pixel, lod;
vec2 across, aft;
vec2 local(vec2 p) { return vec2(dot(p,across),dot(p,aft)); }
float tube(vec2 p,vec2 a,vec2 b,float r) {
    vec2 v=b-a;
    vec2 d=p-a;
    return length(d-v*sat(dot(d,v)/max(.000001,dot(v,v))))-r;
}
// Each cross section belongs to both neighbouring bones. Invert the strip
// between their angle bisectors so the two sides use the same UV and normal
// on a joint, even on the outside of a tight neck or tail bend.
vec2 spine(inout vec4 hit, vec2 p, vec2 joint, float offset, float span,
           float before, float angle, float after) {
    vec2 endPoint=joint+span*vec2(-sin(angle),cos(angle));
    float a=.5*(before+angle), b=.5*(angle+after);
    float from=dot(p-joint,vec2(-sin(a),cos(a)));
    float to=dot(endPoint-p,vec2(-sin(b),cos(b)));
    if (min(from,to)>=-.00001) {
        float t=sat(from/max(.00001,from+to));
        float yaw=mix(a,b,t);
        float side=dot(p-mix(joint,endPoint,t),vec2(cos(yaw),sin(yaw)));
        if (side*side<hit.w) hit=vec4(side,offset+span*t,yaw,side*side);
    }
    return endPoint;
}
vec4 coat(vec2 st) {
    if (st.y<0. || st.y>1. || abs(st.x)>.247) return vec4(0.);
    return textureLod(fur,vec2(.50+2.03*st.x,st.y),lod);
}
// Normal of a tapered elliptical section under orthographic projection.
vec3 surface(float x,float width,float ySlope,float yaw) {
    float v=clamp(x/max(.001,width),-.997,.997);
    float z=sqrt(1.-v*v);
    return normalize(vec3(rot(vec2(v,ySlope*z),yaw),z));
}
vec4 carp(vec2 p,vec3 slope) {
    p.y+=.33;
    float a=u.gait.x;
    float power=.59+.54*u.gait.y;
    float turn=u.gait.w;
    float wave=.064*sin(a+.95)*power;
    float roll=.15*sin(a-.57);
    vec4 hit=vec4(0.,0.,0.,99.);
    vec2 root=vec2(.002*sin(a),.32);
    float head=.043*sin(a+1.7)+turn*.21;
    vec2 nose=root-rot(vec2(0.,.32),head);
    float yawHip=.17*sin(a-.01)*power-.47*turn;
    float yawTail=.28*sin(a-1.27)*power-turn;
    float yawTip=.56*sin(a-2.25)*power-1.2*turn;
    vec2 neck=spine(hit,p,nose,0.,.32,head,head,wave);
    vec2 mid=spine(hit,p,neck,.32,.18,head,wave,yawHip);
    vec2 hip=spine(hit,p,mid,.50,.16,wave,yawHip,yawTail);
    vec2 tail=spine(hit,p,hip,.66,.13,yawHip,yawTail,yawTip);
    vec2 tip=spine(hit,p,tail,.79,.21,yawTail,yawTip,yawTip);
    float shadow=bell(tube(p-vec2(.024,.049),nose+.075*(root-nose),mid,.0)/.115);
    shadow=max(shadow,.76*bell(tube(p-vec2(.032,.043),mid,tip,.0)/.078));
    vec4 shade=ink(vec3(.002,.042,.033),.21*shadow);
    if(hit.w>.079)return shade;
    float y=hit.y;
    float radius=.087-.068*smoothstep(.37,.78,y);
    radius*=.33+.67*sqrt(sat(1.-sq((min(y,.235)-.235)/.236)));
    float relative=abs(hit.x)/radius;
    vec3 n=surface(hit.x,radius,.21*sin(y*8.-1.),hit.z);
    vec2 uv=hit.xy;
    // Fan fins pivot independently around the shoulder and fold on the
    // return stroke. At this scale the fin rays are finer than a pixel.
    bool fin=relative>1. && y>.13 && y<.46;
    float flute=.6+.4*cos(a*1.37);
    if(fin) {
        float side=sign(hit.x);
        vec2 pivot=vec2(side*.076,.252);
        vec2 ray=rot(uv-pivot,-side*(.24*flute+.055));
        ray.x/= .68+.24*flute;
        uv=pivot+ray;
    }
    float veil=max(smoothstep(.73,.85,y),fin?smoothstep(.89,1.41,relative):0.);
    vec4 skin=coat(mix(hit.xy,uv,veil));
    skin*=1.-veil*(.41-.15*flute);
    vec3 beam=normalize(vec3(-.44+roll,-.26,.81));
    float light=.52+.41*max(0.,dot(n,beam));
    float glint=pow(max(0.,dot(n,normalize(beam+vec3(.0,0.,1.)))),18.);
    // Scales under the water pick up the same sky, with less deflection
    // than the reflected canopy. The fins transmit more green than the back.
    float caustic=dot(slope.xy,vec2(-.69,.72));
    float refocus=bell((caustic-.111)*15.);
    vec3 pearl=skin.rgb*(light+.18*refocus+.13*slope.z);
    if(u.gait.z>.5) pearl=mix(pearl,pearl.rrr*vec3(.95,.72,.30),.62);
    pearl+=skin.a*vec3(.29,.25,.18)*glint*(.51+.52*refocus);
    float transmission=.34+.43*u.air.z-.13*veil+.066*sin(.92*u.air.x-.44);
    skin.rgb=mix(vec3(.018,.206,.157)*skin.a,pearl,transmission);
    skin.rgb+=skin.a*vec3(.22,.33,.29)*max(0.,caustic+.14*slope.z);
    skin*=.94-.085*veil;
    return over(skin,shade);
}

// The wrist lifts independently from the shoulder. Project its shadow from
// the actual pad height, so it sharpens and meets the toes on touchdown.
vec4 tabby(vec2 p) {
    p.y+=.104;
    float press=u.gait.x, h=u.air.y;
    if(p.y<-.08 || abs(p.x)>.38) return vec4(0.);
    vec2 carpus=vec2(0.,.24);
    float angle=u.gait.z-.056*u.gait.w*sin(2.7*u.air.x);
    float pitch=.32*(1.-press);
    vec2 wrist=rot(p-carpus,-angle);
    vec2 pad=vec2(wrist.x,wrist.y/cos(pitch)) + carpus;
    vec2 uv=p.y<.24 ? pad : p;
    // The load spreads the four digits; no pads are visible from above.
    float extension=1.-smoothstep(.084,.176,uv.y);
    uv.x/=1.+.081*extension*press;
    float u0=clamp(floor(uv.x/.047+2.),0.,3.);
    float toe=(u0-1.5)*.047;
    float curl=cos(.39*(1.-press)+.124*sin(u.air.x*3.3+u0));
    uv.y+=extension*(uv.y-.129)*(1./curl-1.);
    vec4 hair=coat(uv);
    float r=.075+.017*bell((uv.y-.124)/.084)+.042*sq(max(0.,uv.y-.3));
    vec3 n=surface(uv.x,r,-.37*extension,angle*extension);
    vec3 digit=surface(uv.x-toe,.027,-.47,angle);
    n=normalize(mix(n,digit,.43*extension));
    vec2 sun=local(vec2(-.51,-.72));
    float lighting=max(0.,dot(normalize(vec3(sun,.94)),n));
    float spec=bell((uv.y-.063)/.12)*(.62+.38*cos(u.air.x*2.));
    hair.rgb*=vec3(1.,.956,.88)*(.73+.30*lighting);
    hair.rgb+=hair.a*vec3(.145,.108,.051)*spec;
    vec2 knuckle=carpus+rot(vec2(0.,-.144*cos(pitch)),angle);
    vec2 elbow=vec2(0.,.974);
    vec2 contact=-sun*(.011+h);
    vec2 sunOffset=-sun*(.029+h*.47);
    float a=tube(p,knuckle+contact,carpus+sunOffset,.082);
    float b=tube(p,carpus+sunOffset,elbow+sunOffset*1.9,.088);
    float shadow=1.-smoothstep(-.042,.091+1.15*h,min(a,b));
    float ao=bell(max(0.,min(a,b)) / (.012+.37*h));
    return over(hair,ink(vec3(.221,.093,.022),(.32*shadow+.28*ao)*(1.-1.8*h)));
}

// Diagonal pairs alternate. During stance the relative displacement exactly
// cancels forward travel. Only the lifted foot advances to the next print.
vec4 leg(vec2 p,float side,float lead,vec2 sunOffset) {
    float phase=u.gait.x;
    float hand=u.rig.x<0. ? -side : side;
    float parity=hand<0. ? 1. : 0.;
    float k=2.*floor(.5*(phase+lead+.5-parity))+parity;
    float swing=smoothstep(.5,1.5,phase+lead-k);
    float lift=4.*swing*(1.-swing)*u.gait.y;
    float sole=.36+.19*(phase-k-2.*swing);
    vec3 toe=vec3((.047+.014*lift)*side,sole,.012+.043*lift);
    vec3 hip=vec3(side*.038,.36-lead*.117,.136);
    vec3 knee=mix(toe,hip,.50)+vec3(side*.012,.038*lead,.018);
    // The two leg links and paw cast separate shadows on the snow.
    float d=tube(p,hip.xy+sunOffset*hip.z,knee.xy+sunOffset*knee.z,.029);
    float sh=tube(p,knee.xy+sunOffset*knee.z,toe.xy+sunOffset*toe.z,.020);
    float shade=.41*(1.-smoothstep(-.007,.031,min(d,sh)));
    vec4 outCol=ink(vec3(.141,.285,.50),shade);
    float upper=tube(p,hip.xy,knee.xy,.022);
    float lower=tube(p,knee.xy,toe.xy,.0105);
    float pad=tube(p,toe.xy,toe.xy-vec2(.0,.018),.012);
    float visible=1.-smoothstep(-pixel,pixel,min(upper,min(lower,pad)));
    float copper=1.-smoothstep(-.012,.026,upper);
    vec3 color=mix(vec3(.168,.106,.073),vec3(.48,.206,.052),copper);
    color+=vec3(.12,.075,.045)*bell((lower+.007)/.005)*(.4+.6*grain(floor(p*384.)));
    float contact=bell(length(p-toe.xy)/.028)*.43*(1.-lift);
    return over(ink(color*(.94+.24*lift),visible),over(ink(vec3(.13,.19,.26),contact),outCol));
}
vec4 vulpes(vec2 p) {
    p.y+=.36;
    if(abs(p.x)>.48 || p.y<-.22 || p.y>1.18)return vec4(0.);
    float t=u.air.x, energy=u.gait.y;
    float phase=u.gait.x*3.1415926;
    float bob=cos(2.*phase)*energy;
    float sway=sin(phase)*energy;
    float glance=u.gait.z;
    vec2 sunOffset=local(vec2(-.55,.69));
    float shoulders=.054*sway;
    float head=glance-.048*sway+.028*sin(3.18*t);
    // Forequarters, hips and three free joints of the brush.
    vec4 hit=vec4(0.,0.,0.,99.);
    vec2 neck=vec2(-.011*sway,.219-.006*bob);
    float neckYaw=.46*head-.54*shoulders;
    float trunkYaw=-.085*sway;
    float brush=.25*sin(2.62*t+.6)+.076*sway-.32*glance-.64*u.gait.w;
    float brushMid=brush+.22*sin(2.62*t-.53);
    float brushEnd=brush+.34*sin(2.62*t-1.55);
    vec2 collar=neck-rot(vec2(0.,.054),neckYaw);
    vec2 nose=collar-rot(vec2(0.,.165),head);
    vec2 crown=spine(hit,p,nose,.0,.165,head,head,neckYaw);
    vec2 shoulder=spine(hit,p,crown,.165,.054,head,neckYaw,-shoulders);
    vec2 mid=spine(hit,p,shoulder,.219,.184,neckYaw,-shoulders,trunkYaw);
    vec2 base=spine(hit,p,mid,.403,.162,-shoulders,trunkYaw,brush);
    vec2 a=spine(hit,p,base,.565,.134,trunkYaw,brush,brushMid);
    vec2 b=spine(hit,p,a,.699,.146,brush,brushMid,brushEnd);
    vec2 end0=spine(hit,p,b,.845,.155,brushMid,brushEnd,brushEnd);
    // Low winter sun, a long soft shadow and a tight contact under each paw.
    float rise=.142-.016*bob+.009*sin(3.*t);
    vec2 off=sunOffset*rise;
    float trunk=tube(p,neck+off,base+off,.083);
    float muzzle=tube(p,neck+off,nose+.96*off,.052);
    float brushShade=min(tube(p,base+off,a+.78*off,.058),tube(p,a+.78*off,end0+.39*off,.052));
    float shade=1.-smoothstep(-.043,.052,min(min(muzzle,trunk),brushShade));
    float ambient=bell(tube(p,neck,base,.0)/.123);
    vec4 ground=ink(vec3(.18,.35,.58),.22*shade+.23*ambient);
    if(p.y>-.1 && p.y<.83 && abs(p.x)<.31) {
        ground=over(leg(p,-1.,-1.,sunOffset),ground);
        ground=over(leg(p,1.,-1.,sunOffset),ground);
        ground=over(leg(p,-1.,1.,sunOffset),ground);
        ground=over(leg(p,1.,1.,sunOffset),ground);
    }
    if(hit.w>.023)return ground;
    vec2 uv=hit.xy;
    float ears=bell((uv.y-.123)/.033)*smoothstep(.023,.066,abs(uv.x));
    float twitch=bell((sin(2.93*t)-.94)*16.)*abs(glance);
    uv.y+=ears*(.005*sign(uv.x)*glance+.013*twitch);
    vec4 hair=coat(uv);
    vec3 n=surface(uv.x,.09-.027*smoothstep(.53,1.,uv.y),-.26*ears,hit.z);
    vec3 light=normalize(vec3(-sunOffset,.94));
    float diffuse=.85+.28*max(0.,dot(n,light));
    float backlight=pow(1.-n.z,2.)*max(0.,dot(-n.xy,sunOffset));
    hair.rgb=hair.rgb*diffuse + hair.a*vec3(.40,.24,.15)*backlight;
    hair.rgb+=hair.a*vec3(.016,.037,.068)*(.5+.5*n.x);
    return over(hair,ground);
}
void main() {
    vec2 p=(qt_TexCoord0-.5)*u.rig.w;
    across=vec2(-u.rig.y,u.rig.x);
    aft=-u.rig.xy;
    pixel=max(.0005,fwidth(p.x));
    lod=max(0.,log2(920.*pixel)-.42);
    vec4 c;
    if(u.rig.z==3.) {
        vec2 stage=u.swimmer.xy+p*u.swimmer.z;
        vec3 slope=pondSlope(stage/vec2(u.swimmer.w,1.),u.swimmer.w,u.air.w);
        c=carp(local(p+slope.xy*.008/u.swimmer.z),slope);
    }
    else if(u.rig.z==5.)c=tabby(local(p));
    else c=vulpes(local(p));
    fragColor=vec4(clamp(c.rgb,vec3(0.),vec3(c.a)),c.a)*u.qt_Opacity;
}
