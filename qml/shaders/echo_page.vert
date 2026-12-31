#version 440
layout(location=0) in vec4 qt_Vertex;
layout(location=1) in vec2 qt_MultiTexCoord0;
layout(location=0) out vec2 paper;
layout(location=1) out vec3 normal;
layout(location=2) out vec2 room;
layout(location=3) out float height;
layout(location=4) out float contact;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 leaf; // plate, normalised time, surface, breeze
} u;

const float pi=3.14159265;
// Units are one leaf width. Curl about a diagonal cylinder starting at
// the upper fore-edge, then turn the bent sheet about the fixed spine.
// Arc length plus the straight tail equals the original paper length.
void turn(inout vec3 point, out vec3 n) {
    float t=u.leaf.y;
    float travel=smoothstep(0.,.56,t);
    float pivot=pi*smoothstep(.245,.91,t);
    float skew=mix(.605+.032*u.leaf.w,.062,smoothstep(.146,.526,t));
    vec2 across=vec2(cos(skew),-sin(skew));
    float root=across.x*mix(.963,.016,travel)+.61*smoothstep(.65,1.,t);
    float distanceToRoll=max(0.,dot(point.xy,across)-root);
    float radius=mix(.121,.421,travel);
    float lift=.808*(pi-pivot)*smoothstep(.002,.435,t);
    float settle=.268*smoothstep(.53,.77,t)*(1.-smoothstep(.77,1.,t));
    float curl=lift-settle;
    float arc=min(distanceToRoll,radius*abs(curl));
    float a=sign(curl)*arc/radius;
    float tail=distanceToRoll-arc;
    float reach=radius*sin(abs(a))+tail*cos(a);
    point.xy+=across*(reach-distanceToRoll);
    point.z=radius*sign(a)*(1.-cos(a))+tail*sin(a);
    n=vec3(-across*sin(a),cos(a));
    mat2 hinge=mat2(cos(pivot),sin(pivot),-sin(pivot),cos(pivot));
    point.xz=hinge*point.xz;
    n.xz=hinge*n.xz;
}

void main() {
    float layer=u.leaf.z;
    // The common basis is built in pixels. Changing the viewport cannot
    // splay either fore-edge or make one leaf wider than the other.
    vec2 span=vec2(.406*u.scene.x,-min(.078*u.scene.x,.145*u.scene.y));
    vec2 down=vec2(-span.y,span.x);
    vec2 centre=u.scene.xy*vec2(.506,.735);
    paper=qt_MultiTexCoord0*vec2(1.,1.42);
    if (layer<-.5) paper=qt_MultiTexCoord0*vec2(2.26,1.54)-vec2(1.13,.115);
    vec3 point=vec3(paper,0.);
    normal=vec3(0.,0.,1.);
    contact=0.;
    if (layer>1.5) {
        turn(point,normal);
    } else if (layer>-.5 && layer<.5) {
        point.x=-point.x;
    }
    // The close, lifted edge occludes diffuse light from the paper below.
    // Measure its distance to the receiver in book space on either side.
    if (layer>-.5 && layer<1.5 && u.leaf.y>0. && u.leaf.y<1.) {
        vec3 edge=vec3(1.,paper.y,0.), unused;
        turn(edge,unused);
        float radius=.018+.20*edge.z;
        float offset=(edge.x-point.x)/radius;
        contact=.31*exp(-4.8*edge.z-offset*offset)*smoothstep(.0,.054,edge.z);
    }
    height=max(0.,point.z);
    if (layer>1.5 && layer<2.5) {
        point.xy+=vec2(-.705,-.036)*height;
        point.z=0.;
    }
    // Orthographic camera, elevated toward the lower book edge.
    vec2 xy=centre+span*point.x+down*(.92388*point.y-.38268*point.z);
    room=xy/max(vec2(1.),u.scene.xy);
    gl_Position=u.qt_Matrix*vec4(xy,0.,1.);
}
