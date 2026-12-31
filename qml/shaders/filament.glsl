layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 viewport;  // square side, last grid column, first strand, local units per physical pixel
    vec4 clockData; // elapsed, integrated rotation, dual palette, radius
    vec4 form;      // width, spatial separation, interior brightness, ripple
    vec4 gains;     // beads, glow, response, number of strands
    vec4 bands;     // low, middle, high, average
    vec4 stereo;    // left and right bass, left and right presence
    vec4 firstColor;
    vec4 lastColor;
    vec4 wave0;    // periodic radial field, packed in angular order
    vec4 wave1;
    vec4 wave2;
    vec4 wave3;
    vec4 wave4;
    vec4 wave5;
    vec4 modulation;  // low-mid, mid, shimmer, low
    vec4 dynamicsGain; // bass, local shape, detail, stereo
} u;

const float TAU = 6.28318530718;

// Periodic cubic interpolation. Three adjacent packed vectors cover all
// four samples, including the join between the last and first sectors.
vec4 samples(int k) {
    if (k == -1 || k == 5) return u.wave5;
    if (k == 0 || k == 6) return u.wave0;
    if (k == 1) return u.wave1;
    if (k == 2) return u.wave2;
    if (k == 3) return u.wave3;
    return u.wave4;
}

float displacement(float angle) {
    float cell = fract(angle/TAU)*24.0;
    int groupIndex = int(floor(.25*cell));
    int i = int(floor(cell))-4*groupIndex;
    vec4 m = samples(groupIndex);
    vec4 n = samples(groupIndex+1);
    vec4 p = i == 0 ? vec4(samples(groupIndex-1).w,m.xyz)
           : i == 1 ? m : i == 2 ? vec4(m.yzw,n.x) : vec4(m.zw,n.xy);
    float f = fract(cell);
    float slope = p.z-p.x;
    float bend = 2.0*p.x-5.0*p.y+4.0*p.z-p.w;
    float turn = 3.0*(p.y-p.z)+p.w-p.x;
    return p.y+.5*f*(slope+f*(bend+f*turn));
}
