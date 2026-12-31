#version 440
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 bloom;  // near LOD, far LOD, glow, exposure
} u;
layout(binding=1) uniform sampler2D source;

// Reconstruct two soft penumbras from the same small mip chain. No
// full-window captures or independent geometry for either glow radius.
vec3 haze(vec2 p, float lod, float r) {
    vec2 d = vec2(r,r*.4);
    vec2 e = vec2(-d.y,d.x);
    return .25*(textureLod(source,p+d,lod).rgb+textureLod(source,p-d,lod).rgb
               +textureLod(source,p+e,lod).rgb+textureLod(source,p-e,lod).rgb);
}
void main() {
    vec2 p = qt_TexCoord0;
    vec3 filament = textureLod(source,p,0.0).rgb;
    vec3 soft = haze(p,u.bloom.x,.0078)*.91+haze(p,u.bloom.y,.03125)*.76;
    // Only the diffuse tail can reach the edge, even at the maximum settings.
    float clearance = .5-max(abs(p.x-.5),abs(p.y-.5));
    vec3 light = (filament+soft*u.bloom.z*smoothstep(0.0,.05,clearance))*u.bloom.w;
    fragColor = vec4(light,0.0)*u.qt_Opacity;
}
