#version 300 es
precision highp float;
precision highp int;
in highp vec2 uv;
uniform highp sampler2D img;
uniform highp sampler2D scene;
uniform vec4 u[4];
out vec4 col;
vec2 sizePx;
vec2 at(vec2 p){return clamp(p,vec2(.5),sizePx-.5)/sizePx;}
vec3 rgb(vec2 p){return texture(img,at(p)).bgr;}
vec4 maskAt(vec2 p){return texture(scene,at(p));}
int kind(vec4 m){return int(m.r*255.+.5);}
float hash(vec2 p){
 vec3 a=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
 a+=dot(a,a.yzx+33.33);return fract((a.x+a.y)*a.z);
}
float noise(vec2 p){
 vec2 cell=floor(p),f=fract(p); f=f*f*(3.-2.*f);
 return mix(mix(hash(cell),hash(cell+vec2(1,0)),f.x),
 mix(hash(cell+vec2(0,1)),hash(cell+1.),f.x),f.y);
}
void main(){
 sizePx=vec2(textureSize(img,0));
 int fx=int(u[0].x+.5);
 float t=u[0].y;
 vec2 p=uv*sizePx;
 vec3 raw=rgb(p);
 vec4 m=maskAt(p);
 if(kind(m)==1||dot(raw,raw)<.00001){col=vec4(raw,1.);return;}
 if((fx&64)!=0){
    vec2 next=p+u[3].xy;
    if(kind(maskAt(next))!=1)p=next;
 }
 m=maskAt(p);
 int id=kind(m);
 vec2 world=p+u[0].zw;
 vec3 c=rgb(p);
 if((fx&512)!=0){
    vec2 a=floor(p-.5)+.5,b=smoothstep(vec2(.26),vec2(.74),fract(p-.5));
    c=mix(mix(rgb(a),rgb(a+vec2(1,0)),b.x),mix(rgb(a+vec2(0,1)),rgb(a+1.),b.x),b.y);
 }
 bool outside=u[2].x>.5;
 if(id==2||id==8){
    float wave=sin(world.y*.49+t*2.7+sin(world.x*.079+t))*.68+sin(world.x*.17+world.y*.31-t*1.7)*.32;
    vec2 r=id==2?vec2(wave*1.6,sin(world.x*.23+t)*.62):vec2(0);
    if(id==2&&kind(maskAt(p+r))==2)c=mix(c,rgb(p+r),.42);
    if(id==2){
        c=mix(c,vec3(.01,.38,.54),.22);
        c+=vec3(.18,.29,.31)*smoothstep(.72,1.,wave)*(.35+.65*noise(world*.075));
        if(kind(maskAt(p-vec2(0,1)))==0)c+=vec3(.09,.15,.15);
    }else c+=vec3(.13,.21,.23)*pow(max(0.,sin((world.x+world.y)*.07+t*.5)),12.);
    if((fx&2)!=0){
        vec2 s=p+vec2(r.x,0);
        float row=floor(maskAt(s).b*255.+.5)-1.;
        if(row>=0.)c=mix(c,rgb(vec2(s.x,row+.5)),id==8?.55:.42);
        else if(id==2&&outside)c+=vec3(.04,.087,.11)*noise(world*.027+vec2(t*.06,0.));
    }
 }
 if((fx&8)!=0&&id==0)c*=1.-.49*m.g;
 if((fx&4)!=0){
    vec2 v=p-u[1].xy;
    float dist=length(v);
    float lamp=u[2].w;
    float cone=lamp>0.?smoothstep(.58,.93,dot(v/max(dist,.001),u[1].zw))*(1.-smoothstep(8.,lamp,dist)):0.;
    float local=(1.-smoothstep(0.,43.,dist))*(outside?.09:.21);
    if(!outside)c*=vec3(.82,.86,.96);
    c+=vec3(1.,.61,.22)*(m.a*.44+cone*.28+local)*u[3].w;
 }
 if((fx&128)!=0){
    float h=maskAt(p+vec2(3,0)).a+maskAt(p-vec2(3,0)).a+maskAt(p+vec2(0,3)).a+maskAt(p-vec2(0,3)).a;
    c+=vec3(.069,.034,.013)*h;
 }
 if((fx&16)!=0&&outside){
    float cloud=noise(world*.012+vec2(.048,-.012)*t);
    c*=1.-.18*smoothstep(.35,.8,cloud);
    if(u[2].y>.5)c+=vec3(.10,.012,.105)*noise(world*.034-t*.1);
    else if(u[2].z>.5){
        c*=vec3(.82,.92,1.06);
        vec2 rain=vec2(p.x+p.y*.27,p.y-161.*t)/vec2(11.,23.);
        vec2 f=fract(rain);
        float n=hash(floor(rain));
        c+=vec3(.14,.19,.23)*step(.67,n)*(1.-smoothstep(.01,.079,abs(f.x-n)))*smoothstep(.37,.95,f.y);
    }else c+=vec3(.075,.06,.025)*smoothstep(.62,.95,noise(vec2((world.x+.42*world.y)*.048+t*.035,world.y*.004)));
 }
 if((fx&32)!=0){
    float l=dot(c,vec3(.2126,.7152,.0722));
    c=mix(vec3(l),c,1.14);
    c=c*(1.09-.09*c)+vec3(.011,.013,.043)*(1.-l);
 }
 col=vec4(mix(raw,c,clamp(u[3].z,0.,1.)),1.);
}
