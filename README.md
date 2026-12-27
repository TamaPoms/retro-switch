# Retro Switch

**English** · [Français](README.fr.md)

**Your games on the Nintendo Switch and Switch 2, in a single menu.** An app on your PC gets your games ready and sends them to the
console; a homebrew menu on the console sorts them console by console, with their box art, their game pages and their manuals, and
starts the right program for each one.

![The Retro Switch menu on the console: the Shelf, the column of consoles on the left](docs/images/retro-switch/menu-etagere.png)

> [!WARNING]
> Unofficial software, not affiliated with Nintendo, provided as is, without warranty. **Back up your SD card and your saves before
> you start.** Only use dumps and ROMs of games you own: this repository holds no game, no key and no console file, and the games
> you build are for your own consoles.

## What it does

- **Your 3DS games, recompiled into real Switch programs** (and Switch 2). It isn't an emulator: the game's code is translated into
  C, then compiled for the console; the 3DS's graphics processor, sound and services are rewritten around it.
- **Your retro games**: Game Boy, Game Boy Color and Advance, NES, Super Nintendo, Master System, Game Gear, Mega Drive and 32X, PC
  Engine, Nintendo 64, Dreamcast, Nintendo DS, arcade (FinalBurn Neo), Atari 2600, 7800 and Lynx, PlayStation, PSP, PS Vita,
  PlayStation 2, GameCube, Wii, Wii U and M.U.G.E.N. They start in RetroArch or in an emulator of their own, which the app installs.
- **Your Switch and Switch 2 dumps**, opened by NX2 BreRun or N Launcher (Switch 2 with kaiHEN), with their mods.
- **Ports**: games remade to run as programs of their own, from your own copy of the game: *Zelda: Twilight Princess*
  (Dusklight), *Mario Kart Wii* (KaiKart), *Perfect Dark*, *Metroid: Zero Mission*, *Sonic 3 & Knuckles* (Sonic 3 A.I.R.), *Sonic CD*,
  *Half-Life*, *GTA Vice City*, *Diablo*, *Harry Potter and the Philosopher's Stone*, *Balatro*, *Brotato*, *Warcraft III: Reforged*,
  *Geometry Dash*, *Doom* (UZDoom), and the free *Cave Story* and *Super Mario War*. The app installs each port's latest release and
  puts your game's files where it looks for them.
- **A menu of your own**: five layouts (Shelf, Covers, Cartridges, Grid, Icons), each game's page and its manual, collections, a
  search, themes, pictures and wallpapers for each console, background music.
- **Sending without getting up**: over a USB cable, over Wi-Fi (FTP) or with the SD card. The menu, open on the console, is itself
  the USB and FTP server.
- **In French or in English**, the app as well as the menu.

## What's a homebrew?

A **homebrew** is a program made by fans, not by Nintendo, that runs on an unlocked console. On the Switch 1, it's unlocked with a
custom firmware, [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere). On the Switch 2, with
[kaiHEN](https://github.com/ouncebrew/kaihen). Homebrews are `.nro` files kept in the `/switch/` folder of the SD card. They're
opened from the **homebrew menu** (hbmenu).

Retro Switch is one: `/switch/retro-switch.nro`. So that it gets all of the console's memory (heavy games need it), open the homebrew
menu **by holding R while you start a game**, then Retro Switch in it.

> [!CAUTION]
> A modified console that goes online may be banned from Nintendo's servers. Keep it offline (airplane mode, or a DNS that blocks
> Nintendo such as 90DNS); Retro Switch only needs the Internet on the PC.

## How it works

![How it works: the app on the PC, the sending, the menu on the Switch](docs/images/retro-switch/fonctionnement.svg)

