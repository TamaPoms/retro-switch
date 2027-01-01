# Licences of port/triforge

The .nro that `build_ci.sh` makes is a GPL-3.0 program. Its C host comes from
[PKForge for Switch 2](https://github.com/silver115/PKForge-Switch2) (silver115, GPL-3.0): `host/tamadotnet.diff`,
`host/adapter.h` and the headers in `adapt/` change or extend that host, so they are under GPL-3.0 too. The build
puts its sources, licence texts and notices in the package (`LICENSE-host-GPL-3.0.txt`, and `licenses/` in the .nro).

- The game, [Triforge](https://github.com/Lejiww/Triforge) by Lejiww, is MIT. `adapt/engine.patch`, `adapt/App`
  and `adapt/Modules` change or use it; they are under MIT, like it.
- The runtime is [dotnet/runtime](https://github.com/dotnet/runtime) (MIT) with
  [exelix11/mono-nx](https://github.com/exelix11/mono-nx)'s port (MIT) and PKForge's patches.
  `host/runtime-jumptable.diff` is under MIT.
- The rest of Retro Switch keeps its own licence (EUPL-1.2).

No game data is in this folder or in the package: the player's own ROM makes `zelda3_assets.dat`, on their PC.
