// Shared projection from the garden window onto desk, lifted paper and wings.
// The static painting contains the broad bands. Only their soft edges drift.
float studySpot(float x, float width) {
    float v=x/width;
    return exp2(-v*v);
}
float gardenLight(vec2 p, float t) {
    float breeze=.54*sin(.69*t)+.31*sin(1.28*t)+.15*sin(2.35*t);
    float beam=p.x+.68*p.y-.018*breeze;
    float stem=sin(9.*p.y+2.*p.x+1.24*breeze);
    float leaves=sin(37.*beam+1.05*stem+.54*sin(.78*t+11.*p.x))
                +.67*sin(53.*p.x-26.*p.y+.84*cos(.94*t+stem));
    float slats=studySpot(beam-.807,.071)+.87*studySpot(beam-1.04,.081)
               +.56*studySpot(beam-1.27,.063);
    float patches=smoothstep(-1.1,1.40,leaves);
    return .43*slats+.56*patches+.072*breeze;
}
vec3 morning(vec3 ink, vec2 uv, float t, float height, float reading) {
    vec2 projection=uv+height*vec2(-.36,.47);
    float sun=gardenLight(projection,t);
    float clear=reading*smoothstep(.48,.64,uv.x)*(1.-smoothstep(.86,.98,uv.x));
    vec3 lit=ink*(.93+.124*sun)+vec3(.075,.053,.024)*sun;
    return mix(lit,mix(ink,vec3(1.,.887,.687),.21),.58*clear);
}
