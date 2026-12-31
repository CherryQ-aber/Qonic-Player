#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float mode;
    vec4 primary;
    vec4 secondary;
    float innerFraction;
    float rimFraction;
    float impact;
    float flowTime;
    float strength;
    float contactGlow;
} u;
float band(float r,float center,float width) {
    float d=(r-center)/max(width,0.001);
    return exp(-d*d);
}
void main() {
    vec2 p=2.0*qt_TexCoord0-1.0;
    float r=length(p), a=atan(p.y,p.x);
    float aa=max(fwidth(r),0.001);
    float disc=1.0-smoothstep(0.992-aa,0.992+aa,r);
    vec3 c=vec3(0.0);
    float alpha=0.0;
    if (u.mode<0.5) {
        float sheen=pow(abs(cos(a+0.72)),10.0);
        float grooves=mix(0.5+0.5*cos(r*450.0),0.5,smoothstep(0.002,0.012,aa));
        float annulus=smoothstep(u.innerFraction-0.02,u.innerFraction+0.015,r);
        c=vec3(0.045,0.062,0.084)+u.primary.rgb*0.055
            +(0.04+0.20*sheen)*(0.70+0.30*grooves);
        c+=vec3(0.43)*band(r,0.965,0.021)*(0.32+0.68*sheen);
        c+=u.primary.rgb*0.22*band(r,0.91,0.025);
        c*=1.0-0.28*band(r,u.innerFraction+0.025,0.023);
        alpha=disc*annulus*0.57;
    } else if (u.mode<1.5) {
        float z=sqrt(max(0.0,1.0-r*r));
        float edge=pow(1.0-z,2.6);
        float ribbon=sin(p.x*4.4+p.y*3.0+0.9*sin(p.y*5.2-u.flowTime*0.35)+u.flowTime*0.6);
        float light=pow(max(0.0,dot(vec3(p,z),normalize(vec3(-0.45,-0.58,0.85)))),13.0);
        c=mix(u.primary.rgb,u.secondary.rgb,0.5+0.5*ribbon)*(0.16+0.42*z);
        c+=u.secondary.rgb*pow(max(0.0,ribbon),4.0)*0.32;
        c+=mix(u.primary.rgb,vec3(0.92),0.45)*edge*0.68+vec3(light*0.39);
        alpha=disc*0.98;
    } else if (u.mode<2.5) {
        float z=sqrt(max(0.0,1.0-r*r));
        float light=pow(max(0.0,dot(vec3(p,z),normalize(vec3(-0.48,-0.55,0.85)))),16.0);
        c=mix(u.primary.rgb,vec3(1.0),0.58);
        alpha=disc*(0.12*light+0.21*band(r,0.965,0.034));
    } else {
        float core=band(r,u.rimFraction,0.010);
        c=mix(u.primary.rgb,vec3(1.0),0.65*core);
        float cutoff=1.0-smoothstep(0.94,1.0,r);
        alpha=(0.16+0.60*u.impact)*(0.58*core+0.23*band(r,u.rimFraction,0.035)
            +0.12*band(r,u.rimFraction,0.077))*cutoff;
        // The existing beat term is already near its maximum at impact.
        // Add a compression-only, bounded halo outside the support rather
        // than just whitening the narrow ring or increasing global strength.
        // Retain the exact original material at zero compression.
        float contact=clamp(u.contactGlow,0.0,1.0);
        float shoulder=band(r,u.rimFraction+0.022,0.048);
        float bloom=band(r,u.rimFraction+0.033,0.085);
        // Retain the broad halo shape, soften only its added contact contribution.
        float extra=0.40*contact*clamp(0.38*core+0.56*shoulder+0.28*bloom,0.0,1.0)*cutoff;
        alpha+=max(0.0,1.0-alpha)*extra;
    }
    alpha=clamp(alpha*u.strength,0.0,1.0);
    fragColor=vec4(clamp(c,0.0,1.0)*alpha,alpha)*u.qt_Opacity;
}
