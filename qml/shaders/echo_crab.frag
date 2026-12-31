#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_shore.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 visit;
    float passStart;
    float shoreLift;
    vec4 gait;  // integer stride, fraction, speed, departure
    vec4 cues;  // probe, glance, optional earlier inspection, surf reaction
    vec4 past6, past5, past4, past3, past2, past1, here, next1, next2, next3;
} u;
layout(binding=1) uniform sampler2D shellTex;
// A visit is driven by travelled strides, not by a periodic leg animation.
// Units: one shell width, x right, y towards camera bottom, z above sand.
const float TAU=6.283185307;
float sat(float x){return clamp(x,0.,1.);}
float bell(float d){return exp2(-d*d);}
vec2 rot(vec2 p,float a){return vec2(p.x*cos(a)-p.y*sin(a),p.x*sin(a)+p.y*cos(a));}
// Per-stride positions are shared by the shell, the planted toes and prints.
// The oldest still-visible print trails by six, a raised foot reaches ahead.
vec4 foothold(float i){
    if(i<0.) {
        if(i< -3.)return i< -5.?u.past6:(i< -4.?u.past5:u.past4);
        return i< -2.?u.past3:(i< -1.?u.past2:u.past1);
    }
    return i<1.?u.here:(i<2.?u.next1:(i<3.?u.next2:u.next3));
}
vec3 route(float k){
    float rel=k-u.gait.x;
    float i=floor(rel);
    return mix(foothold(i).xyz,foothold(i+1.).xyz,fract(rel));
}
vec2 sole(float side,int j,float k){
    vec2 rest=j==0?vec2(1.22,-.154):(j==1?vec2(1.235,.483):(j==2?vec2(1.048,.935):vec2(.352,1.083)));
    vec2 jitter=vec2(hash1(vec2(k,side)),hash1(vec2(k+14.,float(j))))-.5;
    return (rest+.065*jitter)*vec2(side,1.);
}
// A half cycle is also a planted stance on extra-wide stages.
float strideRate;
float beatOffset(float side,int j){
    float opp=(j==0||j==2)?side:-side;
    if(strideRate>1.)return .25*opp+.012*(float(j)-1.5);
    return .217*opp+.018*(float(j)-1.5);
}
// The touchdown is evaluated ONCE at the fixed world position of its stride.
// The body may coast or yaw without moving a loaded foot.
vec2 toPlane, center, sun;
float azim, age, time0, phase, effort, liftZ, pitch;
vec2 contact(float k,float side,int j){
    float m=floor(k/strideRate+.5);
    // Only shorten the last step before a pause, even at a higher cadence.
    bool stop=foothold(m-u.gait.x).w>.5;
    float brake=stop && abs(m*strideRate-k)<.30 ? .60 : 0.;
    vec3 pose=route(mix(k/strideRate,m,brake));
    return pose.xy*toPlane+rot(sole(side,j,k),pose.z);
}
vec3 toeAt(float side,int j){
    float shift=beatOffset(side,j);
    float k=floor(phase-shift+.27)+shift;
    float swing=smoothstep(.27,.73,phase-k);
    vec2 a=contact(k,side,j), b=contact(k+1.,side,j);
    vec2 shoe=rot(mix(a,b,swing)-center,-azim);
    float lift=4.*swing*(1.-swing);
    shoe+=lift*vec2(.043*side,.028*(float(j)-1.25));
    float h=j==3?.088:(j==0?.142:.113);
    float stepUp=h*(.72+.31*effort)*(.94+.13*hash1(vec2(k,side)));
    return vec3(shoe,.002+lift*stepUp);
}

