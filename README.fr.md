# Retro Switch

[English](README.md) · **Français**

**Tes jeux sur la Nintendo Switch et la Switch 2, dans un seul menu.** Une app sur ton PC prépare tes jeux et les envoie sur la
console ; un menu homebrew sur la console les range console par console, avec leurs jaquettes, leurs fiches et leurs manuels, et
lance le bon programme pour chacun.

![Le menu Retro Switch sur la console : l'Étagère, la colonne des consoles à gauche](docs/images/retro-switch/menu-etagere.png)

> [!WARNING]
> Logiciel non officiel, sans lien avec Nintendo, fourni tel quel, sans garantie. **Sauvegarde ta carte SD et tes sauvegardes avant
> de commencer.** N'utilise que des dumps et des ROM de jeux que tu possèdes : ce dépôt ne contient aucun jeu, aucune clé, aucun
> fichier de console, et les jeux que tu construis sont pour tes propres consoles.

## Ce que ça fait

- **Tes jeux 3DS, recompilés en vrais programmes Switch** (et Switch 2). Ce n'est pas un émulateur : le code du jeu est traduit en C
  puis compilé pour la console ; le processeur graphique, le son et les services de la 3DS sont réécrits autour.
- **Tes jeux rétro** : Game Boy, Game Boy Color et Advance, NES, Super Nintendo, Master System, Game Gear, Mega Drive et 32X, PC
  Engine, Nintendo 64, Dreamcast, Nintendo DS, arcade (FinalBurn Neo), Atari 2600, 7800 et Lynx, PlayStation, PSP, PS Vita,
  PlayStation 2, GameCube, Wii, Wii U et M.U.G.E.N. Ils sont lancés dans RetroArch ou dans un émulateur à part, que l'app installe.
- **Tes dumps Switch et Switch 2**, ouverts par NX2 BreRun ou N Launcher (Switch 2 avec kaiHEN), avec leurs mods.
- **Les portages** : des jeux refaits pour tourner comme un programme à eux, depuis ta propre copie du jeu : *Zelda : Twilight
  Princess* (Dusklight), *Mario Kart Wii* (KaiKart), *Perfect Dark*, *Metroid: Zero Mission*, *Sonic 3 & Knuckles* (Sonic 3 A.I.R.),
  *Sonic CD*, *Half-Life*, *GTA Vice City*, *Diablo*, *Harry Potter à l'école des sorciers*, *Balatro*, *Brotato*, *Warcraft III:
  Reforged*, *Geometry Dash*, *Doom* (UZDoom), et les gratuits *Cave Story* et *Super Mario War*. L'app installe la dernière version
  de chaque portage et met les fichiers de ton jeu là où il les cherche.
- **Un menu à toi** : cinq présentations (Étagère, Jaquettes, Cartouches, Grille, Icônes), la fiche de chaque jeu et son manuel, des
  collections, une recherche, des thèmes, des images et des fonds d'écran par console, une musique de fond.
- **L'envoi sans se lever** : par câble USB, par Wi-Fi (FTP) ou par la carte SD. Le menu ouvert sur la console fait lui-même serveur
  USB et FTP.
- **En français ou en anglais**, l'app comme le menu.

## C'est quoi, un homebrew ?

Un **homebrew** est un programme fait par des passionnés, pas par Nintendo, qui tourne sur une console débloquée. Sur la Switch 1, on
la débloque avec un firmware modifié, [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere). Sur la Switch 2, avec
[kaiHEN](https://github.com/ouncebrew/kaihen). Les homebrews sont des fichiers `.nro` rangés dans le dossier `/switch/` de la carte
SD. On les ouvre depuis le **menu homebrew** (hbmenu).

Retro Switch en est un : `/switch/retro-switch.nro`. Pour qu'il ait toute la mémoire de la console (les jeux lourds en ont besoin),
on ouvre le menu homebrew **en maintenant R pendant qu'on lance un jeu**, puis Retro Switch dedans.

> [!CAUTION]
> Une console modifiée qui va en ligne risque d'être bannie des serveurs de Nintendo. Garde-la hors ligne (mode avion, ou un DNS
> qui bloque Nintendo comme 90DNS) ; Retro Switch n'a besoin d'Internet que sur le PC.

## Comment ça marche

![Comment ça marche : l'app sur le PC, l'envoi, le menu sur la Switch](docs/images/retro-switch/fonctionnement.svg)

1. **Sur le PC**, l'app Retro Switch range ta bibliothèque : tu y ajoutes tes ROM, tes dumps 3DS ou Switch, ta copie d'un jeu porté.
   Elle va chercher ce qui manque chez ceux qui le font : les jaquettes ([libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails),
   [GameTDB](https://www.gametdb.com/), ou tes images de [Skraper](https://www.skraper.net/)), les émulateurs et les portages
   (sur leurs pages GitHub). Pour un jeu 3DS, elle le recompile : le code ARM du jeu devient du C, compilé avec devkitPro en un
   programme Switch.
2. **L'envoi** : par câble USB (la console apparaît comme un téléphone), par Wi-Fi ou en mettant la carte SD dans le PC. Seul ce qui
   a changé repart.
3. **Sur la console**, le menu Retro Switch lit tout sur la carte, sans Internet. Quand tu choisis un jeu, il lance le programme qui
   lui va : le jeu 3DS lui-même, RetroArch avec le bon core, un émulateur à part, NX2 BreRun, N Launcher ou un portage.

## En images

| L'app sur le PC | |
|---|---|
| ![L'accueil de l'app](docs/images/retro-switch/app-accueil.png) | ![La page Consoles rétro : la console, les portages, la bibliothèque, l'envoi](docs/images/retro-switch/app-consoles.png) |
| **Accueil** : où tu en es, et les trois étapes pour commencer | **Consoles rétro** : ta bibliothèque, console par console, et ce qui part sur la carte |
| ![La page Console : la connexion, le menu, ses thèmes, ses collections, sa musique](docs/images/retro-switch/app-console.png) | |
| **Console** : la connexion, l'installation du menu, ses thèmes, ses collections et sa musique | |

| Le menu sur la console | |
|---|---|
| ![La Grille](docs/images/retro-switch/menu-grille.png) | ![Les Cartouches](docs/images/retro-switch/menu-cartouches.png) |
| **Grille** : dix jeux par page | **Cartouches** : la cartouche ou le disque de chaque jeu |
| ![La fiche d'un jeu](docs/images/retro-switch/menu-fiche.png) | ![Les réglages](docs/images/retro-switch/menu-reglages.png) |
| **Fiche** (X) : année, genre, joueurs, note, résumé, et le manuel | **Réglages** (−) : l'émulateur de chaque console et ses options |

*Les jeux des captures sont inventés, leurs jaquettes dessinées pour l'occasion.*

## Installer

Il te faut un PC sous Windows avec [Python](https://www.python.org/downloads/) 3.10 ou plus récent (coche « Add python.exe to
PATH »), et une Switch (Atmosphère) ou une Switch 2 (kaiHEN) qui ouvre le menu homebrew.

1. **Télécharge Retro Switch** : bouton **Code → Download ZIP** en haut de cette page (ou `git clone`), et décompresse-le.
2. **Ouvre l'app** : double-clique `retro-switch.bat`. La première fois, il installe l'interface (PySide6 et Pillow).
3. **Prérequis** : la page du même nom installe [devkitPro](https://devkitpro.org/wiki/Getting_Started) et ses paquets Switch (pour le
   menu et les jeux 3DS), et [ounce-devkit](https://github.com/ouncebrew/ounce-devkit) pour la Switch 2. Les consoles rétro seules
   n'ont besoin de rien d'autre.
4. **Installe le menu** : page **Console**, choisis comment tu envoies (USB, Wi-Fi, carte SD), puis **Installer le menu**. La première
   fois, la carte SD dans le PC est le plus simple.
5. **Ajoute tes jeux** dans **Consoles rétro** ou **Jeux 3DS**, puis **Envoyer tout**. Les émulateurs s'installent d'un bouton sur la
   page de chaque console.
6. **Sur la console** : menu homebrew (R en lançant un jeu) → **Retro Switch**.

La langue se choisit dans la page **Réglages** de l'app, et sur la console dans les réglages du menu (**−** → Toutes les consoles →
**Langue / Language**). Au départ, chacun suit la langue de son système.

Le [guide complet](docs/guide.md) détaille chaque page de l'app, chaque console, les touches du menu, les mods, les sauvegardes et
le reste. La documentation des jeux 3DS est dans [docs/](docs/).

## Remerciements

Retro Switch tient sur le travail de beaucoup d'autres. Merci à eux. La licence et l'auteur de chaque morceau sont dans
[THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md).

**La base du projet**

| Projet | Auteur | Ce que Retro Switch en a pris |
|---|---|---|
| [3ds-nx](https://github.com/Olmectron/3ds-nx) | Olmectron | sa base : le port Switch et Switch 2 du moteur des jeux 3DS (rendu deko3d et OpenGL, shaders, packs de textures, dispositions d'écrans, forwarders…) |
| [3Dii U](https://github.com/J-Glitch2502/3dii-u) | J-Glitch2502 et ses contributeurs | le Retro Launcher (le premier menu de la console, ses serveurs MTP et FTP) et l'envoi par USB |
| [3dsrecomp](https://github.com/nathsou/3dsrecomp) | Nathan Soufflet (nathsou) | le recompilateur des jeux 3DS et leur moteur |

**Dans le dépôt ou dans les programmes construits**

| Projet | Auteur | Pour quoi |
|---|---|---|
| [devkitPro](https://devkitpro.org/), [libnx](https://github.com/switchbrew/libnx), [deko3d](https://github.com/devkitPro/deko3d), [UAM](https://github.com/devkitPro/uam) | devkitPro, switchbrew, fincs | la compilation pour la Switch, son rendu, ses shaders |
| [ounce-devkit / libounce](https://github.com/ouncebrew/ounce-devkit), [kaiHEN](https://github.com/ouncebrew/kaihen) | ouncebrew | la compilation pour la Switch 2, et ce qui y fait tourner les homebrews |
| [nx-hbloader](https://github.com/switchbrew/nx-hbloader) | switchbrew | les forwarders des jeux 3DS |
| [stb](https://github.com/nothings/stb) (stb_image, stb_truetype, stb_vorbis) | Sean Barrett | les images, le texte et la musique OGG du menu |
| [minimp3](https://github.com/lieff/minimp3) | lieff | la musique MP3 du menu |
| [FFmpeg](https://ffmpeg.org/), [CityHash](https://github.com/google/cityhash), [makerom](https://github.com/3DSGuy/Project_CTR), [pyctr](https://github.com/ihaveamac/pyctr) | leurs auteurs | le son AAC, les packs de textures, la lecture des dumps 3DS |
| [Qt et PySide6](https://www.qt.io/), [Python](https://www.python.org/) | The Qt Company, la PSF | l'app sur le PC |

**Les programmes que le menu lance** (l'app les télécharge chez leurs auteurs, à ta demande ; aucun n'est dans ce dépôt)

| Programme | Auteur | Pour |
|---|---|---|
| [RetroArch](https://www.retroarch.com/) et ses cores, [retroarch-s2](https://github.com/NerdsMcGee/retroarch-s2) | l'équipe libretro, NerdsMcGee | les consoles rétro (Switch, Switch 2) |
| [NX2 BreRun](https://github.com/byizmysh/nx2-brerun) | byizmysh | les dumps Switch et Switch 2 |
| [N Launcher](https://github.com/davidkalil10/n-launcher) | davidkalil10 | les dumps Switch et Switch 2, à la place de BreRun |
| [melonDS NX2](https://github.com/Clutch0011/melonDS-NX2) | Clutch0011 | Nintendo DS |
| [mGBA NX2](https://github.com/wowilookgood/mgba) | wowilookgood | Game Boy, Color et Advance |
| [SW2SNES](https://github.com/Rodpad/SW2SNES), [SW2PS2](https://github.com/Rodpad/SW2PS2) | Rodpad | Super Nintendo, PlayStation 2 |
| [Dolphin NX2](https://github.com/MegaCadeDev/dolphin-nx2), [dolphin-nx](https://github.com/NaGaa95/dolphin-nx) | MegaCadeDev, NaGaa95 | GameCube et Wii |
| [PPSSPP-nx](https://github.com/NaGaa95/ppsspp-nx), [Vita3K-nx](https://github.com/NaGaa95/Vita3K-nx) | NaGaa95 | PSP, PS Vita |
| [Cemu NX2](https://github.com/TheAJLive/Cemu-NX2) | TheAJLive | Wii U |
| [Mugen-NX2](https://github.com/MEGASLAVMAN/Mugen-NX2) | MEGASLAVMAN | M.U.G.E.N |
| [Dusklight Ounce](https://github.com/Tenno6/dusklight-ounce), [Dusklight NX2](https://github.com/Pyro1992/Dusklight-NX2) | Tenno6, Pyro1992, sur [Dusklight](https://github.com/TwilitRealm/dusklight) de Twilit Realm | le portage de *Twilight Princess* |
| [KaiKart](https://github.com/6rimson/KaiKart) | 6rimson | *Mario Kart Wii* |
| [Perfect Dark](https://github.com/OverkillLabs3/perfectdark-switch2), [Half-Life](https://github.com/OverkillLabs3/halflife-switch2), [Vice City](https://github.com/OverkillLabs3/vicecity-switch2), [Balatro](https://github.com/OverkillLabs3/balatro-switch2) | OverkillLabs, sur [perfect_dark](https://github.com/fgsfdsfgs/perfect_dark), [Xash3D FWGS](https://github.com/FWGS/xash3d-fwgs), [reVC](https://github.com/mrxenginner/reVC), [LÖVE](https://love2d.org) | les portages de ces jeux |
| [Metroid: Zero Mission NX](https://github.com/JJTapiaXX/Metroid-Zero-Mission-NX) | JJTapia_XX | *Metroid: Zero Mission* |
| [Sonic 3 A.I.R. for Switch 2](https://github.com/NerdsMcGee/sonic3air-s2) | NerdsMcGee, sur [Sonic 3 A.I.R.](https://github.com/Eukaryot/sonic3air) d'Eukaryot | *Sonic 3 & Knuckles* |
| [Sonic CD (RSDKv3)](https://github.com/oracleofseasons/RSDKv3-Decompilation-Switch2) | oracleofseasons, sur la décompilation RSDKv3 de Rubberduckycooly | *Sonic CD* |
| [NXEngine-evo](https://github.com/ya-v-ia/ounce-nxengine-evo) | ya-v-ia, sur [NXEngine-evo](https://github.com/nxengine/nxengine-evo) | *Cave Story* |
| [UZDoom NX2](https://github.com/DidierSardine/UZDoom-NX2) | DidierSardine, sur [UZDoom](https://github.com/UZDoom/UZDoom) | *Doom* |
| [Super Mario War](https://github.com/HunterMario/supermariowar-oz) | HunterMario, sur [Super Mario War](https://github.com/mmatyas/supermariowar) | *Super Mario War* |
| [DevilutionX NX2](https://github.com/cyberpunkych/DevilutionX-NX2), [Flipendo](https://github.com/cyberpunkych/hp1-nx2) | cyberpunkych, sur [DevilutionX](https://github.com/diasurgical/devilutionX) et SurrealEngine | *Diablo*, *Harry Potter à l'école des sorciers* |
| [Ouncetato](https://github.com/asuasu/ouncetato) | asuasu | *Brotato* |
| [ReforgedNX2](https://github.com/portyport/ReforgedNX2) | portyport | *Warcraft III: Reforged* |
| [gdash_ounce](https://github.com/bigbigrat18/gdash_ounce) | bigbigrat18 | *Geometry Dash* |
| [JKSV-NS2](https://github.com/Aster145/JKSV-NS2) | Aster145 | les sauvegardes |
| [OoT Randomizer (OOTRR)](https://github.com/ootrando/ootrr) | ootrando | le randomizer d'*Ocarina of Time* |
| [Atmosphère](https://github.com/Atmosphere-NX/Atmosphere) | Atmosphère-NX | le moteur de triches de NX2 BreRun (triches) |

**Les données et les idées**

- Jaquettes, fiches et images : [libretro-thumbnails](https://github.com/libretro-thumbnails/libretro-thumbnails),
  [retroarch-assets](https://github.com/libretro/retroarch-assets), [GameTDB](https://www.gametdb.com/),
  [titledb](https://github.com/blawar/titledb) (blawar), [Skraper](https://www.skraper.net/).
- Les thèmes de [Recalbox](https://www.recalbox.com/) : l'app sait les traduire pour le menu. Ils restent à toi : aucun n'est dans
  ce dépôt.
- L'Étagère s'inspire de [WiiFlow](https://github.com/Fledge68/WiiFlow_Lite) ; quelques idées du menu viennent de nx2-flow (aucune
  ligne de son code).
- Les logos des consoles et les fonds d'écran du menu sont de [TamaPoms](https://github.com/TamaPoms).

## Licence

Retro Switch est libre et gratuit, sous licence [EUPL-1.2](LICENSE), comme 3ds-nx, 3Dii U et 3dsrecomp. Pas de version payante,
pas de bêta payante.
