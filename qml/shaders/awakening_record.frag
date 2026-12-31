#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene; // width, height, seconds, revealed
    vec2 arcState; // eased loading milestones, physical pixel
} u;
const float TAU=6.283185307;
float soft(float d) { return exp2(-d*d); }
float lobe(float a,float k){return pow(max(.0,.5+.5*cos(a)),k);}
float hash(vec2 p) {
    vec3 v=fract(p.xyx*vec3(.1031,.11369,.13787));
    v+=dot(v,v.yzx+19.19);
    return fract((v.x+v.y)*v.z);
}
void main(){
    float t=u.scene.z;
    float opening=u.scene.w;
    float sp=min(u.scene.x,u.scene.y);
    vec2 p=(qt_TexCoord0-.5)*u.scene.xy/sp;
    float pixel=max(1.e-5,u.arcState.y);
    float a=atan(p.y,p.x+.000001);
    float r=length(p);
    float arrival=smoothstep(.0,.86,t);
    float spin=1.68*exp2(-3.*t)-.149*t-.54*opening;
    float radius=.244+.12*(1.-arrival)+1.08*opening*opening;
    float d=r-radius;
    float prog=u.arcState.x;
    float ahead=fract(a/TAU+.25);
    float sweep=TAU*prog-TAU*ahead;
    vec3 mint=vec3(.296,1.,.856);
    vec3 blue=vec3(.126,.493,1.);
    vec3 ice=vec3(.782,.994,.996);
    vec3 violet=vec3(.509,.374,1.);
    vec3 color=vec3(.009,.019,.04);
    vec3 glow=mix(blue,mint,.55+.44*cos(a+1.96));
    float s=a+spin;
    // Oblique light reflected off the cut surface of the record.
    float reflect1=lobe(2.*s+1.86,10.);
    float reflect2=lobe(2.*s+2.45,83.);
    float reflect3=lobe(2.*s-1.7,6.);
    float disk=smoothstep(.0,.014,d);
    float grooves=sin(1423.*d-2.*s);
    float gaps=1.-.79*pow(.5+.5*cos(101.*d),11.);
    float finish=.64+.15*grooves+.072*sin(461.*d)+.093*cos(238.*d);
    vec3 ray=mix(mint,blue,.5+.48*sin(s-.35));
    vec3 sky=mix(blue,violet,.52+.44*cos(s+2.));
    color+=disk*(.51+.49*arrival)*soft(d*2.42)*(.053*ray + ray*(.46*reflect1+.57*reflect2)+.193*sky*reflect3)*finish*gaps;
    color+=.049*glow*soft(d*6.)+.061*glow*soft((r-.11)*5.);
    color+=.028*mint*soft(length((p-vec2(-.02,-.067))*vec2(6.,9.)));
    // Concentric, overlapping wavefronts arriving at the spindle.
    float amp=(.3+.7*arrival)*(.045+.027*cos(3.*a-.873*t)+.017*sin(5.*a+1.21*t));
    float pulse=.69+.31*sin(3.*a-1.74*t+2.*sin(a+t));
    float shim=.30*sin(5.*a-1.56*t)+.34*cos(9.*a+t)+.24*sin(4.*a+1.99*t);
    vec3 light=vec3(0.);
    if(d>-.095 && d<.20){
        for(int i=0;i<13;i++){
            float f=float(i)/12.;
            float q=TAU*f;
            float h=amp*(.54+f+.42*sin(a*3.+q*.68-.81*t)+.42*cos(6.*a+q*.69-.94*t)+.27*shim);
            float mm=abs(d-h);
            float sheen=.13+.87*pow(.5+.5*cos(a*3.+q*.87+1.7*t+shim*1.68),3.);
            float w=(.17+.83*sheen)*(.53+.47*pulse)*(.5+.5*sin(f*3.141593));
            vec3 tint=mix(mint,blue,.5-.47*cos(2.*a-1.62+1.42*f));
            tint=mix(tint,violet,.78*lobe(a-.68+f,8.));
            light+=tint*w*(.52*soft(mm/(.67*pixel))+.054*soft(mm/.0053)+.0084*soft(mm/.017));
        }
    }
    // Travelling glints on two narrow lathe marks.
    float inner=soft((d+.012)/(.55*pixel));
    float ring=soft(d/(.62*pixel));
    float spark=lobe(sweep,117.);
    float front=1.-smoothstep(-.003,.003,-sweep);
    float leading=(1.-smoothstep(.985,1.,prog))*spark;
    vec3 arc=mix(mint,vec3(.149,.635,1.),.5+.5*sin(a-.16));
    light+=inner*.18*arc+arc*(.036+.86*front)*(.87*ring+.134*soft(d/.004)+.079*soft(d/.021));
    light+=vec3(.17,.4,.57)*(.64*ring+.18*inner);
    light+=ice*(leading*(1.3*soft(d/.0018)+.43*soft(d/.012))+.025*front*soft(d/.043));
    light+=mint*(.084+.18*pulse)*soft((d+.001)/.027)*lobe(2.*a-.9*t,4.);
    color+=(.16+.84*smoothstep(.04,.6,t))*light;
    // A single wave travels outward when the scene is released.
    color+=glow*(.12*soft(d/.057)+.032*soft(d/.14))*sin(opening*3.14159);
    float grain=hash(floor(p/pixel));
    color+=vec3((grain-.5)*(.017+.019*disk));
    color*=1.-.78*smoothstep(.48,1.07,r);
    float alpha=1.-smoothstep(.02,.9,opening+.42*(1.08*opening*opening-r));
    // A very wide stage can extend past the travelling rim.
    alpha*=1.-smoothstep(.80,1.,opening);
    fragColor=vec4(color,1.)*(alpha*u.qt_Opacity);
}
