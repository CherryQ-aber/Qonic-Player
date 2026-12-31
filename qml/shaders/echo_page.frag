#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_study.glsl"
layout(location=0) in vec2 paper;
layout(location=1) in vec3 normal;
layout(location=2) in vec2 room;
layout(location=3) in float height;
layout(location=4) in float contact;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;
    vec4 leaf;
} u;
layout(binding=1) uniform sampler2D painting;
layout(binding=2) uniform sampler2D plates;

// UVs in the cropped paper stock. Mirror the grain beyond the lower crop.
vec3 stock(vec2 texel) {
    vec2 uv=(texel-vec2(300.,580.))/vec2(1372.,361.);
    uv.y=1.-abs(1.-mod(uv.y,2.));
    return texture(painting,uv).rgb;
}

float coverEdge(vec2 p) {
    vec2 q=vec2(abs(p.x)-1.003,.004-p.y);
    return length(max(q,0.))+min(0.,max(q.x,q.y))-.019;
}

// Cut the cloth to a narrow, equal overhang on both sides. Its contact
// shadow falls on the desk; the colour of the page block is sampled apart.
vec4 binding() {
    float edge=coverEdge(paper);
    float aa=max(.0001,fwidth(edge));
    float silhouette=1.-smoothstep(-.5*aa,.5*aa,edge);
    float shadow=coverEdge(paper+vec2(.018,-.009));
    float shade=.27*exp(-max(shadow,0.)*48.)+.41*exp(-max(edge,0.)*218.);
    float x=abs(paper.x);
    float reach=min(1.,x);
    float dir=sign(paper.x);
    float stack=clamp((x-1.)/.012,0.,1.);
    float cloth=clamp((x-1.012)/.010,0.,1.);
    float width=dir<0. ? 599.*reach+35.*stack+27.*cloth
                       : 611.*reach+32.*stack+21.*cloth;
    float y=paper.y<0. ? 619.+1260.*paper.y : 619.+556.*paper.y;
    vec3 paint=stock(vec2(985.5+dir*width,y));
    // Keep the linen weave but suppress highlights from the stock's old binding.
    float overhang=smoothstep(1.010,1.013,x);
    paint=mix(paint,vec3(.42,.355,.145)*(.60+paint.g),.74*overhang);
    paint=morning(paint,room,u.scene.z,0.,u.scene.w);
    return vec4(paint*silhouette+vec3(.164,.056,.014)*shade*(1.-silhouette),
                silhouette+shade*(1.-silhouette));
}

// Recto and verso share physical paper coordinates. The verso reads
// normally after the leaf has landed on the left.
float engraving(float index, float back) {
    vec2 page=vec2(mix(paper.x,1.-paper.x,back),paper.y);
    vec2 q=(page-vec2(.124+.086*back,.096-.028*back))/vec2(.57+.055*back,.655-.048*back);
    vec2 cell=vec2(mod(index,2.),mod(floor(index*.5),2.));
    vec2 edge=min(q,1.-q);
    float ink=1.-texture(plates,(cell+clamp(q,.003,.997))*.5).r;
    return smoothstep(.0,.009,min(edge.x,edge.y))*smoothstep(.021,.82,ink);
}

void main() {
    float side=u.leaf.z;
    if (side<-.5) {
        fragColor=binding()*u.qt_Opacity;
        return;
    }
    float turn=u.leaf.y;
    bool moving=side>2.5;
    float back=(side<.5 || side>3.5) ? 1. : 0.;
    vec2 bound=min(paper,vec2(1.,1.42)-paper);
    vec2 pixel=max(fwidth(paper),vec2(.0001));
    float rim=min(bound.x/pixel.x,bound.y/pixel.y);
    if (side>1.5 && side<2.5) {
        float shade=smoothstep(.0,.003+.213*height,min(bound.x,bound.y));
        shade*=.48*exp(-1.24*height)*smoothstep(.0,.024,height);
        fragColor=vec4(vec3(.17,.058,.014)*shade,shade)*u.qt_Opacity;
        return;
    }
    float nextSheet=(side>.5 && side<1.5 && turn>0. && turn<1.) ? 1. : 0.;
    float sheet=u.leaf.x+(side<.5 ? 3. : nextSheet);
    float front=engraving(sheet,0.);
    float reverse=engraving(sheet+3.,1.);
    float printInk=mix(front,reverse,back);
    float through=mix(reverse,front,back);
    vec2 texel=vec2(985.5+mix(611.,-599.,back)*paper.x,619.+556.*paper.y);
    vec3 fibre=stock(texel);
    // Keep the permanent bookmark and the dark binding off a lifted leaf.
    if (moving) {
        vec2 q=abs(fract(paper*vec2(1.19,1.21)+.15)-.5)*2.;
        fibre=mix(fibre,stock(vec2(1045.,652.)+q*vec2(505.,270.)),smoothstep(0.,.138,height));
    }
    float read=u.scene.w*smoothstep(.48,.61,room.x)*(1.-smoothstep(.794,.918,room.x));
    float absorb=(.73*printInk+.064*through)*(1.-.56*read);
    vec3 pulp=mix(fibre,fibre*vec3(.257,.176,.087),absorb);
    pulp=morning(pulp,room,u.scene.z,height*.7,u.scene.w);
    pulp*=1.-vec3(.80,.97,1.12)*contact;
    float alpha=smoothstep(.0,1.,rim);
    if (moving) {
        vec3 viewNormal=normalize(normal)*(1.-2.*back);
        float light=dot(viewNormal,vec3(.555,-.42,.718));
        float tilt=1.-max(0.,viewNormal.z);
        float raised=smoothstep(.0,.025,height);
        float shade=.32*min(0.,light-.718)-.097*height-.098*tilt;
        pulp*=1.+vec3(.76,.96,1.19)*(shade+.126*max(0.,light-.718))*raised;
        pulp+=vec3(.038,.021,.004)*tilt*(.8+.94*through);
        // The leading corner is eased and carries a narrow illuminated cut edge.
        vec2 corner=max(vec2(.007)-vec2(1.-paper.x,paper.y),vec2(0.));
        float cut=rim;
        if (min(corner.x,corner.y)>0.)
            cut=min(cut,(.007-length(corner))/max(.00001,length(pixel)));
        float fibreEdge=1.-smoothstep(.2,1.64,cut);
        pulp+=vec3(.236,.189,.12)*fibreEdge*raised;
        alpha*=smoothstep(.011,.019,paper.x)*mix(1.,smoothstep(-.16,.58,cut),raised);
    }
    fragColor=vec4(clamp(pulp,0.,1.)*alpha,alpha)*u.qt_Opacity;
}
