using System;
using System.IO;
using System.Runtime.InteropServices;
using Triforge.ZeldaGame;
using Triforge.Snes;

internal static unsafe class Program {
    [DllImport("pkfhost", EntryPoint="tf_call")]
    static extern long Call(int op,int a=0,int b=0,int c=0,IntPtr data=default);
    static byte[] Read(int file) {
        long n=Call(1,file);
        Console.WriteLine($"File {file} length {n}");
        if(n==0 && file!=0)return null;
        if(n<=0||n>33554432||(file==2&&n!=8192))throw new InvalidDataException($"File {file}");
        byte[] data=new byte[n];
        fixed(byte* p=data)if(Call(2,file,data.Length,0,(IntPtr)p)!=n) throw new IOException("SD read");
        return data;
    }
    static bool failed;
    static void Save(byte[] data){
        fixed(byte* p=data)if(Call(3,8192,0,0,(IntPtr)p)!=8192) {
            failed=true;
            throw new IOException("SRAM write");
        }
        Console.WriteLine("SRAM saved");
    }
    static int Main(){
        int stage=1;
        Console.WriteLine("Triforge Switch 0.4");
        if(Call(0)<0){Console.WriteLine("Video unavailable");return 1;}
        try{
            int code=(int)Call(9);
            if(code<0)return 0;
            Call(7,0);
            int width=Options.Apply(code);
            if((code>>12)==100){stage=7;Options.Custom(Read(4));stage=1;}
            Console.WriteLine($"TF04 options={code} width={width} seed={code>>12}");
            Assets.LoadBytes(Read(0));
            stage=2;
            VersionTables.LoadBytes(Read(1));
            Rules.Apply((int)Call(14));
            stage=3;
            Config.Instance.AudioFreq=48000;
            Assets.LoadLinkGraphics(null);
            if((code&1024)!=0){
                stage=6;
                var sprite=Read(3);
                if(sprite==null||!Assets.ParseLinkGraphics(sprite))throw new InvalidDataException("link.zspr");
                stage=3;
            }
            LoadGfx.InitializeStaticTilesetData();
            ZeldaRtl.Initialize();
            ZeldaRtl.Env.ppu.SetOwnSides(Config.Instance.ExtendedAspectRatio);
            int render=Ppu.kPpuRenderFlags_NewRenderer;
            if(Config.Instance.NoSpriteLimits)render|=Ppu.kPpuRenderFlags_NoSpriteLimits;
            var name=TypeHelpers.FindIndexInMemblk(Assets.kDialogueMap(0),0);
            if(name.ptr!=null){
                var lang=System.Text.Encoding.UTF8.GetString(name.ptr,name.offset,name.size);
                if(lang!="us")ZeldaRtl.ZeldaSetLanguage(lang);
                DialogueAlphabets.Language=lang;
                Console.WriteLine("Language "+lang);
            }
            stage=4;
            ZeldaRtl.Store=Save;
            var save=Read(2);
            if(save!=null)ZeldaRtl.LoadSave(save);
            stage=8;
            int mods=(int)Call(10);
            if(mods!=0)Mods.Start(mods,Read);
            var scene=new Scene(width);scene.Set((int)Call(11));
            ZeldaRtl.GameSnapshot snap=null;
            var pixels=new byte[width*224*4];
            var samples=new short[1600];
            stage=5;
            for(int frame=0;;frame++){
                int pad=(int)Call(4);
                if(pad<0)break;
                if((pad&4096)!=0){
                    int action=(int)Call(13,snap==null?0:1);
                    if(action<0)break;
                    if(action==1)snap=ZeldaRtl.CaptureState();
                    if(action==2&&snap!=null){
                        // Loading a training checkpoint must not undo newer file saves on exit.
                        var persistent=(byte[])ZeldaRtl.Env.sram.Clone();
                        try{ZeldaRtl.RestoreState(snap);}
                        finally{Array.Copy(persistent,ZeldaRtl.Env.sram,8192);}
                    }
                    scene.Set((int)Call(11));continue;
                }
                ZeldaRtl.RunFrame(pad&4095);
                if(ZeldaRtl.RunFrameExceptionCount!=0)throw ZeldaRtl.LastRunFrameException;
                ZeldaRtl.MoveView();
                bool hd=false;
                try{hd=scene.Begin();}
                catch(Exception e){Console.WriteLine("HD begin "+e);scene.Set(0);ZeldaRtl.Env.ppu.enhCapture=false;}
                try{ZeldaRtl.DrawPpuFrame(pixels,width*4,render);}
                catch(Exception e) when(hd){
                    Console.WriteLine("HD draw "+e);scene.Set(0);hd=false;
                    ZeldaRtl.Env.ppu.enhCapture=false;
                    ZeldaRtl.DrawPpuFrame(pixels,width*4,render);
                }
                if(hd)try{
                    if(scene.Build(pixels,frame))fixed(byte* map=scene.packet)Call(12,width,0,0,(IntPtr)map);
                }catch(Exception e){Console.WriteLine("HD scene "+e);scene.Set(0);}
                Audio.ZeldaRenderAudio(samples,800,2);
                fixed(short* a=samples)Call(6,0,0,0,(IntPtr)a);
                fixed(byte* p=pixels)if(Call(5,0,0,0,(IntPtr)p)<0)throw new IOException("Display");
                if(frame==0||frame==300)Console.WriteLine($"Frame {frame} module {Ram.main_module_index}");
            }
            stage=4;
            if(ZeldaRtl.SramChanged) ZeldaRtl.ZeldaWriteSram();
            return 0;
        }catch(Exception e){
            Console.WriteLine($"Stage {stage} {e}");
            while(Call(4,1)>=0 && Call(7,failed?4:stage)>=0){}
            return 1;
        }finally{Call(8);}
    }
}
