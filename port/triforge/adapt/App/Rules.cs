using System;
using Triforge.ZeldaGame;
using static Triforge.ZeldaGame.Features;
internal static class Rules {
    internal static void Apply(int code){
        uint[] flags={ kFeatures0_CarryMoreRupees,kFeatures0_MoreActiveBombs,kFeatures0_ShowMaxItemsInYellow,
            kFeatures0_CancelBirdTravel,kFeatures0_AutomaticTranslation,kFeatures0_SwordCutsWide,
            kFeatures0_KeepBetterItems,kFeatures0_LeftHanded,kFeatures0_MirrorToDarkworld|kFeatures0_MirrorAfterAgahnim,
            kFeatures0_MailsInOrder,kFeatures0_PondBigGifts };
        for(int i=0;i<flags.Length;i++)if((code&(1<<i))!=0)Config.Instance.Features0|=flags[i];
        ZeldaRtl.g_wanted_zelda_features=Config.Instance.Features0;
        int seed=code>>12;
        if(seed==0)return;
        const int id=Assets.kDungeonRoomChests_idx;
        var data=Assets.GetAssetPtr(id);
        int start=Assets.GetAssetOffset(id),size=(int)Assets.GetAssetSize(id);
        int n=Mix(data.AsSpan(start,size),seed);
        Console.WriteLine($"Chest seed {seed}, pool {n}");
    }
    public static int Mix(Span<byte> table,int seed){
        if(seed<1||seed>99||table.Length%3!=0)return 0;
        var indexes=new int[table.Length/3];int count=0;
        for(int i=2;i<table.Length;i+=3){
            if((table[i-1]&128)!=0)continue;
            if(table[i] is 0x27 or 0x28 or 0x31 or 0x34 or 0x35 or 0x36 or 0x40 or 0x41 or 0x42 or 0x43 or 0x44 or 0x45 or 0x46 or 0x47)
                indexes[count++]=i;
        }
        uint state=0x44fa1u+(uint)seed;
        for(int i=count-1;i>0;i--){
            state=unchecked(state*1664525u+1013904223u);
            int a=indexes[i],b=indexes[(state>>8)%(i+1)];
            byte tmp=table[a];table[a]=table[b];table[b]=tmp;
        }
        return count;
    }
}
