using System;
using Triforge.ZeldaGame;
using Triforge.Presentation.Hd;
using H=Triforge.Presentation.Hd.HdScene;

internal sealed class Scene {
    readonly int w;
    // 4 vec4s followed by an RGBA8 scene map. Kept for the whole session.
    public readonly byte[] packet;
    int flags,place=-1;
    float cx,cy;
    public Scene(int width){w=width;packet=new byte[64+w*224*4];}
    public void Set(int f){
        flags=f;place=-1;
        OamOwners.Track=(f&140)!=0;
        var cfg=Config.Instance;
        cfg.EnhWater=(f&1)!=0;
        cfg.EnhReflections=(f&2)!=0;
        cfg.EnhLights=cfg.EnhAmbience=(f&4)!=0;
        cfg.EnhShadows=(f&8)!=0;
        // Keep SNES weather and colour math, then layer the port's effects on top.
        Console.WriteLine("HD flags "+flags);
    }
    public bool Begin(){
        var p=ZeldaRtl.Env.ppu;
        p.enhNoMath=false;
        p.enhCapture=flags!=0&&Ram.main_module_index!=14&&H.InWorld()&&!ZeldaRtl.DungeonMapShown;
        SpriteFires.Mark(p,p.enhCapture&&(flags&132)!=0);
        return p.enhCapture;
    }
    void Spot(int x,int y,int rx,int ry,int channel,int power){
        for(int j=Math.Max(0,y-ry);j<=Math.Min(y+ry,223);j++){
            float v=(float)(j-y)/ry;
            for(int i=Math.Max(0,x-rx);i<=Math.Min(x+rx,w-1);i++){
                float u=(float)(i-x)/rx,weight=1-v*v-u*u;
                if(weight<=0)continue;
                int at=64+4*(j*w+i)+channel;
                packet[at]=Math.Max(packet[at],(byte)(power*weight*weight));
            }
        }
    }
    public bool Build(byte[] pixels,int frame){
        var p=ZeldaRtl.Env.ppu;
        if(!p.enhCapture||p.enhFade<0.01f)return false;
        H.Update(p,224,frame,pixels,4*w,1,(flags&1)!=0,true,(flags&8)!=0,(flags&2)!=0,(flags&256)!=0);
        if(H.Width!=w||H.Spotlight)return false;
        Array.Clear(packet,64,packet.Length-64);
        var u=System.Runtime.InteropServices.MemoryMarshal.Cast<byte,float>(packet.AsSpan(0,64));
        u[0]=flags;u[1]=(frame%216000)/60f;u[2]=H.DriftLeft;u[3]=H.DriftTop;
        u[4]=H.LightX;u[5]=H.LightY;u[6]=H.FaceX;u[7]=H.FaceY;
        u[8]=H.Outdoors?1:0;u[9]=H.DarkWorld?1:0;u[10]=H.Raining&&!H.Sheltered?1:0;u[11]=H.DarkRoom?H.LightR2:0;
        if(place!=H.Place||Math.Abs(cx-H.WorldLeft)>5||Math.Abs(cy-H.WorldTop)>5){cx=H.WorldLeft;cy=H.WorldTop;}
        place=H.Place;cx+=(H.WorldLeft-cx)*0.63f;cy+=(H.WorldTop-cy)*0.63f;
        u[12]=cx-H.WorldLeft;u[13]=cy-H.WorldTop;u[14]=p.enhFade*(1-Math.Clamp(p.enhWhite,0,1));u[15]=H.Flicker;
        int ground=H.WaterOnBg1?0:1, fires=0;
        for(int y=0;y<224;y++){
            int wx=(int)MathF.Floor(H.Rows[2*y]),ty=((int)MathF.Floor(H.Rows[2*y+1])>>3)-H.TileTop;
            int start=y*p.roomWidth+p.roomSide-p.extraLeftRight;
            for(int x=0;x<w;x++){
                int a=64+(y*w+x)*4, layer=p.EnhLayer(start+x);
                if(layer==2||layer==15||x<H.DrawnFrom||x>=H.DrawnTo){packet[a]=1;continue;}
                bool obj=layer is 4 or 6 or 8;
                if(obj)packet[a]=4;
                int tx=((wx+x)>>3)-H.TileLeft;
                uint tile=(uint)tx<H.TileColumns&&(uint)ty<H.TileRows?H.Tiles[ty*H.TileColumns+tx]:0;
                if(!obj){
                    if(H.HasWater&&(layer==ground||layer==5)&&(tile&255) is 1 or 2)packet[a]=2;
                    else if(H.HasIce&&(tile&0xf0000)!=0)packet[a]=8;
                }
                if((flags&132)!=0&&fires<24&&packet[a+3]<120){
                    int j=a-64;
                    bool flame=layer==8||(!obj&&H.Indoors&&(tile&0xff00)==0&&pixels[j+2]>225&&pixels[j+1]>112&&pixels[j+1]<230&&pixels[j]<82);
                    if(flame){Spot(x,y,25,26,3,242);fires++;}
                }
            }
        }
        if((flags&8)!=0){
            foreach(var s in H.Shadows)Spot((int)s.X,(int)s.Y,11,5,1,206);
            Spot((int)H.LightX,(int)H.LightY+11,12,5,1,192);
        }
        if((flags&4)!=0)foreach(var v in H.Windows)Spot((int)v.X,(int)v.Y,29,44,3,180);
        if((flags&2)!=0)foreach(var m in H.Mirrors){
            for(int dy=1;dy<=m.Height;dy++){
                int src=m.Feet-dy+1,dst=m.Feet+dy;
                if((uint)src>=224||(uint)dst>=224)continue;
                for(int x=Math.Max(0,m.Left);x<Math.Min(w,m.Right);x++)
                    if(packet[64+(src*w+x)*4]==4)packet[66+(dst*w+x)*4]=(byte)(src+1);
            }
        }
        return true;
    }
}
