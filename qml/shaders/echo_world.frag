#version 440
#extension GL_GOOGLE_include_directive : require
#include "echo_grain.glsl"
#include "echo_pond.glsl"
layout(location=0) in vec2 qt_TexCoord0;
layout(location=0) out vec4 fragColor;
layout(std140,binding=0) uniform buf {
    mat4 qt_Matrix;
    float qt_Opacity;
    vec4 scene;      // aspect, visible floor, material, record radius
    vec4 daylight;   // scenery clock, travelling light, sky exposure, live
    vec4 sun;        // point on linen, energy
    vec4 swimmerA;   // position, heading and length in stage heights
    vec4 swimmerB;
    vec4 strokes;    // tail phase and proximity to the surface for each fish
    vec2 maskScale;
} u;
layout(binding=1) uniform sampler2D painting;
layout(binding=2) uniform sampler2D foliage;
float bell(float t) { return exp2(-t*t); }
float pin(vec2 p,float r) { return exp2(-dot(p,p)/(r*r)); }
float gate(float x, float w, float f) { return 1.-smoothstep(w-f,w+f,abs(x)); }

// The darkest part of a leaf is still opaque. Use the same silhouette
// as the record waves and reject displaced samples from above the water.
float floatingLeaf(vec2 p,float level) {
    vec2 uv=(p-vec2(1.,0.))*u.maskScale+vec2(1.,0.);
    if(uv.x<0. || uv.y>1.) return 0.;
    return textureLod(foliage,uv,level).a;
}

// The loaded droplet gathers on the painted vein, slows at the rim and
// detaches. Its underside projects a short shadow onto the leaf.
vec3 onLeaf(vec3 col, vec2 p, float s) {
    if(p.x<.794 || p.x>.873 || p.y<.223 || p.y>.392) return col;
    vec2 scale=vec2(u.scene.x,1.);
    vec2 seed=vec2(.8375,.266);
    vec2 rim=vec2(.831,.307);
    float run=smoothstep(2.93,4.08,s);
    float air=clamp((s-4.25)/(landingTime-4.25),0.,1.);
    float grow=smoothstep(6.25,11.6,s);
    float visible=1.-smoothstep(landingTime-.006,landingTime+.022,s);
    // Reveal the same leaf pigment under the vacated lens. A fresh drop
    // gathers there, reaching the size of the painted pearl before release.
    vec2 disk=(p-seed)*vec2(1.77778,1.);
    float erase=(1.-smoothstep(.011,.016,length(disk)))*smoothstep(0.,.21,run)*(1.-grow);
    col=mix(col,texture(painting,p+vec2(.013,-.003)).rgb,erase);
    vec2 centre=mix(seed,rim,run);
    centre.x+=.0011*sin(run*3.14159);
    centre=mix(centre,leafLanding,vec2(air,air*air));
    float live=smoothstep(.0,.135,run)*visible;
    vec2 delta=(p-centre)*scale;
    float stretch=1.+.26*smoothstep(3.78,4.27,s)-.21*air;
    float ir=.0097*mix(1.,.79,air);
    vec2 normal=delta*vec2(sqrt(stretch),1./stretch)/ir;
    normal.x*=1.-.17*normal.y*smoothstep(3.51,4.27,s)*(1.-air);
    float rr=dot(normal,normal);
    float shadow=pin(delta-vec2(-.003,.006+.013*air),ir*.96);
    col*=1.-.34*shadow*live*(1.-air);
    if(rr<1.21) {
        float z=sqrt(max(0.,1.-rr));
        vec3 lens=texture(painting,centre-normal*ir*1.25/scale).rgb;
        vec3 reflection=vec3(.75,.91,.81)*(.31+.56*max(0.,normal.y));
        lens=mix(lens*.58+vec3(.054,.15,.093),reflection,.14+.81*pow(1.-z,1.27));
        float glow=bell((rr-.63)/.29)*max(0.,normal.y-.21*normal.x);
        lens+=vec3(.95,.99,.82)*(.62*glow+.81*pin(normal-vec2(.21,.62),.23)
                              +.81*pin(normal+vec2(.39,.46),.195));
        col=mix(col,lens,live*(1.-smoothstep(.82,1.07,rr)));
    }
    float splash=s-landingTime;
    if(splash>0. && splash<.28) {
        float k=splash/.28;
        vec2 rebound=(p-leafLanding)*scale+vec2(.002*k,.014*4.*k*(1.-k));
        col+=vec3(.64,.83,.66)*pin(rebound,.0036-.0024*k)*sin(3.14159*k);
    }
    return col;
}

