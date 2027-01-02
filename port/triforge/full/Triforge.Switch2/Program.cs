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
            Environment.SetEnvironmentVariable("TRIFORGE_NO_WARMUP", "1");  // (the code warmup off: build_full.sh)
            Directory.CreateDirectory(Root + "Profile");
            var args = new System.Collections.Generic.List<string> { "--profile", Root + "Profile", "--assets", Root + "zelda3_assets.dat" };
            // The menus' language: French, unless language.txt beside the game names another (en: English, or de, es, ru...)
            string code = "fr";
            try { code = File.ReadAllText(Root + "language.txt").Trim().ToLowerInvariant(); }
            catch (IOException) { }
            string po = Path.Combine(AppContext.BaseDirectory, "Languages", code + ".po");
            if (code != "en" && File.Exists(po))
                args.AddRange(new[] { "--language", po });
            Console.WriteLine($"Triforge: menus in {(args.Contains("--language") ? code : "en")}");
            // the mods' texts in that language too (Retro Switch's translation, ModWords): the one built in, then the card's
            // (ModLanguages/<code>.po beside the game, sent by Retro Switch with the mods: newer than the build's)
            if (code != "en")
                Presentation.Ui.ModWords.Load(Path.Combine(AppContext.BaseDirectory, "ModLanguages", code + ".po"), Root + "ModLanguages/" + code + ".po");
            LaunchArgs.Use(args);
            SystemCulture.Settle(LaunchArgs.Get("TF_CULTURE"));
            Presentation.Input.SdlLibrary.KnownTo(typeof(TriforgeEngine).Assembly);
            ProgramRun.Read(args.ToArray());
            CrashReport.Watch();
            // (the file as given, if the game's own reading of the path missed it)
            if (!File.Exists(ZeldaGame.GameFolders.AssetsFile) && File.Exists(Root + "zelda3_assets.dat"))
                ZeldaGame.GameFolders.UseAssets(Root + "zelda3_assets.dat");
            if (!ZeldaGame.GameFolders.Chosen || !File.Exists(ZeldaGame.GameFolders.AssetsFile))
            {
                Console.WriteLine($"Triforge: no game data ({Root}zelda3_assets.dat): add your ROM with Retro Switch on the PC");
                Console.WriteLine($"Triforge:   profile chosen {ZeldaGame.GameFolders.Chosen} ({ZeldaGame.GameFolders.Profile}), data "
                                  + $"{ZeldaGame.GameFolders.AssetsFile}: {File.Exists(ZeldaGame.GameFolders.AssetsFile)}, "
                                  + $"as given: {File.Exists(Root + "zelda3_assets.dat")}");
                try
                {
                    foreach (string f in Directory.EnumerateFileSystemEntries(Root))
                        Console.WriteLine("Triforge:   there: " + f);
                }
                catch (Exception e) { Console.WriteLine("Triforge:   the folder not read: " + e.Message); }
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
