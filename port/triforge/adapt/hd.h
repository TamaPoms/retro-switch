#pragma once
#include "glsl.h"
static unsigned hd_prog,hd_tex;
static int hd_pending,hd_flags=511,hd_init_done,hd_prev=-1;
static int hd_uniform;
static void hd_setup(void){
    if(hd_init_done||!egl05)return;
    hd_init_done=1;
    hd_prog=program05(vert05,frag04);
    if(!hd_prog){puts("HD unavailable, classic renderer");return;}
    qUseProgram(hd_prog);
    qUniform1i(qGetUniformLocation(hd_prog,"img"),0);
    qUniform1i(qGetUniformLocation(hd_prog,"scene"),1);
    hd_uniform=qGetUniformLocation(hd_prog,"u[0]");
    qGenTextures(1,&hd_tex);
    qActiveTexture(0x84C1);
    qBindTexture(TEX05,hd_tex);
    qTexParameteri(TEX05,0x2801,0x2600);qTexParameteri(TEX05,0x2800,0x2600);
    qTexImage2D(TEX05,0,RGBA05,tf_width,224,0,RGBA05,0x1401,NULL);
    qActiveTexture(0x84C0);
    qUseProgram(quad05);
    if(qGetError()||hd_uniform<0){qDeleteProgram(hd_prog);hd_prog=0;puts("HD init failed");}
}
static void hd_upload(int w,void *data){
    if(!hd_prog||w!=tf_width||!data)return;
    float uniforms[16];memcpy(uniforms,data,sizeof uniforms);
    qUseProgram(hd_prog);
    qUniform4fv(hd_uniform,4,uniforms);
    qActiveTexture(0x84C1);
    qBindTexture(TEX05,hd_tex);
    qTexSubImage2D(TEX05,0,0,0,w,224,RGBA05,0x1401,(uint8_t*)data+64);
    qActiveTexture(0x84C0);
    hd_pending=1;
}
