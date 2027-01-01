#pragma once
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#define TD_DIR "sdmc:/switch/Triforge/"
#define TD_W 1920
#define TD_H 1080
#define TD_RGB(r,g,b) (0xff000000u|((b)<<16)|((g)<<8)|(r))
#define ICE TD_RGB(235,246,252)
#define MINT TD_RGB(67,230,182)
#define SOFT TD_RGB(155,182,208)
#define PANEL TD_RGB(26,42,64)
#define WARN TD_RGB(255,154,97)
static uint32_t *pixels02;
static void box02(int x,int y,int w,int h,uint32_t c){
    if(x<0||y<0||x+w>TD_W||y+h>TD_H)return;
    for(int j=y;j<y+h;j++) for(int i=x;i<x+w;i++)pixels02[j*TD_W+i]=c;
}
static void label02(int x,int y,int s,uint32_t col,const char *str){
    static const char keys[]="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.+-/_";
    static const unsigned char font[][7]={
    {14,17,17,31,17,17,17},{30,17,17,30,17,17,30},{15,16,16,16,16,16,15},{30,17,17,17,17,17,30},
    {31,16,16,30,16,16,31},{31,16,16,30,16,16,16},{15,16,16,23,17,17,15},{17,17,17,31,17,17,17},
    {31,4,4,4,4,4,31},{7,2,2,2,2,18,12},{17,18,20,24,20,18,17},{16,16,16,16,16,16,31},
    {17,27,21,21,17,17,17},{17,25,25,21,19,19,17},{14,17,17,17,17,17,14},{30,17,17,30,16,16,16},
    {14,17,17,17,21,18,13},{30,17,17,30,20,18,17},{15,16,16,14,1,1,30},{31,4,4,4,4,4,4},
    {17,17,17,17,17,17,14},{17,17,17,17,17,10,4},{17,17,17,21,21,21,10},{17,17,10,4,10,17,17},
    {17,17,10,4,4,4,4},{31,1,2,4,8,16,31},
    {14,17,19,21,25,17,14},{4,12,4,4,4,4,14},{14,17,1,2,4,8,31},{30,1,1,14,1,1,30},
    {2,6,10,18,31,2,2},{31,16,16,30,1,1,30},{14,16,16,30,17,17,14},{31,1,2,4,8,8,8},
    {14,17,17,14,17,17,14},{14,17,17,15,1,1,14},{0,0,0,0,0,6,6},{0,4,4,31,4,4,0},{0,0,0,31,0,0,0},{1,1,2,4,8,16,16}};
    for(;*str;str++,x+=6*s){
        const char *k=strchr(keys,*str);
        if(k) for(int r=0;r<7;r++) for(int b=0;b<5;b++)
            if(font[k-keys][r]&(16>>b))box02(x+b*s,y+r*s,s,s,col);
    }
}
#include <sys/stat.h>
#include <EGL/egl.h>
/* Load the ES API from the current EGL context without adding a desktop GL dependency. */
#define TD_API(F) \
 F(void,Enable,(unsigned)) F(void,Disable,(unsigned)) F(void,Scissor,(int,int,int,int)) \
 F(unsigned,CreateShader,(unsigned)) F(void,ShaderSource,(unsigned,int,const char*const*,const int*)) \
 F(void,CompileShader,(unsigned)) F(void,GetShaderiv,(unsigned,unsigned,int*)) F(void,GetShaderInfoLog,(unsigned,int,int*,char*)) \
 F(unsigned,CreateProgram,(void)) F(void,AttachShader,(unsigned,unsigned)) F(void,LinkProgram,(unsigned)) \
 F(void,GetProgramiv,(unsigned,unsigned,int*)) F(void,GetProgramInfoLog,(unsigned,int,int*,char*)) \
 F(void,DeleteShader,(unsigned)) F(void,UseProgram,(unsigned)) F(void,DeleteProgram,(unsigned)) \
 F(void,GenTextures,(int,unsigned*)) F(void,BindTexture,(unsigned,unsigned)) F(void,TexParameteri,(unsigned,unsigned,int)) \
 F(void,TexImage2D,(unsigned,int,int,int,int,int,unsigned,unsigned,const void*)) \
 F(void,TexSubImage2D,(unsigned,int,int,int,int,int,unsigned,unsigned,const void*)) \
 F(void,ActiveTexture,(unsigned)) F(void,Uniform1i,(int,int)) F(void,Uniform4fv,(int,int,const float*)) F(void,Viewport,(int,int,int,int)) F(void,DrawArrays,(unsigned,int,int)) F(unsigned,GetError,(void)) \
 F(int,GetUniformLocation,(unsigned,const char*)) F(void,Uniform1f,(int,float)) F(void,ClearColor,(float,float,float,float)) \
 F(void,Clear,(unsigned)) F(void,ReadPixels,(int,int,int,int,unsigned,unsigned,void*)) \
 F(const unsigned char*,GetString,(unsigned)) F(void,DeleteTextures,(int,const unsigned*))
