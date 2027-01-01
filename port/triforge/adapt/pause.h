#pragma once
#define HD_PREFS TD_DIR "video04.txt"
static void hd_load(void){
    FILE *f=fopen(HD_PREFS,"r");int value;
    if(f){if(fscanf(f,"TF04 %d",&value)==1&&value>=0&&value<=1023)hd_flags=value;fclose(f);}
    hd_prev=hd_flags;
}
static void hd_save(void){
    if(hd_prev==hd_flags)return;
    FILE *f=fopen(HD_PREFS,"w");
    if(!f){puts("Video settings write failed");return;}
    int n=fprintf(f,"TF04 %d\n",hd_flags);
    if(!fclose(f)&&n>0)hd_prev=hd_flags;
}
static void hd_draw(int slot,int live,int saved){
    static const char *names[]={"EAU ET VAGUES","REFLETS","ECLAIRAGE","OMBRES","ATMOSPHERE","COULEURS","CAMERA FLUIDE","HALOS","GLACE","LISSAGE PIXEL","MEMORISER","RESTAURER"};
    static const char *notes[]={
    "VAGUES SUR LES ZONES D EAU DU DECOR.",
    "REFLETS SUR L EAU OU LA GLACE SI CES EFFETS SONT ACTIFS.",
    "LUMIERE CHAUDE AUTOUR DU HEROS ET DES FLAMMES.",
    "OMBRES DOUCES AU SOL SOUS LES PERSONNAGES.",
    "NUAGES / PLUIE / RAYONS DE SOLEIL SELON LA ZONE.",
    "COULEURS PLUS VIVES ET OMBRES FROIDES.",
    "ADOUCIT LE DEFILEMENT DE LA CAMERA.",
    "LUEUR DIFFUSE AUTOUR DES FEUX ET DES FENETRES.",
    "REFLETS ET BRILLANCE SUR LES SOLS GELES.",
    "ADOUCIT LES BORDS DES PIXELS. OFF GARDE LE PIXEL ART NET.",
    "POINT EN MEMOIRE POUR CETTE SESSION. PERDU EN QUITTANT.",
    "REVENIR AU POINT MEMORISE. LA PARTIE ACTUELLE SERA REMPLACEE."};
    box02(0,0,1920,1080,BG05);box02(110,80,10,86,MINT);
    label02(156,80,11,ICE,live?"PAUSE / VIDEO":"VIDEO HD");
    label02(1280,112,4,egl05?MINT:WARN,!egl05?"CPU / SANS EFFETS":hd_init_done&&!hd_prog?"GPU / MODE CLASSIQUE":hd_flags?"GPU / EFFETS ACTIFS":"GPU / CLASSIQUE");
    label02(110,222,4,SOFT,"01  /  DECOR");
    label02(990,222,4,SOFT,"02  /  IMAGE");
    for(int i=0;i<(live?12:10);i++){
        int x=i<5||i==10?110:990,y=286+(i>=10?5:i%5)*80;
        int on=i<10?(hd_flags>>i)&1:saved;
        const char *value=i<10?(on?"OUI":"NON"):i==10?(saved?"REMPLACER":"A"):(saved?"A":"VIDE");
        box02(x,y,820,70,i==slot?TD_RGB(34,75,90):PANEL);
        if(i==slot)box02(x,y,8,70,MINT);
        label02(x+28,y+20,4,ICE,names[i]);
        label02(x+790-24*(int)strlen(value),y+20,4,on?MINT:SOFT,value);
    }
    label02(110,810,4,slot>=10?WARN:ICE,notes[slot]);
    box02(110,894,1700,2,PANEL);
    label02(110,942,4,SOFT,"A  CHOISIR    X  TOUT COUPER    Y  DEFAUT    B  RETOUR");
    label02(1550,942,4,MINT,live?"+ REPRENDRE":"+ VALIDER");
    if(egl05)for(int j=0;j<1920*1080;j++)pixels02[j]=tf_rgb(pixels02[j]);
}
static int hd_menu(int live,int saved){
    int prev=0xffff,slot=0,dirty=1,action=0;
    for(;;){
        if(dirty)hd_draw(slot,live,saved);
        dirty=0;
        if(tf_show(pixels02,1)<0)return -1;
        int pad=tf_input(0);
        if(pad<0)return -1;
        int down=pad&~prev;prev=pad;
        if(!down)continue;
        dirty=1;
        if(down&(1|8|4096))break;
        if(down&512)hd_flags=0;
        else if(down&2)hd_flags=511;
        else if(down&256){
            if(slot<10)hd_flags^=1<<slot;
            else if(slot==10||saved){action=slot-9;break;}
        }else if(down&192)slot=slot>=10?(slot^1):(slot+5)%10;
        else if(down&48){
            int col=slot>=10?slot-10:slot/5,row=slot>=10?5:slot%5,n=live?6:5;
            row=(row+(down&16?n-1:1))%n;
            slot=row==5?10+col:5*col+row;
        }
    }
    hd_save();
    for(;;){
        int pad=tf_input(0);if(pad<0)return -1;
        if(!(pad&(1|8|256|4096)))break;
        if(tf_show(pixels02,1)<0)return -1;
    }
    if(!egl05)memset(pixels02,0,1920*1080*4);
    return action;
}
