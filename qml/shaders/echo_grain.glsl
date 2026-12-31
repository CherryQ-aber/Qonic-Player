// Continuous spatial grain for light and vinyl only. No beat or wave inputs.
float grain(vec2 p) {
    vec3 v = fract(p.xyx*vec3(.1031,.11369,.13787));
    v += dot(v, v.yzx + 19.19);
    return fract((v.x+v.y)*v.z);
}

float field(vec2 p) {
    vec2 cell = floor(p);
    vec2 t = fract(p);
    t = t*t*(3.0-2.0*t);
    return mix(mix(grain(cell), grain(cell+vec2(1,0)), t.x),
               mix(grain(cell+vec2(0,1)), grain(cell+1.0), t.x), t.y);
}
