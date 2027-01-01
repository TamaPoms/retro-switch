#pragma once
#define RULE_FILE TD_DIR "regles04.txt"
static int rules04;
static void rules_load(void){
    FILE *f=fopen(RULE_FILE,"r");int value;
    if(f){if(fscanf(f,"TF04 %d",&value)==1&&value>=0&&(value>>12)<=99)rules04=value;fclose(f);}
}
static void rules_draw(int slot){
    static const char *names[]={"BOURSE 9999","BOMBES MULTIPLES","MAX EN JAUNE","ANNULER LE VOL","LIRE AVEC A","COUPE LARGE",
        "GARDER LE MEILLEUR","LINK GAUCHER","MIROIR DOUBLE","ARMURES EN ORDRE","DONS DE 100 RUBIS","COFFRES"};
    static const char *notes[]={
    "LA BOURSE PEUT CONTENIR 9999 RUBIS.",
    "PERMET DE POSER PLUSIEURS BOMBES A LA FOIS.",
    "LES COMPTEURS PLEINS APPARAISSENT EN JAUNE.",
    "X FERME LA CARTE DE LA FLUTE SANS PARTIR.",
    "A LIT LES INSCRIPTIONS SI TU POSSEDES LE LIVRE.",
    "L EPEE COUPE AUSSI SUR LES COTES.",
    "EVITE DE REMPLACER UN BON OBJET PAR UN MOINS BON.",
    "LE HEROS GARDE SON EPEE A GAUCHE QUAND IL REGARDE A DROITE.",
    "VOYAGE DANS LES DEUX SENS APRES AGAHNIM.",
    "LA PREMIERE ARMURE EST BLEUE ET LA SUIVANTE ROUGE.",
    "ACCELERE LES DONS A LA FEE DE L ETANG.",
    "L / R  01-99 MELANGE LES CONSOMMABLES. GARDER LE MEME NUMERO."};
    box02(0,0,1920,1080,BG05);box02(110,80,10,86,MINT);
    label02(156,80,11,ICE,"REGLES SOLO");
    label02(110,220,4,SOFT,"01  /  CONFORT");
    label02(990,220,4,SOFT,"02  /  AVENTURE");
    char seed[16];snprintf(seed,sizeof seed,"%02d",rules04>>12);
    for(int i=0;i<12;i++){
        int x=i<6?110:990,y=286+80*(i%6),on=i==11?rules04>>12:(rules04>>i)&1;
        const char *v=i==11?(on?seed:"NORMAL"):(on?"OUI":"NON");
        box02(x,y,820,70,i==slot?TD_RGB(34,75,90):PANEL);
        if(i==slot)box02(x,y,8,70,MINT);
        label02(x+28,y+20,4,ICE,names[i]);
        label02(x+790-24*(int)strlen(v),y+20,4,on?MINT:SOFT,v);
    }
    label02(110,809,4,ICE,notes[slot]);
    box02(110,894,1700,2,PANEL);
    label02(110,942,4,SOFT,"A  MODIFIER    X  TOUT COUPER    B  RETOUR    +  VALIDER");
    if(egl05)for(int j=0;j<1920*1080;j++)pixels02[j]=tf_rgb(pixels02[j]);
}
static int rules_menu(void){
    int slot=0,dirty=1,prev=0xffff,original=rules04;
    for(;;){
        if(dirty)rules_draw(slot);
        dirty=0;
        if(tf_show(pixels02,1)<0)return -1;
        int pad=tf_input(0);if(pad<0)return -1;
        int down=pad&~prev;prev=pad;
        if(!down)continue;
        dirty=1;
        if(down&(1|8|8192))break;
        if(down&512)rules04=0;
        else if(down&16)slot=(slot+11)%12;
        else if(down&32)slot=(slot+1)%12;
        else if(down&192)slot=(slot+6)%12;
        else if(slot==11&&(down&(256|1024|2048)))
            rules04=(rules04&2047)|((((rules04>>12)+(down&1024?99:1))%100)<<12);
        else if(down&256)rules04^=1<<slot;
    }
    if(original!=rules04){
        FILE *f=fopen(RULE_FILE,"w");
        if(f){fprintf(f,"TF04 %d\n",rules04);fclose(f);}
        else puts("Rules write failed");
    }
    return 0;
}
