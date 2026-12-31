#version 440
layout(location=0) in vec4 light; // colour and primitive type
layout(location=1) in vec4 shape; // transverse coordinates and soft edge parameters
layout(location=2) in vec2 screen;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 params;    // existing brightness in w
    vec4 primary;
    vec4 secondary;
    int motif;
    float veil;
    vec4 view;      // logical width, height, last column, texture scale
    vec4 flight;    // path, star depth, scintillation phase, impulse velocity
    vec4 depths;    // ring position, ring index, mote phase, tracer phase
    vec4 energy;    // impact age, strength, envelope, studio colours
} u;

float bell(float x) { return exp2(-x*x); }

vec3 atmosphere() {
    if (u.motif == 5) {
        vec2 p = screen*min(u.view.x,u.view.y)/max(u.view.x,u.view.y);
        vec3 blue = mix(u.primary.rgb,vec3(.23,.50,1.0),u.energy.w);
        vec3 violet = mix(u.secondary.rgb,vec3(.39,.45,1.0),u.energy.w);
        return blue*.143*bell(3.1*length(p))
             + violet*.103*bell(4.5*length(p+vec2(.25,.13)))
             + blue*.096*bell(4.2*length(p-vec2(.325,.12)));
    }
    float d = length(screen-shape.xy);
    return u.primary.rgb*(.089*bell(1.25*d)+(.135+.1*u.energy.z)*bell(3.3*d)
                         +(.143+.16*u.energy.z)*bell(8.5*d))
         + u.secondary.rgb*.116*bell(4.6*d);
}

float star() {
    float d = length(shape.xy);
    float r = shape.z, trail = shape.w;
    float pixel = 1.0/u.view.w;
    float disc = (1.0-smoothstep(r-.6*pixel,r+.6*pixel,d))*min(1.0,r*1.85/pixel);
    float halo = (light.w-3.0)*.27*bell(d/(2.55*r));
    float line = .48*bell(shape.y/max(.42*pixel,r*.45))
        * smoothstep(-trail-pixel,-trail,shape.x)*(1.0-smoothstep(-pixel,0.0,shape.x))
        * smoothstep(0.0,2.0*pixel,trail);
    return max(disc,line)+halo;
}

void main() {
    float radius = length(screen);
    float edge = .63*length(u.view.xy)/min(u.view.x,u.view.y);
    float exposure = u.params.w*u.veil*(1.0-.73*smoothstep(.21,edge,radius));
    if (light.w < .5) {
        fragColor = vec4(vec3(.008,.016,.042)+atmosphere()*exposure,1.0)*u.qt_Opacity;
        return;
    }
    float brightness;
    if (light.w < 1.5) {
        brightness = .5*bell(shape.x*1.6)+.52*bell(shape.x*3.7);
    } else if (light.w < 2.5) {
        float width = max(1.1/u.view.w,shape.y);
        float core = .8*bell(shape.x*1.65/width)*shape.y/width;
        brightness = core+shape.w*bell(1.54*shape.x/shape.z);
    } else {
        brightness = star();
    }
    // Premultiplied source-over with zero coverage emits light into the
    // preceding opaque background, without a full-screen bloom pass.
    float focus = u.motif == 2 ? .72+.28*smoothstep(.1,.34,radius) : 1.0;
    fragColor = vec4(light.rgb*(brightness*exposure*focus),0.0)*u.qt_Opacity;
}
