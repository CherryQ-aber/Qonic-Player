#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_shore.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
} u;
layout(binding=1) uniform sampler2D painting;

vec2 pool(vec2 p,float t) {
    vec2 g=floor(p), f=fract(p);
    float one=5., two=6.;
    for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++) {
        vec2 b=vec2(i,j);
        vec2 r=vec2(hash1(g+b),hash1(g+b+8.21));
        vec2 pt=b+.5+.432*sin(6.28318*r+t*vec2(.71,1.03))-f;
        float m=dot(pt,pt);
        two=min(two,max(one,m));
        one=min(one,m);
    }
    one=sqrt(one);
    return vec2(sqrt(two)-one,one);
}
// Out-of-frame coconut frond that bends in a mild shore breeze.
float shade(vec2 p,float t) {
    if(p.x>.58 || p.y>.44) return 0.;
    float leaf=0.;
    for(int i=0;i<14;i++) {
        float k=float(i);
        float s=k/13.;
        float u0=.4*sin(.7*t+3.*s)+.2*sin(1.43*t+1.6*s);
        vec2 base=vec2(-.114+s*.286,-.094+.18*(1.-s));
        vec2 tip=vec2(-.02+.466*s,.304-.23*s-.046*s*s);
        tip+=vec2(.015*sin(k*2.7),.028*cos(2.26*k));
        tip+=u0*vec2(.043,.039);
        vec2 a=tip-base;
        vec2 q=p-base;
        float j=clamp(dot(q,a)/dot(a,a),.0,1.);
        float curve=sin(j*3.14159)*(.019+.012*cos(2.35*k)+.014*u0);
        float b=dot(q,normalize(vec2(-a.y,a.x)))+curve;
        float w=(.011+.0035*sin(1.3*k))*(1.0-j*j);
        float f=(1.-smoothstep(w-.006,w+.009,abs(b)))*(1.-smoothstep(.7,1.,j));
        leaf+=f*smoothstep(-.04,.22,j);
    }
    return min(1.,leaf)*.85;
}
void main() {
    float lift=u.scene.w;
    vec2 uv=qt_TexCoord0+vec2(0.,lift);
    float aspect=u.scene.x/max(1.,u.scene.y);
    float t=u.scene.z;
    vec2 w=uv*vec2(aspect,1.);
    // Keep the shell and starfish at their native proportions. Only the
    // empty margin behind the transport has to fill the rest of the screen.
    vec2 sandUV=uv-vec2(0.,lift*smoothstep(.934,1.+lift,uv.y));
    // Fit the detail at the right edge by height. Wider windows can reuse
    // the object-free left half of the sand, never a second set of shells.
    sandUV.x=1.-(1.-uv.x)*aspect*(9./16.);
    if(sandUV.x<0.)sandUV.x=abs(fract(sandUV.x+.5)-.5);
    vec3 base=texture(painting,sandUV).rgb;
    vec4 beach0=beach(uv,t);
    float d=beach0.x;
    float height=beach0.y;
    float reach=beach0.z;
    float push=beach0.w;
    vec2 normal=vec2(.783,.622);
    vec2 across=vec2(-.622,.783);
    float bank=dot(w,across);
    float shoreWater=1.-smoothstep(.018,.072,height+.005*sin(34.*bank)+.024*(1.-smoothstep(.18,.48,uv.y)));
    float memory=clamp(shoreWater*(.91-.52*push),0.,1.);
    float wet=max(memory,1.-smoothstep(.002,.027,-d));
    vec3 sand=base*mix(vec3(1.),vec3(.794,.79,.768),wet)
         +vec3(.022,.024,.026)*wet;
    sand+=vec3(.078,.085,.092)*memory*wash((height-reach-.014)/.046);
    float penumbra=shade(vec2((1.-uv.x)*aspect,qt_TexCoord0.y),t);
    float sunfleck=smoothstep(.65,.95,swell(324.*w+.08*t))*.17*wash((height-reach-.025)/.019)*memory;
    sand+=vec3(1.,.98,.89)*sunfleck;
    vec3 color=sand-vec3(.315,.264,.20)*penumbra;
    if(d>-.012) {
        float depth=max(.0,.97*d-.22*reach+.002);
        vec2 p=w-normal*reach*.36;
        float swell1=swell(7.5*p+vec2(-.11*t,.135*t));
        float swell2=swell(14.7*p+vec2(.058*t,-.22*t));
        float glimmer=swell(32.2*p+vec2(.13*t,.31*t));
        float light=.53*swell1+.32*swell2+.15*glimmer;
        vec3 atten=exp(-max(0.,depth*(.86+.32*light))*vec3(5.65,3.6,3.6));
        vec3 sea=mix(vec3(.0,.705,.700),vec3(.003,.352,.467),smoothstep(.205,.88,depth));
        vec3 under=base*vec3(.824,.842,.824);
        float dust=(swell(316.*w)-.5)*.061+(swell(653.*w)-.5)*.08;
        under+=vec3(dust-.013)*(.86+.3*swell1);
        vec3 water=mix(sea,under,atten)+vec3(.09,.17,.19)*(light-.52);
        // Shallow pool caustics, with crossing wave trains at different scales.
        vec2 bends=vec2(swell1,swell2)-.5;
        vec2 q=p+.050*bends+.0057*vec2(sin(61.*p.y+t),sin(55.*p.x-.84*t))+.005*vec2(swell(p*63.+.15*t),swell(48.*p.yx-.08*t));
        vec2 v=pool(q*11.0+.09*t,t*.83);
        vec2 v2=pool((q+.013*bends.yx)*19.7-vec2(.13*t,.043*t),t*.56);
        float caustic=(wash(v.x*20.)+.28*wash(v.x*6.2))*(.052+.125*glimmer);
        caustic+=(wash(v2.x*24.)+.41*wash(v2.x*4.5))*(.036+.09*swell2);
        float glint=smoothstep(.58,.92,light+.10*glimmer)*wash(v.x*48.)*.62;
        float refractStrength=(.4+.7*smoothstep(.00,.13,d))*(1.-.73*smoothstep(.22,.80,depth));
        water+=refractStrength*vec3(1.,.97,.76)*(caustic+glint*.82);
        float lightgrain=swell(81.*p-.07*t)*.03+swell(w*191.+.18*t)*.033+dust*.7;
        water+=vec3(lightgrain-.039);
        water+=vec3(.22,.237,.17)*smoothstep(.73,.99,swell(304.*q-.21*t))*smoothstep(.54,.86,glimmer);
        water+=vec3(.038,.059,.076)*wash((d-.066)/.049)*(.32+.45*swell1);
        water+=vec3(.98,.96,.79)*.22*pow(smoothstep(.59,.98,swell(405.*p-.31*t)),4.)*smoothstep(.44,.83,light)*wash((d-.12)/.18);
        float film=smoothstep(-.0018,.003,d);
        color=mix(color,water,film);
        color*=1.-.083*wash((d+.0014)/.0037);
        if(d<.135) {
            vec2 fp=vec2(bank-.007*t,d-.002*sin(32.*bank-.8*t));
            float pebbles=swell(fp*156.+vec2(.051*t,-.32*t));
            float eddy=swell(fp*40.+vec2(-.13*t,-.25*t));
            float bubbles=swell(fp*345.+vec2(-.35*t,.56*t));
            float lace=.006+.021*push+.014*eddy+.011*swell1;
            float front=wash(max(.0,d-.003)/lace);
            float pattern=front*(.29+.36*push+.56*eddy)+.62*(pebbles-.5)+.36*(bubbles-.5);
            vec2 fizz=pool(fp*131.+vec2(0.,-.13*t),.58*t);
            float cap=wash((d-.003)/.0048);
            float strings=wash(fizz.x*9.)*smoothstep(.23,.72,pebbles+.25*eddy);
            float foam=clamp(.103*front+.67*smoothstep(.28,1.05,pattern)+.41*cap+
                              (.62*strings+.24*bubbles)*wash(d/(lace*1.22))-.42*wash(fizz.y*5.),0.,1.);
            foam*=smoothstep(-.0015,.001,d+(bubbles-.5)*.005);
            color=mix(color,vec3(1.,.997,.974),foam);
            color+=vec3(.026,.028,.022)*wash((d-.002)/.0013);
        }
    }
    fragColor=vec4(clamp(color,0.,1.),1.)*u.qt_Opacity;
}
