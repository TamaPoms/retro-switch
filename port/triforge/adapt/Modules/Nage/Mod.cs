using Triforge.Api;
public sealed class Nage : Mod {
    public override string Id=>"TamaNage";
    public override string Name=>"Nage";
    public override System.Version Version=>new(1,0,0);
    public override string Author=>"Tama";
    public override string Description=>"Switch 2 solo / Nage";
    public override void LoadServer(ModServer server){}
    public override void Load(ModContext context){
        var f=Game.Items.Functions;
        f.SwordWhileSwimming=true;
    }
}
