#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 arc;
    vec4 ink;
    float luminous;
} u;
layout(binding=1) uniform sampler2D channels;

// One row of 48 opaque RG cells. Bass meets at 45 degrees, high frequencies
// reach the two ends. Interpolation never crosses the stereo split.
float meter(float index) {
    float halfCount = .5*u.arc.w;
    float offset = abs(index+.5-halfCount)-.5;
    float band = offset*47.0 / max(1.0,halfCount-1.0);
    float lo = floor(band);
    vec2 first = texture(channels,vec2((lo+.5)/48.0,.5)).rg;
    vec2 next = texture(channels,vec2((min(47.0,lo+1.0)+.5)/48.0,.5)).rg;
    vec2 samplePair = mix(first,next,band-lo);
    return index < halfCount ? samplePair.r : samplePair.g;
}

void main() {
    vec2 p = qt_TexCoord0*u.arc.x;
    float r = length(p);
    float d = r-u.arc.y;
    float aa = max(.35,.55*fwidth(r));
    if (d < -4.0 || d > u.arc.z+5.0) {
        fragColor = vec4(0.0);
        return;
    }
    float pos = clamp(atan(p.y,p.x)*(.63661977237*u.arc.w),0.0,u.arc.w-.0001);
    float value = meter(floor(pos));
    float lengthDip = u.arc.z*(.028+.972*value*value*(1.42-.42*value));
    float pitch = u.arc.y*1.570796327/u.arc.w;
    float side = (abs(fract(pos)-.5)-.188)*pitch;
    float tip = max(-d,d-lengthDip);
    float bar = 1.0-smoothstep(-aa,aa,max(side,tip));
    float alpha = (.42+.54*value)*bar;
    if (u.luminous > .5) {
        vec2 v = max(vec2(side,tip),vec2(0.0));
        alpha += .23*value*exp(-.24*dot(v,v));
    }
    alpha = min(1.0,alpha)*smoothstep(.002,.085,value);
    fragColor = vec4(u.ink.rgb*alpha,alpha)*u.qt_Opacity;
}