// Oblique waves leave the head and spread along the flanks. Tail strokes
// shed weaker crests downstream, rather than a ring following the nose.
vec3 wakeSlope(vec2 q, vec4 pose, vec2 swim) {
    if(swim.y<.001) return vec3(0.);
    vec2 point=(q-pose.xy)/max(.01,pose.w);
    if(dot(point,point)>2.8) return vec3(0.);
    vec2 dir=vec2(cos(pose.z),sin(pose.z));
    vec2 crossDir=vec2(-dir.y,dir.x);
    float back=.31-dot(point,dir);
    float side=dot(point,crossDir);
    if(back<-.04 || abs(side)>.64) return vec3(0.);
    float spread=sqrt(max(.0,back)+.015);
    float line=abs(side)-.165*spread-.128*back;
    float eddy=sin(22.*back+swim.x*1.55+side*9.);
    line+=.016*eddy*smoothstep(.06,.69,back);
    float w=.028+.027*max(.0,back);
    float bow=sin(3.7*line/w)*bell(line/w)*smoothstep(-.03,.067,back)
             *(.61+.27*eddy)*(1.-smoothstep(.15,1.07,back));
    float pass=swim.x-13.*back;
    float d=side-.067*sin(pass);
    float tail=sin(33.*d-1.6*cos(pass))*bell(d/.134)*bell((back-1.04)/.30);
    // The bow parts the surface. The tail pushes through the centreline
    // in one direction, including when it crosses a falling drop's wake.
    float transverse=.48*bow*clamp(side/.032,-1.,1.)+.24*tail;
    float strength=.48*bow+.24*tail;
    return swim.y*vec3(crossDir*transverse+dir*(.46*strength),.52*strength);
}

vec3 pond(vec3 base, vec2 p, vec2 q, float t) {
    vec2 scale=vec2(u.scene.x,1.);
    float leaf=floatingLeaf(p,0.);
    float clock=leafClock(t);
    if(leaf>=.999)return onLeaf(base,p,clock);
    // A blurred footprint tapers the displacement in the contact shadow.
    // This keeps a moving crest from copying the painted rim into the pond.
    float margin=smoothstep(.006,.45,floatingLeaf(p,4.1));
    vec3 slope=pondSlope(p,u.scene.x,t);
    slope+=wakeSlope(q,u.swimmerA,u.strokes.xy)+wakeSlope(q,u.swimmerB,u.strokes.zw);
    vec2 tilt=slope.xy;
    // Changing normals displace the reflected canopy, catching pale sky
    // on the side facing the light. Only attenuate the opposite side.
    vec2 samplePoint=p+tilt*vec2(.018,.024)*(1.-.92*margin)/scale;
    vec3 bent=texture(painting,samplePoint).rgb;
    bent=mix(bent,base,floatingLeaf(samplePoint,0.));
    vec2 flow=q+tilt*.03;
    float light=field(flow*5.+vec2(-.038*t,.027*t));
    float sun=field(flow*vec2(15.,20.)+vec2(.05*t,.06*t)+light*1.72);
    float dapple=smoothstep(.34,.87,.59*light+.41*sun);
    float rim=dot(tilt,vec2(-.69,.72));
    float wave=clamp(length(tilt)*1.47+abs(slope.z)*.8,0.,1.);
    vec3 col=mix(base,bent,.86+.14*wave)*(.88+.18*light+.12*dapple);
    // A crest reveals different parts of the reflected sky. Keep the
    // mottling in world space so a highlight cannot travel with a ring.
    float fleck=field(q*vec2(36.,57.)+vec2(.106*t,.13*t)+.48*sun);
    float lightPatch=smoothstep(.26,.75,.46*light+.54*fleck);
    float glancing=.25+.75*lightPatch;
    col*=1.+(.46*rim+.14*slope.z)*(.61+.57*lightPatch);
    col+=vec3(.022,.055,.042)*dapple;
    float shimmer=bell((rim-.354)/.146)*(.51+.49*sun);
    float silver=bell((rim+.48)/.138)*dapple;
    col+=vec3(.60,.81,.72)*(.149*shimmer+.11*silver)*glancing*wave;
    col+=vec3(.93,.92,.66)*.18*smoothstep(.44,.75,rim)*glancing;
    col+=vec3(.166,.24,.175)*(.23+.68*lightPatch)*max(0.,slope.z)*.44;
    float flash=bell((.63*rim+.49*slope.z-.34)/.114);
    col+=vec3(.87,.98,.84)*.26*flash*wave*smoothstep(.37,.85,fleck);
    col=mix(col,base,max(leaf,.63*margin));
    return onLeaf(col,p,clock);
}

