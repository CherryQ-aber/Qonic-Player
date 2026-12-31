// Shared incident light in screen-height coordinates. A tilted patch of
// seawater breaks the broad shafts into a slowly travelling network of folds.
float caustic(vec2 p, float s) {
    vec2 q = vec2(p.x + .42*p.y, 1.38*p.y - .17*p.x)*19.;
    q += 1.11*sin(q.yx*vec2(.74,.83)+vec2(.48,-.34)*s)
       + .58*sin(q*1.53 + q.yx*.81 + .31*s);
    q += .23*sin(q.yx*2.67-q*1.64+.63*s);
    vec3 interference = vec3(sin(q.x-.57*s), sin(q.y+.76*s), cos(q.x-q.y+.39*s));
    float f = abs(dot(interference, vec3(.48,.53,.37)));
    float sparkle = .5+.5*cos(q.y+q.x+.53*s);
    return (.42+.58*sparkle)*(.66/(1.+170.*f*f)+.34/(1.+16.*f*f));
}

// A fan of refracted sunlight from just above the surface. Evaluate the
// same column of light at the water, the animal and the vinyl. The broad
// scattered component travels deeper than the narrow silver streaks.
vec3 sunlight(vec2 p, float aspect, float s) {
    float dx = p.x - .716*aspect;
    float spread = 1.+1.64*p.y;
    float arc = (dx + .70*p.y)/spread;
    float drift = .021*sin(.39*s+4.5*arc)+.012*cos(.53*s-8.*arc);
    float a = arc+drift;
    float pool = exp2(-13.*a*a);
    float coarse = field(vec2(13.*a+1.3,s*.29+.76));
    float lace = field(vec2(54.*a+.31*coarse,s*.19+.8));
    vec4 r = (a-vec4(-.232,-.088,.026,.195)
               + .014*sin(vec4(.26,-.21,.34,-.31)*s+vec4(.3,4.2,2.,.6)))
             /vec4(.026,.036,.020,.033);
    vec4 shaft = exp2(-r*r);
    // A weaker refracted lobe fans out to the right. It intersects the
    // near bells as they pass the main patch of sunlight.
    float right = (dx-.161-.55*p.y+.032*sin(.39*s))/(.068+.125*p.y);
    float lobe = exp2(-right*right)*(.69+.31*lace);
    float bands = dot(shaft,vec4(.49,.98,.81,.64));
    float rays = bands*(.39+.54*coarse+.40*lace)
               + .30*pool*smoothstep(.44,.96,lace);
    float haze = (.20+.80*pool)*(.46+.48*coarse+.28*lace);
    float path = exp2(-1.91*p.y);
    return vec3(haze*path, (rays+.48*lobe)*path, pool);
}
