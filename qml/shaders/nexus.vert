#version 440
#extension GL_GOOGLE_include_directive : require
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec4 emission;
layout(location=1) out vec4 local;
#include "filament.glsl"
layout(binding=1) uniform sampler2D lanes;

// 192 intervals, two collapsed ends, then three four-column bead strips.
const float STRIDE = 207.0;

vec3 seedRow(float lane, float row) {
    vec2 p = vec2((lane+.5)/260.0, (row+.5)/6.0);
    vec3 hi = textureLod(lanes, p, 0.0).rgb;
    vec3 lo = textureLod(lanes, p+vec2(0.0,1.0/6.0), 0.0).rgb;
    return (hi*256.0+lo)*(255.0/65536.0);
}

void main() {
    float column = floor(qt_MultiTexCoord0.x*u.viewport.y+.5);
    float index = floor(column/STRIDE);
    float lane = u.viewport.z+index;
    float slot = column-index*STRIDE;
    vec3 a = seedRow(lane,0.0);
    vec3 b = seedRow(lane,2.0);
    vec3 c = seedRow(lane,4.0);
    float phase = TAU*a.y;
    float offset = 2.0*a.z-1.0;
    float rate = (.42+1.32*b.x)*(b.y<.5 ? -1.0 : 1.0);
    float rank = fract(lane*.61803398875+.17);
    float t = u.clockData.x, turn = u.clockData.y;
    float orbit = phase*.79+turn*rate;
    // A pulse never changes membership or re-phases a spatial excursion.
    float intensity = u.gains.z;
    float tilt = rank < u.form.y
        ? orbit-.31*(.7+.55*b.z)*.83*sin(2.0*orbit)
        : .095*sin(phase+t*.42)*u.form.x;
    float axis = TAU*a.x+.13*sin(t*.29+phase)+turn*(c.x-.5)*.5;
    vec2 basis = vec2(cos(axis),sin(axis));
    vec2 crossAxis = vec2(-basis.y,basis.x);
    float ct = cos(tilt), st = sin(tilt), spread = abs(st);
    bool bead = slot >= 195.0;
    float j = floor((slot-195.0)/4.0);
    float part = bead ? slot-195.0-4.0*j : slot;
    float side = (part < .5 || part > (bead ? 2.5 : 193.5))
        ? -1.0 : 2.0*qt_MultiTexCoord0.y-1.0;
    float arc = bead
        ? TAU*(c.y+j*.371)+turn*(1.8+rate)+.24*sin(t+phase+j)
        : TAU*fract(clamp((part-1.0)/192.0,0.0,1.0));

    // Both primitives sample this exact same path. Only the tilt of a lane
    // changes its depth; there is no second shell and no mask across the hole.
    float x = cos(arc), y = sin(arc), z = y*st;
    vec2 direction = basis*x+crossAxis*(y*ct);
    float angle = atan(direction.y,direction.x+.000001);
    // The 24 samples contain the same common radius plus a zero-mean residual.
    // Apply the common part equally to every lane, including the projected shell.
    float lift = u.modulation.w;
    float grip = u.dynamicsGain.w;
    float localWave = displacement(angle+.016*offset)-lift;
    float music = u.dynamicsGain.x*lift;
    float shimmer = intensity*u.dynamicsGain.y*u.modulation.z;
    float sparkle = shimmer*inversesqrt(1.0+shimmer*shimmer);
    float wave = .32*u.form.w/(.228+u.form.w);
    float ripple = .043*sin(3.0*angle-t*.94)+.021*cos(5.0*angle+t*.63);
    float fold = 3.0*angle-.46*t+.74*sin(2.0*angle+.37*t);
    // Neighbouring fibres trade places inside the bundle. Radial width is
    // independent of the common radius. A stretch tightens spacing, not pixels.
    float fine = .020*sin(4.0*arc+phase+t*.64);
    // Whole cycles across the bundle move its bright crests through the
    // fibres while keeping their mean close to the common silhouette.
    float weave = .32*sin(fold+.5*TAU*offset)+.11*cos(TAU*offset-fold);
    float fan = .89+.15*cos(2.0*angle+.32*t);
    float bundle = (.006+.080*u.form.x)*(fan*offset+weave)+wave*fine;
    float flex = music*(.26*u.modulation.x*cos(2.0*angle+offset-.8*t)
                       +.18*u.modulation.y*sin(5.0*angle+.63*offset-t*1.35));
    float detail = .0012*sparkle*sin(17.0*arc+phase+t*4.2);
    float R = u.clockData.w;
    float expansion = 1.0+lift+grip*bundle+.014*z
                    +(1.0-.72*spread)*(localWave+wave*ripple+flex+detail);
    // Leave the normal range linear. Combined extremes still have room to
    // move, without striking the texture boundary or inverting a strand.
    if (expansion > 1.15)
        expansion = 1.15 + .07*(1.0-exp(-(expansion-1.15)/.07));
    if (expansion < .83)
        expansion = .83 - .21*(1.0-exp((expansion-.83)/.21));
    vec2 pos = direction*(R*expansion);
    float depth = 1.0+.55*z;
    // Counter-flow around the weave, independent of stereo pan. Tilted
    // threads carry their own colour along the arc through the polar axis.
    float drift = turn*.78;
    float dye = angle+.53*offset+.38*sin(2.0*angle+drift*1.7+offset);
    float streams = .91*sin(2.0*dye-3.3*drift+.75*z)
                  + .69*cos(angle+2.1*drift-1.35*offset-.62*z)
                  + .32*sin(3.0*angle+2.6*drift+2.75*offset);
    float carried = sin(2.0*arc+phase-drift*(1.5+rate));
    float blend = mix(streams,carried,smoothstep(.28,.95,abs(z)));
    float tint = mix(a.z,smoothstep(-.61,.61,blend),u.clockData.z);
    vec3 ink = mix(u.firstColor.rgb,u.lastColor.rgb,tint);
    ink = mix(ink,vec3(1.0),.035+.39*c.z*c.z);
    float pixel = u.viewport.w;
    float gain = min(1.55,pow((R/205.0)*(155.0/u.gains.w),.58));
    if (bead) {
        vec2 coord = vec2(clamp(part-1.0,0.0,1.0)*2.0-1.0,side);
        float size = (.45+.72*c.z)*(1.0+.09*sparkle);
        float alpha = (.36+.19*z)*(1.0-spread+spread*u.form.z*1.5);
        float power = u.gains.x*alpha*(1.0+sparkle*(.45+.20*cos(phase+j+t*4.0)));
        float extent = max(3.6*size,1.4*pixel);
        pos += coord*extent;
        emission = vec4(ink*power*min(gain,1.25),1.0);
        local = vec4(coord*extent,size,pixel);
    } else {
        float close = 1.0-spread;
        float alpha = (.06+.10*c.z*c.z)*close*close*close*close+u.form.z*.115*spread;
        vec2 tangent = crossAxis*(x*ct)-basis*y;
        vec2 normal = vec2(-tangent.y,tangent.x)*inversesqrt(max(.000001,dot(tangent,tangent)));
        float line = .48+.32*c.z;
        float extent = max(1.3*pixel,1.05+u.gains.y*(3.7-2.7*spread));
        pos += normal*(side*extent);
        emission = vec4(ink*(alpha*depth*gain*sqrt(grip)*(1.0+.048*sparkle)),0.0);
        local = vec4(side*extent,extent,line,pixel);
    }
    gl_Position = u.qt_Matrix*vec4(pos+.5*u.viewport.xx,0.0,1.0);
}