1. **On the PC**, the Retro Switch app keeps your library: you add your ROMs, your 3DS or Switch dumps, your copy of a ported game.
   It fetches what's missing from those who make it: box art ([libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails),
   [GameTDB](https://www.gametdb.com/), or your own pictures from [Skraper](https://www.skraper.net/)), emulators and ports
   (from their GitHub pages). A 3DS game gets recompiled: the game's ARM code becomes C, compiled with devkitPro into a Switch
   program.
2. **Sending**: over a USB cable (the console shows up like a phone), over Wi-Fi, or with the SD card in the PC. Only what changed
   goes again.
3. **On the console**, the Retro Switch menu reads everything from the card, without the Internet. When you pick a game, it starts
   the program that fits it: the 3DS game itself, RetroArch with the right core, an emulator of its own, NX2 BreRun, N Launcher or a
   port.

## In pictures

| The app on the PC | |
|---|---|
| ![The app's home page](docs/images/retro-switch/app-accueil.png) | ![The Retro consoles page: the console, the ports, the library, the sending](docs/images/retro-switch/app-consoles.png) |
| **Home**: where you're at, and the three steps to get started | **Retro consoles**: your library, console by console, and what goes to the card |
| ![The Console page: the connection, the menu, its themes, its collections, its music](docs/images/retro-switch/app-console.png) | |
| **Console**: the connection, installing the menu, its themes, its collections and its music | |

| The menu on the console | |
|---|---|
| ![The Grid](docs/images/retro-switch/menu-grille.png) | ![The Cartridges](docs/images/retro-switch/menu-cartouches.png) |
| **Grid**: ten games a page | **Cartridges**: each game's cartridge or disc |
| ![A game's page](docs/images/retro-switch/menu-fiche.png) | ![The settings](docs/images/retro-switch/menu-reglages.png) |
| **Game page** (X): year, genre, players, rating, summary, and the manual | **Settings** (−): each console's emulator and its options |

*The games in these pictures are made up, their box art drawn for the occasion. The pictures show the menu in French; it's in
English too.*

## Installing

You need a Windows PC with [Python](https://www.python.org/downloads/) 3.10 or newer (tick "Add python.exe to PATH"), and a Switch
(Atmosphère) or a Switch 2 (kaiHEN) that opens the homebrew menu.

1. **Download Retro Switch**: **Code → Download ZIP** at the top of this page (or `git clone`), and unzip it.
2. **Open the app**: double-click `retro-switch.bat`. The first time, it installs the interface (PySide6 and Pillow).
3. **Prerequisites**: the page of that name installs [devkitPro](https://devkitpro.org/wiki/Getting_Started) and its Switch packages
   (for the menu and the 3DS games), and [ounce-devkit](https://github.com/ouncebrew/ounce-devkit) for the Switch 2. Retro consoles
   alone need nothing else.
4. **Install the menu**: on the **Console** page, choose how you send (USB, Wi-Fi, SD card), then **Install the menu**. The first
   time, the SD card in the PC is the easiest.
5. **Add your games** in **Retro consoles** or **3DS games**, then **Send all**. Emulators are installed with a button on each
   console's page.
6. **On the console**: homebrew menu (R while starting a game) → **Retro Switch**.

The language is chosen in the app's **Settings** page, and on the console in the menu's settings (**−** → All consoles →
**Langue / Language**). At first, each follows the language of its system.

The [full guide](docs/guide.md) (in French) goes through each page of the app, each console, the menu's buttons, mods, saves and
the rest. The 3DS games' documentation is in [docs/](docs/).

## Thanks

Retro Switch stands on the work of many others. Thank you all. The licence and the author of each piece are in
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

**The project's base**

| Project | Author | What Retro Switch took from it |
|---|---|---|
| [3ds-nx](https://github.com/Olmectron/3ds-nx) | Olmectron | its base: the Switch and Switch 2 port of the 3DS games' engine (deko3d and OpenGL rendering, shaders, texture packs, screen layouts, forwarders…) |
| [3Dii U](https://github.com/J-Glitch2502/3dii-u) | J-Glitch2502 and its contributors | the Retro Launcher (the console's first menu, its MTP and FTP servers) and sending over USB |
| [3dsrecomp](https://github.com/nathsou/3dsrecomp) | Nathan Soufflet (nathsou) | the 3DS games' recompiler and their engine |

**In the repository, or in the programs built**

| Project | Author | What for |
|---|---|---|
| [devkitPro](https://devkitpro.org/), [libnx](https://github.com/switchbrew/libnx), [deko3d](https://github.com/devkitPro/deko3d), [UAM](https://github.com/devkitPro/uam) | devkitPro, switchbrew, fincs | building for the Switch, its rendering, its shaders |
| [ounce-devkit / libounce](https://github.com/ouncebrew/ounce-devkit), [kaiHEN](https://github.com/ouncebrew/kaihen) | ouncebrew | building for the Switch 2, and what runs homebrews on it |
| [nx-hbloader](https://github.com/switchbrew/nx-hbloader) | switchbrew | the 3DS games' forwarders |
| [stb](https://github.com/nothings/stb) (stb_image, stb_truetype, stb_vorbis) | Sean Barrett | the menu's pictures, text and OGG music |
| [minimp3](https://github.com/lieff/minimp3) | lieff | the menu's MP3 music |
| [FFmpeg](https://ffmpeg.org/), [CityHash](https://github.com/google/cityhash), [makerom](https://github.com/3DSGuy/Project_CTR), [pyctr](https://github.com/ihaveamac/pyctr) | their authors | AAC sound, texture packs, reading 3DS dumps |
| [Qt and PySide6](https://www.qt.io/), [Python](https://www.python.org/) | The Qt Company, the PSF | the app on the PC |

**The programs the menu starts** (the app downloads them from their authors, when you ask; none of them is in this repository)

| Program | Author | For |
|---|---|---|
| [RetroArch](https://www.retroarch.com/) and its cores, [retroarch-s2](https://github.com/NerdsMcGee/retroarch-s2) | the libretro team, NerdsMcGee | retro consoles (Switch, Switch 2) |
| [NX2 BreRun](https://github.com/byizmysh/nx2-brerun) | byizmysh | Switch and Switch 2 dumps |
| [N Launcher](https://github.com/davidkalil10/n-launcher) | davidkalil10 | Switch and Switch 2 dumps, in place of BreRun |
| [melonDS NX2](https://github.com/Clutch0011/melonDS-NX2) | Clutch0011 | Nintendo DS |
| [mGBA NX2](https://github.com/wowilookgood/mgba) | wowilookgood | Game Boy, Color and Advance |
| [SW2SNES](https://github.com/Rodpad/SW2SNES), [SW2PS2](https://github.com/Rodpad/SW2PS2) | Rodpad | Super Nintendo, PlayStation 2 |
| [Dolphin NX2](https://github.com/MegaCadeDev/dolphin-nx2), [dolphin-nx](https://github.com/NaGaa95/dolphin-nx) | MegaCadeDev, NaGaa95 | GameCube and Wii |
| [PPSSPP-nx](https://github.com/NaGaa95/ppsspp-nx), [Vita3K-nx](https://github.com/NaGaa95/Vita3K-nx) | NaGaa95 | PSP, PS Vita |
| [Cemu NX2](https://github.com/TheAJLive/Cemu-NX2) | TheAJLive | Wii U |
| [Mugen-NX2](https://github.com/MEGASLAVMAN/Mugen-NX2) | MEGASLAVMAN | M.U.G.E.N |
| [Dusklight Ounce](https://github.com/Tenno6/dusklight-ounce), [Dusklight NX2](https://github.com/Pyro1992/Dusklight-NX2) | Tenno6, Pyro1992, on Twilit Realm's [Dusklight](https://github.com/TwilitRealm/dusklight) | the port of *Twilight Princess* |
| [KaiKart](https://github.com/6rimson/KaiKart) | 6rimson | *Mario Kart Wii* |
| [Perfect Dark](https://github.com/OverkillLabs3/perfectdark-switch2), [Half-Life](https://github.com/OverkillLabs3/halflife-switch2), [Vice City](https://github.com/OverkillLabs3/vicecity-switch2), [Balatro](https://github.com/OverkillLabs3/balatro-switch2) | OverkillLabs, on [perfect_dark](https://github.com/fgsfdsfgs/perfect_dark), [Xash3D FWGS](https://github.com/FWGS/xash3d-fwgs), [reVC](https://github.com/mrxenginner/reVC), [LÖVE](https://love2d.org) | the ports of these games |
| [Metroid: Zero Mission NX](https://github.com/JJTapiaXX/Metroid-Zero-Mission-NX) | JJTapia_XX | *Metroid: Zero Mission* |
| [Sonic 3 A.I.R. for Switch 2](https://github.com/NerdsMcGee/sonic3air-s2) | NerdsMcGee, on Eukaryot's [Sonic 3 A.I.R.](https://github.com/Eukaryot/sonic3air) | *Sonic 3 & Knuckles* |
| [Sonic CD (RSDKv3)](https://github.com/oracleofseasons/RSDKv3-Decompilation-Switch2) | oracleofseasons, on Rubberduckycooly's RSDKv3 decompilation | *Sonic CD* |
| [NXEngine-evo](https://github.com/ya-v-ia/ounce-nxengine-evo) | ya-v-ia, on [NXEngine-evo](https://github.com/nxengine/nxengine-evo) | *Cave Story* |
| [UZDoom NX2](https://github.com/DidierSardine/UZDoom-NX2) | DidierSardine, on [UZDoom](https://github.com/UZDoom/UZDoom) | *Doom* |
| [Super Mario War](https://github.com/HunterMario/supermariowar-oz) | HunterMario, on [Super Mario War](https://github.com/mmatyas/supermariowar) | *Super Mario War* |
| [DevilutionX NX2](https://github.com/cyberpunkych/DevilutionX-NX2), [Flipendo](https://github.com/cyberpunkych/hp1-nx2) | cyberpunkych, on [DevilutionX](https://github.com/diasurgical/devilutionX) and SurrealEngine | *Diablo*, *Harry Potter and the Philosopher's Stone* |
| [Ouncetato](https://github.com/asuasu/ouncetato) | asuasu | *Brotato* |
| [ReforgedNX2](https://github.com/portyport/ReforgedNX2) | portyport | *Warcraft III: Reforged* |
| [gdash_ounce](https://github.com/bigbigrat18/gdash_ounce) | bigbigrat18 | *Geometry Dash* |
| [JKSV-NS2](https://github.com/Aster145/JKSV-NS2) | Aster145 | saves |
| [OoT Randomizer (OOTRR)](https://github.com/ootrando/ootrr) | ootrando | the *Ocarina of Time* randomizer |
| [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere) | Atmosphère-NX | the cheat VM in NX2 BreRun (triches) |

**Data and ideas**

- Box art, game pages and pictures: [libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails),
  [retroarch-assets](https://github.com/libretro/retroarch-assets), [GameTDB](https://www.gametdb.com/),
  [titledb](https://github.com/blawar/titledb) (blawar), [Skraper](https://www.skraper.net/).
- [Recalbox](https://www.recalbox.com/)'s themes: the app can translate them for the menu. They stay yours: none is in this
  repository.
- The Shelf is inspired by [WiiFlow](https://github.com/Fledge68/WiiFlow_Lite); a few of the menu's ideas come from nx2-flow (not a
  line of its code).
- The menu's console logos and wallpapers are by [TamaPoms](https://github.com/TamaPoms).

## Licence

Retro Switch is free, under the [EUPL-1.2](LICENSE) licence, like 3ds-nx, 3Dii U and 3dsrecomp. No paid version, no paid beta.
