using System;
using System.IO;
using System.Runtime.Loader;
using System.Reflection;
using Triforge.Api;
using Triforge.Modding;
using Triforge.ZeldaGame;

internal static class Mods {
    sealed class Plugin : AssemblyLoadContext {
        internal Plugin(string name):base(name,false){}
        protected override Assembly Load(AssemblyName name) =>
            name.Name=="Triforge.Api"?typeof(Mod).Assembly:null;
    }
    static readonly Mod[] active=new Mod[5];
    public static void Start(int mask, Func<int,byte[]> read){
        if(mask==0)return;
        // Only install the item rules. Do not start the desktop UI, network or mod worlds.
        var oldItems=GameHost.Items;
        ModHost.Connect();
        GameHost.ItemFlow=OriginalGame.Instance;GameHost.Enemies=OriginalGame.Instance;
        GameHost.Player=OriginalGame.Instance;GameHost.World=OriginalGame.Instance;
        GameHost.Doors=OriginalGame.Instance;GameHost.Story=OriginalGame.Instance;
        GameHost.Menus=OriginalGame.Instance;GameHost.Events=OriginalGame.Instance;
        GameHost.Sound=OriginalGame.Instance;
        ModHost.Items.PrizePacks=oldItems.PrizePacks;
        for(int i=0;i<active.Length;i++){
            if((mask&(1<<i))==0)continue;
            Console.WriteLine("Loading mod slot "+i);
            var bytes=read(5+i);
            if(bytes==null||bytes.Length>4194304)throw new InvalidDataException("Mod size");
            using var stream=new MemoryStream(bytes,false);
            var asm=new Plugin("SD"+i).LoadFromStream(stream);
            if(!ModApi.IsCompatible(ModApi.BuiltWith(asm))||ModApi.ReachesBeneath(asm).Count!=0)
                throw new InvalidDataException("Triforge.Api mismatch");
            foreach(var t in asm.GetTypes()){
                if(t.IsAbstract||!typeof(Mod).IsAssignableFrom(t))continue;
                if(active[i]!=null)throw new InvalidDataException("Multiple mods per DLL");
                var mod=(Mod)Activator.CreateInstance(t);
                if(mod.Dependencies.Length!=0)throw new InvalidDataException("Dependencies unsupported");
                for(int j=0;j<i;j++)if(active[j]?.Id==mod.Id)throw new InvalidDataException("Duplicate mod");
                mod.Context=new ModContext(mod,"/mods/slot"+i);
                mod.Load(mod.Context);
                active[i]=mod;
                Console.WriteLine("Loaded "+mod.Id+" API "+mod.ApiVersion);
            }
            if(active[i]==null)throw new InvalidDataException("No Mod in assembly");
        }
        foreach(var m in active)if(m!=null)m.LoadContent(m.Context);
        foreach(var m in active)if(m!=null)m.PostLoad(m.Context);
        Console.WriteLine("Mods ready "+mask);
    }
}