// Glass and the passing view are in separate planes. The first three
// runners start in the painted drops, in image coordinates. Remove just
// their still silhouettes, keeping the beads and fine tracks above them.
void glassBead(inout vec4 wet,vec2 d,float r,float stretch,float strength) {
    vec2 n=d/vec2(r,r*stretch);
    n.x*=1.-.22*clamp(n.y,-1.,1.);
    float a=(1.-smoothstep(.87,1.06,length(n)))*strength;
    if(a>wet.z)wet.xyz=vec3(n,a);
}

void rivulet(inout vec4 wet,inout float clearSpot,vec2 q,vec2 start,
             float radius,float phase,float seed,bool painted) {
    vec2 d=q-start;
    vec2 encounter=vec2(floor(phase)+2.7,seed*83.);
    float slip=grain(encounter);
    float across=d.x+.348*d.y;
    float drift=.057*(slip-.5)*d.y;
    if(painted && abs(d.y)<.027) {
        // The still painting stretches with the window. Mask it in its
        // own 16:9 coordinates, keeping the moving lens in stage units.
        float imageX=d.x*((16./9.)/u.scene.x);
        vec2 source=vec2(imageX+.16*d.y,d.y*.68)/radius;
        clearSpot=max(clearSpot,1.-smoothstep(1.02,1.46,length(source)));
    }
    if(d.y<-.027 || abs(across+drift)>.025)return;
    // Static friction holds a drop, then it creeps to a smaller bead.
    // The extra mass pulls both away, leaving a broken wet edge on glass.
    float age=fract(phase);
    float load=grain(encounter.yx+5.73);
    float hold=.083+.24*load;
    float join=.13+.21*slip;
    float touch=hold+.088+.132*seed;
    float release=touch+.016+.13*grain(encounter+4.08);
    float creep=smoothstep(hold,touch,age);
    float slide=max(0.,(age-release)/(.975-release));
    // A run can catch briefly on a dry patch a second time. Integrate
    // two forward strokes, keeping both ends of each trail continuous.
    float snag=.17+.29*seed;
    float eased=snag*smoothstep(.0,.435,slide)
                +(1.-snag)*pow(max(0.,(slide-.53)/.47),1.67);
    float travel=mix(slide*slide,eased,.91*smoothstep(.33,.84,slip));
    float dist=join*creep+(1.11-start.y-join)*travel;
    float full=smoothstep(join-.012,join,dist);
    float renew=smoothstep(.0,.33,age);
    float grow=smoothstep(.0,.15,age);
    float wobble=.0028*sin(d.y*41.+slip*35.)+.0011*sin(d.y*86.+load*61.);
    // Keep the remnant and the next drop identical at the attachment
    // point. A new path only bends after the bead starts sliding.
    float x=across+(drift+wobble)*smoothstep(.016,.075,d.y);
    float v=smoothstep(.02,.16,dist)+slide;
    float tail=dist-d.y;
    float r=radius*(.58+.37*grow+.12*full);
    glassBead(wet,vec2(x-.15*(d.y-join)+.0013,d.y-join),radius*.53,1.34,renew*(1.-full));
    glassBead(wet,vec2(x+.18*tail,-tail),r,1.30+.29*v,1.);
    if(dist>.045)glassBead(wet,vec2(across-.18*d.y,d.y),radius*(.31+.27*age),1.30,
                           smoothstep(.05,.16,dist));
    if(tail<=0. || d.y<=0. || abs(x)>.006)return;
    float run=smoothstep(0.,.027,d.y)*bell(tail/(.105+.089*slide))*(1.-smoothstep(.9,1.,age));
    float bits=field(vec2(d.y*96.,seed*43.));
    float edge=x/(.00072+.0011*bits);
    wet.w+=run*((.077*bell(edge-.91)-.043*bell(edge+.36))*(.26+bits)
           +.22*bell(x/.0013)*smoothstep(.66,.9,bits));
}

