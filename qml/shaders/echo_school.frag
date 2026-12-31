#version 440
layout(location=0) in vec3 fish;
layout(location=1) in vec4 optics;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 shoal;
} u;

void main() {
    float x = fish.x;
    float y = fish.y;
    float aa = clamp(.57*fwidth(y),.007,.063);
    if (fish.z < .999) { fragColor = vec4(0.); return; }
    // Streamlined back, tapering caudal peduncle and a forked tail.
    float t = clamp(x/.789,0.,1.);
    float radius = .108*sqrt(4.*t*(1.-t))*(1.30-.82*t);
    float v = y+.013*sin(3.14159*t);
    float body = max(abs(v)-max(radius,.019),max(-x,x-.79));
    float fork = clamp((x-.73)/.263,0.,1.);
    float fin = max(abs(y)-(.019+.123*fork),.255*(fork-.58)-abs(y));
    fin = max(fin,max(.73-x,x-.993));
    float dorsal = max(abs(x-.437+.36*y)-.062,abs(y+.105)-.035);
    float alpha = 1.-smoothstep(-aa,aa,min(body,min(fin,dorsal)));
    float side = v/max(.024,radius);
    float stripe = 1.-smoothstep(.0,.51,abs(side+.17));
    float pearl = (.065+optics.y)*(.23+1.07*optics.z);
    vec3 ink = mix(vec3(.012,.091,.145),vec3(.083,.295,.359),smoothstep(-.48,.93,side));
    ink += vec3(.70,.91,.97)*(stripe+.17)*pearl*(1.-smoothstep(.53,.82,x));
    ink += vec3(.22,.47,.55)*optics.y*smoothstep(.37,.84,-side);
    float eye = length(vec2(x-.143,v+.021));
    ink *= .36+.64*smoothstep(.012,.022+aa,eye);
    alpha *= (.55+.30*optics.x)*(1.-.23*optics.w);
    fragColor = vec4(min(ink,vec3(1.))*alpha,alpha)*u.qt_Opacity;
}
