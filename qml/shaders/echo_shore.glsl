// Signed waterline (positive in water), distance to shore, run-up and wave phase.
float hash1(vec2 p) {
    vec3 v=fract(p.xyx*vec3(.1031,.11369,.13787));
    v+=dot(v,v.yzx+19.19);
    return fract((v.x+v.y)*v.z);
}
float swell(vec2 p) {
    vec2 a=floor(p), f=fract(p);
    f=f*f*(3.-2.*f);
    return mix(mix(hash1(a),hash1(a+vec2(1,0)),f.x),mix(hash1(a+vec2(0,1)),hash1(a+1.),f.x),f.y);
}
float wash(float x) {return exp2(-x*x);}
float contour(float y) {
    return .557-.34*y-.02*wash((y-.18)/.126)+.033*smoothstep(.265,.54,y)-.014*smoothstep(.70,.96,y)+.009*sin(12.3*y+.15)-.007*sin(18.2*y+2.1)+.003*sin(40.*y+1.4);
}
// The water moves along the local shore normal. Each reach has a slightly different phase.
vec4 beach(vec2 uv,float t) {
    float s=.75*uv.y-.76*uv.x;
    float rhythm=.731*t+.46*sin(5.4*s+.63*t)+.24*sin(11.*s+.37*t);
    float tide=sin(rhythm);
    float high=(.061+.009*sin(7.3*s+.32*t))*mix(.45,1.,smoothstep(.21,.54,uv.y));
    float reach=high*(tide+.092*sin(2.*rhythm+.8));
    float dist=(uv.x-contour(uv.y))*1.386;
    float toes=.029*(swell(vec2(23.*s,.40*t))-.5)+.012*(swell(vec2(53.*s,-.66*t))-.5)
          +.006*(swell(vec2(121.*s,.93*t))-.5)+.003*(swell(vec2(290.*s,-1.4*t))-.5);
    return vec4(reach+toes-dist,dist,reach,.5+.5*cos(rhythm));
}
