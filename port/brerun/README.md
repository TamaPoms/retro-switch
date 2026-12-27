# NX2 BreRun, with cheats

[NX2 BreRun](https://github.com/byizmysh/nx2-brerun) (byizmysh, GPL-2.0), its Switch 2 build, with codes and a memory search
added to its in-game menu (**+** and **−** together → **Cheats**) for the games its Direct loader runs. Built by this repository's
GitHub Actions (`.github/workflows/brerun.yml`) and published as a release `brerun-triches-…`; the Retro Switch app installs it
as `/switch/nx2-brerun/nx2-brerun-triches.nro`, beside the player's own NX2 BreRun (same folder: same mods, saves, settings),
and the menu opens it when it's chosen as the Switch 2 tab's « Lanceur ».

- `cheats/br_cheat_vm.cpp`, `.hpp`: [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere)'s cheat VM
  (`stratosphere/dmnt/source/cheat/impl/dmnt_cheat_vm.cpp`, GPL-2.0), its opcodes unchanged; the game's memory is reached in
  this process (`br_cheat_host.h`) in place of dmnt's debug session.
- `cheats/br_cheats.cpp`: the codes' files, parsed as dmnt parses them (`<data folder>/cheats/<build id>.txt`, or Atmosphère's
  `sdmc:/atmosphere/contents/<title id>/cheats/<build id>.txt`; `toggles.txt`), run 12 times a second; the search (a known
  value, then equal, changed, unchanged, increased, decreased) and a result made into a code (type 0, main+ or heap+).
- `cheats/br_cheat_nx.c`: the console's side (the main module where the loader mapped it, the game's heap after the host's part,
  the card through the file system service: the game's threads can't use the C library).
- `cheats/br_cheats_menu.inc`: the menu's pages.
- `apply.py`: puts them into BreRun's sources (tag `v1.2`), changing the few lines that reach them.
- `tests/test_cheats.cpp`: the codes and the search on a PC
  (`g++ -std=gnu++20 -Icheats tests/test_cheats.cpp cheats/br_cheats.cpp cheats/br_cheat_vm.cpp`).

Not in it: BreRun's Switch 1 support (its sources aren't public), a search for an unknown value (the Switch 2's memory is
gigabytes), codes that write into the game's code (it's read-only in this process: such a write is skipped).

This folder is under the GPL-2.0, as BreRun and Atmosphère are.
