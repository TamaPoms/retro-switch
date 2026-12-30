# Guide de Retro Switch

Tout ce que fait Retro Switch, page par page et console par console. Pour une présentation rapide, voir le
[README](../README.fr.md).

## Démarrer

Sur le PC (Windows) : double-clique **`retro-switch.bat`**. Il installe l'interface la première fois (PySide6), puis ouvre l'app.

**Mises à jour de l'app** : au démarrage, l'app regarde sur GitHub (TamaPoms/retro-switch) s'il y a une version plus récente. Si oui,
une fenêtre la propose : « Mettre à jour et relancer » ferme l'app, télécharge la nouvelle version, met ses fichiers à la place des
anciens (tes jeux, réglages et fichiers à toi ne sont pas touchés), puis rouvre l'app ; « Plus tard » ne la redemande pas pour cette
version-là. Réglages : la recherche au démarrage s'allume ou se coupe, et « Chercher maintenant » la refait. Ce qui s'est passé est
dans `~/.retro-switch/update/update.log`. Un dossier qui est un clone git n'est pas mis à jour ainsi (`git pull`).

L'app a six pages :

| Page | Ce qu'on y fait |
|---|---|
| **Accueil** | où tu en es, et les trois étapes pour commencer |
| **Jeux 3DS** | ajouter un dump (`.3ds`, `.cci`, `.cia`), le compiler pour la Switch, la Switch 2 ou les deux, l'envoyer ; lire le log d'un jeu sur la console ; « Code manquant » recompile ce que le jeu n'avait pas |
| **Consoles rétro** | ta bibliothèque de ROM par console, leurs jaquettes (libretro-thumbnails, la française quand elle existe), l'émulateur de chaque console (téléchargé chez libretro), l'envoi sur la carte |
| **Console** | la connexion : **USB** (le menu Retro Switch ouvert, un câble), **Wi-Fi** (FTP), la carte SD dans le PC, ou un dossier ; l'installation du menu |
| **Prérequis** | devkitPro et ses paquets Switch (seulement pour les jeux 3DS), et le reste, avec un bouton pour chaque chose qui manque |
| **Réglages** | les dossiers (jeux, compilation, ROM, clés 3DS) |

