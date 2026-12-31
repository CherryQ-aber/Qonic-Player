#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    float radius;
    float limitRadius;
    float gain;
} u;
layout(binding=1) uniform sampler2D levels;

void main() {
    vec2 p = qt_TexCoord0 - 0.5;
    float d = length(p);
    float aa = max(fwidth(d), 0.0001);
    if (d < u.radius-aa || d > u.limitRadius+aa) {
        fragColor = vec4(0.0);
        return;
    }
    const float angle = 6.28318530718 / 200.0;
    float a = atan(p.y,p.x)/angle;
    float bin = floor(a + 0.5);
    float side = abs(sin((a-bin)*angle))*d;
    float halfWidth = u.radius*sin(angle*0.5);
    float mask = 1.0-smoothstep(halfWidth-aa*0.5,halfWidth+aa*0.5,side);
    float total = 0.0;
    for (int layer=0; layer<5; ++layer) {
        float x = (mod(bin - float(layer)*40.0,200.0)+0.5)/200.0;
        float value = texture(levels,vec2(x,0.5)).r;
        float endPoint = min(u.limitRadius,u.radius*(1.0+(600.0/(512.0*0.94/2.0))*value));
        total += step(1.0/600.0,value)*(1.0-smoothstep(endPoint-aa*0.5,endPoint+aa*0.5,d));
    }
    fragColor = vec4(1.0,0.97,1.0,1.0)*mask*total*u.gain*u.qt_Opacity;
}