#define TD_DECLARE(ret,id,args) static ret (*q##id)args;
TD_API(TD_DECLARE)
static unsigned quad05,tex05[2];
static int egl05,tf_width=256;
#define TEX05 0x0DE1
#define RGBA05 0x1908
#define BG05 TD_RGB(10,21,36)
static const char *vert05=
"#version 300 es\n"
"out highp vec2 uv;void main(){vec2 p=vec2(float(gl_VertexID&1),float(gl_VertexID>>1));"
"uv=vec2(p.x,1.-p.y);gl_Position=vec4(p*2.-1.,0.,1.);}";
static const char *frag05=
"#version 300 es\nprecision highp float;in highp vec2 uv;uniform sampler2D img;out vec4 col;"
"void main(){col=vec4(texture(img,uv).bgr,1.);}";
static unsigned program05(const char* v,const char* f){
    char log[600]={0};int valid=0;
    unsigned p=qCreateProgram();
    for(int i=0;i<2;i++){
        unsigned sh=qCreateShader(i?0x8B30:0x8B31);
        const char *src=i?f:v;
        qShaderSource(sh,1,&src,NULL);qCompileShader(sh);
        qGetShaderiv(sh,0x8B81,&valid);
        if(!valid){qGetShaderInfoLog(sh,599,NULL,log);printf("SHADER FAIL %s\n",log);return 0;}
        qAttachShader(p,sh);qDeleteShader(sh);
    }
    qLinkProgram(p);qGetProgramiv(p,0x8B82,&valid);
    if(!valid){qGetProgramInfoLog(p,599,NULL,log);printf("LINK FAIL %s\n",log);return 0;}
    return p;
}
#include <errno.h>
static int setup_tf(void){
#define TD_LOAD(ret,id,args) q##id=(ret (*)args)eglGetProcAddress("gl" #id); if(!q##id)return 0;
    TD_API(TD_LOAD)
    quad05=program05(vert05,frag05);
    if(!quad05)return 0;
    qGenTextures(2,tex05);
    for(int i=0;i<2;i++){
        qBindTexture(TEX05,tex05[i]);
        qTexParameteri(TEX05,0x2801,0x2600);qTexParameteri(TEX05,0x2800,0x2600);
        qTexImage2D(TEX05,0,RGBA05,i?1920:256,i?1080:224,0,RGBA05,0x1401,NULL);
    }
    return qGetError()==0;
}
static uint32_t tf_rgb(uint32_t p){
    return 0xff000000u|((p&255)<<16)|(p&0xff00)|((p>>16)&255);
}
#include "hd.h"
static int tf_show(uint32_t *p,int menu){
    if(egl05){
        qClearColor(0,0,0,1); qClear(0x4000);
        qViewport(menu||tf_width>256?0:240,0,menu||tf_width>256?1920:1440,1080);
        int use_hd=hd_pending&&!menu&&hd_prog;hd_pending=0;
        qUseProgram(use_hd?hd_prog:quad05);qBindTexture(TEX05,tex05[menu]);
        qTexSubImage2D(TEX05,0,0,0,menu?1920:tf_width,menu?1080:224,RGBA05,0x1401,p);
        qDrawArrays(5,0,4);
        if(use_hd&&qGetError()){
            puts("HD GL failure");qDeleteProgram(hd_prog);hd_prog=0;
            qUseProgram(quad05);qDrawArrays(5,0,4);
        }
        return pkf_gpu_swap()<0?-1:0;
    }
    if(!menu){
        int w=tf_width==256?1440:1920;
        for(int y=0;y<1080;y++){
            uint32_t *dst=pixels02+y*1920+(1920-w)/2,*src=p+(y*224/1080)*tf_width;
            for(int x=0;x<w;x++)dst[x]=tf_rgb(src[x*tf_width/w]);
        }
    }
    return pkf_present(pixels02,7680)<0?-1:0;
}
static int tf_status(int i){
    static const char *msg[]={"CHARGEMENT","DONNEES DU JEU ABSENTES OU INVALIDES","TABLES DE VERSION INVALIDES","INITIALISATION DU JEU IMPOSSIBLE","ERREUR DE SAUVEGARDE SUR SD","ERREUR PENDANT LE JEU","LINK.ZSPR ABSENT OU INVALIDE","BUTIN.TF ABSENT OU INVALIDE","ECHEC MOD / Y PUIS X AU PROCHAIN LANCEMENT"};
    static int last=-1;
    if(last!=i){
        box02(0,0,1920,1080,BG05);box02(160,220,12,108,MINT);
        label02(208,220,15,ICE,"TRIFORGE");
        label02(210,390,5,SOFT,"SWITCH 2   /   SOLO   /   0.4");
        label02(210,525,6,i?WARN:MINT,msg[i]);
        if(i) {
            label02(210,655,5,ICE,i==1?"VERIFIER /SWITCH/TRIFORGE/ZELDA3_ASSETS.DAT":"VOIR /SWITCH/TRIFORGE/LOGS/MONO.TXT");
            label02(210,822,5,MINT,"+   QUITTER");
        }
        if(egl05)for(int j=0;j<1920*1080;j++)pixels02[j]=tf_rgb(pixels02[j]);
        last=i;
    }
    int ret=tf_show(pixels02,1);if(!egl05&&!i)memset(pixels02,0,1920*1080*4);return ret;
}
#ifndef TF_SIM
static AudioOutBuffer tf_buffers[4];
static unsigned tf_busy;
static int tf_sound;
static unsigned char tf_pcm[4][4096] __attribute__((aligned(4096)));
static void tf_audio(void *pcm){
    if(!tf_sound){
        tf_sound=-1;
        if(R_FAILED(audoutInitialize())){puts("Audio unavailable");return;}
        if(R_FAILED(audoutStartAudioOut())){audoutExit();puts("Audio start failed");return;}
        tf_sound=1;
    }
    if(tf_sound<0)return;
    for(int i=0;i<4&&tf_busy;i++){
        AudioOutBuffer *released=NULL;u32 n=0;
        if(R_FAILED(audoutWaitPlayFinish(&released,&n,0))||!n)break;
        for(int j=0;j<4;j++)if(released==tf_buffers+j)tf_busy&=~(1u<<j);
    }
    for(int i=0;i<4;i++)if(!(tf_busy&(1u<<i))){
        memcpy(tf_pcm[i],pcm,3200);
        tf_buffers[i]=(AudioOutBuffer){.buffer=tf_pcm[i],.buffer_size=4096,.data_size=3200};
        if(R_SUCCEEDED(audoutAppendAudioOutBuffer(tf_buffers+i)))tf_busy|=1u<<i;
        break;
    }
}
#endif
#define TF_SAVE TD_DIR "sram.dat"
#define TF_BAK TD_DIR "sram.bak"
#define TF_TMP TD_DIR "sram.tmp"
static long tf_read(int id,void *data,int size){
    const char *path[]={TD_DIR "zelda3_assets.dat",TD_DIR "zelda3_assets.tables",TF_SAVE,TD_DIR "link.zspr",TD_DIR "butin.tf",
        TD_DIR "mods/Sprint.dll", TD_DIR "mods/Rayon.dll", TD_DIR "mods/Nage.dll",
        TD_DIR "mods/Reserve.dll", TD_DIR "mods/Perso.dll"};
    FILE *f=fopen(path[id],"rb");
    if(!f&&id==2&&errno==ENOENT)f=fopen(TF_BAK,"rb");
    if(!f)return errno==ENOENT?0:-1;
    long n=fseek(f,0,SEEK_END)?-1:ftell(f);
    if(n<=0)n=-1;
    if(data&&(n!=size||fseek(f,0,SEEK_SET)||fread(data,1,size,f)!=(size_t)size))n=-1;
    fclose(f);return n;
}
static int tf_store(void *data){
    FILE *f=fopen(TF_TMP,"wb");if(!f)return -1;
    int ok=fwrite(data,1,8192,f)==8192;
    if(fclose(f)||!ok)return -1;
    struct stat st;
    if(stat(TF_SAVE,&st)==0){
        if(st.st_size!=8192)return -1;
        if(remove(TF_BAK)&&errno!=ENOENT)return -1;
        if(rename(TF_SAVE,TF_BAK))return -1;
    }else if(errno!=ENOENT)return -1;
    if(rename(TF_TMP,TF_SAVE)){rename(TF_BAK,TF_SAVE);return -1;}
    return 8192;
}
static int tf_input(int error){
    PkfInput in={0};pkf_poll(&in);
    unsigned b=in.buttons_held;
    if(in.applet_quit||(b&0x4c0)==0x4c0||(error&&(in.buttons_down&1024)))return -1;
    if(in.stick_lx>12500)b|=1<<14;
    if(in.stick_lx<-12500)b|=1<<12;
    if(in.stick_ly>12500)b|=1<<13;
    if(in.stick_ly<-12500)b|=1<<15;
    static const int bit[]={8,0,9,1,-1,-1,10,11,-1,-1,3,2,6,4,7,5};
    int result=0;
    for(int i=0;i<16;i++)if(bit[i]>=0&&(b&(1u<<i)))result|=1<<bit[i];
    return result|((b&512)?4096:0)|((b&256)?8192:0);
}
#include "pause.h"
#include "rules.h"
#include "mods.h"
#include "options.h"
int64_t tf_call(int op,int a,int b,int c,void *data){
    (void)c;
    switch(op){
    case 0:{
        char why[256]={0};
        int64_t rc=pkf_video_init(1920,1080,1,why,sizeof why);
        if(rc==1&&!setup_tf()){pkf_video_exit();rc=pkf_video_init(1920,1080,0,why,sizeof why);}
        printf("Video %lld %s\n",(long long)rc,why);
        if(rc<0)return -1;
        egl05=rc==1; pixels02=calloc(1920*1080,4);
        if(!pixels02){pkf_video_exit();return -1;}
        return 0;}
    case 1:return tf_read(a,NULL,0);
    case 2:return tf_read(a,data,b);
    case 3:return a==8192?tf_store(data):-1;
    case 4:return tf_input(a);
    case 5:return tf_show(data,0);
    case 6:
#ifndef TF_SIM
        tf_audio(data);
#endif
        return 0;
    case 11:if(hd_flags)hd_setup();return hd_prog?hd_flags:0;
    case 12:hd_upload(a,data);return 0;
    case 13:return hd_menu(1,a);
    case 14:return rules04;
    case 10:return tf_mod_mask;
    case 9:return tf_options();
    case 7:return tf_status(a);
    case 8:
#ifndef TF_SIM
        if(tf_sound==1){audoutStopAudioOut();audoutExit();}
#endif
        if(hd_tex)qDeleteTextures(1,&hd_tex);
        if(hd_prog)qDeleteProgram(hd_prog);
        if(egl05){qDeleteTextures(2,tex05);qDeleteProgram(quad05);}
        pkf_video_exit();free(pixels02);return 0;
    }
    return -1;
}