// Orthographic ray from the zenith. Find the foremost of the tapered
// links, then shade only the single visible surface at this subpixel.
vec2 p, partUVW;
vec3 normal0, tint;
float depth0, shadow0, penumbra, gloss, ao, texMix, texLOD;
void hit(float z,vec3 n,vec3 c,vec2 uv,float mottling,float specular,float occ){
    depth0=z;
    normal0=n;
    tint=c;
    partUVW=uv;
    texMix=mottling;
    gloss=specular;
    ao=occ;
}
const vec3 buck=vec3(.783,.555,.343);
const vec3 ochre=vec3(.743,.442,.172);
const vec3 shell=vec3(.870,.682,.433);
const vec3 ivory=vec3(.969,.848,.615);
const vec3 bone=vec3(.951,.768,.503);
void link3(vec3 a,vec3 b,float ra,float rb,float swell0,vec3 color,float key){
    vec3 d=b-a;
    vec2 q=p-a.xy;
    vec2 v=d.xy-sun*d.z;
    vec2 qp=q+sun*a.z;
    float h=sat(dot(qp,v)/max(dot(v,v),.000001));
    float rad=mix(ra,rb,h)+swell0*(4.*h*(1.-h));
    float high=max(0.,a.z+h*d.z);
    float blur=.008+.13*high;
    float ds=length(qp-v*h)-rad;
    float castAO=(.47-.40*high)*mix(.48,1.,sat(rad/blur))*(1.-smoothstep(-.7*blur,1.42*blur,ds));
    shadow0=max(shadow0,castAO);
    float pen=1.-smoothstep(-blur,blur*2.+.084,ds);
    penumbra=max(penumbra,pen*(.126-.09*high));
    if(key>15. && key<17.1){
        float onSand=length(q-sat(dot(q,d.xy)/max(dot(d.xy,d.xy),.000001))*d.xy);
        penumbra=max(penumbra,.282*bell(onSand/.054)*(1.-smoothstep(.006,.116,high)));
    }
    float r2=max(dot(d.xy,d.xy),.000001);
    float w=sat(dot(q,d.xy)/r2);
    vec2 q0=q-w*d.xy;
    float radius=mix(ra,rb,w)+swell0*(4.*w*(1.-w));
    float l2=dot(q0,q0), gap=radius*radius-l2;
    if(max(a.z,b.z)+radius<depth0)return;
    if(gap<0.){
        // Short rows of translucent sensory hairs along the walking leg.
        if(key<8.98 && w>.05 && w<.94 && radius>.023 && texLOD<2.4){
            float beyond=sqrt(l2)-radius;
            float strand=20.*w+10.*key-9.*beyond-1.5*sin(6.4*w+key);
            float curl=hash1(vec2(key,floor(strand)));
            float tip= .009+.019*curl;
            if(curl>.18 && beyond<tip && abs(fract(strand)-.35-.2*curl)<.136*(1.-beyond/tip)){
                float z0=mix(a.z,b.z,w)+.008;
                if(z0>depth0)hit(z0,vec3(0.,0.,1.),mix(ivory,buck,.43),vec2(641.,487.),.025,.011,.875);
            }
        }
        return;
    }
    float t=sat(w+d.z*sqrt(gap/(r2*(r2+d.z*d.z))));
    vec2 rv=q-d.xy*t;
    float dz=sqrt(max(0.,radius*radius-dot(rv,rv)));
    float z=a.z+d.z*t+dz;
    if(z<=depth0)return;
    vec3 N=normalize(vec3(rv,dz)+vec3(.000001));
    // Follow the taper and the broad outer ridge, not an inflated cylinder.
    float slope=mix(rb-ra+4.*swell0*(1.-2.*w),0.,step(.497,abs(w-.5)));
    N=normalize(N-.82*vec3(d.xy,d.z)*slope/(r2+d.z*d.z));
    float across=dot(q0,vec2(-d.y,d.x))/(sqrt(r2)*max(.002,radius));
    float wrap=1.-.125*bell((w-.04)*20.)-.05*bell((w-.95)*23.);
    float arc=.14+.72*clamp(dot(q,d.xy)/r2,-.175,1.18);
    vec2 uv=vec2(897.+141.*w,606.+across*19.-w*50.);
    float spot=.73;
    float spec=.137;
    if(key>19.){
        // Ellipsoidal compound eyes have a narrow corneal highlight.
        spot=0.;spec=.34;wrap=1.;
    }else if(key>14.){
        spot=.20;
        spec=.147;
        wrap=.99+.01*t;
    }else if(key>9.){
        // Sample obliquely across the palmar face. Copper is strongest at the hinge.
        uv=vec2(301.+150.*arc+across*33.,303.-77.*arc+across*50.);
        float knuckle=bell((arc-.91)*17.);
        color=mix(color,ochre,.56*knuckle);
        color+=vec3(.062,.081,.071)*bell((across+.78)*16.);
        if(key>11.7)color=mix(color,bone,smoothstep(.53,.97,arc));
        wrap=.95+.05*t;
        spot=.92;
    }else{
        // Mottling follows the length and circumference of each rigid segment.
        if(fract(key*.419)<.5)uv=vec2(193.+141.*w,565.+across*20.+w*49.);
        if(fract(key*.315)<.42)uv=vec2(872.+122.*w,712.+across*25.-w*15.);
        // Spherical end caps use unclamped texture position as well.
        uv.x+=7.*sin(key*16.)+clamp((dot(q,d.xy)/r2-w)*147.,-19.,19.);
        color+=vec3(.081,.089,.064)*bell((abs(across)-.77)*12.);
        float seam=bell((w-.078)*43.)+.62*bell((w-.933)*47.);
        color=mix(color,vec3(.715,.380,.112),sat(.52*seam));
        color*=vec3(1.)-.042*bell((across-.52)*6.);
        float band=bell((w-(.27+.38*fract(key*.39)))*12.);
        color*=mix(vec3(1.),vec3(.83,.74,.69),band*.54);
    }
    float cavity=.694+.306*smoothstep(.325,.682,length(p));
    hit(z,N,color*wrap,uv,spot,spec,cavity);
}
void body(){
    vec2 q=p;
    vec2 sh=q+sun*(liftZ+.06);
    float under=length(sh/vec2(.509,.364))-1.;
    float core=length(q/vec2(.423,.317))-1.;
    penumbra=max(penumbra,.25*(1.-smoothstep(-.07,.72,core)));
    shadow0=max(shadow0,max(.508*(1.-smoothstep(-.13,.2,under)),.68*(1.-smoothstep(-.24,.26,core))));
    if(abs(q.x)>.525 || abs(q.y)>.406)return;
    // Trapezoidal shell, recessed orbits and a narrow unbroken posterior rim.
    float x=abs(q.x),y=q.y;
    float width=.493-.165*(y+.035)-.183*(y+.026)*(y+.026);
    float crest=.352-.049*bell((x-.177)*19.)+.032*bell(x*15.);
    float top=-crest+.041*smoothstep(.22,.45,x);
    float corner=mix(.079,.146,smoothstep(-.22,.24,y));
    vec2 edge=vec2(x-width,max(top-y,y-.371))+corner;
    float sd=length(max(edge,vec2(0.)))+min(0.,max(edge.x,edge.y))-corner;
    sd-=.025*bell((y+.250)*57.)+.012*bell((y+.176)*63.);
    sd-=.031*bell((x-.397)*51.)*bell((y+.309)*17.);
    if(sd>0.)return;
    float dome=sqrt(max(.001,1.-dot(q*vec2(1.49,1.947),q*vec2(1.49,1.947))));
    float rim=1.-smoothstep(.0,.071,-sd);
    float z=liftZ+.144*dome+.053-.067*rim-pitch*y;
    if(z<depth0)return;
    vec2 flank=normalize(vec2(sign(q.x)*sat((edge.x-edge.y)*6.+.5),sign(q.y)*sat((edge.y-edge.x)*6.+.5))+vec2(.00001));
    vec3 N=normalize(vec3(q*vec2(.46,.80)+flank*(rim*1.07)+vec2(0.,pitch),.78));
    vec2 uv=vec2(620.,568.)+q*vec2(417.-24.*smoothstep(-.12,.32,y),393.);
    uv.y+=smoothstep(.203,.40,-y)*(10.+8.*smoothstep(.15,.39,x));
    float trim=bell((sd+.0135)*123.);
    vec3 c=mix(vec3(.791,.584,.362),vec3(.968,.841,.653),.91*trim);
    c*=1.-.113*bell((sd+.032)*173.);
    c*=1.-.136*smoothstep(.02,.33,y);
    c+=vec3(.127,.107,.076)*bell((y-.35)*77.);
    c+=vec3(.078,.067,.059)*bell((sd+.069)*29.)*bell((y-.286)*7.);
    float pit=.26*bell(length((vec2(x,y)-vec2(.161,-.306))*vec2(14.,20.)));
    hit(z,N,c,uv,1.25-.67*trim,.105,1.-pit);
}
vec3 shade(){
    vec3 L=normalize(vec3(sun,1.0));
    vec3 H=normalize(L+vec3(0.,0.,1.));
    vec3 albedo=textureLod(shellTex,partUVW/1254.,texLOD).rgb;
    float granule=(hash1(floor(partUVW*1.21))-.5)*(1.-smoothstep(1.1,2.7,texLOD));
    albedo+=vec3(.096,.092,.087)*granule;
    vec3 pigment=tint*clamp(vec3(1.)+texMix*(albedo/vec3(.823,.655,.451)-1.),vec3(.38),vec3(1.63));
    float l=dot(normal0,L);
    float fres=pow(1.-sat(normal0.z),3.);
    float gloss0=pow(sat(dot(normal0,H)),gloss>.23?80.:30.);
    vec3 diffuse=vec3(.506,.463,.432)+vec3(.577,.579,.597)*max(l+.04,0.);
    diffuse+=vec3(.101,.073,.046)*(1.-normal0.z);
    vec3 c=pigment*diffuse*ao+vec3(1.,.96,.833)*(gloss*gloss0+.059*fres);
    if(gloss>.3){
        float facets=hash1(floor(partUVW*.48));
        c+=vec3(.041,.05,.054)*(.54+.53*facets);
        c+=vec3(.14,.137,.121)*bell((normal0.z-.50)*10.)*(.61+.39*facets);
    }
    return clamp(c,0.,1.);
}

