# Licences of port/triforge

The .nro that `full/build_full.sh` makes is a GPL-3.0 program. Its C host comes from
[PKForge for Switch 2](https://github.com/silver115/PKForge-Switch2) (silver115, GPL-3.0); `full/host.py` and
`full/mg_shim.c` change or extend that host, so they are under GPL-3.0 too. The build puts the licence texts and
notices in the package (`LICENSE-host-GPL-3.0.txt`, and `licenses/` in the .nro).

- The game, [Triforge](https://github.com/Lejiww/Triforge) by Lejiww, is MIT. It is built unchanged; `full/Triforge.Switch2`
  (its program for the Switch 2, the French menus `Languages/fr.po`) and `full/RomData` use it and are under MIT, like it.
- The runtime is [dotnet/runtime](https://github.com/dotnet/runtime) (MIT) with
  [exelix11/mono-nx](https://github.com/exelix11/mono-nx)'s port (MIT) and PKForge's patches.
  `host/runtime-jumptable.diff` is under MIT.
- MonoGame (MS-PL and MIT), SDL2 (zlib) and OpenAL Soft (LGPL-2.1, linked statically: its source is devkitPro's
  `switch-openal-soft`) are linked into the .nro.
- The rest of Retro Switch keeps its own licence (EUPL-1.2).

No game data is in this folder or in the package: the player's own ROM makes `zelda3_assets.dat`, on their PC.

## The mods' texts in French

`full/Triforge.Switch2/ModLanguages/fr.po` (made from `full/mod_texts/`) holds texts of the mods of Triforge's catalogue
(github.com/Lejiww/Triforge-mods, each under the MIT license of its author) beside Retro Switch's French translation of them.
The mods themselves are not in this repository nor in the game's package: Retro Switch downloads them from their authors' releases.
