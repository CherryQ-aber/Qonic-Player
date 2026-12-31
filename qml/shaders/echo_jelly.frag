#version 440
layout(location=0) in vec2 tissueUV;
layout(location=1) in vec3 optics;
layout(location=2) in vec2 light;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 drift;
    float seed;
} u;
layout(binding=1) uniform sampler2D tissue;

void main() {
    vec4 tex = texture(tissue,tissueUV);
    vec3 ink = tex.rgb/max(tex.a,.005);
    // Thin transparent bell, dense pearly rim and warm radial canals.
    float lit = smoothstep(.63,.96,ink.r);
    float arms = smoothstep(.27,.45,tissueUV.y);
    float column = smoothstep(u.scene.w-.03,u.scene.w+.08,optics.x)
                 * (1.-smoothstep(.83,.98,optics.x));
    float fade = mix(.58,1.,smoothstep(.026,.23,optics.z));
    float glow = min(.90,light.x);
    float density = .154+optics.y+.44*lit+.062*arms+.37*glow;
    float alpha = min(1.,density*fade)*tex.a*(1.-.71*column);
    ink *= mix(vec3(.74,.95,1.12),vec3(1.10,1.02,1.08),lit)*(.84+.16*light.y);
    ink += vec3(.44,.496,.484)*glow;
    ink += vec3(.164,.274,.296)*light.y*(.38+.62*arms);
    ink += vec3(.02,.044,.066)*sin(.43*u.scene.z+u.seed*3.4);
    ink = min(ink,.78)+.22*(1.-exp2(-6.56*max(ink-.78,vec3(0.))));
    fragColor = vec4(max(ink,vec3(0.))*alpha,alpha)*u.qt_Opacity;
}