// Shear into each depth plane's mean direction. Neighbouring streams
// have independent clocks, spacing and velocities. The identity travels
// with a drop, so a passing lamp changes its light, never its position.
float shower(vec2 q,float t,float gust,float depth,vec3 layer) {
    // Train motion carries the rain across the view. Local wind passes
    // through at a different speed, without a fixed pivot on the screen.
    float drift=.038+.102*depth;
    float slope=layer.y+gust*(.56+.49*depth);
    float column=(q.x+slope*q.y+drift*t)*layer.x;
    float lane=floor(column);
    float id=depth*71.1+3.27;
    float path=grain(vec2(lane,id));
    float rate=grain(vec2(id+3.6,lane));
    float spacing=mix(14.,4.6,depth)*(.59+.77*path);
    float fall=layer.z*(.60+.82*rate);
    float y=(q.y-t*fall)*spacing+path*27.;
    vec2 cell=vec2(lane,floor(y))+id;
    float seed=grain(cell);
    float weight=grain(cell+vec2(7.81,1.6));
    float scatter=grain(cell.yx+vec2(17.41,8.73));
    float dy=(fract(y)-.26-.48*seed)/spacing;
    float dx=(fract(column)-.18-.64*scatter)/layer.x;
    dx+=dy*(drift/fall+.106*(seed-.5)+.13*(path-.5));
    // Faster drops are longer. A few pass close to the window, broader
    // and much softer than either the distant rain or the beads on glass.
    float shutter=.010+.016*grain(cell+9.81);
    float len=min(.109/spacing,fall*shutter);
    float width=mix(.00088,.00278,depth)*(.74+.72*seed);
    float focus=exp2(-dx*dx/(width*width)-dy*dy/(len*len));
    float light=smoothstep(.16,.92,weight)*(.54+.46*scatter);
    vec2 seam=abs(fract(vec2(column,y))-.5);
    return focus*light*(1.-smoothstep(.397,.5,max(seam.x,seam.y)));
}

