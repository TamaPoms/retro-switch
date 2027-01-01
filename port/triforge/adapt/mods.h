#pragma once
#define TF_MODS TD_DIR "mods03.txt"
static int tf_mod_mask,tf_found;
static void tf_scan_mods(void){
    tf_found=0;
    for(int i=0;i<5;i++){
        long size=tf_read(5+i,NULL,0);
        if(size>0&&size<=4194304)tf_found|=1<<i;
    }
    int value=0;
    FILE *f=fopen(TF_MODS,"r");
    if(f){if(fscanf(f,"TF03 %d",&value)!=1)value=0;fclose(f);}
    tf_mod_mask=value&tf_found&15;  // custom DLL requires explicit opt-in on each run
}
static int tf_write_mods(void){
    FILE *f=fopen(TF_MODS,"w");
    if(!f)return 0;
    int ok=fprintf(f,"TF03 %d\n",tf_mod_mask&15)>0;
    return fclose(f)==0&&ok;
}
static void tf_mod_page(int item){
    static const char *names[]={"SPRINT","RAYON","NAGE","RESERVE","PERSO.DLL"};
    static const char *desc[]={
        "COURIR SANS BOTTES. LES CHOCS GARDENT LEURS LIMITES.",
        "RAYON DES LA PREMIERE EPEE MEME AVEC DES COEURS EN MOINS.",
        "UTILISER L EPEE EN NAGEANT.",
        "FLECHES ET BOMBES INEPUISABLES.",
        "DLL DE CONFIANCE UNIQUEMENT. A REACTIVER A CHAQUE LANCEMENT."
    };
    box02(0,0,1920,1080,BG05);box02(110,80,10,86,MINT);
    label02(156,80,12,ICE,"MODS SOLO");
    label02(1220,112,4,MINT,"TRIFORGE.API   /   14.47");
    label02(110,219,4,SOFT,"/SWITCH/TRIFORGE/MODS/");
    for(int i=0;i<5;i++){
        int y=285+i*99,ok=tf_found&(1<<i),on=tf_mod_mask&(1<<i);
        box02(110,y,1700,89,i==item?TD_RGB(34,75,90):PANEL);
        if(i==item)box02(110,y,8,89,MINT);
        label02(152,y+27,5,ok?ICE:SOFT,names[i]);
        label02(1480,y+27,5,ok?(on?MINT:SOFT):WARN,ok?(on?"ACTIF":"INACTIF"):"ABSENT");
    }
    label02(110,811,4,item==4?WARN:ICE,desc[item]);
    box02(110,894,1700,2,PANEL);
    label02(110,942,4,SOFT,"A  ACTIVER / DESACTIVER     X  TOUT COUPER     B  RETOUR");
    label02(1570,936,5,MINT,"+ JOUER");
    if(egl05)for(int j=0;j<1920*1080;j++)pixels02[j]=tf_rgb(pixels02[j]);
}
