#version 440

// The artwork service already supplies area averages. Reconstruct one smooth
// field from those swatches, with no texture, clock or offscreen render pass.
layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 northWest;
    vec4 northEast;
    vec4 southWest;
    vec4 southEast;
    vec4 accent;
    float softness;
};

void main() {
    vec2 p = qt_TexCoord0;
    // Stagger the two colour transitions to avoid a cross at the centre.
    float u = smoothstep(0.05, 0.93, p.x + 0.25 * (p.y - 0.5));
    float v = smoothstep(0.03, 0.96, p.y + 0.24 * (0.5 - p.x));
    vec3 top = mix(northWest.rgb, northEast.rgb, u);
    vec3 bottom = mix(southWest.rgb, southEast.rgb, u * u);
    vec3 field = mix(top, bottom, v);
    vec2 q = (p - vec2(0.63, 0.36)) * vec2(1.0, 1.55);
    float pool = exp2(-dot(q, q) * softness);
    field = mix(field, accent.rgb, 0.56 * pool);
    field *= 1.02 - 0.18 * p.y + 0.07 * (1.0 - u);
    vec2 hollow = (p - vec2(0.92, 0.65)) * vec2(1.45, 1.0);
    field *= 1.0 - 0.37 * exp2(-dot(hollow, hollow) * 3.0);
    // Bound the luminance behind small metadata even on a white sleeve.
    float energy = sqrt(dot(field * field, vec3(0.213, 0.715, 0.072)));
    float excess = max(0.0, energy - 0.17);
    field *= 1.0 - excess * excess / ((0.065 + excess) * max(energy, 0.001));

    // Subtle fixed dithering suppresses visible steps on 8-bit displays.
    float grain = fract(52.982 * fract(dot(gl_FragCoord.xy, vec2(0.06711, 0.00584))));
    field += (grain - 0.5) * (1.65 / 255.0);
    fragColor = vec4(field, 1.0) * qt_Opacity;
}
