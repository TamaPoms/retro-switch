using Triforge.Api;
public sealed class Sprint : Mod {
    public override string Id=>"TamaSprint";
    public override string Name=>"Sprint";
    public override System.Version Version=>new(1,0,0);
    public override string Author=>"Tama";
    public override string Description=>"Switch 2 solo / Sprint";
    public override void LoadServer(ModServer server){}
    public override void Load(ModContext context){
        var f=Game.Items.Functions;
        f.DashWithoutBoots=true; f.BonksNeedBoots=true;
    }
}
