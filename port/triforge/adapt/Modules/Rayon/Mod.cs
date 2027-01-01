using Triforge.Api;
public sealed class Rayon : Mod {
    public override string Id=>"TamaRayon";
    public override string Name=>"Rayon";
    public override System.Version Version=>new(1,0,0);
    public override string Author=>"Tama";
    public override string Description=>"Switch 2 solo / Rayon";
    public override void LoadServer(ModServer server){}
    public override void Load(ModContext context){
        var f=Game.Items.Functions;
        f.SwordBeamFrom=1; f.SwordBeamAtAnyHealth=true;
    }
}