vec3 platform(vec3 base,vec2 p,vec2 q,float t) {
    float sky=u.daylight.z;
    vec4 wet=vec4(0.);
    float clearSpot=0.;
    vec2 scale=vec2(u.scene.x,1.);
    rivulet(wet,clearSpot,q,vec2(.6267,.061)*scale,.0115,t/12.9+.16,.27,true);
    rivulet(wet,clearSpot,q,vec2(.8946,.224)*scale,.0123,t/14.5+.335,.72,true);
    rivulet(wet,clearSpot,q,vec2(.5012,.173)*scale,.0108,t/16.9+.79,.46,true);
    float lane=floor((q.x+.348*q.y)*3.76);
    float seed=grain(vec2(lane,4.1));
    float phase=t/(7.7+8.9*seed)+seed*5.9;
    float stream=grain(vec2(lane,floor(phase)+3.91));
    float head=(lane+.235+.53*stream)/3.76;
    rivulet(wet,clearSpot,q,vec2(head+.036,-.104),.0036+.0038*stream,phase,seed,false);
    if(clearSpot>0.)base=mix(base,texture(painting,p-vec2(.021,0.)).rgb,clearSpot);

    // The curved glass-water interface redirects the distant lamps, not
    // the neighbouring droplets on the same side of the window.
    float rim=length(wet.xy);
    vec2 bend=-wet.xy*wet.z*(.065+.091*rim);
    q+=bend;
    p+=bend/scale;
    float drift=t*.215+.22*sin(.37*t);
    float lamp=fract((q.x+drift)*.63+.04);
    float fog=bell((lamp-.55)/.153);
    float y=p.y-u.scene.y+.048+.086*(p.x-.53);
    float lit=fog*bell((y+.115)/.265);
    vec3 outside=vec3(.074,.096,.125)*fog*(.13+.53*p.y);
    if(y>-.36 && y<.34) {
        // The carriage and station each light the rain in front of them.
        float pass=mod(t+5.,19.);
        float meet=smoothstep(.2,1.9,pass)*(1.-smoothstep(8.8,10.5,pass));
        float row=(q.x+drift+.41*pass)*5.65;
        float w=fract(row)-.5;
        float id=grain(vec2(floor(row),12.4));
        float shade=.40+.60*id;
        float pane=gate(w,.34,.106)*gate(y,.054,.022);
        float sash=1.-.39*bell((y+.025)/.007)-mix(.52,.10,step(.64,id))*bell((w-.01)/.055);
        float edge=gate(w,.31,.14)*bell((y+.102)/.014);
        float scatter=bell(y/.111)*bell(w/.46);
        vec3 amber=mix(vec3(1.,.48,.15),vec3(1.,.84,.56),id);
        float gap=1.-smoothstep(.34,.50,abs(w));
        float cars=meet*shade*(.63*pane*sash+.21*edge+.17*scatter*gap);
        float lamps=.78*bell((y+.11)/.022)*bell((lamp-.54)/.042);
        float rails=.133*bell((y-.124)/.015)+.061*bell((y+.149)/.011);
        float post=.94*gate(fract((q.x+drift*2.8)*1.29)-.5,.018,.024);
        float silhouettes=1.-post*smoothstep(-.26,-.12,y);
        outside+=silhouettes*(amber*cars+vec3(1.,.6,.26)*(lamps+.18*fog*bell(y/.145))
                              +vec3(.40,.57,.83)*rails)*(.69+.31*smoothstep(.62,.84,p.y));
        lit+=silhouettes*(lamps+.84*cars+.6*meet*shade*bell((y+.092)/.119));
    }
    if(sky>.001) {
        float gust=.045*sin(.74*t-1.53*q.x)+.029*sin(1.09*t-3.72*q.x+.68*q.y);
        float farRain=shower(q,t,gust,.08,vec3(41.,.236,.35));
        float rain=shower(q,t,gust,.52,vec3(24.,.39,.61));
        float closeRain=shower(q,t,gust,1.,vec3(12.,.59,.89));
        float veil=field(q*vec2(3.9,2.3)+vec2(.34*t,-.26*t));
        float mist=(.32*farRain+.66*rain+.36*closeRain)
                   *(.26+.93*veil+.41*fog);
        outside+=mist*(vec3(.073,.137,.202)+vec3(.29,.207,.117)*lit);
    }
    // Static beads occlude the moving view. Their highlights pick up
    // the same passing light as the moving lenses and the broken trails.
    float bead=smoothstep(.086,.34,base.r)*smoothstep(.065,.24,base.b);
    float warmth=min(1.,.32*fog+.84*lit)*sky;
    vec3 catchLight=mix(vec3(.52,.79,.99),vec3(1.,.75,.41),warmth);
    vec3 col=base*(.46+.54*sky)+outside*sky*(1.-.87*bead);
    col+=catchLight*(.41+.59*sky)*(wet.w+bead*(.027+.16*warmth));

    // The tunnel darkens the view, leaving interior reflections on glass.
    float windowLight=gate(q.x+.12*q.y-1.08,.37,.09)*bell((q.y-.1)/.047);
    col+=vec3(.24,.17,.106)*(1.-sky)*windowLight;
    col+=vec3(.34,.23,.12)*(1.-sky)*bell((q.y-.88)/.071)*bell((q.x-1.5)/.26);
    if(wet.z>0.) {
        vec2 n=wet.xy;
        float edge=bell((rim-.82)/.091);
        float key=pin(n+vec2(.39,.34),.124)+.33*pin(n+vec2(.18,.46),.21);
        float caustic=.85*pin(n-vec2(.04,.81),.174)+.53*pin(n-vec2(.38,.75),.122);
        vec3 lens=col*(.25+.57*rim-.24*n.y)+.047*catchLight*(1.+n.x);
        lens+=(.43+.57*sky)*((.71*key+(.19+.25*n.y-.14*n.x)*edge)*catchLight
              +caustic*vec3(1.,.77,.39)+.32*edge*max(0.,n.y)*vec3(1.,.38,.034));
        col=mix(col,lens,wet.z);
    }
    return col;
}

