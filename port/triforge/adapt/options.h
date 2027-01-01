#pragma once
#define TF_PREFS TD_DIR "options02.txt"
#define TF_DEFAULT 0x1bf
static int tf_load_options(void){
    FILE *f=fopen(TF_PREFS,"r");int value=0;
    if(!f)return TF_DEFAULT;
    int ok=fscanf(f,"TF02 %d",&value);fclose(f);
    return ok==1&&value>=0&&(value>>12)<=100&&!(value&2048)?value:TF_DEFAULT;
}
static void tf_draw_options(int item,int code,int sprite,int warning){
    static const char *names[]={
        "FORMAT ECRAN","OBJETS AVEC L/R","RAMASSER A L EPEE","POTS A L EPEE","VIRAGES EN COURSE","PASSER L INTRO",
        "COUPER BIP DE VIE","FLASHES ATTENUES","CORRECTIFS","MONDE OUVERT","SPRITE LINK.ZSPR","BUTIN ENNEMI"
    };
    static const char *notes[]={
        "16/9   LE JEU DESSINE PLUS DE DECOR SUR LES COTES.",
        "MAINTENIR L OU R POUR AFFICHER LA BARRE DES OBJETS.",
        "UN COUP D EPEE PERMET DE RECUPERER LE BUTIN.",
        "LA PREMIERE EPEE PEUT DEJA BRISER LES POTS.",
        "CHANGER DE DIRECTION PENDANT UNE COURSE AVEC LES BOTTES.",
        "APPUYER SUR UNE TOUCHE POUR ECOURTER L INTRO.",
        "DESACTIVE LE SIGNAL SONORE QUAND IL RESTE PEU DE VIE.",
        "REDUIT LES ECLAIRS LUMINEUX DU JEU.",
        "CORRIGE DES BUGS ET GARDE LES OBJETS PORTES VISIBLES.",
        "EXPERIMENTAL / REDUIT LES TRANSITIONS ENTRE ZONES VOISINES.",
        "PLACER LINK.ZSPR DANS /SWITCH/TRIFORGE SUR LA CARTE SD.",
        "L OU R   01-99 MELANGE / PERSO LIT BUTIN.TF."
    };
    box02(0,0,1920,1080,BG05);box02(110,80,10,86,MINT);
    label02(156,80,12,ICE,"TRIFORGE");
    label02(1250,112,4,MINT,"SWITCH 2   /   SOLO  0.4");
    label02(110,224,4,SOFT,"01   /   AFFICHAGE ET COMMANDES");
    label02(990,224,4,SOFT,"02   /   CONFORT ET MODS");
    char seed[12];snprintf(seed,sizeof seed,"%02d",code>>12);
    for(int i=0;i<12;i++){
        int x=i<6?110:990,y=286+80*(i%6),on=(code>>i)&1;
        const char *v=on?"OUI":"NON";
        if(i==0)v=on?"16/9":"4/3";
        if(i==10&&!sprite)v="ABSENT";
        if(i==11)v=(code>>12)==100?"PERSO":code>>12?seed:"NORMAL";
        box02(x,y,820,70,i==item?TD_RGB(34,75,90):PANEL);
        if(i==item)box02(x,y,8,70,MINT);
        label02(x+28,y+20,4,ICE,names[i]);
        label02(x+790-24*(int)strlen(v),y+20,4,(i==11?code>>12:on)?MINT:SOFT,v);
    }
    label02(110,809,4,warning?WARN:ICE,warning?"REGLAGES NON ENREGISTRES. + POUR CONTINUER.":notes[item]);
    box02(110,894,1700,2,PANEL);
    label02(110,942,4,SOFT,"A CHOISIR  X DEFAUT  B SORTIR");
    label02(845,942,4,MINT,"ZL REGLES ZR VIDEO");
    label02(1350,942,4,tf_mod_mask?MINT:ICE,"Y MODS");
    label02(1570,936,5,MINT,"+ JOUER");
    if(egl05)for(int j=0;j<1920*1080;j++)pixels02[j]=tf_rgb(pixels02[j]);
}
static int tf_options(void){
    tf_scan_mods();hd_load();rules_load();
    int page=0,slot=0,original=tf_mod_mask;
    int code=tf_load_options(),item=0,dirty=1,warning=0;
    int sprite=tf_read(3,NULL,0)>0;
    if(!sprite)code&=~1024;
    int prev=0;
    for(;;){
        if(dirty){if(page)tf_mod_page(slot);else tf_draw_options(item,code,sprite,warning);}
        dirty=0;
        if(tf_show(pixels02,1)<0)return -1;
        int pad=tf_input(0);
        if(pad<0)return -1;
        int down=pad&~prev;prev=pad;
        if(!down)continue;
        dirty=1;
        if(down&8192){if(rules_menu()<0)return -1;prev=0xffff;continue;}
        if(down&4096){if(hd_menu(0,0)<0)return -1;prev=0;continue;}
        if(down&2){page=!page;continue;}
        if(page&&!(down&8)){
            if(down&1)page=0;
            else if(down&512)tf_mod_mask=0;
            else if(down&16)slot=(slot+4)%5;
            else if(down&32)slot=(slot+1)%5;
            else if((down&256)&&(tf_found&(1<<slot)))tf_mod_mask^=1<<slot;
            continue;
        }
        if(down&1)return -1;
        if(down&8){
            page=0;
            if(!warning&&((original^tf_mod_mask)&15)&&!tf_write_mods()){warning=1;continue;}
            if(!warning&&code!=tf_load_options()){
                FILE *f=fopen(TF_PREFS,"w");
                int ok=f&&fprintf(f,"TF02 %d\n",code)>0;
                if(f&&fclose(f))ok=0;
                if(!ok){warning=1;continue;}
            }
            tf_width=(code&1)?398:256;
            if(egl05){
                qBindTexture(TEX05,tex05[0]);
                qTexImage2D(TEX05,0,RGBA05,tf_width,224,0,RGBA05,0x1401,NULL);
                if(qGetError()!=0){puts("Game texture failed");return -1;}
            }
            do{if(tf_show(pixels02,1)<0)return -1;pad=tf_input(0);if(pad<0)return -1;}while(pad&8);
            return code;
        }
        warning=0;
        if(down&512)code=TF_DEFAULT;
        else if(down&16)item=(item+11)%12;
        else if(down&32)item=(item+1)%12;
        else if(down&192)item=(item+6)%12;
        else if(item==11&&(down&(256|1024|2048))){
            int seed=((code>>12)+(down&1024?100:1))%101;
            code=(code&2047)|(seed<<12);
        }else if((down&256)&&(item!=10||sprite))code^=1<<item;
    }
}
