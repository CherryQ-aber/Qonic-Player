#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 primary;
    vec4 secondary;
    float mode;
    float rootFraction;
    float reachFraction;
    float impact;
    float angle;
    float flowTime;
    float strength;
    float transitionMs;
    float stepEnabled;
    float deform;
} u;
layout(binding=1) uniform sampler2D spectrumData;
const float TAU=6.28318530718;
vec2 sampleBin(float i) {
    float x=(mod(i,96.0)+0.5)/96.0;
    vec2 before=texture(spectrumData,vec2(x,0.25)).rg;
    vec2 after=texture(spectrumData,vec2(x,0.75)).rg;
    vec2 durations=mix(vec2(32.0),vec2(12.0),step(before,after));
    return mix(before,after,clamp(vec2(u.transitionMs)/durations,0.0,1.0));
}
vec2 smoothBand(float index) {
    float i=floor(index), f=fract(index);
    return mix(sampleBin(mod(i,96.0)),sampleBin(mod(i+1.0,96.0)),f*f*(3.0-2.0*f));
}
// Periodic cubic B-spline for the artistic Flow surface only. Positive
// weights sum to one; there is no overshoot or change to measured bar bins.
vec2 flowBand(float index) {
    float i=floor(index), t=fract(index), s=1.0-t;
    vec4 w=vec4(s*s*s, 4.0-6.0*t*t+3.0*t*t*t,
                1.0+3.0*t+3.0*t*t-3.0*t*t*t, t*t*t)/6.0;
    return w.x*sampleBin(i-1.0)+w.y*sampleBin(i)
        +w.z*sampleBin(i+1.0)+w.w*sampleBin(i+2.0);
}
float glow(float d,float w) {
    float q=d/max(w,0.001);
    return exp(-q*q);
}
void over(inout vec4 dst,vec3 c,float a) {
    a=clamp(a,0.0,1.0);
    dst=vec4(clamp(c,0.0,1.0)*a,a)+dst*(1.0-a);
}
// B uses the exact approved cubic artistic layer, in the spare blue channel.
float artBin(float i) {
    return texture(spectrumData,vec2((mod(i,96.0)+0.5)/96.0,0.75)).b;
}
float energy(float i) {
    float k=floor(i), t=fract(i), s=1.0-t;
    return (s*s*s*artBin(k-1.0)+(4.0-6.0*t*t+3.0*t*t*t)*artBin(k)
         +(1.0+3.0*t+3.0*t*t-3.0*t*t*t)*artBin(k+1.0)+t*t*t*artBin(k+2.0))/6.0;
}
void main() {
    vec2 p=2.0*qt_TexCoord0-1.0;
    float r=length(p), aa=max(fwidth(r),0.001);
    float a=mod(atan(p.x,-p.y)+TAU,TAU);
    float index=a/TAU*96.0;
    float reach=max(u.reachFraction,0.001);
    float x=(r-u.rootFraction)/reach;
    vec4 result=vec4(0.0);
    float mask=smoothstep(-aa,0.0,r-u.rootFraction)*(1.0-smoothstep(0.96,1.0,r));
    vec2 bin=sampleBin(floor(index));
    float fast=bin.r, slow=bin.g;
    vec3 color=mix(u.primary.rgb,u.secondary.rgb,u.mode<0.5?0.13:0.42+0.35*sin(a+u.flowTime*0.18));
    if (u.mode<0.5) {
        // Pulse: mechanical foundation, translucent measured columns,
        // fine fast detail, and an independent travelling light accent.
        float gap=abs(fract(index)-0.5);
        float angularAA=clamp(aa*96.0/(TAU*max(r,0.01)),0.02,0.18);
        float ax=max(aa/reach,0.008);
        float level=0.88*fast+0.12*slow;
        float height=0.035+0.79*pow(level,1.30);
        float lowHeight=0.035+0.70*pow(slow,1.20);
        float body=1.0-smoothstep(0.23-angularAA*0.5,0.23+angularAA*0.5,gap);
        float baseTick=1.0-smoothstep(0.24,0.38,abs(fract(index*2.0)-0.5));
        float baseFill=1.0-smoothstep(0.040,0.075,x);
        float back=1.0-smoothstep(lowHeight-ax,lowHeight+ax,x);
        float filled=1.0-smoothstep(height-ax,height+ax,x);
        float along=clamp(x/max(height,0.01),0.0,1.0);
        float travel=pow(max(0.0,cos(a-u.angle)),18.0)*u.stepEnabled;
        float trailing=pow(max(0.0,cos(a-u.angle+0.65)),8.0)*u.stepEnabled;
        float localLight=travel*(0.32+0.68*u.impact);
        vec3 luminous=mix(u.primary.rgb,vec3(1.0),0.38+0.18*localLight);
        vec3 column=mix(u.primary.rgb*0.50,luminous,smoothstep(0.08,0.90,along));
        over(result,u.primary.rgb,mask*back*(1.0-smoothstep(0.31,0.48,gap))*(0.10+0.13*slow));
        over(result,u.primary.rgb,mask*baseFill*baseTick*(0.19+0.30*localLight));
        over(result,column,mask*body*filled*(0.24+0.60*fast+0.10*localLight));
        float tipLight=glow(x-height,max(ax,0.021));
        over(result,luminous,mask*body*tipLight*fast*(0.13+0.24*localLight));
        float detail=max(0.0,fast-slow);
        float tip=height+0.14*detail;
        float needle=(1.0-smoothstep(0.035,0.105,gap))*smoothstep(height-0.015,height,x)
            *(1.0-smoothstep(tip,tip+ax,x));
        over(result,luminous,mask*needle*detail*0.86);
        // The decorative step brightens the foundation, without rotating
        // measured bins or adding artificial frequency peaks.
        over(result,luminous,mask*glow(x-0.045,0.065)*(0.36*localLight+0.10*trailing));
        over(result,u.primary.rgb,mask*glow(x-0.11,0.12)*travel*u.impact*0.12);
    }
    if (u.mode>0.5 && u.mode<1.5) {
        // Flow: one coherent translucent medium with a soft inner attachment,
        // a broad moving wave surface and finer internal strands. Only the
        // artistic carrier and highlights move around the circumference.
        vec2 level=flowBand(index-0.5);
        float t=u.flowTime;
        float measured=0.62*level.r+0.38*level.g;
        float carrier=0.52*sin(5.0*a-0.90*t+0.65*sin(2.0*a+0.38*t))
                     +0.32*sin(3.0*a+0.53*t)+0.16*sin(9.0*a-1.12*t);
        float wave=carrier*(0.035+0.115*measured);
        float pulse=u.impact*(0.025+0.035*measured)*(0.65+0.35*cos(a-0.6*t));
        float inner=0.055+0.11*level.g+0.30*wave;
        float artist=u.deform>0.5 ? energy(index-0.5) : 0.0;
        float outer=clamp(0.20*artist+0.22+0.53*measured+wave+pulse,inner+0.12,0.91);
        float w=max(outer-inner,0.12), y=(x-inner)/w;
        float yy=clamp(y,0.0,1.0);
        float ax=max(aa/reach,0.008);
        float fill=smoothstep(-ax,0.08,y)*(1.0-smoothstep(0.89,1.0+ax,y));
        float colorPhase=0.5+0.5*sin(2.0*a-0.31*t+1.4*yy);
        vec3 ribbon=mix(u.primary.rgb,u.secondary.rgb,0.18+0.58*colorPhase);
        // Two flowing highlights have different speeds and directions.
        float front=pow(max(0.0,cos(a-0.34*t)),8.0);
        float back=pow(max(0.0,cos(a+0.23*t+2.4)),12.0);
        float light=clamp(1.20*artist+0.60*front+0.48*back,0.0,1.0);
        vec3 luminous=mix(ribbon,vec3(1.0),0.34+0.28*light);
        // Soft sheath and curved interior strands, without opaque outlines.
        float strandPhase=yy*5.0+0.23*sin(3.0*a-0.68*t+2.0*yy)
                              +0.09*sin(7.0*a+0.39*t-3.0*yy);
        float strands=pow(0.5+0.5*cos(TAU*strandPhase),7.0);
        float strandMask=smoothstep(0.08,0.26,yy)*(1.0-smoothstep(0.78,0.99,yy));
        float bridge=1.0-smoothstep(0.0,max(inner,0.035),x);
        float halo=glow(x-outer-0.025,0.11);
        float edge=glow(x-outer,max(0.024,ax));
        over(result,ribbon,mask*bridge*(0.14+0.12*level.g));
        over(result,ribbon,mask*halo*(0.17+0.14*light));
        over(result,ribbon,mask*fill*(0.20+0.16*measured+0.10*light));
        over(result,luminous,mask*fill*strands*strandMask*(0.13+0.15*light));
        over(result,luminous,mask*edge*(0.42+0.24*light));
        over(result,luminous,mask*glow(x-0.035,0.055)*(0.14+0.24*light+0.30*u.impact));
    }
    fragColor=result*clamp(u.strength,0.0,1.0)*u.qt_Opacity;
}