Pour compiler les jeux 3DS il faut [devkitPro](https://devkitpro.org/wiki/Getting_Started) avec `switch-dev`, `switch-mesa`,
`switch-libdrm_nouveau` et `switch-glad` (la page Prérequis les installe). Pour la Switch 2, en plus, ounce-devkit. Les consoles rétro
n'ont besoin de rien de tout ça.

## Sur la console

Le menu **Retro Switch** (`/switch/retro-switch.nro`) montre tes jeux console par console. À gauche, sous le logo, la colonne des
consoles, chacune avec son image et son nombre de jeux : **ZL** et **ZR** (ou un appui sur une console) passent de l'une à l'autre. À
droite, les jeux de la console : **gauche** et **droite** d'un jeu, **L**, **R**, **haut** et **bas** de 10 jeux ; **A** lance, **Y**
change la présentation, **X** ouvre la fiche du jeu. Cinq présentations, gardées d'une fois sur l'autre : l'**Étagère** (celle de base,
façon WiiFlow : les jeux dans leur boîtier, la bande et le nom de la console en haut, la jaquette entière dedans, le boîtier prenant sa
forme — haut pour une jaquette européenne, large pour une américaine —, la tranche des boîtiers voisins, la vraie si Skraper l'a, et leur
reflet au sol), les **Jaquettes** en carrousel, les **Cartouches** (la cartouche ou le disque de chaque jeu, celui de Skraper, sinon une
cartouche grise avec la jaquette pour étiquette), la **Grille** (dix boîtiers par page, 5 × 2 ; L/R ou haut/bas tournent la page) et les
**Icônes**. Un appui sur un boîtier le choisit, un second le lance. Quand Skraper a fait le logo d'un jeu, il remplace son nom.
**Fiche du jeu** (**X**) : sa boîte en grand (**Y** la retourne : son dos), son année, son genre, ses joueurs, qui l'a fait, sa note, son
résumé (haut et bas le font défiler) et deux captures ; gauche et droite passent au jeu d'à côté, **A** le lance, **B** revient. **X** sur
la fiche ouvre son **manuel** : gauche et droite tournent les pages, L et R de 10, **Y** zoome (haut et bas descendent la page).
Le FTP s'allume ou se coupe dans **−** (Réglages) → Toutes les consoles → **FTP (Wi-Fi)** ; **Ordre des jeux** y range les jeux par nom
ou par année (celle des fiches).
**Images et fonds d'écran** : le menu a les siens pour chaque onglet (dans `app/data/menu/`), envoyés avec les jeux ou par
« Installer le menu » ; le fond d'écran s'affiche derrière les jeux quand aucun thème n'est choisi. Sur la page d'une console,
« Image de la console… » et « Fond d'écran… » mettent les tiens (clic droit : revenir à ceux de Retro Switch ; Switch / Switch 2 : pour chacun de ses deux
onglets ; Portages : celle de l'onglet Portages). **Collections** : elles se font sur la Switch (B → Collections) ; dans l'app,
« Collections du menu » → « Lire les collections » les prend sur la console, « Image… » en donne une à chacune (clic droit : la
retirer), « Envoyer les images » les met dans la colonne du menu.
**Musique du menu** : des MP3, OGG ou WAV choisis dans l'app PC (Le menu → « Musique du menu »), pour toutes les consoles ou pour une ;
l'onglet d'une console joue les siennes, sinon celles pour toutes, l'une après l'autre (`/retro-switch/music/<console>/` et `all/`). Dans
**−** → Toutes les consoles : **Musique du menu** (allumée ou coupée) et son **volume**. Elle se tait quand un jeu se lance.
**Émulateurs à part (Switch 2, kaiHEN)**, installés par l'app (la page de la console) : **melonDS NX2** (DS) et **mGBA NX2** (Game Boy,
Color, Advance ; pas de version sur GitHub : « Installer depuis un .nro… » avec le tien) démarrent sur le jeu ; **SW2SNES** (SNES)
s'ouvre sur le dossier des jeux SNES et le jeu se choisit dedans. On les prend à la place de RetroArch dans **−** sur l'onglet de la
console → **Émulateur**. **Wii U** : **Cemu NX2**, ses jeux (.wua, .wud, .wux, .wuhb, .rpx) dans `/switch/cemu/games`, lancés
directement (un .wud ou .wux veut `keys.txt` : bouton « Clés Wii U »). **M.U.G.E.N** : **Mugen-NX2**, un onglet avec une entrée qui
l'ouvre ; l'app y met tes packs (« Ajouter un pack… » : un dossier avec `chars/`, `stages/`, `sound/`, `data/`, ou un .zip, ou un
personnage seul). SW2NES n'est pas un programme .nro mais une appli CivHomebrew (.civapp) : le menu ne peut pas la lancer.
**N Launcher** (github.com/davidkalil10/n-launcher, son propre chargeur : *Super Mario Bros. Wonder* et *Mario Tennis Fever* y sont
confirmés) peut ouvrir les dumps Switch et Switch 2 à la place de NX2 BreRun : l'app l'installe (onglet Switch → « Installer N
Launcher »), puis dans le menu **−** sur l'onglet Switch 2 (ou Switch) → **Lanceur** → N Launcher. Le menu lui donne SD:/Games comme
bibliothèque et coupe sa recherche de mises à jour (la console reste hors ligne) ; le jeu se choisit dedans.
**Direct** : avec **NX2 BreRun (triches)** comme lanceur de l'onglet Switch 2, **A** sur un .nup le lance tout de suite (BreRun reçoit
le jeu comme sa bibliothèque le lui donne, avec la place du chargeur réglée pour ce jeu dans BreRun quand le nom du dump a son
title id `[04…]`) ; avec **NX2 Flow (Direct 64 bits)** (github.com/Olmectron/nx2-flow, à installer toi-même dans
`/switch/nx2-flow/` : `nx2-flow.nro` et `nx2-game.nro`) comme lanceur de l'onglet Switch, **A** donne le .nsp ou le .xci à son chargeur
de jeu, puis revient au menu Retro Switch quand le jeu se ferme. Seulement pour les jeux Switch 64 bits : un jeu 32 bits, un XCI de
plusieurs jeux, ou un jeu qui veut LayeredFS se lance depuis le menu de Flow. **A + X** ouvre le menu du lanceur au lieu de lancer le
jeu, et un fichier vide `<le jeu>.menu` à côté du dump (`SD:/Games/Zelda.nup.menu`) fait toujours ouvrir le menu pour ce jeu-là.
**Portages** : des jeux refaits pour tourner sur la console comme un programme à eux, depuis ta propre copie du jeu. L'app les montre
dans « Consoles rétro » → **Portages**, le menu dans un onglet **Portages**. Pour l'instant : **Zelda : Twilight Princess** avec
[Dusklight Ounce](https://github.com/Tenno6/dusklight-ounce) (Switch 2, kaiHEN) : « Installer Dusklight », puis « Ajouter ton
disque… » avec ton image du disque de Twilight Princess, **GameCube ou Wii, européen, américain ou japonais** (ceux que Dusklight
accepte), en .iso, .gcm, .rvz, .wia ou .gcz (l'app lit le disque : un autre jeu va dans sa console), « Envoyer » le met à côté, dans
`/switch/dusklight/`. L'autre portage Switch 2, [Dusklight NX2](https://github.com/Pyro1992/Dusklight-NX2) (mods, 120 Hz), se met à
la même place : « Installer Dusklight NX2 » (il remplace l'autre ; les sauvegardes restent). Le menu
lance Dusklight sur ce disque. Son premier démarrage prépare ses shaders (environ 18 minutes, une seule fois).

Les autres portages ont chacun leur bouton dans « Consoles rétro » → **Portages** : « Installer » télécharge sa dernière version sur
GitHub et la met sur la carte, « Ajouter ton jeu… » vérifie tes fichiers et les met où le programme les cherche (sans les copier
d'abord sur le PC), puis le menu le montre dans l'onglet Portages (« pas encore ton jeu » tant qu'il manque). Seuls ceux que
[switch2homebrew.com](https://switch2homebrew.com/projects) donne comme version publique, et qui s'installent en copiant des
fichiers :

| Jeu | Portage | Ce qu'il lui faut | Sur la carte |
|---|---|---|---|
| Mario Kart Wii | [KaiKart](https://github.com/6rimson/KaiKart) | ton disque européen (RMCP01), .iso ou .wbfs | `/switch/KaiKart.nro`, `/wiicompiled/` |
| Perfect Dark | [perfectdark-switch2](https://github.com/OverkillLabs3/perfectdark-switch2) | la ROM américaine (.z64 ; une .n64 ou .v64 est remise dans l'ordre) | `/switch/pd/data/pd.ntsc-final.z64` |
| Metroid: Zero Mission | [Metroid-Zero-Mission-NX](https://github.com/JJTapiaXX/Metroid-Zero-Mission-NX) | la ROM GBA (américaine de préférence) | `/switch/mzm/mzm.gba` |
| Sonic 3 & Knuckles | [Sonic 3 A.I.R.](https://github.com/NerdsMcGee/sonic3air-s2) | `Sonic_Knuckles_wSonic3.bin` (Steam) | `/switch/sonic3air_switch/savedata/` |
| Sonic CD | [RSDKv3](https://github.com/oracleofseasons/RSDKv3-Decompilation-Switch2) | le dossier Steam (`Data.rsdk`, `videos`) | `/switch/SonicCD/` |
| Cave Story | [NXEngine-evo](https://github.com/ya-v-ia/ounce-nxengine-evo) | rien (le jeu est dedans) | |
| Doom | [UZDoom NX2](https://github.com/DidierSardine/UZDoom-NX2) | rien (Freedoom fourni) ; tes IWAD en plus | `/switch/uzdoom-nx2/iwads/` |
| Super Mario War | [supermariowar-oz](https://github.com/HunterMario/supermariowar-oz) | rien | |
| Half-Life | [halflife-switch2](https://github.com/OverkillLabs3/halflife-switch2) | le dossier Steam, version d'avant les 25 ans (`steam_legacy`) | `/switch/xash3d/valve/` |
| GTA Vice City | [vicecity-switch2](https://github.com/OverkillLabs3/vicecity-switch2) | le dossier Steam (les fichiers du portage restent) | `/switch/gtavc/` |
| Diablo | [DevilutionX-NX2](https://github.com/cyberpunkych/DevilutionX-NX2) | `diabdat.mpq` (et Hellfire), CD ou GOG | `/switch/devilutionx/` |
| Harry Potter à l'école des sorciers | [Flipendo](https://github.com/cyberpunkych/hp1-nx2) | le dossier du jeu PC (2001) | `/switch/flipendo/games/HP/` |
| Balatro | [balatro-switch2](https://github.com/OverkillLabs3/balatro-switch2) | `Balatro.exe` (Steam) : le jeu en est sorti ici | `/switch/balatro/game/` |
| Brotato | [Ouncetato](https://github.com/asuasu/ouncetato) | `Brotato.pck` 1.2.0.3 (Steam) | `/switch/brotato/` |
| Warcraft III: Reforged | [ReforgedNX2](https://github.com/portyport/ReforgedNX2) | le dossier PC (3.0.1.24371) : `Data`, `.build.info` | `/switch/reforged-nx/` |
| Geometry Dash | [gdash_ounce](https://github.com/bigbigrat18/gdash_ounce) | l'APK Android 2.2.14x arm64 : ses bibliothèques et ses assets en sont sortis ici | `/switch/gdash/` |

Pas dans la liste : ceux qui ont leur propre installateur sur PC (The Wind Waker HD, Minecraft, Ratchet & Clank, Black Ops, Need
for Speed Hot Pursuit 2), ceux qu'il faut compiler soi-même (F.E.A.R., F.E.A.R. 2, DriveClub, Phantasy Star Nova, Super Mario 64),
et ceux en bêta ou expérimentaux. Un **clic sur le stick gauche** cherche un jeu sur toutes
les consoles (« mario » : tous les jeux dont le nom a ce mot) et montre les résultats dans un onglet à part, qu'on peut garder comme
collection.
**Thèmes** : le menu garde son look, « Retro Switch », et peut prendre ceux de Recalbox. Dans l'app, page Console → « Thèmes du
menu » → « Importer un thème » (le dossier d'un thème Recalbox, ou son .zip) : l'app le traduit (`app/themes.py`) en ce que le menu
montre, pour chaque console, son image, son logo (à la place de son nom) et son fond (derrière ses jeux, assombri), et « Envoyer les
thèmes » (ou « Installer le menu ») les met dans `/retro-switch/themes/<nom>/`. Autant de thèmes qu'on veut : sur la Switch, **−**
(Réglages) → Toutes les consoles → **Thème du menu** choisit (Y : « Retro Switch » à nouveau). La mise en page, les vidéos et les menus
d'un thème Recalbox ne sont pas repris ; un thème qui prend ses images dans un autre (recalbox-next, pour Next Pixel) n'a rien à
traduire seul.

Un **clic sur le stick droit** réduit la colonne à ses images (le logo en carré, sans les noms des consoles), pour laisser plus de
place aux jeux ; un autre clic remet les noms. Le menu s'en souvient.

Les images des consoles sont celles de RetroArch (son thème « systematic ») : l'app les prend dans le RetroArch qu'elle a téléchargé,
ou sur GitHub, et les envoie dans `/retro-switch/launcher/consoles/` avec le menu et avec les jeux de chaque console. « Image de la
console… », sur la page d'une console, en met une à toi à la place (clic droit : celle de RetroArch à nouveau).

**B** ouvre les **Collections** : des onglets à toi, après ceux des consoles, avec des jeux de toutes les consoles. Une collection a un
nom et des recherches : « mario » y met tous les jeux dont le nom contient ce mot, sur toutes les consoles (accents et majuscules à
part), et d'autres recherches s'y ajoutent (« zelda », « mario kart »…). Le jeu choisi en ouvrant les collections peut y être ajouté
à la main, ou retiré de ce qu'une recherche a trouvé. Les collections se renomment (Y) et se suppriment (X deux fois) ; les jeux restent
sur la carte. A lance un jeu d'une collection comme sa console le lance. Elles sont dans `/retro-switch/launcher/collections.txt`, qui
s'écrit aussi à la main :

```
[Mario]
cherche = mario
cherche = zelda
jeu = nes/Duck Tales 1.nes
sans = snes/Mario Paint (Europe).sfc
```

**−** ouvre les **Réglages** de RetroArch, en français, sans passer par son menu : une page pour toutes les consoles (bouton du menu en
jeu, sauvegarde auto de l'état, format et lissage de l'image, compteur d'images par seconde…) et une pour la console affichée : son
émulateur (`/retro-switch/cores.txt`) et les options choisies de son core (par exemple pour la DS : rendu 3D sur un cœur à part,
disposition des écrans, écran tactile). Haut et bas choisissent, gauche, droite ou A changent, Y remet la valeur par défaut, L et R
changent de page. Les changements vont dans `/retroarch/retroarch.cfg` et `/retroarch/config/<core>/<core>.opt`, les autres lignes y
restent, et comptent au prochain jeu lancé.

- Ouvre-le **en maintenant R au lancement d'un jeu** (title takeover) : un jeu 3DS a besoin de toute la mémoire, que l'album ne donne pas.
- Tant qu'il est à l'écran, la carte SD est joignable depuis le PC par **câble USB** (comme un téléphone, MTP, sans pilote) et par
  **Wi-Fi** (FTP, port 5000, l'adresse est en bas de l'écran).

Sur la carte :

```
/switch/retro-switch.nro                         le menu
/switch/retro-switch/<jeu>.nro                   les jeux 3DS
/retro-switch/games/<jeu>/                       leurs fichiers (exheader.bin, code.bin, romfs.bin, exefs/)
/retro-switch/saves/<title id>/                  leurs sauvegardes, log.txt et cheats.txt (codes de triche)
/retro-switch/roms/<console>/                    les ROM : gb, gbc, gba, nes, snes, sms, gg, md, 32x, pce, nds, n64, psx, dc, arcade, a2600, a7800, lynx (jaquettes dans covers/)
/retroarch/cores/<cœur>_libretro_libnx.nro       les émulateurs (RetroArch : mGBA pour la GBA, melonDS pour la DS, PCSX ReARMed pour la PlayStation ; un .vcd de POPStarter devient un .bin/.cue)
/retroarch/cores/system/                         les BIOS (PlayStation : scph5502.bin… ; GBA : gba_bios.bin ; facultatifs)
/retro-switch/cores.txt                          facultatif : « md = sdmc:/retroarch/cores/picodrive_libretro_libnx.nro »
```

Chaque console rétro prend le premier émulateur présent de sa liste : Game Boy gambatte, sameboy, gearboy, mgba ; NES mesen,
nestopia, fceumm, quicknes ; Super Nintendo snes9x, snes9x2010, bsnes ; Master System et Game Gear genesis_plus_gx, picodrive,
gearsystem ; Mega Drive genesis_plus_gx, picodrive. L'app installe le premier de la liste ; RetroArch gère ensuite les
overlays, les filtres et les sauvegardes d'état.

### Switch 2

Avec « Pour quelle console ? » sur **Switch 2** (fiche d'un jeu 3DS), l'app fait tout pour la Switch 2 : les jeux 3DS en
`<jeu>-switch2.nro`, le menu compilé avec ounce-devkit (il ne montre que les jeux de la Switch 2), et les émulateurs depuis
**RetroArch pour Switch 2** ([retroarch-s2](https://github.com/NerdsMcGee/retroarch-s2)), installé en entier sur la carte au premier
« Installer l'émulateur ». Les consoles exigeantes (Nintendo 64, Dreamcast) y sont bien plus fluides. Le menu n'affiche que les
consoles qui ont des jeux sur la carte.

L'app sait pour quelle console est la carte en y regardant : le dossier de kaiHEN (ou NS2xUSBDirect par USB) dit Switch 2,
celui d'Atmosphère dit Switch. Le kit Switch 2 (ounce-devkit) s'installe depuis l'app (« Installer le kit Switch 2 »).

**Jeux Switch et Switch 2** : la console « Switch / Switch 2 » de l'app prend tes dumps (.nsp, .xci, .nsz, .nup, et les parties
.001, .002… de 7-Zip), les met dans `SD:/Games/` et installe [NX2 BreRun](https://github.com/byizmysh/nx2-brerun) (« Installer NX2
BreRun », vérifié par sa somme SHA-256). Deux BreRun se partagent les jeux, et le menu Retro Switch a un onglet pour chacun ; A ouvre
le bon BreRun, où l'on choisit le jeu (sous kaiHEN, BreRun ne se laisse pas dire quel jeu lancer) :

- onglet **Switch** (les .nsp, .xci, .nsz Switch 1) : **NX2 BreRun SW1**, `/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro`, la version
  officielle (1.3, ou 1.2) que l'app installe, corrigée à l'envoi (limite de 150 000 fichiers relevée, cache des services en ligne d'Epic que
  demande Professor Layton, nom « NX2 BreRun SW1 ») ; ses réglages et sauvegardes sont dans son dossier ;
- onglet **Switch 2** (les .nup, et les dumps dont le title id commence par 04) : **NX2 BreRun SW2**, `/switch/nx2-brerun/nx2-brerun.nro`,
  la version Switch 2 seule compilée avec le kit BreRun de Retro Switch, plus légère : elle laisse assez de mémoire à Ocarina of Time et à
  son randomizer (Loader room 512 Mo). L'app ne la remplace jamais.

**Sauvegardes Switch 1** (console Switch / Switch 2, « Sauvegarde Switch 1… ») : une sauvegarde faite par JKSV sur la Switch 1
(son dossier `/JKSV/<jeu>/<sauvegarde>/`, ou son .zip, copié sur le PC) part vers la Switch 2. Pour un jeu lancé par NX2 BreRun, elle
va dans un emplacement libre du jeu (`/switch/nx2-brerun-sw1/contents/<title id>/saves/direct/slot-N/`, celui de NX2 BreRun SW1, le title id lu dans le nom du dump),
sans toucher aux autres : il suffit de choisir cet emplacement dans BreRun (Y → Données sauvegardées → Y). Pour un jeu installé, elle va
à côté des sauvegardes de [JKSV-NS2](https://github.com/Aster145/JKSV-NS2) (« Installer JKSV-NS2 ») dans `/JKSV/<jeu>/`, où on la
restaure ; JKSV-NS2 doit avoir déjà fait une sauvegarde du jeu, pour que son dossier existe.

**Mods des jeux Switch** (« Mods… » sur un jeu de la console Switch, `app/switch_mods.py`) : un mod tel qu'on le télécharge
(GameBanana…), en .zip, .7z, .rar, en dossier, ou un patch .ips / .pchtxt. L'app trouve son `romfs/` (dans `romfs/`,
`<title id>/romfs/`, `atmosphere/contents/<title id>/romfs/`…), refuse un mod fait pour un autre jeu, fait un pack de chaque variante
(« Rouge », « Bleu »… : allume celle que tu veux), et le range comme NX2 BreRun le veut, dans le dossier du jeu du bon BreRun
(`/switch/nx2-brerun-sw1/contents/<title id>/` pour un jeu Switch 1, `/switch/nx2-brerun/…` pour un Switch 2) : `mods/<pack>/romfs/`,
allumé dans `profiles/selection.txt` (tes autres packs et ton emplacement de sauvegarde lié gardés ; le dernier de la liste gagne quand
deux changent le même fichier, ↑ ↓ pour l'ordre). Les patchs de code vont dans `exefs_patches/` (le mode LayeredFS les prend) et
`downloads/ips/` (pour le mode Direct, à importer une fois dans BreRun : Y → IPS patches → Import from SD card). Les codes de triche et
les exécutables remplacés ne sont pas repris. Le title id vient du nom du dump (`[0100…]`), sinon du ticket de l'NSP, sinon tu le
tapes. Chaque changement part tout de suite sur la console ; les mods restent aussi sur le PC (`~/.retro-switch/switch-mods/`).

**GameTDB** (Switch et Switch 2, `app/gametdb.py`) : « Jaquettes » prend d'abord sur [GameTDB](https://www.gametdb.com) le scan de la
boîte de chaque dump (une jaquette choisie à la main ou de Skraper est gardée ; l'image de l'eShop de titledb est remplacée), sa
boîte entière coupée en dos et tranche (la fiche du jeu et l'étagère du menu), et ses infos (titre français, résumé, année, genre,
joueurs, studio, éditeur). GameTDB range les jeux sous un code à lui (cinq lettres et chiffres, celui de la boîte) et non sous le
title id : l'app cherche le jeu par son nom (celui du dump, et celui que titledb donne à son title id), la version française ou
européenne d'abord ; sinon donne-lui son code (clic sur la jaquette → « Code GameTDB », celui de l'adresse de sa page). Sa base
(switchtdb.zip) est téléchargée une fois par mois ; si GameTDB refuse l'app, télécharge-la avec ton navigateur (www.gametdb.com →
Switch → Downloads) et donne-la à l'app (« Base GameTDB… »). Les jeux Switch 2 y sont cherchés aussi, et dans sa base Switch 2 quand
elle existera.

**Ce qui est déjà sur la console** : « Voir ce qui est sur la console » lit la carte (USB, FTP ou carte dans le PC) et marque chaque
jeu (« ✓ sur la console », ou « à renvoyer » s'il manque un morceau). Un jeu que la carte a et que la bibliothèque n'a pas apparaît aussi, « sur la
console seulement » : clic droit → « Copier sur le PC » (par USB, 2 Go au plus par fichier ; au-delà, la carte dans le PC ou le FTP).
Supprimer un jeu dans l'app (✕, après confirmation) le retire de la bibliothèque et de la carte, avec ses jaquettes et images (ses
sauvegardes restent) ; si la console n'est pas joignable, il est retiré au prochain envoi ou à la prochaine lecture de la carte. On coche des jeux (un par un, tous, aucun, ou ceux absents) et
« Envoyer la sélection » n'envoie qu'eux, avec leurs jaquettes ; « Envoyer tout » envoie toute la console comme avant.
« Envoyer les jaquettes » n'envoie que les jaquettes de la console (celles qui ont changé), sans toucher aux ROM : une jaquette
remplacée par une image d'un autre format (un .jpg à la place d'un .png) voit l'ancienne retirée de la carte, pour que le menu
montre la nouvelle.

**GameCube et Wii** : Dolphin, un émulateur à part. « Installer Dolphin » met dans `/switch/dolphin/dolphin.nro`
[dolphin-nx2](https://github.com/MegaCadeDev/dolphin-nx2) pour une carte de Switch 2 (kaiHEN), ou
[dolphin-nx](https://github.com/NaGaa95/dolphin-nx) pour une carte de Switch. Les jeux (.iso, .rvz, .gcz, .wbfs, .wia, .wad…) vont
dans `/retro-switch/roms/gc/` et `/retro-switch/roms/wii/`, avec leurs jaquettes libretro, et le menu lance le jeu choisi directement
(`--game`). Un .iso n'est pas deviné : ajoute-le dans la bonne console (PlayStation, GameCube, Wii ou PlayStation 2).

**PlayStation 2** (Switch 2) : [SW2PS2](https://github.com/Rodpad/SW2PS2). « Installer SW2PS2 » le met dans
`/switch/sw2ps2/sw2ps2.nro` ; les jeux (.iso, .chd, .cso, .zso, .ciso, .gz, .cue/.bin, et les .iso découpés en .001, .002…) vont dans
`/roms/ps2/` et le BIOS de ta console (« BIOS PS2… ») dans `/bios/ps2/`, les dossiers où SW2PS2 regarde lui-même. Le menu lance le
jeu choisi : il l'écrit dans `/switch/sw2ps2/launch.json`, que SW2PS2 lit à son démarrage.

**PSP** (Switch et Switch 2) : PPSSPP, la version [ppsspp-nx](https://github.com/NaGaa95/ppsspp-nx) (une même version a
`PPSSPP-NX2.nro` pour la Switch 2 et `PPSSPP.nro` pour la Switch ; « Installer PPSSPP » met celui de ta console dans
`/switch/ppsspp-nx/`). Les jeux (.iso, .cso, .chd, .pbp, .zso) vont dans `/switch/ppsspp-nx/games/`, sa propre bibliothèque ; aucun
BIOS à fournir. Un .iso ou un .cso est lu à l'ajout : celui d'un UMD (dossier PSP_GAME) va dans PSP, celui d'un DVD de PS2 dans
PlayStation 2. Le menu donne à PPSSPP le jeu choisi.

**PS Vita** (Switch et Switch 2) : Vita3K, la version [Vita3K-nx](https://github.com/NaGaa95/Vita3K-nx) (`Vita3K-NX2.nro` ou
`Vita3K.nro` dans `/switch/vita3k/`). Vita3K a besoin du firmware de la Vita : « Firmware Vita » télécharge sur le PC les trois fichiers
officiels de Sony (≈ 320 Mo, vérifiés par leur SHA-256, gardés pour la fois suivante) et les met dans `/switch/vita3k/install/` sous les
noms qu'il attend ; « Mes .PUP… » prend tes fichiers à la place. La console n'a jamais besoin d'Internet. Ensuite, une fois
dans Vita3K : Firmware → fichiers locaux. Les jeux (.vpk, .pkg) sont envoyés dans `/switch/vita3k/install/` ; Vita3K les installe
(Fichiers → ce dossier → le jeu → Installer ; un .pkg demande aussi sa licence zRIF). Le menu Retro Switch montre alors les jeux
installés, avec leur nom et leur icône, et les lance directement ; « Installer N jeux », en dernier, ouvre Vita3K pour ceux qui
attendent.

**Randomizer Ocarina of Time** (Switch 2) : la page « Randomizer OoT » crée des seeds du remake Switch 2 avec
[OOTRR](https://github.com/ootrando/ootrr) (GPL-3), quand tu veux. Toutes ses options sont en français (préréglages, monde, mélanges,
clés, objectifs, départ, difficulté ; « Montrer aussi les options avancées » pour les plus rares), et une option qu'une autre empêche est
grisée avec la raison. Le premier chargement télécharge OOTRR depuis sa page GitHub et le vérifie (SHA256SUMS.txt) ; l'app le pilote
ensuite par `ootrr serve --stdio`, sans ouvrir de port. Le jeu : ton .nup de la bibliothèque Switch (`[0400486024dec000]` dans le nom,
version 1.1.1), ou celui que tu choisis. « Créer la seed et l'installer » fait la seed, son mod, et le met dans
`/switch/nx2-brerun/contents/0400486024DEC000/mods/OOTRR/romfs/`, un pack de mods de NX2 BreRun, et l'active dans sa sélection
(`profiles/selection.txt`, tes autres packs gardés) : Y sur le jeu → Mods le montre sur On. La console n'a qu'une seed à la
fois : la nouvelle prend la place de l'ancienne, et chaque seed reste sur le PC (`~/.retro-switch/randomizer/seeds/`, avec sa solution)
pour être remise d'un clic. Chaque seed a ses sauvegardes : quand elle quitte la carte, l'emplacement de NX2 BreRun
(`saves/direct/slot-N/`, celui que `/slot=N` désigne, sinon le 1) est copié sur le PC avec elle (`seeds/<seed>/saves/`, la copie
d'avant dans `saves.prev/`) puis vidé ; il revient quand tu la réinstalles, et une nouvelle seed trouve l'emplacement vide. Les
sauvegardes du jeu sans seed attendent dans `randomizer/saves-jeu/` et reviennent quand tu retires le randomizer. (Le mode LayeredFS
de BreRun garde ses sauvegardes dans le jeu hôte : celles-là ne bougent pas.)
« Apparence de Link » met dans le mod les couleurs des tuniques, de l'équipement, des cheveux, de Navi… (d'origine, tout au hasard,
une teinte au hasard, ou partie par partie) et la ligne « Randomizer » sous le logo du titre, qui montre que le mod est chargé ;
« Couleurs » sur une seed refait son mod avec l'apparence choisie, sans changer la seed. « Journaux de NX2 BreRun » copie sur le PC ce
que BreRun a noté au lancement du jeu (`contents/0400486024DEC000/log.txt`, plantages, erreurs de lancement). Les trousseaux de clés
(Clés → « Trousseaux de clés ») ne sont pas dans la 0.9.1 : « Version d'OOTRR : Nightly », en haut de la page, prend sa version de
développement (la release `nightly-build` d'OOTRR, refaite chaque jour), qui les a, comme ses autres nouveautés, moins testées ; son
auteur note les trousseaux « non testés en jeu ». « Stable » revient à la dernière version publiée. Une seed se refait avec la
version qui l'a faite.

**Tout envoyer (images et manuels)** : un seul bouton pour toutes les consoles qui ont des jeux : ce que Skraper a fait (et GameTDB
pour la Switch) est repris, envoyé à la console, puis les manuels ; une console qui échoue est dite, les autres continuent. Les ROM
ne sont pas renvoyées.

**Le reste de Skraper** (`app/extras.py`) : si tu lui fais faire aussi le dos de la boîte (*box2dback*), sa tranche (*box2dside*), le
support (*support*), le logo (*wheel*), une capture (*screenshot*), l'écran titre (*screenshottitle*) et le gamelist.xml (les infos),
« Images de Skraper » (et chaque envoi) en fait, à côté des ROM, `spines/`, `backs/`, `supports/`, `logos/`, `shots/`, `titles/` et
`info/<jeu>.txt`, envoyés avec les jaquettes : la vraie tranche sur l'étagère, les cartouches, les logos, la fiche du jeu, et les
collections par **genre** (« genre = Plates-formes » dans `collections.txt`, ou « Ajouter un genre… » sur la console). Les **manuels**
(*manual*, en PDF) deviennent des pages JPEG (`notices/<jeu>/001.jpg`…, 1440 pixels de haut, lues par Qt) avec « Envoyer les manuels »,
à part : quelques mégaoctets chacun, ils ne partent pas avec les ROM.

**Jaquettes de Skraper** : si tu passes [Skraper](https://www.skraper.net) (compte ScreenScraper) sur les dossiers de la
bibliothèque, l'app reprend ses boîtes : `media/box2dfront/` (ou la boîte 3D, l'image composée, à défaut une capture) et les images de
`gamelist.xml`, même avec le MD5 que Skraper ajoute aux noms. Elles sont réduites en JPEG de 600 pixels pour le menu, passent avant
celles de libretro (« Jaquettes », ou « Jaquettes de Skraper » pour toutes les consoles d'un coup), et une jaquette choisie à la main
reste. Les dossiers de Skraper (`media/`, manuels, vidéos) et `gamelist.xml` ne sont jamais envoyés sur la carte.

**Jaquette à la main** : sur la fenêtre de jaquette d'un jeu, « Image sur ce PC… » prend un .png ou .jpg à toi, et « Image en URL… »
un lien d'image du web (clic droit sur l'image → « Copier l'adresse de l'image ») : l'app la télécharge (png, jpg, webp, gif, bmp),
la réduit en JPEG de 600 pixels, la renomme comme la ROM et la range dans `covers/`. Certains sites (boutiques…) refusent les
téléchargements hors navigateur : clic droit sur l'image → « Copier l'image », puis « Coller l'image copiée » dans la même fenêtre.
Une jaquette choisie ainsi reste quand les jaquettes sont cherchées de nouveau.

### Fichiers système 3DS et jaquettes

Certains jeux (New Super Mario Bros. 2, Tomodachi Life, Miitopia…) ont besoin des **fichiers système de la 3DS** : les données
Mii et la police. Au démarrage, l'app les cherche toute seule sur le PC, comme le faisait 3Dii U : dans les dossiers d'Azahar,
de Citra ou de Lime3DS, et dans Téléchargements, le Bureau, Documents et les racines des disques (un dossier de 3DS ou le
`games/system_archives` de l'ancienne version 3Dii U). Sinon : **Prérequis → Fichiers système 3DS → Importer depuis un
dossier…** Un jeu qui en a besoin et ne les a pas affiche « Fichiers 3DS manquants ». Ils partent avec le jeu au prochain envoi,
sans recompiler.

Les **jaquettes** des jeux 3DS du menu de la console viennent de GameTDB (par le code produit du jeu, comme dans 3Dii U) ou des
vignettes de libretro (par le nom du jeu). Elles sont téléchargées une fois puis envoyées avec le jeu. Pour en choisir une
autre, mets un fichier `cover.jpg` ou `cover.png` dans le dossier du jeu (`games/<jeu>/`).

### Langue et menu en jeu (jeux 3DS)

Un jeu 3DS démarre **en français** s'il a le français (la version européenne ou américaine), sinon dans la langue de la console.
Le menu en jeu (**+** et **−** ensemble) en propose une autre : « Langue du jeu », au prochain lancement. Ce menu est en français.

### Codes de triche (jeux Switch 2, NX2 BreRun)

« Installer NX2 BreRun (triches) » (page Switch / Switch 2) met sur la carte une version de NX2 BreRun avec des codes de triche,
compilée depuis [port/brerun/](../port/brerun/README.md) : `/switch/nx2-brerun/nx2-brerun-triches.nro`, à côté du tien (mêmes
mods, sauvegardes et réglages). Dans le menu, **−** sur l'onglet Switch 2 → **Lanceur** → NX2 BreRun (triches). En jeu, **+** et
**−** ensemble → **Cheats** : les codes du jeu (A les active ou les coupe), au format d'Atmosphère, dans
`/switch/nx2-brerun/contents/<title id>/cheats/<build id>.txt` (celui de `/atmosphere/contents/…` est lu sinon), et **Search
memory** : le type (8, 16, 32, 64 bits, ou flottant), la valeur (au D-pad), « New search », puis en jouant « Keep » (égal, a
changé, n'a pas changé, a augmenté, a diminué) ; dans « Results », A sur une adresse en fait un code (la valeur choisie), activé
et enregistré. La recherche voit les données du module principal, le tas du jeu et la mémoire qu'il s'est donnée dans la région
« alias » (là où un jeu Switch 2 garde l'essentiel de son état ; un code y est de la région 2, comme ceux d'Atmosphère). Un jeu
garde souvent un nombre à plusieurs endroits : si un code ne le tient pas, c'était une copie (celle de l'affichage, par exemple) ;
une autre adresse des résultats est la bonne. Le journal du jeu dit, à la première fois que les codes tournent, combien de valeurs
ils ont écrites. **Y** sur un code ouvre sa page : son **nom** (Haut/Bas change la lettre, Gauche/Droite se déplace, Y efface,
A valide), la **valeur** qu'il garde (pour un code qui n'en garde qu'une, comme ceux de la recherche) et **Supprimer** (A deux
fois) ; le fichier de codes et `toggles.txt` sont réécrits. Le menu en jeu (celui de BreRun et les triches) est en français
quand la console l'est, comme l'écran de lancement de BreRun (sa bibliothèque, ses menus ; les textes faits avec des nombres
restent en anglais). Cette version ne montre que les jeux Switch 2 (les autres ne s'y lancent pas) ; un fichier vide
`/switch/nx2-brerun/show-switch1` les fait revenir. Sur le PC, **Triches Switch 2…** (page Consoles rétro → Switch) lit les codes de
la console (« Lire depuis la console »), les montre jeu par jeu, et permet de les activer ou couper, de les renommer, de changer
leur valeur ou leurs lignes, d'en ajouter et d'en supprimer ; « Mettre à jour sur la Switch 2 » les remet sur la carte (pris au
prochain lancement du jeu). N'utilise pas « Mises à jour de BreRun » dans cette version : elle mettrait la version officielle, sans
les triches, à sa place (« Installer NX2 BreRun (triches) » de l'app la met à jour). Seulement pour les jeux Switch 2 (la version Switch 1 de BreRun ne se recompile pas : ses sources ne sont pas
publiques).

### Codes de triche (jeux 3DS)

Dans le menu en jeu (**+** et **−** ensemble), **Codes de triche** liste les codes du jeu : **A** les active ou les coupe, **X** les
modifie, **Y** deux fois les supprime, et « Ajouter un code... » en ajoute un au clavier (un nom, puis les lignes `XXXXXXXX YYYYYYYY`). Ce
sont des codes Action Replay au format Gateway, celui de Luma3DS, CTRPF et Citra ; les codes actifs tournent à chaque image.

Avant de lancer le jeu, l'écran de la bannière 3D les montre aussi : **Y** (Réglages) → **Codes de triche**, où chaque
code s'active ou se coupe (A, ou Gauche/Droite).

Ils sont gardés dans `/retro-switch/saves/<title id>/cheats.txt`, au format de Citra (`[Nom du code]` puis les lignes ;
`*citra_enabled` pour ceux qui sont actifs). Un fichier de Luma, `/cheats/<title id>.txt`, est lu aussi, et les codes d'une
version 3Dii U du jeu (`/switch/<jeu>/save/cheats.txt`) sont repris tant que le jeu n'a pas encore les siens.

« Chercher une valeur dans la mémoire... » trouve où le jeu garde un nombre (vies, rubis, argent) : une **valeur connue** (le nombre affiché)
ou **inconnue** (la mémoire copiée), puis, en jouant entre deux, garder ce qui vaut tel nombre, ce qui a changé, augmenté ou
diminué ; une adresse restante reçoit une valeur et devient un code si on la nomme.

Le reste du fonctionnement des jeux 3DS (écran de démarrage, menu en jeu, dispositions, packs de textures, mods, multijoueur local)
est décrit dans [docs/3ds-games.md](3ds-games.md) et les autres pages de [docs/](.).

### Final Fantasy XIII sur Switch 2 (Gungnir)

[Gungnir](https://github.com/RAM-1EL/gungnir) (RAMIEL), le portage Switch 2 de fnxf_xiii : son NRO vient de sa page GitHub
(« Installer Gungnir »). « Ajouter ton jeu (dossier)… » prend un dossier qui contient les fichiers de tes trois disques (un
sous-dossier par disque), celui du disque 1 seul, ou un dossier avec les trois images `.iso` (Redump ou autre) : l'app en
sort elle-même les fichiers sur le PC (de la place est nécessaire sur le disque de `~/.retro-switch`, autant que les images, le
temps de l'envoi), puis lit dans chaque `default.xex` le Title ID (535107E4), le Media ID
(602A3E5A pour le disque 1) et le numéro du disque, et envoie le disque 1, puis les disques 2 et 3 sans les fichiers qu'il a déjà,
dans `/switch/fnxf_xiii/assets/`. Pour savoir sans l'app ce qu'est une image : `python app/xiso.py <image.iso>` (Title ID,
Media ID, numéro du disque, et « OK » si c'est l'édition que le portage attend). Environ 17 Go sur la carte ; le premier démarrage compile les shaders (8 minutes, une fois).

**Une image par portage** : « Image… » sur la page d'un portage prend une image à toi (une jaquette, par exemple), la met à la
bonne taille et l'envoie dans `/retro-switch/launcher/ports/<id>.jpg` ; le menu la montre dans l'onglet Portages. L'image peut venir de ce
PC, d'un lien (« Copier l'adresse de l'image » dans le navigateur, puis Ctrl+V) ou du presse-papiers (« Copier l'image », puis
« Coller l'image copiée »).

### Final Fantasy XIII-2 sur Switch 2 (à compiler sur ton PC)

Le jeu Xbox 360, recompilé : [fnxf_xiii-2](https://github.com/recomp-nx/fnxf_xiii-2) (Switch 1) avec la couche Switch 2 que
[Gungnir](https://github.com/RAM-1EL/gungnir) a faite pour FF XIII, appliquée par `port/ff13-2-switch2/ff13-2-switch2.patch`. Le
code du jeu vient de tes propres fichiers (les cinq `.xex` du disque et les cinq `.xexp` de la mise à jour 6) : il se compile chez
toi, sous WSL. Dans l'app : Consoles rétro → Portages → Final Fantasy XIII-2, « Ajouter ton jeu (dossier)… » avec le dossier de
l'image `.iso` du disque ou de ses fichiers (le fichier `tu0000000b_00000000` de la mise à jour dedans : l'app vérifie Title ID, Media ID et version, et
les envoie dans `assets/`), puis « Compiler et installer » (WSL, en root : aucun mot de passe ; plusieurs heures la première fois).
À la main : `bash port/ff13-2-switch2/build.sh all GAME=/mnt/e/<dossier>` ; le détail est dans
[port/ff13-2-switch2/README.md](../port/ff13-2-switch2/README.md). Le résultat va dans `/switch/fnxf_xiii-2/` de la carte, avec
le contenu du disque dans `assets/`. Expérimental, pas encore essayé sur console.

### Zelda 3 HD-2D sur Switch 2 (A Link to the Past en 3D)

[Zelda 3 HD-2D](https://github.com/promptnpray/zelda-a-link-to-the-past-3d-remaster) (promptnpray, sur
[snesrev/zelda3](https://github.com/snesrev/zelda3), MIT) : A Link to the Past en vrai 3D avec les personnages en pixel art.
Ce dépôt le compile pour la Switch 2 (`port/zelda3-hd2d/` : libounce, l'OpenGL d'OunceVK, switch-sdl2) dans GitHub Actions
et le publie en release `zelda3-hd2d-…`, sans aucune donnée du jeu. Dans l'app : Portages → Zelda 3 HD-2D, « Installer », puis
« Ajouter ton jeu… » avec la ROM **américaine** (SHA-1 sans en-tête 6d4f10a8…) : l'app la prépare sur le PC avec les outils du
jeu (`zelda3_assets.dat`, Pillow et PyYAML installés à part par eux la première fois) et l'envoie dans `/switch/zelda3-hd2d/`.
Une ROM française ajoutée de la même façon donne les textes en français (`zelda3_language_fr.dat`, à choisir dans les réglages
du jeu : clic sur le stick gauche). Les menus du jeu sont en français quand la console l'est (`port/zelda3-hd2d/fr.txt`).
Tourne sur Switch 2 ; s'il rame : Réglages → Filtres d'image → Résolution 3D à 75 % ou 50 %, et Lueur et profondeur sur NON.

### Un disque USB à côté de la carte (Switch 2)

Sur une Switch 2, le menu Retro Switch lit et écrit un disque USB (FAT32 ou exFAT ; exFAT pour un fichier de plus de 4 Go) branché
sur la console : le lecteur USB de [NX2 BreRun](https://github.com/byizmysh/nx2-brerun), repris de
[nx2-flow](https://github.com/Olmectron/nx2-flow) (`port/launcher/usb/`, GPL-2.0-or-later : le `retro-switch.nro` de la Switch 2
est donc sous GPL). Sur la fiche d'un jeu (X), **R** l'envoie sur le disque ou le remet sur la carte : copié, relu et comparé, puis
enlevé de là où il était ; la place libre est vérifiée avant. Le disque a le même rangement que la carte (`SD:/Games/x.nup` va dans
`usb:/Games/x.nup`, une ROM GameCube dans `usb:/retro-switch/roms/gc/`). Les jeux du disque restent dans les listes avec une marque
USB dans le coin de leur jaquette (la jaquette et les sauvegardes restent sur la carte), même disque débranché (marque grisée :
le menu garde la liste de chaque disque dans `/retro-switch/launcher/usb/`). Chaque disque est reconnu à son numéro de série : son
nom, la couleur et le chiffre ou la lettre de sa marque se règlent dans Réglages → Toutes les consoles (« Disque USB : … »). Un
jeu Switch 2 en `.nup` dont le nom porte son Title ID (`[04…]`) se lance depuis le disque : NX2 BreRun le lit lui-même (son chemin
`usb:/<title id>/…`) ; les autres, R les remet d'abord sur la carte. Vont sur le disque : les jeux Switch et Switch 2, les ROM (une `.m3u` avec ses disques et leurs pistes), les données des
portages. Le menu note ce qui est sur le disque dans `/retro-switch/launcher/usb.txt` ; l'app PC le lit (« Voir ce qui est sur la
console ») et montre ces jeux « sur l'USB de la console ». Avec le disque en bas, le câble du PC ne peut pas être branché en même
temps. Pas encore essayé sur console.

### GitHub et sa limite

Les émulateurs, les portages et les mises à jour viennent des pages GitHub de leurs auteurs. Sans compte, GitHub permet 60
demandes par heure depuis un PC (« HTTP Error 403: rate limit exceeded » au-delà). L'app garde chaque réponse sur le PC
(`~/.retro-switch/github/`) : la même question n'est reposée qu'après 15 minutes, et quand GitHub refuse, elle se sert de la
dernière réponse. Pour ne plus y penser : Réglages → « Jeton GitHub », avec un jeton fait sur github.com (Settings → Developer
settings → Fine-grained tokens, sans aucune permission : il ne sert qu'à lire les pages publiques) ; la limite passe à 5000.

## Le dépôt

| Dossier | Contenu |
|---|---|
| `app/` | l'app PC : `retro_switch.py` (la fenêtre, `ui/Main.qml`), `backend.py` (son travail), `test_app.py` |
| `port/launcher/` | le menu de la console (`launcher.cpp`), ses serveurs MTP et FTP ; `tools/launcher/build_launcher.py` le compile |
| `port/switch/` | le port Switch des jeux 3DS (frontend, rendu OpenGL et deko3d) ; `port/common/` le générateur de shaders |
| `third_party/3dsrecomp/` | le recompilateur et le moteur (runtime) |
| `tools/switch/` | la compilation d'un jeu (`build_switch.py`), les liens vers la console (`console_link.py`), les anciennes fenêtres |
| `core/` | la lecture des dumps (déchiffrement, extraction, mods) et l'envoi par USB |

Les tests sans console : `python app/test_app.py`, `python tools/launcher/test_mtp.py`, `test_ftp.py`, `test_usb.py`, et
`python tools/selftest.py`.
