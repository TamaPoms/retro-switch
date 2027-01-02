using System;
using System.IO;
using Triforge.RomData;
try {
    var rom=new Rom(File.ReadAllBytes(args[0]));
    if (rom.Version?.Supported!=true) throw new InvalidDataException("ROM non reconnue ou version incompatible.");
    Console.WriteLine(rom.Version.Label);
    var data=GameDataBuilder.Build(rom);
    var tables=GameDataBuilder.BuildTables(rom);
    Directory.CreateDirectory(args[1]);
    string path=Path.Combine(args[1],"zelda3_assets.dat");
    File.WriteAllBytes(path+".tmp",data);
    string other=Path.ChangeExtension(path,".tables");
    if(tables!=null) File.WriteAllBytes(other,tables);
    else if(File.Exists(other)) File.Delete(other);
    File.Move(path+".tmp",path,true);
    Console.WriteLine($"Données prêtes ({data.Length} octets)");
    return 0;
} catch(Exception e){Console.Error.WriteLine(e.Message);return 1;}
