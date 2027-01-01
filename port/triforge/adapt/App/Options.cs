using Triforge.ZeldaGame;
using static Triforge.ZeldaGame.Features;
using Triforge.Snes;

internal static class Options {
    public static int Apply(int code) {
        uint[] flags={
            kFeatures0_ExtendScreen64 | kFeatures0_WidescreenVisualFixes,
            kFeatures0_SwitchLR | kFeatures0_ItemLine,
            kFeatures0_CollectItemsWithSword,
            kFeatures0_BreakPotsWithSword | kFeatures0_PotsWithFirstSword,
            kFeatures0_TurnWhileDashing,
            kFeatures0_SkipIntroOnKeypress,
            kFeatures0_DisableLowHealthBeep,
            kFeatures0_DimFlashes,
            kFeatures0_MiscBugFixes | kFeatures0_CarriedObjectsOnTop,
            kFeatures0_OpenWorld
        };
        uint mask=0;
        for(int i=0;i<flags.Length;i++) if((code&(1<<i))!=0) mask|=flags[i];
        var cfg=Config.Instance;
        cfg.ExtendedAspectRatio=(code&1)!=0?(224*16/9-256)/2:0;
        cfg.WideCamera=true;
        cfg.Features0=ZeldaRtl.g_wanted_zelda_features=mask;
        OriginalGame.Instance.PrizePacks=(code>>12)==100?null:Shuffle(code>>12);
        return 256+2*cfg.ExtendedAspectRatio;
    }
    public static void Custom(byte[] data){
        if(data==null||data.Length!=56)throw new System.IO.InvalidDataException("butin.tf");
        foreach(byte b in data)if(b<0xd8||b>0xe3)throw new System.IO.InvalidDataException("butin.tf");
        OriginalGame.Instance.PrizePacks=data;
    }
    internal static byte[] Shuffle(int seed){
        if(seed==0)return null;
        var packs=new byte[56];
        for(int i=0;i<packs.Length;i++) packs[i]=Sprite.GamePrizeItem(i);
        uint state=(uint)seed;
        for(int i=packs.Length-1;i>0;i--){
            state=unchecked(state*1664525u+1013904223u);
            int k=(int)((state>>8)%(i+1));
            (packs[i],packs[k])=(packs[k],packs[i]);
        }
        return packs;
    }
}
