using Triforge.Api;
public sealed class Reserve : Mod {
    public override string Id=>"TamaReserve";
    public override string Name=>"Reserve";
    public override System.Version Version=>new(1,0,0);
    public override string Author=>"Tama";
    public override string Description=>"Switch 2 solo / Reserve";
    public override void LoadServer(ModServer server){}
    public override void Load(ModContext context){
        var f=Game.Items.Functions;
        f.EndlessBombs=true; f.EndlessArrows=true;
    }
}