struct Link {vec3 beginAt;vec3 endAt;float baseSize;float tipSize;float ridge;vec3 shellColor;float id;};
Link rig[8];

// Four walking legs per side. Each coordinated step solves a two-link
// knee against a flexing tarsus, with oblique lateral and upward bends.
void leg(float side,int j){
    float i=float(j),id=1.+i+(side>0.?4.:0.);
    vec2 anchor=j==0?vec2(.411,-.048):(j==1?vec2(.409,.141):(j==2?vec2(.341,.256):vec2(.236,.31)));
    vec3 hip=vec3(anchor*vec2(side,1.),liftZ-.027);
    vec3 tip=toeAt(side,j);
    vec2 claw=j==0?vec2(-.151,-.200):(j==1?vec2(-.019,-.274):(j==2?vec2(.053,-.213):vec2(.127,-.142)));
    // A folded front leg turns its pointed tip in underneath the wrist.
    if(j==0)claw=rot(claw,1.08*(1.-smoothstep(.83,1.2,abs(tip.x))));
    vec3 ankle=tip+vec3(claw*vec2(side,1.),j==3?.143:.199);
    vec2 limits=j==0?vec2(.659,.384):(j==1?vec2(.7,.46):(j==2?vec2(.65,.524):vec2(.486,.39)));
    // Constrain reach without stretching segments. The last joint
    // pivots in its plane, retaining the fixed point on the ground.
    vec3 axis0=hip-tip;
    float d=length(axis0),tarsus=length(ankle-tip);
    vec3 toward=axis0/d,neutral=(ankle-tip)/tarsus;
    float rest=dot(neutral,toward);
    float limit=(limits.x+limits.y)*.979;
    float need=(d*d+tarsus*tarsus-limit*limit)/(2.*d*tarsus);
    float softness=max(0.,1.-abs(need-rest)/.153);
    float angle0=min(.995,max(rest,need)+.03825*softness*softness);
    vec3 tangent=normalize(neutral-rest*toward);
    ankle=tip+tarsus*(angle0*toward+sqrt(max(.0,1.-angle0*angle0))*tangent);
    vec3 delta=ankle-hip;
    float len=max(.1,length(delta));
    float along=(limits.x*limits.x-limits.y*limits.y+len*len)/(2.*len);
    vec3 aim=delta/len;
    float forward=1.7-.64*(1.-smoothstep(.82,1.25,abs(tip.x)));
    vec3 bend=vec3(side*(j==0?forward:.29+.20*i),(j==0?-1.13:(j==1?-.763:(j==2?-.27:-.39))),.928);
    bend=normalize(bend-dot(bend,aim)*aim);
    vec3 k=hip+along*aim+sqrt(max(.0003,limits.x*limits.x-along*along))*bend;
    float f=j==0?.70:(j==3?.67:(j==1?1.:.955));
    vec3 kn=hip+.181*(k-hip);
    vec3 wrist=mix(k,ankle,j==0?.35:.43)+vec3(.018*side,-.015,.015);
    vec3 nail=mix(ankle,tip,.565)+vec3(.024*side,-.001,.021);
    rig[0]=Link(hip,kn,f*.063,f*.055,.009,buck,id+.06);
    rig[1]=Link(kn,k,f*.079,f*.061,.021,mix(buck,shell,.83),id+.5);
    rig[2]=Link(k,wrist,f*.040,f*.053,.012,mix(buck,shell,.64),id+.14);
    rig[3]=Link(wrist,ankle,f*.054,f*.038,.006,shell,id+.83);
    rig[4]=Link(k-(k-kn)*.074+vec3(0.,0.,.021),k+.066*(wrist-k)+vec3(0.,0.,.018),f*.044,f*.039,.005,ochre,9.0);
    rig[5]=Link(ankle,nail,f*.034,f*.022,0.,bone,16.);
    rig[6]=Link(nail,tip,f*.023,.004,0.,mix(ivory,ochre,.29),17.);
}
// The small chela feels the sand. The heavier claw folds in when fleeing.
void chela(float side){
    bool big=side>0.;
    float check=smoothstep(6.69,7.13,time0)-smoothstep(7.57,7.79,time0);
    float look=age-u.cues.z;
    float reach=(big?.24:1.)*(check+.56*(smoothstep(-.23,-.05,look)-smoothstep(.03,.25,look)));
    float shy=u.cues.w*(smoothstep(7.63,7.81,time0)-smoothstep(8.54,9.04,time0));
    float move=sin(phase*TAU+.66)*effort*side;
    float tuck=.43*effort+.51*shy;
    float size=big?.944:.666;
    vec3 root=vec3(side*.323,-.164,liftZ-.019);
    vec3 elbow=vec3(side*((big?.60:.54)-.038*tuck+.081*reach),-.431-.085*reach+.028*tuck+.014*move,liftZ+.061-.028*reach);
    vec3 base=elbow+vec3(-side*.036,-.099,.024);
    vec2 dir=normalize(vec2(-side,-.687-.92*reach+.172*tuck+.05*move));
    vec3 f=normalize(vec3(dir,-.123-.35*reach+.221*shy));
    vec3 n=vec3(-dir.y*side,dir.x*side,.034);
    vec3 a=base+size*(f*.331-n*.012);
    float pick=smoothstep(7.08,7.22,time0)-smoothstep(7.33,7.48,time0);
    float gap=(big?.062:.086)+(.098-.105*pick)*reach+.011*sin(time0*6.63+.35)*reach;
    vec3 b=a+size*(f*.136+n*(.039+gap));
    vec3 c=b+size*(f*.125-n*.028);
    vec3 d=c+size*(f*.076-n*.064);
    vec3 low0=a-size*n*.094;
    vec3 e=low0+size*(f*.169+n*.025);
    vec3 g=e+size*(f*.159+n*.051);
    rig[0]=Link(root,elbow,size*.068,size*.095,.017,mix(buck,shell,.35),2.28);
    rig[1]=Link(elbow,base,size*.074,size*.083,.008,mix(ochre,buck,.52),9.);
    rig[2]=Link(base,a,.102*size,.114*size,.046,mix(shell,bone,.29),11.);
    rig[3]=Link(a+size*(f*.015+n*.031),b,.087*size,.057*size,.005,mix(buck,ochre,.66),12.);
    rig[4]=Link(b-f*size*.03,c+f*size*.021,.061*size,.036*size,.004,bone,14.8);
    rig[5]=Link(c-f*size*.022,d,.043*size,.008*size,.006,mix(ivory,bone,.31),15.9);
    rig[6]=Link(low0,e,.051*size,.037*size,.003,mix(bone,shell,.66),15.1);
    rig[7]=Link(e-f*size*.023,g,.039*size,.008*size,.003,mix(ivory,bone,.24),15.7);
}
void optic(float side){
    float shy=u.cues.w*(smoothstep(7.615,7.78,time0)-smoothstep(8.17,8.73,time0));
    float look=age-u.cues.y;
    float gaze=.032*(smoothstep(-.06,.08,look)-smoothstep(.31,.48,look))
             -.026*(smoothstep(6.5,6.92,time0)-smoothstep(7.68,7.94,time0));
    vec3 root=vec3(side*.156,-.309,liftZ+.071);
    vec3 end=root+vec3(side*(.047-.031*shy)+gaze,-.122+.056*shy,.168-.065*shy);
    rig[0]=Link(root,end,.053,.044,0.,mix(bone,buck,.22),17.);
    vec3 eye=end+vec3(.012*side,-.024,.046);
    float yaw=side*.126+gaze;
    vec2 radii=vec2(.042,.082-.015*shy);
    vec2 o=rot(p-eye.xy,-yaw)/radii;
    float z=1.-dot(o,o);
    if(z>0.){
        z=sqrt(z);
        vec3 n=normalize(vec3(rot(o*vec2(1.,.63),yaw),z));
        vec3 col=mix(vec3(.158,.122,.108),vec3(.083,.048,.035),smoothstep(-.6,.79,o.y));
        if(eye.z+.056*z>depth0)hit(eye.z+.056*z,n,col,vec2(627.,448.)+o*47.,.16,.51,1.);
    }
}