// A sparse drifting layer. Each seed is inset from the cell boundary, so
// even a soft flake has gone transparent before reaching a neighbouring cell.
float airDust(vec2 p,float t,float scale) {
    vec2 tile=floor(p);
    float n=grain(tile);
    vec2 q=fract(p)-.5-.62*(vec2(n,grain(tile+.72))-.5);
    float radius=scale*(.4+.6*n);
    float energy=.67+.33*sin(31.*n+t*(.53+n));
    return energy*pin(q,radius)*smoothstep(.25,.8,n);
}
vec3 linen(vec3 base,vec2 p,vec2 q,float t) {
    float breeze=.5*sin(t*.94)+.27*sin(t*1.6+1.2)+.23*cos(t*.36);
    vec2 tree=vec2(q.x+.53*q.y,q.y-.29*q.x);
    tree+=vec2(.032*breeze,.021*sin(1.25*t+tree.x*4.));
    float shade=field(tree*vec2(5.,8.));
    float leaves=field(tree*vec2(15.,22.)+.85*shade+.14*breeze);
    float gaps=smoothstep(.27,.72,.64*shade+.36*leaves);
    float edges=1.-smoothstep(.36,.74,p.x);
    float branch=(.17+.83*edges)*(.62+.38*sin(tree.x*13.+.36*t));
    vec3 col=base*(1.-vec3(.24,.31,.42)*branch*(1.-gaps));
    col+=vec3(.08,.06,.032)*gaps*edges;
    // Linen stays fixed. A soft projected shadow and bands of light
    // transmit the folds of a moving sheer across the sunlit seat.
    float hem=p.x-.51*p.y+.018*breeze+.008*sin(1.37*t+7.*p.y);
    float veil=smoothstep(.66,.91,hem)*(1.-smoothstep(.20,.66,p.y));
    float fold=.5+.5*sin(46.*hem+1.5*cos(22.*hem-.68*t));
    col*=1.-vec3(.13,.15,.18)*veil*(.36+.64*fold);
    col+=vec3(.15,.132,.088)*bell((hem-.746)/.016)*veil;
    vec2 air=q+vec2(.015*cos(4.*q.y+.92*t),.01*sin(q.x*7.+t));
    float specks=airDust(air*10.+vec2(-.14*t,.12*t),t,.021)
               +.66*airDust(air*4.5+vec2(.058*t,.074*t),t,.022);
    col+=vec3(.75,.62,.42)*specks*(.22+.63*edges);
    if(u.sun.z>.0) {
        vec2 d=q-u.sun.xy;
        vec2 v=vec2(.84*d.x+.54*d.y,-.54*d.x+.84*d.y);
        float spot=pin(v*vec2(.92,1.5),.038)+.89*pin(v*vec2(1.3,1.),.017);
        float rays=.11*pin(v*vec2(.37,2.5),.050)+.15*pin(v,.086);
        col+=u.sun.z*vec3(1.,.81,.44)*(.49*spot+rays);
    }
    return col;
}
vec3 snowfield(vec3 base,vec2 p,vec2 q,float t) {
    float gust=.5+.5*sin(.66*t+.67*sin(.71*t));
    float wind=t*.074+.043*sin(t*.77);
    float bank=field(vec2(q.x*3.4+wind,q.y*9.+.15*gust));
    vec3 col=base*mix(vec3(.89,.925,.99),vec3(1.015,1.012,1.),
                       smoothstep(.14,.85,bank+.13*gust));
    vec2 flow=q+vec2(.037*sin(.95*t+5.*q.y),.008*sin(.81*t+4.*q.x));
    float flakes=airDust(flow*9.+vec2(.72*wind,-.49*t),t,.020)
               +.64*airDust(flow*4.7+vec2(.52*wind,-.43*t),t,.018);
    // A small staggered cascade of powder underneath the fir bough.
    float s=mod(t+1.,14.6);
    float fall=max(0.,s-2.3);
    vec2 d=q-vec2(u.scene.x*.919-.049*fall,.13+.086*fall*fall);
    float powder=pin(d*vec2(1.,.66),.046+.013*fall)*smoothstep(2.3,2.7,s)*(1.-smoothstep(3.9,4.8,s));
    float spray=airDust((d+.018*vec2(sin(t*4.+q.y*25.),0.))*33.,t,.076)*powder;
    float flicker=airDust(q*68.,2.*t,.066)*(.39+.61*gust);
    float margin=.35+.65*smoothstep(.26,.52,abs(p.y-.48));
    col+=vec3(.62,.71,.78)*(flakes*.46*margin+.28*powder+.8*spray+.18*flicker*margin);
    return col;
}
void main() {
    vec2 p=qt_TexCoord0;
    vec2 q=p*vec2(u.scene.x,1.);
    vec3 base=texture(painting,p).rgb;
    vec3 col;
    float t=u.daylight.x;
    if(u.scene.z==3.) col=pond(base,p,q,t);
    else if(u.scene.z==4.) col=platform(base,p,q,t);
    else if(u.scene.z==5.) col=linen(base,p,q,t);
    else col=snowfield(base,p,q,t);
    fragColor=vec4(clamp(col,0.,1.),1.)*u.qt_Opacity;
}
