#version 440

layout(location = 0) in vec2 qt_TexCoord0;
layout(location = 0) out vec4 fragColor;
layout(std140, binding = 0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec2 panelSize;
    float padding;
    float cornerRadius;
    float fadeStart;
    vec4 tint;
    vec4 light;
    vec4 shade;
    vec4 glow;
    vec4 optics; // feather DIP, reflection, contact shadow, lower-edge fade
    float castOpacity;
};

float roundedBox(vec2 p, vec2 halfSize, float radius) {
    vec2 q = abs(p) - halfSize + radius;
    return length(max(q, vec2(0.0))) + min(max(q.x, q.y), 0.0) - radius;
}

void main() {
    vec2 halfSize = 0.5 * panelSize;
    vec2 p = (qt_TexCoord0 - 0.5) * (panelSize + 2.0 * padding);
    vec2 uv = p / panelSize + 0.5;
    float r = min(cornerRadius, min(halfSize.x, halfSize.y));
    float d = roundedBox(p, halfSize, r);
    float feather = optics.x;
    float fade = 1.0 - optics.w * smoothstep(fadeStart, 1.0, uv.y);
    // The dock dissolves more slowly down its sides than across the top lip.
    float sides = smoothstep(0.0, 0.26, uv.y);
    float width = feather * mix(1.0 - 0.66 * optics.w, 1.0, sides);
    float body = (1.0 - smoothstep(-1.12 * width, 0.65 * width, d)) * fade;
    float proximity = max(0.0, d - 2.0 * (uv.y - 0.5)) / max(1.0, padding);
    float contact = optics.z * (1.0 - smoothstep(0.0, 1.0, proximity));
    contact *= (1.0 - smoothstep(0.0, 3.0, -d)) * fade * (0.3 + 0.7 * uv.y);

    // A broad incident wash and a much narrower crest share the same normal.
    // Both decay around the corners instead of outlining the entire rectangle.
    float above = clamp(1.0 - uv.y, 0.0, 1.0);
    float direction = (0.49 + 0.51 * (1.0 - uv.x)) * above * above;
    float incident = optics.y * direction;
    float crest = exp2(-1.35 * (d + 0.75) * (d + 0.75));
    float gloss = incident * (0.32 * body + 0.72 * crest);
    gloss *= mix(1.0, 1.0 - smoothstep(0.0, 0.20, uv.y), optics.w);

    // QML color uniforms and the scene graph use premultiplied alpha.
    vec4 plate = tint * body;
    plate += shade * contact * (1.0 - plate.a);
    // Dock only. Offset and slightly contract the casting shape. The mask
    // leaves the glass interior and the top seek rail untouched.
    if (castOpacity > 0.0) {
        float castDistance = roundedBox(p - vec2(0.0, 3.5), halfSize - vec2(2.0, 1.25), r - 1.25);
        float shadow = smoothstep(-2.4, 1.2, d) * (1.0 - smoothstep(-2.5, 10.5, castDistance));
        // Black behind premultiplied glass contributes alpha only. A tinted
        // shadow can brighten a nearly black scene instead of darkening it.
        plate.a += castOpacity * shadow * smoothstep(0.05, 0.56, uv.y) * (1.0 - plate.a);
    }
    // A single local reflection around the primary control on the dock.
    if (glow.a > 0.0) {
        vec2 local = p / vec2(38.0, 33.0);
        vec4 reflection = glow * (exp2(-dot(local, local)) * body);
        plate = reflection + plate * (1.0 - reflection.a);
    }
    fragColor = (light * gloss + plate * (1.0 - gloss)) * qt_Opacity;
}