// Faint paired punctures left by a few load-bearing feet, at their
// original sand coordinates. Incoming foam erases wet imprints.
vec4 traces(vec2 w,float wet){
    float cut=0.,lip=0.;
    float first=floor(phase);
    for(int i=0;i<6;i++){
        float k=first-float(i);
        if(k<0.)break;
        for(int j=0;j<4;j++){
            float side=j%2==0?-1.:1.;
            int pair=j<2?1:2;
            float m=k+beatOffset(side,pair);
            float age=phase-m;
            float seed=hash1(vec2(m+19.,float(j)+1.));
            if(seed<.22||age<.27)continue;
            float fade=smoothstep(.27,.52,age)*(1.-smoothstep(2.22,5.36,age))*(.37+seed*.62);
            vec2 data=rot(w-contact(m,side,pair),seed-.47);
            data.y+=seed*.006-data.x*data.x*7.;
            float a=length((data+vec2(.002,.004))*vec2(26.,42.));
            float b=length((data+vec2(.009,-.012))*vec2(22.,35.));
            cut=max(cut,fade*bell(a));
            lip=max(lip,fade*bell(b));
        }
    }
    return (.30*vec4(.331,.216,.12,1.)*cut+.20*vec4(1.,.949,.861,1.)*lip)*(1.-wet);
}
vec4 animal(float water){
    depth0=-1.;shadow0=0.;penumbra=0.;
    body();
    for(int s=0;s<2;s++){
        float side=s==0?-1.:1.;
        for(int j=0;j<6;j++){
            int count=j<4?7:(j==4?8:1);
            if(j<4)leg(side,j);
            else if(j==4)chela(side);
            else optic(side);
            for(int i=0;i<count;i++){
                Link joint=rig[i];
                link3(joint.beginAt,joint.endAt,joint.baseSize,joint.tipSize,joint.ridge,joint.shellColor,joint.id);
            }
        }
    }
    if(depth0>-.5){
        float soak=smoothstep(-.0012,.0045,water)*(1.-smoothstep(.002,.114,depth0));
        vec3 coat=shade()*mix(vec3(1.),vec3(.92,.965,.968),soak);
        float alpha=1.-.87*soak;
        return vec4(coat,1.)*alpha;
    }
    shadow0+=penumbra*(1.-shadow0);
    shadow0*=1.-.86*smoothstep(-.0015,.004,water);
    return vec4(.241,.149,.094,1.)*shadow0;
}
void stance(){
    // Gesture timings are relative to the probe. Water keeps the real clock.
    time0=age-u.cues.x+7.59;
    float progress=u.gait.x+u.gait.y+(age-u.visit.z)*u.gait.z;
    phase=progress*strideRate;
    vec3 pose=route(progress);
    center=pose.xy*toPlane;
    effort=smoothstep(.12,4.91,u.gait.z);
    float cower=u.cues.w*(smoothstep(7.58,7.73,time0)-smoothstep(7.73,7.89,time0));
    float sniff=smoothstep(6.74,7.21,time0)-smoothstep(7.51,7.79,time0);
    azim=pose.z+.024*effort*sin(TAU*(phase-.067))-.046*sniff;
    sun=rot(vec2(.462,-.549),-azim);
    vec2 shift=vec2(.012*sin(TAU*phase),.019*cos(TAU*(phase-.19)))*effort;
    center+=rot(shift+vec2(-.018*sniff,-.023*sniff),azim);
    liftZ=.166+.047*effort-.068*cower-.028*sniff+.014*effort*sin(TAU*(phase*2.-.34));
    pitch=-.071*sniff+.038*effort*sin(TAU*(phase+.031));
}
void main(){
    age=u.visit.z;
    // Match the shore's world Y all the way through the transparent dock.
    vec2 uv=vec2(qt_TexCoord0.x,.59+(.41+u.shoreLift)*qt_TexCoord0.y);
    if(age<0.||age>u.gait.w||uv.y<.59){
        fragColor=vec4(0.);return;
    }
    // Keep the same path and surf timing. Add steps above a 2.56:1 aspect.
    float aspect=max(1.,u.visit.x)/max(1.,u.visit.y);
    float unit=.043*clamp(aspect*9./16.,.97,1.32);
    strideRate=max(1.,.5*ceil(aspect/1.28));
    toPlane=vec2(aspect,1.)/unit;
    vec2 world=uv*toPlane;
    stance();
    vec2 delta=world-center;
    if(abs(delta.x)>7.2||abs(delta.y)>6.4){fragColor=vec4(0.);return;}
    float edge0=uv.x<.411?beach(uv,age+u.passStart).x:-1.;
    float wet=smoothstep(-.003,.002,edge0);
    vec4 sandPrints=traces(world,wet)*(1.-smoothstep(u.gait.w-1.29,u.gait.w-.42,age));
    if(dot(delta,delta)>3.84){fragColor=sandPrints*u.qt_Opacity;return;}
    float px=1./(unit*max(1.,u.visit.y*u.visit.w));
    texLOD=max(0.,log2(439.*px)-1.04);
    vec4 coat=vec4(0.);
    for(int i=0;i<4;i++){
        vec2 ray=i==0?vec2(.125,.375):(i==1?vec2(.375,-.125):(i==2?vec2(-.375,.125):vec2(-.125,-.375)));
        // Four stratified subpixel times across a short shutter expose
        // a moving toe without blurring the planted toes.
        age=u.visit.z+ray.y*.0038/max(1.,.387*u.visit.w);
        stance();
        p=rot(world-center+px*ray,-azim);
        coat+=animal(edge0)*.25;
    }
    fragColor=(coat+(1.-coat.a)*sandPrints)*u.qt_Opacity;
}
