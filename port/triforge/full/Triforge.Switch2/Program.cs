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
            // The folders .NET gives as the user's (the game's own data, settings, caches, temporary files) come from HOME and
            // XDG_*, which nothing sets here: .NET then made "/.local/share" in the romfs, which cannot be written (the first try)
            foreach (var (name, folder) in new[] { ("HOME", "home"), ("XDG_DATA_HOME", "home/data"), ("XDG_CONFIG_HOME", "home/config"),
                                                   ("XDG_CACHE_HOME", "home/cache"), ("TMPDIR", "home/tmp") })
            {
                Directory.CreateDirectory(Root + folder);
                Environment.SetEnvironmentVariable(name, Root + folder);
            }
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
