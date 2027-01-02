// Triforge on the Switch 2: the game started as src/Triforge/Program.cs starts it, without the launcher (there is none here)
// and without what a computer alone has (a hidden desktop, the dev panel, one copy at a time). Its profile (saves, settings,
// mods) and its data, zelda3_assets.dat made on the PC by Retro Switch from the player's ROM, are on the card:
//   sdmc:/switch/Triforge/Profile/   sdmc:/switch/Triforge/zelda3_assets.dat
using System;
using System.IO;
using Triforge.Host;

namespace Triforge.Switch2;

internal static class SwitchProgram
{
    private const string Root = "sdmc:/switch/Triforge/";

    private static int Main()
    {
        Console.WriteLine("Triforge for the Switch 2: start");
        try
        {
            Directory.CreateDirectory(Root + "Profile");
            string[] args = { "--profile", Root + "Profile", "--assets", Root + "zelda3_assets.dat" };
            LaunchArgs.Use(args);
            SystemCulture.Settle(LaunchArgs.Get("TF_CULTURE"));
            Presentation.Input.SdlLibrary.KnownTo(typeof(TriforgeEngine).Assembly);
            ProgramRun.Read(args);
            CrashReport.Watch();
            if (!ZeldaGame.GameFolders.Chosen || !File.Exists(ZeldaGame.GameFolders.AssetsFile))
            {
                Console.WriteLine($"Triforge: no game data ({Root}zelda3_assets.dat): add your ROM with Retro Switch on the PC");
                return 2;
            }
            using (var engine = new TriforgeEngine())
                engine.Run();
            Console.WriteLine("Triforge: the game is over");
            return 0;
        }
        catch (Exception e)
        {
            Console.WriteLine("Triforge: stopped by " + e);
            return 1;
        }
    }
}
