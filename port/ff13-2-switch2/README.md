# Final Fantasy XIII-2 sur Switch 2

*English below.*

[fnxf_xiii-2](https://github.com/recomp-nx/fnxf_xiii-2) (recomp-nx, GPL-3.0) est la recompilation statique de Final Fantasy XIII-2
(Xbox 360) pour la Switch 1. [Gungnir](https://github.com/RAM-1EL/gungnir) (RAMIEL, GPL-3.0) a porté son jumeau, fnxf_xiii
(Final Fantasy XIII), sur la Switch 2 sous kaiHEN : même base, plus une couche Switch 2 (la mémoire de kaiHEN, six cœurs, drako3d
et uam2rt pour le GPU, libounce). `ff13-2-switch2.patch` est cette couche appliquée à fnxf_xiii-2 (commit `447c959`).

**Rien n'est testé sur console pour l'instant.** Le patch s'applique en entier et le script compile ses dépendances sur GitHub
Actions (`.github/workflows/ff13-2-switch2.yml`), mais le jeu lui-même ne peut être compilé qu'avec tes propres fichiers.

## Ce qu'il te faut

- Ton disque de Final Fantasy XIII-2 Xbox 360 (Title ID `53510806`, Media ID `02E81F15`) et sa mise à jour 6 (version
  0.0.6.11), copiés sur le PC : `default.xex`, `z0070.xex`, `z0130.xex`, `z0160.xex`, `z0161.xex` et les cinq `.xexp` de la
  mise à jour (`default.xexp`, `z0070.xexp`, …), tous dans un même dossier.
- WSL avec Ubuntu 24.04 (`wsl --install -d Ubuntu-24.04` dans un terminal Windows), environ 40 Go de libre et quelques heures.

## Compiler

Dans Ubuntu (WSL), avec le dossier de Retro Switch :

```
cd /mnt/d/retro-switch/retro-switch/port/ff13-2-switch2
bash build.sh all GAME=/mnt/e/ff13-2
```

Avec l'image du disque plutôt que les xex : `ISO=/mnt/d/Games/<image>.iso TU=/mnt/d/Games/tu0000000b_00000000` à la
place de `GAME=`. Le script sort les cinq xex de l'image et vérifie que c'est la bonne édition (Title ID, Media ID, version).
`bash build.sh check ISO=... TU=...` ne fait que cette vérification ; sous Windows, sans WSL :
`py game_files.py C:\temp\ff13-2 "D:\Games\<image>.iso"`. Le SHA-256 de l'image ne dit pas grand-chose : deux copies du même
disque n'ont pas le même selon l'outil qui les a faites. C'est le Media ID des xex qui compte.

`GAME` est le dossier où sont tes xex et xexp (`E:\ff13-2` sous Windows devient `/mnt/e/ff13-2`). Le script demande ton mot de
passe Ubuntu au début (sudo, pour installer les outils). Chaque étape saute ce qui est déjà fait : si ça s'arrête, relance la même
commande. On peut aussi lancer les étapes une à une : `setup`, `deps`, `source`, `codegen`, `build`, `pack`.

Tout se fait dans `~/ff13-2-switch2` (une autre place : `WORK=...`). Le code du jeu fait à partir de tes fichiers ne quitte pas ton
PC : il n'est que dans ton NRO. Ne le partage pas.

## Sur la carte SD

1. Copie le dossier `switch` de `~/ff13-2-switch2/out/sd` à la racine de la carte (sous Windows :
   `\\wsl$\Ubuntu\home\<toi>\ff13-2-switch2\out\sd`). Il contient `/switch/fnxf_xiii-2/fnxf_xiii-2.nro`, les listes de shaders
   et le pack de langue polonais.
2. Copie dans `/switch/fnxf_xiii-2/assets/` le contenu de ton disque, puis les fichiers de la mise à jour 6 : l'arborescence
   complète est dans le [README de fnxf_xiii-2](https://github.com/recomp-nx/fnxf_xiii-2#game-data).
3. Lance-le depuis le hbmenu de kaiHEN. Le premier démarrage compile les shaders du jeu (plusieurs minutes, une seule fois).

Ne lance jamais le NRO Switch 1 de fnxf_xiii-2 sur la Switch 2. Après un plantage, garde le dossier `log` de
`/switch/fnxf_xiii-2/` avant de relancer.

## Ce que fait le patch

- La couche Switch 2 de Gungnir 0.1.2 (sdk/, plume, renut, `switch2/`), avec les noms de fnxf_xiii-2.
- Les accès des fonctions natives de FF XIII-2 à la mémoire du jeu passent par `rex::memory::GuestPtr` (sur Switch 2, les vues
  physiques 0xC0000000 et 0xE0000000 sont repliées sur une seule : `base + adresse` y tomberait à côté), comme Gungnir l'a fait
  pour celles de FF XIII.
- Les cœurs des threads du jeu suivent ceux de FF XIII-2 (ses points d'entrée), sur les six cœurs ; `fnxf_xiii_2_core0` aussi.
- Laissés de côté : les diagnostics de Gungnir propres aux adresses de FF XIII (le test audio de son mixeur).

Compilé avec drako3d 0.5.1 et uam2 (ouncebrew) corrigés par les deux patchs de Gungnir, et glslang pour la console compilé par
le `switch2/shaderkit` de [Murasama](https://github.com/RAM-1EL/murasama).

`stfs_extract.py` (le paquet de la mise à jour) vient de [FFXIII-2-NX](https://github.com/BlackDes1/FFXIII-2-NX) (BlackDes1,
GPL-3.0).

Licence : GPL-3.0, comme fnxf_xiii-2 et Gungnir. Final Fantasy XIII-2 est © SQUARE ENIX ; projet de fans, sans lien avec SQUARE
ENIX, Microsoft ou Nintendo.

---

# Final Fantasy XIII-2 on the Switch 2

[fnxf_xiii-2](https://github.com/recomp-nx/fnxf_xiii-2) (recomp-nx, GPL-3.0) is the static recompilation of Final Fantasy XIII-2
(Xbox 360) for the Switch 1. [Gungnir](https://github.com/RAM-1EL/gungnir) (RAMIEL, GPL-3.0) ported its twin, fnxf_xiii
(Final Fantasy XIII), to the Switch 2 under kaiHEN: the same base, plus a Switch 2 layer (kaiHEN's memory, six cores, drako3d
and uam2rt for the GPU, libounce). `ff13-2-switch2.patch` is that layer applied to fnxf_xiii-2 (commit `447c959`).

**Nothing is tested on a console yet.** The patch applies whole and the script builds its dependencies on GitHub Actions
(`.github/workflows/ff13-2-switch2.yml`), but the game itself can only be built from your own files.

## What you need

- Your Final Fantasy XIII-2 Xbox 360 disc (Title ID `53510806`, Media ID `02E81F15`) and its Title Update 6 (version 0.0.6.11),
  copied to the PC: `default.xex`, `z0070.xex`, `z0130.xex`, `z0160.xex`, `z0161.xex` and the update's five `.xexp`
  (`default.xexp`, `z0070.xexp`, …), all in one folder.
- WSL with Ubuntu 24.04 (`wsl --install -d Ubuntu-24.04` in a Windows terminal), about 40 GB free and a few hours.

## Building

In Ubuntu (WSL), from the Retro Switch folder:

```
cd /mnt/d/retro-switch/retro-switch/port/ff13-2-switch2
bash build.sh all GAME=/mnt/e/ff13-2
```

With the disc image rather than the xex files: `ISO=/mnt/d/Games/<image>.iso TU=/mnt/d/Games/tu0000000b_00000000` instead of
`GAME=`. The script takes the five xex out of the image and checks it is the right edition (Title ID, Media ID, version).
`bash build.sh check ISO=... TU=...` does only that check; on Windows, without WSL:
`py game_files.py C:\temp\ff13-2 "D:\Games\<image>.iso"`. The image's SHA-256 says little: two copies of the same disc differ
depending on the tool that made them. What counts is the xex files' Media ID.

`GAME` is the folder with your xex and xexp files (Windows' `E:\ff13-2` is `/mnt/e/ff13-2`). The script asks for your Ubuntu
password at the start (sudo, to install the tools). Each stage skips what is already done: if it stops, run the same command
again. The stages can also be run one by one: `setup`, `deps`, `source`, `codegen`, `build`, `pack`.

Everything goes into `~/ff13-2-switch2` (elsewhere: `WORK=...`). The game code made from your files never leaves your PC: it is
only inside your NRO. Don't share it.

## On the SD card

1. Copy the `switch` folder of `~/ff13-2-switch2/out/sd` to the card's root (from Windows:
   `\\wsl$\Ubuntu\home\<you>\ff13-2-switch2\out\sd`). It holds `/switch/fnxf_xiii-2/fnxf_xiii-2.nro`, the shader lists and the
   Polish language pack.
2. Copy your disc's contents into `/switch/fnxf_xiii-2/assets/`, then Title Update 6's files: the full tree is in
   [fnxf_xiii-2's README](https://github.com/recomp-nx/fnxf_xiii-2#game-data).
3. Start it from kaiHEN's hbmenu. The first start compiles the game's shaders (several minutes, once).

Never start fnxf_xiii-2's Switch 1 NRO on the Switch 2. After a crash, keep the `log` folder of `/switch/fnxf_xiii-2/` before
starting again.

## What the patch does

- Gungnir 0.1.2's Switch 2 layer (sdk/, plume, renut, `switch2/`), with fnxf_xiii-2's names.
- FF XIII-2's native functions reach the game's memory through `rex::memory::GuestPtr` (on the Switch 2 the physical views
  0xC0000000 and 0xE0000000 are folded onto one: `base + address` would miss there), as Gungnir did for FF XIII's.
- The game threads' cores follow FF XIII-2's (its entry points), on six cores; `fnxf_xiii_2_core0` too.
- Left out: Gungnir's diagnostics tied to FF XIII's addresses (its mixer's audio test).

Built with drako3d 0.5.1 and uam2 (ouncebrew) fixed by Gungnir's two patches, and glslang for the console built by
[Murasama](https://github.com/RAM-1EL/murasama)'s `switch2/shaderkit`.

`stfs_extract.py` (the update's package) comes from [FFXIII-2-NX](https://github.com/BlackDes1/FFXIII-2-NX) (BlackDes1,
GPL-3.0).

License: GPL-3.0, as fnxf_xiii-2 and Gungnir. Final Fantasy XIII-2 is © SQUARE ENIX; a fan project, not affiliated with SQUARE
ENIX, Microsoft or Nintendo.
