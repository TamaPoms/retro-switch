"""Retro Switch, the PC app's work without its window (retro_switch.py draws it, and tests drive this directly).

- 3DS games: a dump read (tools/switch/gui_core.game_info), extracted into the games folder, its code found and recompiled for the Switch,
  the Switch 2 or both (tools/switch/build_switch.py), then sent to the console's card.
- The older consoles: a library of ROMs on this PC (<library>/<console>/), their covers from libretro's thumbnails, RetroArch's core for
  each console downloaded from libretro's build server, all sent to the card (/retro-switch/roms/<console>/, /retroarch/cores/).
- The console: its card reached by USB (the Retro Switch launcher open, a cable), Wi-Fi (FTP), the card in this PC, or a folder.

Settings live with the build tools' (~/.retro-switch/gui.json); this app's own keys start with a_."""
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import unicodedata
import urllib.parse
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools', 'switch'))
sys.path.insert(0, os.path.join(ROOT, 'core'))
import gui_core as core  # noqa: E402
import gh  # noqa: E402  (GitHub's API, its answers kept)
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core.LANG = 'fr'  # (gui_core's messages that have their French)


def _no_windows():
    """Windows: the app runs under pythonw, with no console, so every console program it starts (python for a step, tar/7z for a
    mod, pip, the compiler...) would open a terminal of its own. Every process it starts here gets none, and python.exe stands in for
    pythonw.exe so the programs a step runs share its hidden console."""
    if os.name != 'nt' or getattr(subprocess.Popen, '_rs_quiet', False):
        return
    base = subprocess.Popen

    class Quiet(base):
        _rs_quiet = True

        def __init__(self, args, *a, **kw):
            flags = kw.get('creationflags', 0) or 0
            if not flags & (subprocess.CREATE_NEW_CONSOLE | subprocess.DETACHED_PROCESS):
                kw['creationflags'] = flags | subprocess.CREATE_NO_WINDOW
            if isinstance(args, (list, tuple)) and args:
                args = [core.console_python(str(args[0]))] + list(args[1:])
            super().__init__(args, *a, **kw)

    subprocess.Popen = Quiet


_no_windows()

VERSION = '0.1.0'
APP_DEFAULTS = {
    'a_library': os.path.join(os.path.expanduser('~'), 'RetroSwitch', 'roms'),
    'a_target': 'switch',      # switch, switch2, both
    'a_send_after': True,       # send a game once it's built
    'a_link': 'usb',           # usb, ftp, sd, folder
}

# ---------------------------------------------------------------- the older consoles
# id: the card's folder (/retro-switch/roms/<id>/, port/launcher/launcher.cpp has the same), the ROMs' extensions, RetroArch's cores
# for it in the order the launcher tries them, and libretro's thumbnail collections (by extension where a console has two)
SYSTEMS = [
    {'id': 'gb', 'name': 'Game Boy', 'exts': ['.gb', '.sgb', '.zip'], 'cores': ['gambatte', 'sameboy', 'gearboy', 'mgba'],
     'thumbs': {'': 'Nintendo_-_Game_Boy', '.zip': 'Nintendo_-_Game_Boy'}, 'color': '#78A014'},
    {'id': 'gbc', 'name': 'Game Boy Color', 'exts': ['.gbc', '.zip'], 'cores': ['gambatte', 'sameboy', 'gearboy', 'mgba'],
     'thumbs': {'': 'Nintendo_-_Game_Boy_Color'}, 'color': '#C83C8C'},
    {'id': 'gba', 'name': 'Game Boy Advance', 'exts': ['.gba', '.zip'], 'cores': ['mgba', 'gpsp', 'vba_next'],
     'thumbs': {'': 'Nintendo_-_Game_Boy_Advance'}, 'color': '#5A46AA', 'bios': ['gba_bios.bin']},
    {'id': 'nes', 'name': 'NES', 'exts': ['.nes', '.fds', '.unf', '.zip'], 'cores': ['mesen', 'nestopia', 'fceumm', 'quicknes'],
     'thumbs': {'': 'Nintendo_-_Nintendo_Entertainment_System'}, 'color': '#E6781E'},
    {'id': 'snes', 'name': 'Super Nintendo', 'exts': ['.sfc', '.smc', '.fig', '.swc', '.zip'], 'cores': ['snes9x', 'snes9x2010', 'bsnes'],
     'thumbs': {'': 'Nintendo_-_Super_Nintendo_Entertainment_System'}, 'color': '#7C4DFF'},
    {'id': 'sms', 'name': 'Master System', 'exts': ['.sms', '.zip'], 'cores': ['genesis_plus_gx', 'picodrive', 'gearsystem'],
     'thumbs': {'': 'Sega_-_Master_System_-_Mark_III'}, 'color': '#0089CC'},
    {'id': 'gg', 'name': 'Game Gear', 'exts': ['.gg', '.zip'], 'cores': ['genesis_plus_gx', 'picodrive', 'gearsystem'],
     'thumbs': {'': 'Sega_-_Game_Gear'}, 'color': '#00A082'},
    {'id': 'md', 'name': 'Mega Drive', 'exts': ['.md', '.gen', '.smd', '.bin', '.zip'], 'cores': ['genesis_plus_gx', 'picodrive'],
     'thumbs': {'': 'Sega_-_Mega_Drive_-_Genesis'}, 'color': '#285ADC'},
    {'id': 'nds', 'name': 'Nintendo DS', 'exts': ['.nds', '.zip'], 'cores': ['melonds', 'desmume'],
     'thumbs': {'': 'Nintendo_-_Nintendo_DS'}, 'color': '#9698A5'},
    # PlayStation: a game is a .cue (its tracks, the .bin files it names, come with it), a .chd or a .pbp; one on several discs gets an
    # .m3u listing them (playlists), which the launcher shows in their place. 'parts': files taken in, not listed apart
    # (a POPStarter .vcd, the PS2's, is turned into a .bin and its .cue as it comes in: vcd_to_cue)
    {'id': 'n64', 'name': 'Nintendo 64', 'exts': ['.n64', '.z64', '.v64', '.zip'], 'cores': ['mupen64plus_next'],
     'thumbs': {'': 'Nintendo_-_Nintendo_64'}, 'color': '#009646', 'heavy': True},
    {'id': 'dc', 'name': 'Dreamcast', 'exts': ['.chd', '.cdi', '.gdi', '.m3u'], 'parts': ['.bin', '.raw'], 'cores': ['flycast'],
     'thumbs': {'': 'Sega_-_Dreamcast'}, 'color': '#F07814', 'heavy': True, 'bios': ['dc_boot.bin', 'dc_flash.bin']},
    {'id': '32x', 'name': 'Mega Drive 32X', 'exts': ['.32x', '.zip'], 'cores': ['picodrive'],
     'thumbs': {'': 'Sega_-_32X'}, 'color': '#BE2828'},
    {'id': 'pce', 'name': 'PC Engine', 'exts': ['.pce', '.sgx', '.cue', '.chd', '.zip'], 'parts': ['.bin', '.iso', '.wav'],
     'cores': ['mednafen_pce_fast', 'mednafen_supergrafx'], 'thumbs': {'': 'NEC_-_PC_Engine_-_TurboGrafx_16'}, 'color': '#DC5A28',
     'bios': ['syscard3.pce']},
    {'id': 'arcade', 'name': 'Arcade (FinalBurn Neo)', 'exts': ['.zip', '.7z'], 'cores': ['fbneo'],
     'thumbs': {'': 'FBNeo_-_Arcade_Games'}, 'color': '#C8AA14'},
    {'id': 'a2600', 'name': 'Atari 2600', 'exts': ['.a26', '.bin', '.zip'], 'cores': ['stella', 'stella2014'],
     'thumbs': {'': 'Atari_-_2600'}, 'color': '#A05A32'},
    {'id': 'a7800', 'name': 'Atari 7800', 'exts': ['.a78', '.zip'], 'cores': ['prosystem'],
     'thumbs': {'': 'Atari_-_7800'}, 'color': '#784632'},
    {'id': 'lynx', 'name': 'Atari Lynx', 'exts': ['.lnx', '.zip'], 'cores': ['handy'],
     'thumbs': {'': 'Atari_-_Lynx'}, 'color': '#F0961E', 'bios': ['lynxboot.img']},
    # Switch and Switch 2 games, the player's dumps (.nsp, .xci, .nsz, .nup; 7-Zip's parts of a big one: .001, .002...), for NX2 BreRun
    # (github.com/byizmysh/nx2-brerun) on a Switch 2 under kaiHEN: on the card in SD:/Games/, its library's shared folder. A dump comes
    # into the library as a hard link when it can (one of 20 GB isn't copied on the same drive)
    {'id': 'switch', 'name': 'Switch / Switch 2', 'exts': ['.nsp', '.xci', '.nsz', '.xcz', '.nup'], 'cores': ['nx2-brerun'], 'thumbs': {},
     'covers': 'titledb',
     'color': '#E60012', 'app': 'brerun', 'card': '/Games', 'only': 'switch2', 'big': True},
    # GameCube and Wii: Dolphin, on its own (a whole emulator, not a RetroArch core): dolphin-nx2 (github.com/MegaCadeDev/dolphin-nx2)
    # on a Switch 2 under kaiHEN, dolphin-nx (github.com/NaGaa95/dolphin-nx) on a Switch; the menu gives it the game (--game). Its
    # discs are big: hard links as the Switch's dumps
    {'id': 'gc', 'name': 'GameCube', 'exts': ['.iso', '.gcm', '.rvz', '.gcz', '.ciso', '.tgc', '.nfs'], 'cores': ['dolphin'],
     'thumbs': {'': 'Nintendo_-_GameCube'}, 'color': '#6A5ACD', 'app': 'dolphin', 'heavy': True, 'big': True},
    {'id': 'wii', 'name': 'Wii', 'exts': ['.wbfs', '.rvz', '.wia', '.iso', '.gcz', '.wad'], 'cores': ['dolphin'],
     'thumbs': {'': 'Nintendo_-_Wii'}, 'color': '#3FA9E0', 'app': 'dolphin', 'heavy': True, 'big': True},
    # PlayStation 2: SW2PS2 (github.com/Rodpad/SW2PS2), a program of its own, on a Switch 2 under kaiHEN. Its games and BIOS where it
    # looks by default (/roms/ps2, /bios/ps2: any BIOS dump there is found); the menu has it start the game chosen (launch.json)
    {'id': 'ps2', 'name': 'PlayStation 2', 'exts': ['.iso', '.chd', '.cso', '.zso', '.ciso', '.gz', '.cue'], 'parts': ['.bin'],
     'cores': ['sw2ps2'], 'thumbs': {'': 'Sony_-_PlayStation_2'}, 'color': '#2E3A8C', 'app': 'sw2ps2', 'card': '/roms/ps2',
     'only': 'switch2', 'heavy': True, 'big': True, 'bios': ['scph….bin'], 'bios_any': True, 'bios_dir': '/bios/ps2'},
    {'id': 'psx', 'name': 'PlayStation', 'exts': ['.m3u', '.cue', '.chd', '.pbp', '.iso'], 'parts': ['.bin', '.img', '.sub'], 'converts': ['.vcd'],
     'cores': ['pcsx_rearmed'],
     'thumbs': {'': 'Sony_-_PlayStation'}, 'color': '#465AA0', 'bios': ['scph5502.bin', 'scph5501.bin', 'scph1001.bin', 'scph7001.bin', 'scph5500.bin']},
    # PSP: PPSSPP (github.com/NaGaa95/ppsspp-nx: PPSSPP-NX2.nro for a Switch 2, PPSSPP.nro for a Switch), a program of its own; its
    # games in its own library folder (/switch/ppsspp-nx/games); the menu gives it the game chosen. No BIOS: PPSSPP needs none
    {'id': 'psp', 'name': 'PSP', 'exts': ['.iso', '.cso', '.chd', '.pbp', '.zso'], 'cores': ['ppsspp'],
     'thumbs': {'': 'Sony_-_PlayStation_Portable'}, 'color': '#3C3C46', 'app': 'ppsspp', 'card': '/switch/ppsspp-nx/games', 'heavy': True,
     'big': True},
    # PS Vita: Vita3K (github.com/NaGaa95/Vita3K-nx: Vita3K-NX2.nro, Vita3K.nro). Its games are installed in it (ux0/app/<title id>/):
    # the packages (.vpk, .pkg) go to its install/ folder, where its file manager installs them; the menu then starts them by their
    # title id. It needs the Vita's firmware, Sony's three files, which the PC fetches (vita_firmware: the console stays offline)
    {'id': 'vita', 'name': 'PS Vita', 'exts': ['.vpk', '.pkg'], 'cores': ['vita3k'], 'thumbs': {}, 'color': '#0070CC', 'app': 'vita3k',
     'card': '/switch/vita3k/install', 'heavy': True, 'big': True, 'firmware': True},
    # Wii U: Cemu NX2 (github.com/TheAJLive/Cemu-NX2), a Switch 2 under kaiHEN; its games in its own folder (/switch/cemu/games); a
    # disc image's keys in its keys.txt (a .wua needs none)
    {'id': 'wiiu', 'name': 'Wii U', 'exts': ['.wua', '.wud', '.wux', '.wuhb', '.rpx'], 'cores': ['cemu'], 'thumbs': {'': 'Nintendo_-_Wii_U'},
     'color': '#00AAD2', 'app': 'cemu', 'card': '/switch/cemu/games', 'only': 'switch2', 'heavy': True, 'big': True,
     'bios': ['keys.txt'], 'bios_dir': '/switch/cemu'},
    # M.U.G.E.N: Mugen-NX2 (github.com/MEGASLAVMAN/Mugen-NX2); its « games » are the player's packs: characters (chars/<name>/) and
    # stages (stages/<name>.def…), with the sound/, data/ and font/ they come with, all beside it (/switch/Mugen-NX2/)
    {'id': 'mugen', 'name': 'M.U.G.E.N', 'exts': [], 'cores': ['mugen'], 'thumbs': {}, 'color': '#C82828', 'app': 'mugen',
     'card': '/switch/Mugen-NX2', 'only': 'switch2', 'packs': True},
    # the ports (« Portages »): games remade to run on the console as programs of their own, from the player's own copy of the game.
    # The menu has one tab for them all (« Portages »). Zelda: Twilight Princess: Dusklight Ounce (github.com/Tenno6/dusklight-ounce,
    # Twilit Realm's Dusklight for the Switch 2 under kaiHEN; or Pyro1992's Dusklight NX2, in the same place), from the game's disc:
    # GameCube or Wii, Europe, USA or Japan (the ones Dusklight takes: its iso_validate.cpp), beside it in /switch/dusklight/; started on
    # it (its path after its own)
    {'id': 'tp', 'name': 'Zelda : Twilight Princess', 'exts': ['.iso', '.gcm', '.rvz', '.wia', '.gcz'], 'cores': ['dusklight'],
     'thumbs': {'': 'Nintendo_-_GameCube'}, 'color': '#C9A227', 'app': 'dusklight', 'card': '/switch/dusklight', 'only': 'switch2',
     'heavy': True, 'big': True, 'port': True, 'discs': ['GZ2P01', 'GZ2E01', 'GZ2J01', 'RZDP01', 'RZDE01', 'RZDJ01'],
     'disc_name': 'Twilight Princess, GameCube ou Wii, européen, américain ou japonais'},
]
# the emulators of their own that can take a console's games in place of RetroArch's core (the menu's « Réglages » → Émulateur)
ALT_APPS = {'nds': ['melonds'], 'gba': ['mgba'], 'gb': ['mgba'], 'gbc': ['mgba'], 'snes': ['sw2snes'], 'switch': ['n-launcher', 'brerun-triches'],
            'tp': ['dusklight-nx2']}
MUGEN_DIRS = ('chars', 'stages', 'sound', 'data', 'font')
SYSTEM = {s['id']: s for s in SYSTEMS}
CORES_URL = 'https://buildbot.libretro.com/nightly/nintendo/switch/libnx/latest/{core}_libretro_libnx.nro.zip'
THUMBS_URL = 'https://raw.githubusercontent.com/libretro-thumbnails/{repo}/master/Named_Boxarts/{name}.png'
CARD_ROMS = '/retro-switch/roms'
CARD_CORES = '/retroarch/cores'
LAUNCHER_NRO = '/switch/retro-switch.nro'


def settings():
    s = core.load_settings()
    for k, v in APP_DEFAULTS.items():
        s.setdefault(k, v)
    return s


def save(s):
    core.save_settings(s)


# ---------------------------------------------------------------- the ROM library
def system_dir(s, sid):
    return os.path.join(s['a_library'], sid)


def thumb_name(title):
    """a ROM's name as libretro's thumbnails name it: these characters as _"""
    return re.sub(r'[&*/:`<>?\\|"]', '_', title)


def _tree_size(p):
    if os.path.isfile(p):
        return os.path.getsize(p)
    return sum(os.path.getsize(os.path.join(b, f)) for b, _d, fs in os.walk(p) for f in fs)


def pack_items(d):
    """M.U.G.E.N's library: its characters (chars/<name>/) and stages (stages/<name>.def), each an entry"""
    out = []
    chars = os.path.join(d, 'chars')
    for n in sorted(os.listdir(chars) if os.path.isdir(chars) else [], key=str.lower):
        if os.path.isdir(os.path.join(chars, n)):
            out.append({'file': f'chars/{n}', 'title': f'{n} (personnage)', 'size': _tree_size(os.path.join(chars, n)), 'cover': ''})
    stages = os.path.join(d, 'stages')
    for n in sorted(os.listdir(stages) if os.path.isdir(stages) else [], key=str.lower):
        if n.lower().endswith('.def'):
            base = os.path.splitext(n)[0].lower()
            size = sum(os.path.getsize(os.path.join(stages, x)) for x in os.listdir(stages) if os.path.splitext(x)[0].lower() == base)
            out.append({'file': f'stages/{n}', 'title': _L('{0} (décor)', os.path.splitext(n)[0]), 'size': size, 'cover': ''})
    return out


def pack_files(d, file):
    """an entry of M.U.G.E.N's library: its paths, relative to the library's folder (a stage: its .def and the files of its name)"""
    if file.startswith('stages/'):
        base = os.path.splitext(os.path.basename(file))[0].lower()
        st = os.path.join(d, 'stages')
        return [f'stages/{x}' for x in (os.listdir(st) if os.path.isdir(st) else []) if os.path.splitext(x)[0].lower() == base]
    return [file]


def add_mugen_pack(s, src, log=print):
    """a M.U.G.E.N pack (a folder or a .zip) into the library: its chars/, stages/, sound/, data/ and font/ merged with those there; a
    lone character (a folder with its .def) into chars/. Returns how many characters and stages it brought"""
    import tempfile
    import zipfile
    d = system_dir(s, 'mugen')
    os.makedirs(d, exist_ok=True)
    tmp = None
    if os.path.isfile(src) and zipfile.is_zipfile(src):
        tmp = tempfile.mkdtemp(prefix='retro-switch-mugen-')
        with zipfile.ZipFile(src) as z:
            for m in z.infolist():
                out = os.path.realpath(os.path.join(tmp, m.filename))
                if not out.startswith(os.path.realpath(tmp) + os.sep):
                    raise RuntimeError(_L('chemin refusé dans le .zip ({0})', m.filename))
            z.extractall(tmp)
        src = tmp
    try:
        before = {x['file'] for x in pack_items(d)}
        # (the folder that holds chars/, stages/...: the pack's top, wherever it is in it)
        top = None
        for base, dirs, _files in os.walk(src):
            if any(x.lower() in ('chars', 'stages') for x in dirs):
                top = base
                break
        if top:
            for x in os.listdir(top):
                if x.lower() in MUGEN_DIRS and os.path.isdir(os.path.join(top, x)):
                    shutil.copytree(os.path.join(top, x), os.path.join(d, x.lower()), dirs_exist_ok=True)
        else:
            defs = [f for f in os.listdir(src) if f.lower().endswith('.def')]
            if not defs:
                raise RuntimeError(_L("ce n'est pas un pack M.U.G.E.N : ni dossiers chars/ et stages/, ni personnage (.def)"))
            shutil.copytree(src, os.path.join(d, 'chars', os.path.basename(src.rstrip('/\\')) or 'perso'), dirs_exist_ok=True)
        new = [x for x in pack_items(d) if x['file'] not in before]
        chars = sum(1 for x in new if x['file'].startswith('chars/'))
        log(_L('Pack M.U.G.E.N : {0} personnage(s), {1} décor(s) ajouté(s)\n', chars, len(new) - chars))
        return len(new)
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def roms(s, sid):
    """[{file, title, size, cover}] in the library for a console, cover: the picture's path or ''"""
    d = system_dir(s, sid)
    out = []
    if not os.path.isdir(d):
        return out
    if SYSTEM[sid].get('packs'):
        return pack_items(d)
    exts = SYSTEM[sid]['exts']
    discs = {f.lower() for m in os.listdir(d) if m.lower().endswith('.m3u') for f in playlist(os.path.join(d, m))}
    for n in sorted(os.listdir(d), key=str.lower):
        p = os.path.join(d, n)
        base, ext = os.path.splitext(n)
        split = SPLIT.match(n)
        if split and os.path.splitext(split.group(1))[1].lower() in exts:  # (a split dump: its first part stands for it)
            if split.group(2) != '001' or not os.path.isfile(p):
                continue
        elif not os.path.isfile(p) or ext.lower() not in exts or n.lower() in discs:
            continue
        cover = next((c for c in (os.path.join(d, 'covers', base + e) for e in ('.png', '.jpg')) if os.path.isfile(c)), '')
        size = sum(os.path.getsize(os.path.join(d, f)) for f in [n] + game_parts(d, n) if os.path.isfile(os.path.join(d, f)))
        title = os.path.splitext(split.group(1))[0] if split else base
        if SYSTEM[sid].get('covers') == 'titledb':  # (a dump's [title id][v0] tags: not in its name as shown)
            title = re.sub(r'\s*\[[^\]]*\]', '', title).strip() or title
        out.append({'file': n, 'title': title.replace('_', ' '), 'size': size, 'cover': cover})
    return out


def playlist(path):
    """the files an .m3u lists"""
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return [l.strip() for l in f if l.strip() and not l.startswith('#')]
    except OSError:
        return []


def cue_tracks(path):
    """the files a .cue names (its tracks: FILE "x.bin" BINARY)"""
    try:
        with open(path, encoding='utf-8', errors='replace') as f:
            return re.findall(r'^\s*FILE\s+"([^"]+)"', f.read(), re.M | re.I)
    except OSError:
        return []


SPLIT = re.compile(r'^(.+\.(?:nsp|xci|nsz|xcz|nup|iso))\.(\d{3})$', re.I)  # (7-Zip's parts of a big dump: game.nup.001, game.nup.002...)


def split_parts(d, file):
    """a split dump's other parts (its .001 named), in order"""
    m = SPLIT.match(file)
    if not m or not os.path.isdir(d):
        return []
    stem = m.group(1).lower()
    return sorted(n for n in os.listdir(d) if n != file and (lambda x: x and x.group(1).lower() == stem)(SPLIT.match(n)))


def game_parts(d, file):
    """the other files of a game in the library: an .m3u's discs (and their tracks), a .cue's tracks, a split dump's parts"""
    if SPLIT.match(file):
        return split_parts(d, file)
    ext = os.path.splitext(file)[1].lower()
    if ext == '.m3u':
        out = []
        for disc in playlist(os.path.join(d, file)):
            out.append(disc)
            out += game_parts(d, disc)
        return out
    if ext == '.cue':
        return cue_tracks(os.path.join(d, file))
    return []


# "(Disc 2)", "(Disc 2 of 4)", "[CD2]", " CD2", "Disque 2"...: at the name's end or before its other parentheses
DISC = re.compile(r'[\s_-]*[(\[]?\b(?:Disc|Disque|CD|Disk)[\s_]*(\d+)(?:\s*(?:of|sur)\s*\d+)?[)\]]?(?=\s*(?:[(\[]|$))', re.I)


def bcd(b):
    return (b >> 4) * 10 + (b & 15)


def vcd_to_cue(path, dest_dir):
    """a POPStarter .vcd (the PS2's PlayStation format: a 1 MiB header holding the disc's table of contents, then the disc's raw
    sectors) as a .bin and its .cue in dest_dir, named as the game (its serial "SCES_030.44." taken off the front). The tracks'
    times in the header count the disc's 2 s lead-in, which a .cue doesn't. Returns the .cue's name"""
    with open(path, 'rb') as f:
        hdr = f.read(0x410)
        if len(hdr) < 0x410 or hdr[0] != 0x41 or hdr[2] != 0xA0 or hdr[0xC] != 0xA1 or hdr[0x16] != 0xA2:
            raise ValueError(_L("pas une image POPStarter (.vcd)"))
        last = bcd(hdr[0x11])
        base = re.sub(r'^[A-Z]{4}[_-]\d{3}\.\d{2}\.', '', os.path.splitext(os.path.basename(path))[0]).strip() or 'game'
        lines = [f'FILE "{base}.bin" BINARY']

        def msf(m, s_, fr):
            t = max(0, (bcd(m) * 60 + bcd(s_)) * 75 + bcd(fr) - 150)
            return f'{t // 4500:02d}:{t // 75 % 60:02d}:{t % 75:02d}'
        for i in range(last):
            e = hdr[0x1E + 10 * i: 0x28 + 10 * i]
            track = bcd(e[2])
            lines.append(f'  TRACK {track:02d} ' + ('MODE2/2352' if e[0] == 0x41 else 'AUDIO'))
            if i == 0:
                lines.append('    INDEX 01 00:00:00')
                continue
            if e[3:6] != e[7:10]:
                lines.append('    INDEX 00 ' + msf(*e[3:6]))
            lines.append('    INDEX 01 ' + msf(*e[7:10]))
        os.makedirs(dest_dir, exist_ok=True)
        f.seek(0x100000)
        tmp = os.path.join(dest_dir, base + '.bin.part')
        with open(tmp, 'wb') as out:
            shutil.copyfileobj(f, out, 8 << 20)
    os.replace(tmp, os.path.join(dest_dir, base + '.bin'))
    with open(os.path.join(dest_dir, base + '.cue'), 'w', encoding='utf-8', newline='\n') as c:
        c.write('\n'.join(lines) + '\n')
    return base + '.cue'


def make_playlists(d):
    """an .m3u for each game on several discs ("... (Disc 1).cue", "(Disc 2)"...), named as the game without "(Disc n)", its discs in
    order; one whose discs are all gone, taken away. Returns the playlists written"""
    games = {}
    for n in os.listdir(d):
        base, ext = os.path.splitext(n)
        if ext.lower() in ('.cue', '.chd', '.pbp') and DISC.search(base):
            games.setdefault(DISC.sub('', base).strip(), []).append((int(DISC.search(base).group(1)), n))
    written = []
    for title, discs in games.items():
        if len(discs) < 2:
            continue
        m3u = os.path.join(d, title + '.m3u')
        text = ''.join(n + '\n' for _i, n in sorted(discs))
        try:
            with open(m3u, encoding='utf-8') as f:
                if f.read() == text:
                    continue
        except OSError:
            pass
        with open(m3u, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        written.append(os.path.basename(m3u))
    for n in os.listdir(d):
        if n.lower().endswith('.m3u') and not any(os.path.isfile(os.path.join(d, x)) for x in playlist(os.path.join(d, n))):
            os.remove(os.path.join(d, n))
    return written


def sort_library(s):
    """Game Boy Color's ROMs, which an older version kept with the Game Boy's, into their own console's folder (with their covers)"""
    old, new = system_dir(s, 'gb'), system_dir(s, 'gbc')
    if not os.path.isdir(old):
        return 0
    moved = 0
    for n in os.listdir(old):
        base, ext = os.path.splitext(n)
        if ext.lower() != '.gbc':
            continue
        os.makedirs(os.path.join(new, 'covers'), exist_ok=True)
        shutil.move(os.path.join(old, n), os.path.join(new, n))
        for c in (base + '.png', base + '.jpg'):
            if os.path.isfile(os.path.join(old, 'covers', c)):
                shutil.move(os.path.join(old, 'covers', c), os.path.join(new, 'covers', c))
        moved += 1
    return moved + sort_discs(s)


def sort_discs(s, log=lambda line: None):
    """the disc images of the consoles that share .iso, .bin and .cue (PlayStation, PlayStation 2, PSP, GameCube, Wii) put in the console read
    in them (disc_console), with their parts and covers; and what a stopped copy left (.part) taken away. Returns the discs moved"""
    moved = 0
    for sid in ('psx', 'ps2', 'psp', 'gc', 'wii'):
        d = system_dir(s, sid)
        if not os.path.isdir(d):
            continue
        for folder in (d, os.path.join(d, 'covers')):
            for n in os.listdir(folder) if os.path.isdir(folder) else []:
                if n.endswith('.part'):
                    try:
                        os.remove(os.path.join(folder, n))
                    except OSError:
                        pass
        for n in sorted(os.listdir(d)):
            p = os.path.join(d, n)
            base, ext = os.path.splitext(n)
            if not os.path.isfile(p) or ext.lower() not in DISC_EXTS:
                continue
            if ext.lower() == '.bin' and any(os.path.isfile(os.path.join(d, base + c)) for c in ('.cue', '.CUE')):
                continue  # (its .cue moves it)
            own = disc_console(p)
            if not own or own == sid or own not in SYSTEM or ext.lower() not in SYSTEM[own]['exts'] + SYSTEM[own].get('parts', []):
                continue
            to = system_dir(s, own)
            os.makedirs(os.path.join(to, 'covers'), exist_ok=True)
            for f in [n] + game_parts(d, n):
                if os.path.isfile(os.path.join(d, f)) and not os.path.exists(os.path.join(to, f)):
                    shutil.move(os.path.join(d, f), os.path.join(to, f))
            for c in (base + '.png', base + '.jpg'):
                if os.path.isfile(os.path.join(d, 'covers', c)) and not os.path.exists(os.path.join(to, 'covers', c)):
                    shutil.move(os.path.join(d, 'covers', c), os.path.join(to, 'covers', c))
            log(_L('{0} : disque de {1}, rangé là (il était dans {2})\n', n, SYSTEM[own]["name"], SYSTEM[sid]["name"]))
            moved += 1
    return moved


ARCHIVES_NOT_READ = ('.7z', '.rar', '.ecm', '.ape')


def is_picture(path):
    """a whole PNG or JPEG (its first bytes, and more than an error page's few)"""
    try:
        with open(path, 'rb') as f:
            head = f.read(8)
        return os.path.getsize(path) > 512 and (head.startswith(b'\x89PNG') or head.startswith(b'\xff\xd8'))
    except OSError:
        return False


GC_MAGIC, WII_MAGIC = b'\xc2\x33\x9f\x3d', b'\x5d\x1c\x9e\xa3'


def disc_game_id(path):
    """a GameCube or Wii disc's game id (GZ2E01…), read in its header: a plain image's first bytes, a WIA's or RVZ's copy of that header
    (0x58 in); None when it can't be read (a .gcz: compressed)"""
    try:
        with open(path, 'rb') as f:
            head = f.read(0x100)
    except OSError:
        return None
    at = 0x58 if head[:4] in (b'WIA\x01', b'RVZ\x01') else 0
    gid = head[at:at + 6]
    if len(gid) == 6 and (head[at + 0x1C:at + 0x20] == GC_MAGIC or head[at + 0x18:at + 0x1C] == WII_MAGIC):
        return gid.decode('ascii', 'replace')
    return None


def disc_console(path):
    """the console a disc image is for, read in it (None when it can't tell): a GameCube's or a Wii's by the magic word of their discs'
    header (a .wbfs: the Wii's), a PlayStation's or a PlayStation 2's by the SYSTEM.CNF of their ISO 9660 (BOOT2 = PS2), a PSP's by
    its UMD's PSP_GAME folder, in a .iso of 2048-byte sectors, a .cso (the same, its blocks deflated) or a .bin of raw ones (2352: the
    data 24 bytes in for mode 2, 16 for mode 1). A .cue: its first file's"""
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == '.cue':
            with open(path, encoding='utf-8', errors='replace') as f:
                m = re.search(r'FILE\s+"([^"]+)"', f.read())
            return disc_console(os.path.join(os.path.dirname(path), m.group(1))) if m else None
        with open(path, 'rb') as f:
            head = f.read(0x20)
            if head[:4] == b'CISO':
                return _cso_console(f, head)
            if head[:4] == b'WBFS':
                return 'wii'
            if head[0x1C:0x20] == GC_MAGIC:
                return 'gc'
            if head[0x18:0x1C] == WII_MAGIC:
                return 'wii'
            for size, skip in ((2048, 0), (2352, 24), (2352, 16)):
                def sector(n, size=size, skip=skip):
                    f.seek(n * size + skip)
                    return f.read(2048)
                pvd = sector(16)
                if pvd[1:6] != b'CD001':
                    continue
                root = pvd[156:156 + 34]
                lba, length = int.from_bytes(root[2:6], 'little'), int.from_bytes(root[10:14], 'little')
                data = b''.join(sector(lba + i) for i in range(min(8, (length + 2047) // 2048)))
                i = 0
                while i < len(data):
                    n = data[i]
                    if not n:
                        i = (i // 2048 + 1) * 2048
                        continue
                    rec = data[i:i + n]
                    name = rec[33:33 + rec[32]].split(b';')[0].upper()
                    if name in (b'PSP_GAME', b'UMD_DATA.BIN', b'UMD_VIDEO'):  # (a UMD's: the PSP's)
                        return 'psp'
                    if name == b'SYSTEM.CNF':
                        cnf = sector(int.from_bytes(rec[2:6], 'little'))[:int.from_bytes(rec[10:14], 'little')]
                        return 'ps2' if b'BOOT2' in cnf.upper() else 'psx' if b'BOOT' in cnf.upper() else None
                    i += n
                return None
    except (OSError, ValueError, IndexError):
        return None
    return None


DISC_EXTS = ('.iso', '.gcm', '.wbfs', '.bin', '.cue', '.cso')


def _cso_console(f, head):
    """a .cso's console (PSP or PlayStation 2, both use it): its ISO's sectors read through its block index (each block deflated, or
    stored when its index has the top bit)"""
    import zlib
    block, align = int.from_bytes(head[16:20], 'little'), head[21]
    total = int.from_bytes(head[8:16], 'little')
    if block < 2048 or block % 2048 or not total:
        return None
    count = (total + block - 1) // block

    def read_block(n):
        if n >= count:
            return b''
        f.seek(24 + 4 * n)
        a, b = int.from_bytes(f.read(4), 'little'), int.from_bytes(f.read(4), 'little')
        start, end = (a & 0x7FFFFFFF) << align, (b & 0x7FFFFFFF) << align
        f.seek(start)
        raw = f.read(max(0, min(end - start, block + 1024)))
        return raw[:block] if a & 0x80000000 else zlib.decompressobj(-15).decompress(raw, block)

    def sector(n):
        data = read_block(n * 2048 // block)
        o = n * 2048 % block
        return data[o:o + 2048]
    pvd = sector(16)
    if pvd[1:6] != b'CD001':
        return None
    root = pvd[156:156 + 34]
    lba, length = int.from_bytes(root[2:6], 'little'), int.from_bytes(root[10:14], 'little')
    data = b''.join(sector(lba + i) for i in range(min(8, (length + 2047) // 2048)))
    i = 0
    while i < len(data):
        n = data[i]
        if not n:
            i = (i // 2048 + 1) * 2048
            continue
        name = data[i + 33:i + 33 + data[i + 32]].split(b';')[0].upper()
        if name in (b'PSP_GAME', b'UMD_DATA.BIN', b'UMD_VIDEO'):
            return 'psp'
        if name == b'SYSTEM.CNF':
            return 'ps2'
        i += n
    return None


class Track:
    """the bytes of an addition copied so far, for its progress (progress(label, fraction)), and the file being done"""

    def __init__(self, paths, progress=None):
        self.total = sum(os.path.getsize(p) for p in paths if os.path.isfile(p)) or 1
        self.done, self.progress, self.n, self.count, self.name = 0, progress, 0, len(paths), ''

    def start(self, name):
        self.n, self.name = self.n + 1, name
        self.tell(0)

    def tell(self, extra):
        if self.progress:
            self.progress(f'{min(self.n, self.count)}/{self.count} · {self.name}', min(1.0, (self.done + extra) / self.total))

    def add(self, n):
        self.done += n
        self.tell(0)


def add_roms(s, sid, paths, log=None, progress=None, track=None):
    """copies of the files into the library; returns (added, refused: "name (why)"). A ROM of another console goes to its own; a .zip
    is opened (what's in it added); PlayStation: a .cue comes with its tracks (one whose track has been renamed is mended), a lone
    .bin gets a .cue, a .vcd becomes a .bin and its .cue, a game on several discs its .m3u. log(line): each one as it goes"""
    d = system_dir(s, sid)
    os.makedirs(d, exist_ok=True)
    added, refused = 0, []
    sysd = SYSTEM[sid]
    parts, converts = sysd.get('parts', []), sysd.get('converts', [])
    known = sysd['exts'] + parts + converts
    say = log or (lambda line: None)
    track = track or Track(paths, progress)
    for p in paths:
        name = os.path.basename(p)
        ext = os.path.splitext(p)[1].lower()
        if not os.path.isfile(p):
            refused.append(f'{name} (introuvable)')
            continue
        track.start(name)
        # (a port's disc: the one it was made from, read in it; another game of that console goes to the console)
        if sysd.get('port'):
            gid = disc_game_id(p)
            if gid and gid not in sysd['discs']:
                own = disc_console(p)
                if own in SYSTEM and ext in SYSTEM[own]['exts']:
                    say(_L("{0} : ce n'est pas {1} mais {2}, un jeu de {3} : rangé là\n", name, sysd['disc_name'], gid, SYSTEM[own]['name']))
                    track.n -= 1
                    n, bad = add_roms(s, own, [p], log, track=track)
                    added, refused = added + n, refused + bad
                else:
                    refused.append(_L("{0} (c'est {1}, il faut {2})", name, gid, sysd['disc_name']))
                continue
        # (a disc image read for its console: a GameCube .iso given to the PlayStation 2 goes to the GameCube)
        if ext in DISC_EXTS and not sysd.get('port') and not (ext == '.bin' and os.path.isfile(os.path.splitext(p)[0] + '.cue')):
            own = disc_console(p)
            if own and own != sid and own in SYSTEM and ext in SYSTEM[own]['exts'] + SYSTEM[own].get('parts', []):
                say(_L('{0} : disque de {1} (lu dedans), rangé là\n', name, SYSTEM[own]["name"]))
                track.n -= 1
                n, bad = add_roms(s, own, [p], log, track=track)
                added, refused = added + n, refused + bad
                continue
        split = SPLIT.match(name)
        inner = os.path.splitext(split.group(1))[1].lower() if split else ''
        if split and (inner not in sysd['exts'] or not sysd.get('big')):
            # (another console's split dump: the one whose dumps those are, when only one is: a split .iso is the PlayStation 2's)
            others = [x['id'] for x in SYSTEMS if inner in x['exts'] and x.get('big') and not x.get('port') and x['id'] not in ('gc', 'wii', 'psp')]  # (a UMD fits a FAT32 card whole)
            if len(others) == 1 and others[0] != sid:
                track.n -= 1
                n, bad = add_roms(s, others[0], [p], log, track=track)
                added, refused = added + n, refused + bad
            else:
                refused.append(_L('{0} (une partie de dump : pas pour {1})', name, sysd["name"]))
            continue
        if split:
            # a split dump: its parts together (any of them given brings all), the game counted once
            src_dir = os.path.dirname(p)
            first = SPLIT.sub(lambda m: m.group(1) + '.001', name)
            if split.group(2) != '001' and any(os.path.basename(q) == first for q in paths):
                continue
            try:
                how = set()
                for f in [first] + split_parts(src_dir, first):
                    if os.path.isfile(os.path.join(src_dir, f)):
                        how.add(link_or_copy(os.path.join(src_dir, f), os.path.join(d, f), track))
                say(_L('{0}/{1} {2} : ses {3} parties, {4}\n', track.n, track.count, first, 1 + len(split_parts(src_dir, first)), "liées (même disque, rien copié)" if how == {"lien"} else "copiées"))
                added += 1
            except OSError as e:
                refused.append(f'{name} ({e})')
            continue
        if ext not in known:
            # (a ROM of another console, by its own extension: a .gbc in Game Boy's goes to Game Boy Color's)
            # (one console's only: an .iso is the PlayStation's, the GameCube's or the Wii's, so it stays where it was given)
            others = [x['id'] for x in SYSTEMS if ext in x['exts'] + x.get('converts', []) and ext not in ('.zip', '.bin') and not x.get('port')]
            other = others[0] if len(others) == 1 else None
            if other:
                track.n -= 1
                n, bad = add_roms(s, other, [p], log, track=track)
                added, refused = added + n, refused + bad
                continue
        if ext == '.zip' and '.zip' not in sysd['exts']:
            n, bad = add_from_zip(s, sid, p, log)
            added, refused = added + n, refused + bad
            continue
        if ext in ARCHIVES_NOT_READ:
            refused.append(_L("{0} (archive {1} : décompresse-la d'abord)", name, ext))
            continue
        if ext not in known:
            many = [x['name'] for x in SYSTEMS if ext in x['exts']]
            refused.append(_L('{0} (pas un format de {1}', name, sysd["name"]) + (_L(' : ajoute-le dans {0}', " ou ".join(many)) if len(many) > 1 else '') + ')')
            continue
        try:
            if ext == '.vcd':
                say(f'{name} : conversion en .bin/.cue…\n')
                vcd_to_cue(p, d)
                added += 1
                continue
            src_dir = os.path.dirname(p)
            if sid == 'psx' and ext == '.bin':
                # a track: its .cue beside it brings it; a lone .bin gets one (one data track, as most PlayStation games)
                cue = next((c for c in os.listdir(src_dir) if c.lower().endswith('.cue') and
                            name.lower() in (t.lower() for t in cue_tracks(os.path.join(src_dir, c)))), None)
                if cue:
                    if any(os.path.join(src_dir, cue) == q for q in paths):
                        continue  # (its .cue is in the list: it comes with it)
                    p, name, ext = os.path.join(src_dir, cue), cue, '.cue'
                else:
                    copy_if_changed(p, os.path.join(d, name))
                    base = os.path.splitext(name)[0]
                    with open(os.path.join(d, base + '.cue'), 'w', encoding='utf-8', newline='\n') as c:
                        c.write(f'FILE "{name}" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
                    say(_L('{0} : seul, sans .cue : un .cue lui est écrit\n', name))
                    added += 1
                    continue
            if ext == '.cue':
                added += add_cue(p, d, say)
                continue
            if sysd.get('big'):
                how = link_or_copy(p, os.path.join(d, name), track)
                say(f'{track.n}/{track.count} {name} ({core.size_text(os.path.getsize(p))}) : '
                    + {'lien': _L('lié (même disque, rien copié)'), 'là': _L('déjà dans la bibliothèque'), 'copie': _L('copié')}[how] + '\n')
                added += 1
                continue
            # (an .m3u: its discs, each with its tracks)
            for f in [name] + game_parts(src_dir, name):
                if os.path.isfile(os.path.join(src_dir, f)):
                    if f.lower().endswith('.cue') and f != name:
                        add_cue(os.path.join(src_dir, f), d, say)
                    else:
                        copy_if_changed(os.path.join(src_dir, f), os.path.join(d, f), track)
            say(_L('{0}/{1} {2} : ajouté\n', track.n, track.count, name))
            added += ext not in parts
        except (OSError, ValueError) as e:
            refused.append(f'{name} ({e})')
    if sid == 'psx':
        for m in make_playlists(d):
            say(_L('{0} : ses disques en une seule entrée\n', m))
    return added, refused


def link_or_copy(src, dst, track=None):
    """a big file into the library: a hard link on the same drive (nothing copied), else a copy (copy_if_changed). Returns how:
    'là' (there already), 'lien' or 'copie'"""
    size = os.path.getsize(src)
    if os.path.exists(dst) and os.path.getsize(dst) == size:
        if track:
            track.add(size)
        return 'là'
    try:
        if os.path.exists(dst):
            os.remove(dst)
        os.link(src, dst)
        if track:
            track.add(size)
        return 'lien'
    except OSError:
        copy_if_changed(src, dst, track)
        return 'copie'


def copy_if_changed(src, dst, track=None):
    size = os.path.getsize(src)
    if not (os.path.exists(dst) and os.path.getsize(dst) == size):
        with open(src, 'rb') as i, open(dst + '.part', 'wb') as o:
            got = 0
            while True:
                b = i.read(8 << 20)
                if not b:
                    break
                o.write(b)
                got += len(b)
                if track:
                    track.tell(got)
        os.replace(dst + '.part', dst)
    if track:
        track.add(size)


def add_cue(path, d, say=lambda line: None):
    """a .cue and its tracks into the library. A track the .cue names that isn't beside it (the files renamed since): the .bin of the
    same name as the .cue takes its place, or, for a .cue of one track, the only .bin there whose name starts as the .cue's"""
    src_dir, name = os.path.dirname(path), os.path.basename(path)
    with open(path, encoding='utf-8', errors='replace') as f:
        text = f.read()
    tracks = cue_tracks(path)
    base = os.path.splitext(name)[0]
    bins = [b for b in os.listdir(src_dir) if b.lower().endswith(('.bin', '.img'))]
    for t in tracks:
        if os.path.isfile(os.path.join(src_dir, t)):
            continue
        same = [b for b in bins if os.path.splitext(b)[0].lower() == base.lower()]
        if not same and len(tracks) == 1:
            same = [b for b in bins if b.lower().startswith(base.lower()[:12])]
        if len(same) != 1:
            raise ValueError(_L('piste {0} introuvable à côté du .cue', t))
        text = text.replace(f'"{t}"', f'"{same[0]}"')
        say(_L('{0} : sa piste {1} est {2}\n', name, t, same[0]))
    with open(os.path.join(d, name), 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    for t in cue_tracks(os.path.join(d, name)):
        copy_if_changed(os.path.join(src_dir, t), os.path.join(d, t))
    return 1


def add_from_zip(s, sid, path, log=None):
    """what a .zip holds, taken out into a folder beside the library's and added from there (a console whose emulator doesn't read
    .zip: the PlayStation's)"""
    import zipfile
    out = os.path.join(s['a_library'], '.unzipped', os.path.splitext(os.path.basename(path))[0])
    try:
        with zipfile.ZipFile(path) as z:
            members = [m for m in z.namelist() if not m.endswith('/')]
            z.extractall(out, members)
    except (OSError, zipfile.BadZipFile) as e:
        return 0, [f'{os.path.basename(path)} ({e})']
    files = [os.path.join(out, m) for m in members]
    main = [f for f in files if os.path.splitext(f)[1].lower() in SYSTEM[sid]['exts'] + SYSTEM[sid].get('converts', [])]
    if not main:  # (only tracks: they find their .cue, or get one)
        main = [f for f in files if os.path.splitext(f)[1].lower() in SYSTEM[sid].get('parts', [])]
    try:
        return add_roms(s, sid, main, log) if main else (0, [_L('{0} (rien de {1} dedans)', os.path.basename(path), SYSTEM[sid]["name"])])
    finally:
        shutil.rmtree(out, ignore_errors=True)


def remove_rom(s, sid, file):
    d = system_dir(s, sid)
    if SYSTEM[sid].get('packs'):  # (M.U.G.E.N: a character's folder, a stage's files)
        for rel in pack_files(d, file):
            p = os.path.join(d, rel)
            if os.path.isdir(p):
                shutil.rmtree(p)
            elif os.path.isfile(p):
                os.remove(p)
        return
    base = os.path.splitext(file)[0]
    for p in ([os.path.join(d, file)] + [os.path.join(d, f) for f in game_parts(d, file)] +
              [os.path.join(d, 'covers', base + e) for e in ('.png', '.jpg')]):
        if os.path.isfile(p):
            os.remove(p)
    if sid == 'psx':
        make_playlists(d)


def fetch(url, dest, timeout=30):
    req = urllib.request.Request(url, headers={'User-Agent': f'retro-switch/{VERSION}'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    tmp = dest + '.part'
    with open(tmp, 'wb') as f:
        f.write(data)
    os.replace(tmp, dest)
    return dest


def cover_choice(sid, base, ext):
    """the box for a ROM (its file name without extension): of the boxes libretro has for that game (the same name, regions and
    versions aside), the French one if there is, else Europe's... (region_rank); without the list, the one named as the ROM.
    Returns (repository, file name)"""
    thumbs = SYSTEM[sid]['thumbs']
    repos = [thumbs.get(ext.lower(), thumbs[''])] + [r for r in thumbs.values() if r != thumbs.get(ext.lower(), thumbs[''])]
    own = thumb_name(base) + '.png'
    words = plain_words(base)
    for repo in repos:  # (a .zip: Game Boy's, then Game Boy Color's)
        try:
            files = libretro_index(repo).get(words, [])
        except Exception:
            return repos[0], own
        if files:
            return repo, sorted(files, key=lambda f: (region_rank(f), f != own))[0]
    return repos[0], own


def fetch_covers(s, sid, log=print, stop=lambda: False):
    """the boxes' pictures from libretro's thumbnails: the French box of each game when there is one (cover_choice), else the one of
    its ROM's region. A box fetched before for a ROM is changed for a French one found since (covers/sources.json says which was
    fetched); one the player put there stays"""
    folder = os.path.join(system_dir(s, sid), 'covers')
    taken = scraper_covers(s, sid, log, stop)  # (a scraper's first: Skraper's boxes are ScreenScraper's, French ones included)
    if SYSTEM[sid].get('covers') == 'titledb':
        import gametdb  # (GameTDB's box scans and info first, the eShop's pictures for the games it hasn't)
        got_tdb, _missing = gametdb.fetch_all(s, sid, log, stop)
        got, missing = fetch_titledb_covers(s, sid, log, stop)
        return got + got_tdb + taken, missing
    if not SYSTEM[sid]['thumbs']:
        log(_L("Jaquettes : libretro n'en a pas pour {0}. NX2 BreRun montre celles des dumps ; pour le menu Retro Switch, choisis-en une à la main (clic sur un jeu)\n", SYSTEM[sid]['name']))
        return 0, 0
    record = os.path.join(folder, 'sources.json')
    try:
        with open(record, encoding='utf-8') as f:
            sources = json.load(f)
    except (OSError, ValueError):
        sources = {}
    got = missing = kept = 0
    for r in roms(s, sid):
        if stop():
            break
        base, ext = os.path.splitext(r['file'])
        repo, file = cover_choice(sid, base, ext)
        was = sources.get(base)
        if r['cover'] and not str(sources.get(base, 'manual')).startswith('manual') and not is_picture(r['cover']):
            os.remove(r['cover'])  # (a box fetched before that wasn't one: an error page)
            r['cover'] = ''
        if r['cover'] and (str(was).startswith(('manual', 'skraper')) or was == file or (was is None and file == thumb_name(base) + '.png') or
                           (was is None and os.path.splitext(r['cover'])[1].lower() != '.png')):
            kept += 1
            continue
        try:
            fetch(THUMBS_URL.format(repo=repo, name=urllib.parse.quote(file[:-4])), os.path.join(folder, base + '.png'))
            if not is_picture(os.path.join(folder, base + '.png')):  # (an error page, or a box cut short: not a cover)
                os.remove(os.path.join(folder, base + '.png'))
                raise OSError('not a picture')
            for other in ('.jpg', '.jpeg'):  # (the box fetched now is the one shown)
                if os.path.isfile(os.path.join(folder, base + other)):
                    os.remove(os.path.join(folder, base + other))
            sources[base] = file
            got += 1
        except Exception:
            missing += 1
    os.makedirs(folder, exist_ok=True)
    with open(record, 'w', encoding='utf-8') as f:
        json.dump(sources, f, indent=1, ensure_ascii=False)
    got += taken
    log(_L('Jaquettes : {0} téléchargées', got) + (_L(', {0} déjà là', kept) if kept else '') +
        (_L(', {0} introuvables (le nom de la ROM doit être celui de No-Intro)', missing) if missing else '') + '\n')
    return got, missing


def _sources(sid, s):
    path = os.path.join(system_dir(s, sid), 'covers', 'sources.json')
    try:
        with open(path, encoding='utf-8') as f:
            return path, json.load(f)
    except (OSError, ValueError):
        return path, {}


def _set_cover(s, sid, file, src, origin):
    """src (a picture) as the ROM's cover, the other one taken away, where it came from kept (fetch_covers leaves a chosen one)"""
    folder = os.path.join(system_dir(s, sid), 'covers')
    os.makedirs(folder, exist_ok=True)
    base = os.path.splitext(file)[0]
    ext = '.jpg' if os.path.splitext(src)[1].lower() in ('.jpg', '.jpeg') else '.png'
    for e in ('.png', '.jpg', '.jpeg'):
        if os.path.isfile(os.path.join(folder, base + e)) and e != ext:
            os.remove(os.path.join(folder, base + e))
    if os.path.abspath(src) != os.path.abspath(os.path.join(folder, base + ext)):
        shutil.copyfile(src, os.path.join(folder, base + ext))
    path, sources = _sources(sid, s)
    sources[base] = origin
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(sources, f, indent=1, ensure_ascii=False)


def set_cover_file(s, sid, file, picture):
    """a picture of the player's as a ROM's cover (a .png or .jpg)"""
    if os.path.splitext(picture)[1].lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValueError(_L('une image .png ou .jpg'))
    _set_cover(s, sid, file, picture, 'manual:' + os.path.basename(picture))


COVER_URL_MAX = 40 << 20  # (bytes: a picture bigger than this from a link isn't a cover)


def picture_kind(head):
    """what a downloaded file is, by its first bytes: 'png', 'jpg', 'webp', 'gif', 'bmp', 'avif', 'html' or None"""
    if head.startswith(b'\x89PNG\r\n\x1a\n'):
        return 'png'
    if head.startswith(b'\xff\xd8\xff'):
        return 'jpg'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP':
        return 'webp'
    if head[:6] in (b'GIF87a', b'GIF89a'):
        return 'gif'
    if head[:2] == b'BM':
        return 'bmp'
    if head[4:12] in (b'ftypavif', b'ftypavis'):
        return 'avif'
    if head.lstrip()[:15].lower().startswith((b'<!doctype html', b'<html', b'<head', b'<?xml')):
        return 'html'
    return None


def set_cover_picture(s, sid, file, src, origin):
    """a picture already on the PC (pasted from the clipboard...) as a ROM's cover: made a small JPEG, named after the ROM"""
    cover = small_cover(src, os.path.splitext(src)[0] + '-cover.jpg')
    if os.path.splitext(cover)[1].lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValueError(_L('cette image ne peut pas être convertie ici : prends un .png ou un .jpg'))
    _set_cover(s, sid, file, cover, origin)
    return cover


def picture_from_url(url, log=print, what=None):
    """a picture from the web, downloaded on the PC (covers_dir()/picked/url/<key>.<its kind>); ValueError said in words
    (a page and not a picture, a site that refuses the app, too big...). Returns its path"""
    url = (url or '').strip().strip('"\'<>')
    if url.lower().startswith('www.'):
        url = 'https://' + url
    if urllib.parse.urlsplit(url).scheme.lower() not in ('http', 'https') or not urllib.parse.urlsplit(url).netloc:
        raise ValueError(_L("un lien d'image en http:// ou https://"))
    folder = os.path.join(covers_dir(), 'picked', 'url')
    os.makedirs(folder, exist_ok=True)
    key = hashlib.sha1(url.encode('utf-8')).hexdigest()[:16]
    raw = os.path.join(folder, key + '.download')
    req = urllib.request.Request(url, headers={'User-Agent': f'retro-switch/{VERSION}', 'Accept': 'image/*,*/*;q=0.5'})
    log((what or _L('Jaquette : téléchargement de {0}\n', url)))
    paste = _L("dans le navigateur, clic droit sur l'image → « Copier l'image », puis « Coller l'image copiée » ici")
    try:
        with urllib.request.urlopen(req, timeout=30) as r, open(raw, 'wb') as f:
            got = 0
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                got += len(chunk)
                if got > COVER_URL_MAX:
                    raise ValueError(_L('image trop grosse (plus de {0} Mo)', COVER_URL_MAX >> 20))
                f.write(chunk)
    except urllib.error.HTTPError as e:
        if os.path.exists(raw):
            os.remove(raw)
        if e.code in (401, 403, 429, 503):
            raise ValueError(_L("le site refuse que l'app télécharge l'image (erreur {0}, il n'accepte que les navigateurs) : {1}", e.code, paste))
        if e.code == 404:
            raise ValueError(_L("pas d'image à ce lien (erreur 404) : vérifie le lien, ou ") + paste)
        raise ValueError(_L("le site a répondu par l'erreur {0} : {1}", e.code, paste))
    except urllib.error.URLError as e:
        if os.path.exists(raw):
            os.remove(raw)
        raise ValueError(_L('site injoignable ({0}) : vérifie la connexion du PC, ou {1}', e.reason, paste))
    except Exception:
        if os.path.exists(raw):
            os.remove(raw)
        raise
    with open(raw, 'rb') as f:
        kind = picture_kind(f.read(64))
    if kind == 'html':
        os.remove(raw)
        raise ValueError(_L("ce lien mène à une page web, pas à une image : fais un clic droit sur l'image, "
                         "« Copier l'adresse de l'image », et colle ce lien-là"))
    if kind is None:
        os.remove(raw)
        raise ValueError(_L("ce lien ne donne pas une image (png, jpg, webp, gif, bmp)"))
    src = os.path.join(folder, key + '.' + kind)
    os.replace(raw, src)
    return src


def set_cover_url(s, sid, file, url, log=print):
    """a picture from the web as a ROM's cover: downloaded on the PC (picture_from_url), made a JPEG of COVER_SIZE pixels at most
    (small_cover: a .webp, .gif... too), named after the ROM in the console's covers folder; where it came from kept, so that
    fetch_covers leaves it"""
    src = picture_from_url(url, log)
    url = (url or '').strip().strip('"\'<>')
    if url.lower().startswith('www.'):
        url = 'https://' + url
    key = os.path.splitext(os.path.basename(src))[0]
    cover = small_cover(src, os.path.join(os.path.dirname(src), key + '-cover.jpg'))
    if os.path.splitext(cover)[1].lower() not in ('.png', '.jpg', '.jpeg'):
        raise ValueError(_L('une image .{0} ne peut pas être convertie ici (Pillow manque) : prends un lien en .png ou .jpg',
                            os.path.splitext(src)[1].lstrip('.')))
    _set_cover(s, sid, file, cover, 'manual:url:' + url)
    return cover


# ---- a scraper's pictures (Skraper, with a ScreenScraper account...): what it left in a console's folder taken as its covers.
# Skraper writes each game's pictures under media/<kind>/ beside the ROMs, named after the ROM (plus its MD5 with its default
# naming), and a gamelist.xml that lists them. Its covers are made smaller JPEGs (the menu shows ~500 pixels); its folders and
# gamelist.xml aren't sent to the card (send_roms)
SCRAPER_DIRS = {'media', 'images', 'videos', 'manuals', 'downloaded_images', 'downloaded_media', 'downloaded_videos'}
SCRAPER_FILES = {'gamelist.xml', 'gamelist.xml.old', 'gamelist.xml.bak'}
SCRAPER_KINDS = [  # (the picture taken first: a box's front, then its 3D view, a composed picture, any other image, a screenshot)
    ('box2dfront', 'box-2d', 'box2d', 'boxfront', 'box-front', 'covers', 'cover', 'boxart', 'boxarts'),
    ('box3d', 'box-3d', 'boxart3d'),
    ('mixrbv2', 'mixrbv1', 'mix', 'miximage', 'miximages'),
    ('images', 'image', 'thumbnails', 'thumbnail'),
    ('screenshots', 'screenshot', 'ss', 'snap', 'snaps', 'titlescreens', 'sstitle'),
]
MD5_TAIL = re.compile(r'\s+[0-9A-Fa-f]{32}$')
COVER_SIZE = 600  # (pixels, the longer side)


def scraper_rank(kind):
    kind = kind.lower()
    return next((i for i, names in enumerate(SCRAPER_KINDS) if kind in names), None)


def scraper_skip(rel):
    """a file a scraper left in a console's folder (not sent to the card)"""
    first = rel.split('/')[0]
    return (first.lower() in SCRAPER_DIRS and '/' in rel) or rel.lower() in SCRAPER_FILES


def scraped_pictures(folder):
    """{a ROM's name without extension, lower case: [(rank, picture)]}: gamelist.xml's pictures for each game, and those in the scraper's
    folders named after a ROM"""
    out = {}

    def add(key, rank, path):
        if rank is not None and os.path.isfile(path) and os.path.splitext(path)[1].lower() in ('.png', '.jpg', '.jpeg'):
            out.setdefault(key.lower(), []).append((rank, path))
    gl = os.path.join(folder, 'gamelist.xml')
    if os.path.isfile(gl):
        import xml.etree.ElementTree as ET
        try:
            root = ET.parse(gl).getroot()
        except ET.ParseError:
            root = None
        for g in (root.iter('game') if root is not None else []):
            rom = (g.findtext('path') or '').strip()
            if not rom:
                continue
            key = os.path.splitext(os.path.basename(rom.replace('\\', '/')))[0]
            for tag in ('image', 'thumbnail', 'cover', 'boxart', 'box'):
                v = (g.findtext(tag) or '').strip()
                if v:
                    pic = os.path.normpath(os.path.join(folder, v.replace('\\', '/')))
                    rank = scraper_rank(os.path.basename(os.path.dirname(pic)))
                    add(key, rank if rank is not None else (3 if tag == 'thumbnail' else 2), pic)
    for d in os.listdir(folder) if os.path.isdir(folder) else []:
        if d.lower() not in SCRAPER_DIRS or not os.path.isdir(os.path.join(folder, d)):
            continue
        for base, _dirs, files in os.walk(os.path.join(folder, d)):
            rank = scraper_rank(os.path.basename(base))
            if rank is None:
                continue
            for f in files:
                add(MD5_TAIL.sub('', os.path.splitext(f)[0]), rank, os.path.join(base, f))
    return out


def small_cover(src, dest):
    """a picture as a cover the menu loads fast: a JPEG at most COVER_SIZE pixels on its longer side (Pillow, or Qt's QImage; else
    copied as it is). Returns the file written"""
    try:
        from PIL import Image
        with Image.open(src) as im:
            im.load()
            if im.mode in ('RGBA', 'LA', 'P'):
                im = im.convert('RGBA')
                ground = Image.new('RGB', im.size, (24, 25, 29))
                ground.paste(im, mask=im.split()[-1])
                im = ground
            im = im.convert('RGB')
            im.thumbnail((COVER_SIZE, COVER_SIZE), Image.LANCZOS)
            im.save(dest, 'JPEG', quality=88)
        return dest
    except ImportError:
        pass
    try:
        from PySide6.QtCore import Qt
        from PySide6.QtGui import QColor, QImage, QPainter
        img = QImage(src)
        if not img.isNull():
            img = img.scaled(COVER_SIZE, COVER_SIZE, Qt.KeepAspectRatio, Qt.SmoothTransformation) \
                if max(img.width(), img.height()) > COVER_SIZE else img
            out = QImage(img.size(), QImage.Format_RGB32)
            out.fill(QColor(24, 25, 29))
            p = QPainter(out)
            p.drawImage(0, 0, img)
            p.end()
            if out.save(dest, 'JPG', 88):
                return dest
    except ImportError:
        pass
    dest = os.path.splitext(dest)[0] + os.path.splitext(src)[1].lower().replace('.jpeg', '.jpg')
    shutil.copyfile(src, dest)
    return dest


# ---------------------------------------------------------------- the consoles' pictures in the menu's column
# The menu shows each console with a picture (/retro-switch/launcher/consoles/<id>.png, the menu's ids): the player's own when one was
# chosen (« Image de la console… »), else RetroArch's icon of it (its systematic theme, else automatic), from the RetroArch the app
# downloaded, else from RetroArch's assets on GitHub. Made PNGs of CONSOLE_PICTURE_H pixels high, kept in covers/consoles/.
CONSOLE_PICTURE = {
    '3ds': 'Nintendo - Nintendo 3DS', 'gb': 'Nintendo - Game Boy', 'gbc': 'Nintendo - Game Boy Color', 'gba': 'Nintendo - Game Boy Advance',
    'nes': 'Nintendo - Nintendo Entertainment System', 'snes': 'Nintendo - Super Nintendo Entertainment System',
    'sms': 'Sega - Master System - Mark III', 'gg': 'Sega - Game Gear', 'md': 'Sega - Mega Drive - Genesis', 'nds': 'Nintendo - Nintendo DS',
    'psx': 'Sony - PlayStation', 'n64': 'Nintendo - Nintendo 64', 'dc': 'Sega - Dreamcast', '32x': 'Sega - 32X',
    'pce': 'NEC - PC Engine - TurboGrafx 16', 'arcade': 'FBNeo - Arcade Games', 'a2600': 'Atari - 2600', 'a7800': 'Atari - 7800',
    'lynx': 'Atari - Lynx', 'switch': 'Nintendo - Switch', 'switch2': 'Nintendo - Switch 2', 'gc': 'Nintendo - GameCube', 'wii': 'Nintendo - Wii',
    'ps2': 'Sony - PlayStation 2', 'psp': 'Sony - PlayStation Portable', 'vita': 'Sony - PlayStation Vita',
}
CONSOLE_PICTURE_THEMES = ('systematic', 'automatic')
CONSOLE_PICTURE_H = 128
CARD_CONSOLE_PICTURES = '/retro-switch/launcher/consoles'
# the menu's own look: a picture (128x128) and a background (1280x720) for each of its tabs, Retro Switch's (data/menu/), the player's
# in their place (covers/consoles/<id>.png, covers/consoles/backgrounds/<id>.jpg); the backgrounds shown behind the games when no
# theme is chosen
MENU_DEFAULTS = os.path.join(HERE, 'data', 'menu')
CARD_BACKGROUNDS = '/retro-switch/launcher/backgrounds'
RA_ASSETS_URL = 'https://raw.githubusercontent.com/libretro/retroarch-assets/master/xmb/{theme}/png/{name}.png'


def menu_ids(sid):
    """the menu's consoles for one of the app's: the Switch's dumps are two there (Switch, Switch 2), the ports one (Portages)"""
    return ['switch', 'switch2'] if sid == 'switch' else ['ports'] if SYSTEM.get(sid, {}).get('port') else [sid]


def console_pictures_dir():
    return os.path.join(covers_dir(), 'consoles')


def picture_png(src, dest, height=CONSOLE_PICTURE_H):
    """a picture as a console's: a PNG height pixels high at most, its transparency kept (Pillow, or Qt's QImage). Returns dest"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    try:
        from PIL import Image
        with Image.open(src) as im:
            im = im.convert('RGBA')
            if im.height > height:
                im = im.resize((max(1, round(im.width * height / im.height)), height), Image.LANCZOS)
            im.save(dest, 'PNG')
        return dest
    except ImportError:
        pass
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    img = QImage(src)
    if img.isNull():
        raise ValueError(_L("ce n'est pas une image"))
    if img.height() > height:
        img = img.scaledToHeight(height, Qt.SmoothTransformation)
    if not img.save(dest, 'PNG'):
        raise OSError(_L('{0} : pas écrit', dest))
    return dest


def retroarch_icon_dirs():
    """RetroArch's icon folders on the PC (assets/xmb/<theme>/png of the RetroArch the app downloaded), the themes in their order"""
    import glob
    out = []
    for theme in CONSOLE_PICTURE_THEMES:
        for pattern in ('*', os.path.join('*', '*'), os.path.join('*', '*', '*')):
            out += sorted(glob.glob(os.path.join(core.HOME, pattern, 'retroarch', 'assets', 'xmb', theme, 'png')))
    return out


def console_picture(mid, fetch=True, log=print):
    """the picture of one of the menu's consoles: the player's own (covers/consoles/<id>.png), else RetroArch's icon of it, made once
    (covers/consoles/retroarch/<id>.png); fetch: from GitHub when the PC's RetroArch hasn't it. None when there's none"""
    mine = os.path.join(console_pictures_dir(), mid + '.png')
    if os.path.isfile(mine):
        return mine
    if os.path.isfile(default := os.path.join(MENU_DEFAULTS, 'consoles', mid + '.png')):  # (Retro Switch's own: data/menu/consoles)
        return default
    made = os.path.join(console_pictures_dir(), 'retroarch', mid + '.png')
    if os.path.isfile(made):
        return made
    name = CONSOLE_PICTURE.get(mid)
    if not name:
        return None
    for d in retroarch_icon_dirs():
        src = os.path.join(d, name + '.png')
        if os.path.isfile(src):
            return picture_png(src, made)
    if not fetch:
        return None
    for theme in CONSOLE_PICTURE_THEMES:
        url = RA_ASSETS_URL.format(theme=theme, name=urllib.parse.quote(name))
        try:
            req = urllib.request.Request(url, headers={'User-Agent': f'retro-switch/{VERSION}'})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = r.read(4 << 20)
        except (urllib.error.URLError, OSError):
            continue
        if picture_kind(data[:64]) != 'png':
            continue
        tmp = made + '.download'
        os.makedirs(os.path.dirname(made), exist_ok=True)
        with open(tmp, 'wb') as f:
            f.write(data)
        try:
            return picture_png(tmp, made)
        finally:
            os.remove(tmp)
    log(_L("Pas d'image pour {0} (ni dans RetroArch sur le PC, ni sur GitHub)\n", name))
    return None


def set_console_picture(sid, src):
    """the player's own picture for a console of the app, or of the menu (the Switch's two tabs each their own: 'switch', 'switch2');
    src None: RetroArch's again"""
    for mid in [sid] if sid in ('switch', 'switch2') else menu_ids(sid):
        mine = os.path.join(console_pictures_dir(), mid + '.png')
        if src is None:
            if os.path.isfile(mine):
                os.remove(mine)
        else:
            picture_png(src, mine)


def send_console_pictures(s, link, ids=None, log=print):
    """the consoles' pictures onto the card (CARD_CONSOLE_PICTURES), those there of the same size left; ids: the menu's consoles
    (default every one). Returns how many went"""
    there = link.listdir(CARD_CONSOLE_PICTURES) or {}
    sent = 0
    defaults = os.path.join(MENU_DEFAULTS, 'consoles')
    ids = ids or list(dict.fromkeys(list(CONSOLE_PICTURE) + [f[:-4] for f in (os.listdir(defaults) if os.path.isdir(defaults) else [])]
                                    + own_console_pictures() + own_backgrounds()))
    try:
        send_backgrounds(link, ids, log)  # (and their backgrounds)
    except Exception as e:
        log(_L("⚠ Fonds d'écran : {0}\n", e))
    for mid in ids:
        try:
            pic = console_picture(mid, log=log)
        except Exception as e:
            log(_L('⚠ Image de console {0} : {1}\n', mid, e))
            continue
        if not pic or there.get(mid + '.png') == os.path.getsize(pic):
            continue
        link.put(pic, f'{CARD_CONSOLE_PICTURES}/{mid}.png')
        sent += 1
    if sent:
        log(_L('{0} image(s) de console envoyée(s) pour le menu\n', sent))
    return sent


def background_of(mid):
    """a tab's background: the player's, else Retro Switch's; None when there's none"""
    for p in (os.path.join(console_pictures_dir(), 'backgrounds', mid + '.jpg'), os.path.join(MENU_DEFAULTS, 'backgrounds', mid + '.jpg')):
        if os.path.isfile(p):
            return p
    return None


def set_background(sid, src):
    """the player's own background for a console of the app or a tab of the menu (as set_console_picture), 1280x720 cropped to fill;
    src None: Retro Switch's again"""
    import themes
    for mid in [sid] if sid in ('switch', 'switch2') else menu_ids(sid):
        mine = os.path.join(console_pictures_dir(), 'backgrounds', mid + '.jpg')
        if src is None:
            if os.path.isfile(mine):
                os.remove(mine)
        elif not themes.save_background(src, mine):
            raise ValueError(_L("ce n'est pas une image"))


def send_backgrounds(link, ids, log=print):
    """the tabs' backgrounds onto the card (CARD_BACKGROUNDS), those there of the same size left, those with none any more taken off"""
    there = link.listdir(CARD_BACKGROUNDS) or {}
    sent = 0
    for mid in ids:
        bg = background_of(mid)
        if not bg:
            if there.get(mid + '.jpg') is not None:
                link.rmtree(f'{CARD_BACKGROUNDS}/{mid}.jpg')
            continue
        if there.get(mid + '.jpg') == os.path.getsize(bg):
            continue
        link.put(bg, f'{CARD_BACKGROUNDS}/{mid}.jpg')
        sent += 1
    if sent:
        log(_L("{0} fond(s) d'écran envoyé(s) pour le menu\n", sent))
    return sent


def own_backgrounds():
    d = os.path.join(console_pictures_dir(), 'backgrounds')
    return sorted(f[:-4] for f in os.listdir(d) if f.endswith('.jpg')) if os.path.isdir(d) else []


def own_console_pictures():
    """the menu's tabs the player gave a picture of their own (a console's, the Portages', a collection's: collection_<name>)"""
    d = console_pictures_dir()
    return sorted(f[:-4] for f in os.listdir(d) if f.endswith('.png')) if os.path.isdir(d) else []


# ---------------------------------------------------------------- the menu's collections (made on the console: B → Collections)
CARD_COLLECTIONS = '/retro-switch/launcher/collections.txt'
_PLAIN = {'àáâãäå': 'a', 'ç': 'c', 'èéêë': 'e', 'ìíîï': 'i', 'ñ': 'n', 'òóôõöø': 'o', 'ùúûü': 'u', 'ýÿ': 'y', 'æ': 'ae', 'œ': 'oe'}


def collection_id(name):
    """a collection's tab's id, as the menu makes it (launcher.cpp's collection_id and plain): « Pokémon » collection_pokemon"""
    o = ''
    for ch in name:
        if ord(ch) < 0x80:
            o += ch.lower() if ch.isalnum() else ' '
            continue
        low = ch.lower() if 0xC0 <= ord(ch) <= 0xDE and ord(ch) != 0xD7 or ch == 'Œ' else ch
        o += next((to for fr, to in _PLAIN.items() if low in fr), low)
    words = ' '.join(o.split())
    return ('collection_' + words.replace(' ', '_')).rstrip('_')


def collections_cache():
    return os.path.join(core.HOME, 'collections.txt')


def parse_collections(text):
    """collections.txt's collections: [{name, id, rules}] (rules: how many searches, games and genres it has)"""
    out = []
    for line in text.lstrip('\ufeff').splitlines():
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        if line.startswith('[') and line.endswith(']'):
            name = line[1:-1].strip()
            if name:
                out.append({'name': name, 'id': collection_id(name), 'rules': 0})
        elif '=' in line and out and line.split('=', 1)[1].strip():
            out[-1]['rules'] += 1
    return out


def read_collections(s, log=print):
    """the console's collections, read from its card (and kept here, to be shown without it); [] when it has none"""
    link = open_link(s)
    try:
        if not (link.listdir('/retro-switch/launcher') or {}).get('collections.txt'):
            text = ''
        else:
            tmp = collections_cache() + '.part'
            os.makedirs(core.HOME, exist_ok=True)
            link.get(CARD_COLLECTIONS, tmp)
            with open(tmp, encoding='utf-8', errors='replace') as f:
                text = f.read()
            os.remove(tmp)
    finally:
        link.close()
    with open(collections_cache(), 'w', encoding='utf-8') as f:
        f.write(text)
    cols = parse_collections(text)
    log(_L('{0} collection(s) sur la console\n', len(cols)) if cols else _L("Pas encore de collection sur la console (B → Collections, dans le menu)\n"))
    return cols


def send_collection_pictures(s, log=print):
    """the collections' pictures onto the card, and those the player took away taken off it. Returns how many went"""
    mine = [m for m in own_console_pictures() if m.startswith('collection_')]
    names = {c['id'] for c in known_collections()} | set(mine) | {m for m in own_backgrounds() if m.startswith('collection_')}
    link = open_link(s)
    try:
        for f in (link.listdir(CARD_CONSOLE_PICTURES) or {}):
            if f.startswith('collection_') and f.endswith('.png') and f[:-4] not in mine:
                link.rmtree(f'{CARD_CONSOLE_PICTURES}/{f}')
                log(_L('Image de la collection {0} retirée de la console\n', f[11:-4]))
        return send_console_pictures(s, link, sorted(names), log) if names else 0  # (a background taken away: off the card too)
    finally:
        link.close()


def known_collections():
    """the collections last read from the card"""
    try:
        with open(collections_cache(), encoding='utf-8') as f:
            return parse_collections(f.read())
    except OSError:
        return []


def send_console_pictures_now(s, ids, log=print):
    """send_console_pictures on a link of its own (a failure only said)"""
    try:
        link = open_link(s)
    except Exception as e:
        log(_L('⚠ Images des consoles pas envoyées : {0}\n', e))
        return 0
    try:
        return send_console_pictures(s, link, ids, log)
    except Exception as e:
        log(_L('⚠ Images des consoles pas envoyées : {0}\n', e))
        return 0
    finally:
        try:
            link.close()
        except Exception:
            pass


def game_bases(s, sid):
    """the console's games as their files are named, without extension (a split dump's first part: game.nsp)"""
    out = []
    for r in roms(s, sid):
        base = os.path.splitext(r['file'])[0]
        out.append(os.path.splitext(base)[0] if SPLIT.match(r['file']) else base)
    return out


def scraper_extras(s, sid, log=print, stop=lambda: False):
    """the rest of what Skraper left for the console's games (spines, backs, cartridges, logos, screenshots, gamelist.xml's info: app/
    extras.py) made what the menu reads, beside the ROMs. Returns {kind: how many}"""
    import extras
    folder = system_dir(s, sid)
    if not os.path.isdir(folder):
        return {}
    return extras.make(folder, game_bases(s, sid), log, stop)


def send_manuals(s, sid, job):
    """the console's manuals (Skraper's PDF made pages, notices/<ROM>/) onto the card, those already there and unchanged left.
    Returns (files, bytes)"""
    import extras
    d = system_dir(s, sid)
    n, pages = extras.make_manuals(d, game_bases(s, sid), job.on_line, lambda: getattr(job, 'stopped', False))
    if not n:
        job.on_line(_L('{0} : pas de manuel de Skraper (media/manual/) pour ces jeux\n', SYSTEM[sid]['name']))
        return 0, 0
    job.on_line(f"{SYSTEM[sid]['name']} : {n} manuel(s), {pages} pages\n")
    # (its pages, and « done », which says how many: the menu reads it)
    skip = lambda rel: not rel.startswith(extras.NOTICES + '/') or not (rel.lower().endswith('.jpg') or rel.endswith('/done'))  # noqa: E731
    files, total, _name = send_robust(s, d, job, card_rom_dir(sid), what=f'{SYSTEM[sid]["name"]}, manuels : ', skip=skip)
    return files, total


def scraper_covers(s, sid, log=print, stop=lambda: False):
    """the covers a scraper left in a console's folder (Skraper's...) taken as its games' covers, a cover chosen by hand kept, one
    taken before made again only when the scraper's picture changed. Returns how many were taken"""
    folder = system_dir(s, sid)
    pics = scraped_pictures(folder)
    if not pics:
        return 0
    path, sources = _sources(sid, s)
    covers = os.path.join(folder, 'covers')
    os.makedirs(covers, exist_ok=True)
    got = kept = 0
    games = roms(s, sid)
    for r in games:
        if stop():
            break
        base = os.path.splitext(r['file'])[0]
        cands = pics.get(base.lower()) or pics.get(os.path.splitext(base)[0].lower())  # (a dump in parts: game.nsp.001)
        if not cands:
            continue
        src = min(cands)[1]
        was = str(sources.get(base, ''))
        if was.startswith('manual') and r['cover']:
            continue
        tag = f"skraper:{os.path.relpath(src, folder).replace(os.sep, '/')}:{int(os.path.getmtime(src))}"
        if was == tag and r['cover']:
            kept += 1
            continue
        try:
            made = small_cover(src, os.path.join(covers, base + '.jpg.part'))
            final = os.path.join(covers, base + ('.png' if made.endswith('.png') else '.jpg'))
            for e in ('.png', '.jpg', '.jpeg'):
                if os.path.isfile(os.path.join(covers, base + e)):
                    os.remove(os.path.join(covers, base + e))
            os.replace(made, final)
        except Exception as e:
            log(_L('Jaquette de Skraper illisible ({0}) : {1}\n', os.path.basename(src), e))
            continue
        sources[base] = tag
        got += 1
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(sources, f, indent=1, ensure_ascii=False)
    have = got + kept
    log(_L('{0} jeux sur {1} ont une jaquette de Skraper', have, len(games)) +
        (f" ({got} nouvelle{'s' if got > 1 else ''})" if got else _L(" (rien de nouveau depuis la dernière fois)")) +
        ("" if have >= len(games) else _L(" : les autres viendront quand Skraper les aura faits")) + '\n')
    return got


# ---- the Switch's covers: the eShop's pictures of each game, as titledb (github.com/blawar/titledb) lists them, French names first
TITLEDB = ['https://raw.githubusercontent.com/blawar/titledb/master/FR.fr.json',
           'https://raw.githubusercontent.com/blawar/titledb/master/GB.en.json']
TITLE_ID = re.compile(r'[\[(]?\b(0[14]0[0-9A-Fa-f]{13})\b[\])]?')  # (a dump's name often has its title id: [0100152000022000])


def plain_title(name):
    """a game's name to compare: no ™ ®, no [title id] (Europe) [v0] tags, its words lower case"""
    name = re.sub(r'[\[(][^\])]*[\])]', ' ', name.replace('™', '').replace('®', ''))
    return re.sub(r'[^a-z0-9]+', ' ', unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower()).strip()


def titledb_index(log=print, which=0):
    """{'ids': {base title id: [name, picture]}, 'names': {plain name: [name, picture, id]}} from titledb's list (TITLEDB[which]: the
    French one, then the British one), its games' square eShop pictures; kept a month in the covers folder (the list is ~90 MB)"""
    path = os.path.join(covers_dir(), f'titledb-{which}.json')
    if os.path.isfile(path) and time.time() - os.path.getmtime(path) < 30 * 86400:
        with open(path, encoding='utf-8') as f:
            return json.load(f)
    raw = path + '.download'
    os.makedirs(covers_dir(), exist_ok=True)
    log(_L('Liste des jeux Switch de titledb ({0}, ~90 Mo, une fois par mois)…\n', "français" if which == 0 else "anglais"))
    fetch(TITLEDB[which], raw, timeout=600)
    with open(raw, encoding='utf-8') as f:
        data = json.load(f)
    ids, names = {}, {}
    for v in data.values():
        tid, name, pic = str(v.get('id') or '').upper(), v.get('name') or '', v.get('iconUrl') or v.get('bannerUrl')
        if not (name and pic) or v.get('isDemo'):
            continue
        if tid and tid.endswith('000'):
            ids.setdefault(tid, [name, pic])
        names.setdefault(plain_title(name), [name, pic, tid])
    index = {'ids': ids, 'names': names}
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(index, f, ensure_ascii=False)
    os.remove(raw)
    return index


def titledb_pick(title, file, log=print):
    """the eShop picture for a dump: by the title id in its name (its base game's: an update's or a DLC's id has the base's first
    digits), else by its name. Returns (name, url) or None"""
    m = TITLE_ID.search(file)
    for which in range(len(TITLEDB)):
        index = titledb_index(log, which)
        if m:
            base = m.group(1).upper()[:-3] + '000'
            base = base[:-4] + format(int(base[-4], 16) & 0xE, 'X') + base[-3:]  # (an update: ...800, a DLC: ...1xxx of the next)
            hit = index['ids'].get(base) or index['ids'].get(m.group(1).upper()[:-3] + '000')
            if hit:
                return hit[0], hit[1]
        hit = index['names'].get(plain_title(title))
        if hit:
            return hit[0], hit[1]
    return None


def fetch_titledb_covers(s, sid, log=print, stop=lambda: False):
    """the Switch's dumps' covers: their eShop pictures (titledb_pick), a cover chosen by hand kept"""
    folder = os.path.join(system_dir(s, sid), 'covers')
    os.makedirs(folder, exist_ok=True)
    path, sources = _sources(sid, s)
    got = missing = kept = 0
    for r in roms(s, sid):
        if stop():
            break
        base = os.path.splitext(r['file'])[0]
        if r['cover'] and str(sources.get(base, 'manual')).startswith(('manual', 'titledb', 'skraper', 'gametdb')):
            kept += 1
            continue
        try:
            hit = titledb_pick(r['title'], r['file'], log)
        except Exception as e:
            log(f'titledb : {e}\n')
            hit = None
        if not hit:
            missing += 1
            log(_L('{0} : pas trouvé dans titledb (mets son title id dans le nom, [0100…], ou choisis une image)\n', r['title']))
            continue
        fetch(hit[1], os.path.join(folder, base + '.jpg'))
        if not is_picture(os.path.join(folder, base + '.jpg')):
            os.remove(os.path.join(folder, base + '.jpg'))
            missing += 1
            continue
        if os.path.isfile(os.path.join(folder, base + '.png')):
            os.remove(os.path.join(folder, base + '.png'))
        sources[base] = 'titledb:' + hit[0]
        got += 1
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(sources, f, indent=1, ensure_ascii=False)
    log(_L('Jaquettes : {0} téléchargées (eShop, par titledb)', got) + (_L(', {0} déjà là', kept) if kept else '') +
        (f', {missing} introuvables' if missing else '') + '\n')
    return got, missing


def cover_search(sid, query, most=20):
    """libretro's boxes for the console whose names come nearest the query (the words in common), French ones first among equals:
    [{repo, name}]"""
    if SYSTEM[sid].get('covers') == 'titledb':
        want = set(plain_title(query).split())
        found = []
        for words, (name, _pic, _tid) in titledb_index(lambda line: None, 0)['names'].items():
            have = set(words.split())
            score = (len(want & have) / len(want), -len(have)) if want else (0, 0)  # (the query's words it has, then the shorter)
            if score[0] > 0:
                found.append((score, name))
        found.sort(key=lambda x: (-x[0][0], -x[0][1], x[1]))
        return [{'repo': 'titledb', 'name': name} for _score, name in found[:most]]
    want = set(plain_words(query).split())
    if not want:
        return []
    found = []
    for repo in dict.fromkeys(SYSTEM[sid]['thumbs'].values()):
        for words, files in libretro_index(repo).items():
            have = set(words.split())
            score = len(want & have) / len(want | have)
            if score > 0:
                found += [(score, f, repo) for f in files]
    found.sort(key=lambda x: (-x[0], region_rank(x[1]), x[1]))
    return [{'repo': repo, 'name': f[:-4]} for _score, f, repo in found[:most]]


def pick_cover(s, sid, file, repo, name):
    """one of libretro's boxes (cover_search's) as a ROM's cover; the Switch's: an eShop picture (titledb)"""
    if repo == 'titledb':
        pic = next((p for n, p, _t in titledb_index(lambda line: None, 0)['names'].values() if n == name), None)
        if not pic:
            raise RuntimeError(_L('{0} : pas dans titledb', name))
        tmp = os.path.join(covers_dir(), 'picked', 'titledb', plain_title(name) + '.jpg')
        os.makedirs(os.path.dirname(tmp), exist_ok=True)
        fetch(pic, tmp)
        _set_cover(s, sid, file, tmp, 'manual:titledb:' + name)
        return
    tmp = os.path.join(covers_dir(), 'picked', repo, name + '.png')
    fetch(THUMBS_URL.format(repo=repo, name=urllib.parse.quote(name)), tmp)
    _set_cover(s, sid, file, tmp, 'manual:' + name + '.png')


def core_file(sid):
    return SYSTEM[sid]['cores'][0] + '_libretro_libnx.nro'


def download_core(sid, cache=None, log=print):
    """RetroArch's first core for the console, from libretro's build server (a zip holding the .nro), kept in the cache; returns its path"""
    cache = cache or os.path.join(core.HOME, 'cores')
    name = core_file(sid)
    dest = os.path.join(cache, name)
    if os.path.isfile(dest):
        return dest
    z = os.path.join(tempfile.gettempdir(), name + '.zip')
    log(_L('Téléchargement de {0} (libretro)…\n', name))
    fetch(CORES_URL.format(core=SYSTEM[sid]['cores'][0]), z, timeout=120)
    with zipfile.ZipFile(z) as zf:
        member = next((m for m in zf.namelist() if m.endswith('.nro')), None)
        if not member:
            raise RuntimeError(f'{name}: the download holds no .nro')
        os.makedirs(cache, exist_ok=True)
        with zf.open(member) as i, open(dest + '.part', 'wb') as o:
            shutil.copyfileobj(i, o)
    os.replace(dest + '.part', dest)
    os.remove(z)
    return dest


# ---------------------------------------------------------------- the console
LINK_NAMES = {'usb': 'USB', 'ftp': 'Wi-Fi (FTP)', 'sd': 'Carte SD', 'folder': 'Dossier'}


def open_link(s):
    return core.open_link(s['a_link'], s)


def test_link(s):
    link = open_link(s)
    try:
        return core.test_link(link)
    finally:
        link.close()


def card_games(s, sid, link=None):
    """which of the console's games in the library the card has: {ROM file: 'ok' (every file of it there, the same size), 'other'
    (there, but a size differs, or a part is missing)}; a game not there isn't in it. Raises when the card can't be reached"""
    d = system_dir(s, sid)
    own = link is None
    link = link or open_link(s)
    try:
        if not hasattr(link, 'listdir'):
            raise RuntimeError(_L('cette connexion ({0}) ne sait pas lister la carte : USB, FTP ou carte dans le PC', link.name))
        have = link.listdir(card_rom_dir(sid))
        if SYSTEM[sid].get('packs'):  # (M.U.G.E.N: its characters' and stages' folders there)
            have = {sub: link.listdir(f'{card_rom_dir(sid)}/{sub}') for sub in ('chars', 'stages')}
    finally:
        if own:
            link.close()
    out = {}
    if SYSTEM[sid].get('packs'):  # (a character or a stage there, or not)
        for r in roms(s, sid):
            sub, name = r['file'].split('/', 1)
            if name in have.get(sub, {}):
                out[r['file']] = 'ok'
        return out
    for r in roms(s, sid):
        files = [r['file']] + game_parts(d, r['file'])
        there = [f for f in files if have.get(f) is not None]
        if not there:
            continue
        same = all(have.get(f) == os.path.getsize(os.path.join(d, f)) for f in files if os.path.isfile(os.path.join(d, f)))
        out[r['file']] = 'ok' if same and len(there) == len(files) else 'other'
    return out


def card_only(s, sid, have):
    """the games the card has (have: its console's folder, listdir's) that the library hasn't: [{file, size}] (a split dump by its first
    part, its parts' sizes counted)"""
    exts = SYSTEM[sid]['exts']
    if not exts:  # (M.U.G.E.N's packs: not looked for)
        return []
    mine = {r['file'].lower() for r in roms(s, sid)}
    gone = {f.lower() for f in (s.get('a_card_removals') or {}).get(sid, [])}
    out = []
    for n, size in sorted(have.items(), key=lambda x: x[0].lower()):
        if size is None or n.startswith('.'):
            continue
        split = SPLIT.match(n)
        if split:
            if split.group(2) != '001':
                continue
            size = sum(v or 0 for k, v in have.items() if SPLIT.match(k) and SPLIT.match(k).group(1).lower() == split.group(1).lower())
        elif os.path.splitext(n)[1].lower() not in exts:
            continue
        if n.lower() not in mine and n.lower() not in gone:
            out.append({'file': n, 'size': size})
    return out


def card_check(s, sid):
    """(card_games: the library's games the card has, card_only: those it has and the library hasn't), the removals the card was
    owed done first"""
    link = open_link(s)
    try:
        if not hasattr(link, 'listdir'):
            raise RuntimeError(_L('cette connexion ({0}) ne sait pas lister la carte : USB, FTP ou carte dans le PC', link.name))
        owed_removals(s, link)
        have = link.listdir(card_rom_dir(sid))
        games, only = card_games(s, sid, link), card_only(s, sid, have)
        for f in usb_games(link, sid):  # (moved by the menu onto the console's USB drive: there too, not on the card)
            if f not in games:
                games[f] = 'usb'
        only = [g for g in only if g['file'] not in games]
        return games, only
    finally:
        link.close()


CARD_USB_LIST = '/retro-switch/launcher/usb.txt'


def usb_games(link, sid):
    """the console's games the menu moved onto its USB drive (a Switch 2's: R on the game's page), as it last saw the drive: its
    usb.txt, the first file of each from the card's root. Those of this console: their file names (the folder's own)"""
    import randomizer as rando  # (its reader of a small text file of the card)
    text = rando._read_card(link, CARD_USB_LIST) or ''
    root = card_rom_dir(sid).rstrip('/') + '/'
    paths = [line.split('\t')[0].strip() for line in text.splitlines()]  # (a line: the path, a tab, the drive's name)
    return [p[len(root):] for p in paths if p.startswith(root) and '/' not in p[len(root):]]


def card_game_paths(sid, file, have):
    """what of a game the card holds: its file, its parts (have: its console's folder there), its covers, the menu's pictures and info
    for it, its manual's pages (paths on the card)"""
    root = card_rom_dir(sid)
    base = os.path.splitext(file)[0]
    out = [f'{root}/{file}']
    m = SPLIT.match(file)
    if m:
        out += [f'{root}/{k}' for k in have if k != file and SPLIT.match(k) and SPLIT.match(k).group(1).lower() == m.group(1).lower()]
    out += [f'{root}/{k}/{base}{e}' for k in ('covers', 'spines', 'backs', 'supports', 'logos', 'shots', 'titles') for e in ('.png', '.jpg')]
    out += [f'{root}/info/{base}.txt', f'{root}/notices/{base}']
    return out


def remove_from_card(s, sid, file, log=print, link=None):
    """a game taken off the card: its files and all the menu had for it (its saves, BreRun's and RetroArch's, are left). A card out of
    reach: owed (a_card_removals), done the next time the card is reached"""
    own = link is None
    try:
        link = link or open_link(s)
    except Exception as e:
        owe_removal(s, sid, file)
        log(_L("{0} : la console n'est pas joignable ({1}) ; il sera retiré de la carte la prochaine fois\n", file, e))
        return False
    try:
        have = link.listdir(card_rom_dir(sid)) if hasattr(link, 'listdir') else {}
        local = system_dir(s, sid)
        parts = [p for p in game_parts(local, file)] if os.path.isfile(os.path.join(local, file)) else []
        paths = card_game_paths(sid, file, have) + [f'{card_rom_dir(sid)}/{x}' for x in parts]
        if SYSTEM[sid].get('packs'):  # (M.U.G.E.N: a character's folder; a stage's files, those of its name)
            paths = [f'{card_rom_dir(sid)}/{file}']
            if file.startswith('stages/') and hasattr(link, 'listdir'):
                base = os.path.splitext(os.path.basename(file))[0].lower()
                paths = [f'{card_rom_dir(sid)}/stages/{x}' for x in link.listdir(f'{card_rom_dir(sid)}/stages')
                         if os.path.splitext(x)[0].lower() == base]
        for p in paths:
            link.rmtree(p)
        done = (s.get('a_card_removals') or {}).get(sid, [])
        if file in done:
            d = dict(s['a_card_removals'])
            d[sid] = [f for f in done if f != file]
            s['a_card_removals'] = d
            save(s)
        log(_L('{0} retiré de la console\n', file))
        return True
    except Exception as e:
        owe_removal(s, sid, file)
        log(_L('{0} : pas retiré de la console ({1}) ; il le sera la prochaine fois\n', file, e))
        return False
    finally:
        if own and link:
            link.close()


def owe_removal(s, sid, file):
    d = dict(s.get('a_card_removals') or {})
    d[sid] = sorted(set(d.get(sid, [])) | {file})
    s['a_card_removals'] = d
    save(s)


def owed_removals(s, link, log=print):
    """the games taken off in the app while the card was out of reach, taken off it now"""
    for sid, files in list((s.get('a_card_removals') or {}).items()):
        for f in list(files):
            remove_from_card(s, sid, f, log, link)


def copy_from_card(s, sid, file, job):
    """a game the card has and the library hasn't, copied into the library (its parts, its tracks or discs, its cover). Over USB a file
    of more than 2 GB can't come (the console's MTP gives it whole): the card in this PC, or FTP"""
    link = open_link(s)
    d = system_dir(s, sid)
    os.makedirs(d, exist_ok=True)
    try:
        root = card_rom_dir(sid)
        have = link.listdir(root)
        names = [file] + [k for k in sorted(have) if k != file and SPLIT.match(file) and SPLIT.match(k) and
                          SPLIT.match(k).group(1).lower() == SPLIT.match(file).group(1).lower()]
        big = [n for n in names if (have.get(n) or 0) > (2 << 30) - (64 << 20)]
        if big and type(link).__name__ == 'UsbLink':
            raise RuntimeError(_L('{0} est trop gros pour revenir par USB ({1}) : mets la carte de la console dans le PC (connexion « Carte SD »), ou passe par le FTP', file, core.size_text(have[big[0]])))
        got = 0
        todo = list(names)
        while todo:
            n = todo.pop(0)
            if have.get(n) is None:
                continue
            job.on_progress({'phase': 'send', 'fraction': got / max(1, len(names)), 'label': _L('Copie sur le PC : {0}', n)})
            link.get(f'{root}/{n}', os.path.join(d, n + '.part'))
            os.replace(os.path.join(d, n + '.part'), os.path.join(d, n))
            got += 1
            if n == file:  # (a .cue's tracks, an .m3u's discs: named in it)
                for extra in game_parts(d, file):
                    if extra not in names and extra not in todo:
                        names.append(extra)
                        todo.append(extra)
        base = os.path.splitext(file)[0]
        covers = link.listdir(f'{root}/covers')
        for e in ('.png', '.jpg'):
            if base + e in covers:
                os.makedirs(os.path.join(d, 'covers'), exist_ok=True)
                link.get(f'{root}/covers/{base}{e}', os.path.join(d, 'covers', base + e))
        job.on_line(_L('{0} copié de la console dans la bibliothèque ({1} fichier(s))\n', file, got))
        return got
    finally:
        link.close()


def game_files(s, sid, files):
    """the paths, relative to the console's folder, of what these games need on the card: their files, parts and covers"""
    d = system_dir(s, sid)
    out = set()
    if SYSTEM[sid].get('packs'):  # (M.U.G.E.N: a character's every file, a stage's files)
        for f in files:
            for rel in pack_files(d, f):
                p = os.path.join(d, rel)
                out.update(os.path.relpath(os.path.join(b, x), d).replace(os.sep, '/') for b, _d, fs in os.walk(p) for x in fs) \
                    if os.path.isdir(p) else out.add(rel)
        return out
    for f in files:
        out.add(f)
        out.update(game_parts(d, f))
        base = os.path.splitext(f)[0]
        out.update(f'covers/{base}{e}' for e in ('.png', '.jpg'))
        out.update(f'{k}/{base}{e}' for k in ('spines', 'backs', 'supports', 'logos', 'shots', 'titles')
                   for e in ('.png', '.jpg'))
        out.add(f'info/{base}.txt')
    return out


def send_roms(s, sid, job, only=None):
    """the console's ROMs and their covers onto the card (/retro-switch/roms/<id>/), as a game is sent (send_robust: a lost link
    doesn't lose what arrived); only: just these games (their ROM files), with their parts and covers. Returns (files, bytes)"""
    d = system_dir(s, sid)
    if not os.path.isdir(d):
        return 0, 0
    if SYSTEM[sid].get('only') and card_console(s) != SYSTEM[sid]['only']:
        raise RuntimeError(_L("{0} : ces jeux se lancent avec {1}, sur une Switch 2 (kaiHEN) ; cette carte est celle d'une {2}", SYSTEM[sid]['name'], APPS[SYSTEM[sid]['app']]['name'], console_name(card_console(s))))
    if (s.get('a_card_removals') or {}).get(sid):  # (the games taken off in the app while the card was out of reach)
        try:
            link = open_link(s)
            try:
                owed_removals(s, link, job.on_line)
            finally:
                link.close()
        except Exception as e:
            job.on_line(_L('⚠ Jeux à retirer de la console : {0}\n', e))
    try:  # (the covers Skraper made since: taken before the send)
        scraper_covers(s, sid, job.on_line)
    except Exception as e:
        job.on_line(_L('⚠ Jaquettes de Skraper : {0}\n', e))
    try:
        scraper_extras(s, sid, job.on_line)
    except Exception as e:
        job.on_line(_L('⚠ Images de Skraper : {0}\n', e))
    drop_stale_covers(s, sid, job.on_line)
    send_console_pictures_now(s, menu_ids(sid), job.on_line)
    skip = lambda rel: scraper_skip(rel) or rel.startswith('notices/')  # noqa: E731  (the manuals: « Envoyer les manuels »)
    if only is not None:
        wanted = game_files(s, sid, only)
        skip = lambda rel: rel not in wanted or scraper_skip(rel) or rel.startswith('notices/')  # noqa: E731
        job.on_line(_L('{0} : {1} jeu(x) choisi(s) à envoyer\n', SYSTEM[sid]['name'], len(only)))
    n, total, _name = send_robust(s, d, job, card_rom_dir(sid), what=f'{SYSTEM[sid]["name"]} : ', skip=skip)
    try:  # (their emulator there too, put there if not: the games must start from the menu)
        check_emulators(s, job.on_line, only=[sid])
    except Exception as e:
        job.on_line(_L("⚠ L'émulateur de {0} n'a pas pu être vérifié : {1}\n", SYSTEM[sid]['name'], e))
    return n, total


def stale_covers(s, sid, link):
    """the covers on the card that the menu would show in place of the ones here: a game's cover in another format (the menu takes a
    .png before a .jpg, so an old .png there hides a new .jpg). Returns their paths on the card"""
    local = os.path.join(system_dir(s, sid), 'covers')
    if not os.path.isdir(local):
        return []
    mine = {}
    for n in os.listdir(local):
        base, ext = os.path.splitext(n)
        if ext.lower() in ('.png', '.jpg', '.jpeg'):
            mine[base] = n
    remote = card_rom_dir(sid) + '/covers'
    there = link.listdir(remote) or {}
    out = []
    for n, size in there.items():
        base, ext = os.path.splitext(n)
        if size is not None and ext.lower() in ('.png', '.jpg', '.jpeg') and base in mine and mine[base] != n:
            out.append(f'{remote}/{n}')
    return out


def drop_stale_covers(s, sid, log=print):
    """stale_covers taken off the card, before covers are sent (a failure only said: the send goes on)"""
    try:
        link = open_link(s)
    except Exception as e:
        log(_L('⚠ Anciennes jaquettes de la carte pas vérifiées : {0}\n', e))
        return 0
    try:
        old = stale_covers(s, sid, link)
        for p in old:
            link.rmtree(p)
        if old:
            log(_L("{0} : {1} ancienne(s) jaquette(s) d'un autre format retirée(s) de la carte\n", SYSTEM[sid]['name'], len(old)))
        return len(old)
    except Exception as e:
        log(_L('⚠ Anciennes jaquettes de la carte pas retirées : {0}\n', e))
        return 0
    finally:
        try:
            link.close()
        except Exception:
            pass


def send_covers(s, sid, job):
    """only the console's covers onto the card (covers/ beside its ROMs there), those already there and unchanged left; a game's
    cover of another format taken off first. Returns (files, bytes)"""
    d = system_dir(s, sid)
    try:  # (the covers Skraper made since: taken first)
        scraper_covers(s, sid, job.on_line)
    except Exception as e:
        job.on_line(_L('⚠ Jaquettes de Skraper : {0}\n', e))
    try:
        scraper_extras(s, sid, job.on_line)
    except Exception as e:
        job.on_line(_L('⚠ Images de Skraper : {0}\n', e))
    if not os.path.isdir(os.path.join(d, 'covers')):
        job.on_line(_L('{0} : aucune jaquette dans la bibliothèque\n', SYSTEM[sid]['name']))
        return 0, 0
    drop_stale_covers(s, sid, job.on_line)
    send_console_pictures_now(s, menu_ids(sid), job.on_line)
    import extras
    kinds = ('covers',) + extras.SENT_WITH_COVERS  # (the spines, backs, logos… and info files Skraper gave too)
    skip = lambda rel: rel.split('/')[0] not in kinds or rel.count('/') != 1 or \
        os.path.splitext(rel)[1].lower() not in ('.png', '.jpg', '.jpeg', '.txt')  # noqa: E731
    n, total, _name = send_robust(s, d, job, card_rom_dir(sid), what=f'{SYSTEM[sid]["name"]}, jaquettes : ', skip=skip)
    return n, total


def card_rom_dir(sid):
    """where a console's ROMs go on the card: /retro-switch/roms/<id>/, the Switch's dumps SD:/Games/ (NX2 BreRun's library)"""
    return SYSTEM[sid].get('card') or f'{CARD_ROMS}/{sid}'


CARD_SYSTEM = '/retroarch/cores/system'  # (RetroArch's system folder on the Switch and the Switch 2: beside its cores)


def install_bios(s, sid, paths, log=print):
    """a console's BIOS onto the card, where RetroArch's cores look (/retroarch/cores/system/), named as the core wants it (PlayStation:
    scph5502.bin...): without one, PCSX ReARMed uses its own, which most games take but a few don't"""
    sysd = SYSTEM[sid]
    want = [] if sysd.get('bios_any') else sysd.get('bios', [])
    where = sysd.get('bios_dir', CARD_SYSTEM)  # (SW2PS2: /bios/ps2, where it finds any dump by itself)
    link = open_link(s)
    sent = []
    try:
        for p in paths:
            name = os.path.basename(p)
            if want and name.lower() not in want:
                log(_L('{0} : pas un BIOS attendu ({1})\n', name, ", ".join(want)))
                continue
            name = name if sysd.get('bios_any') else name.lower()
            link.put(p, f'{where}/{name}')
            sent.append(name)
    finally:
        link.close()
    log(_L('BIOS envoyé(s) dans {0}/ : {1}\n', where, ", ".join(sent) or "aucun"))
    return sent


def card_console(s, link=None):
    """the console the card is for. The card says it when it can: kaiHEN's folder is a Switch 2's (its homebrew must be built for it, a
    Switch 1 NRO is refused there), Atmosphère's a Switch's. Otherwise the setting: the Switch 2 when the games are built for it alone
    (« Pour quelle console ? »). link: the card's, open; None opens one for the question (and the setting answers when it can't)"""
    own = link is None
    try:
        if own:
            link = open_link(s)
        try:
            # (NS2xUSBDirect, the Switch 2's MTP over USB, names itself "Nintendo Switch 2" and hides kaiHEN's and Atmosphère's
            # folders: its own folder, and OunceShell's, say a Switch 2 there)
            if 'switch 2' in str(getattr(link, 'name', '')).lower() or any(
                    link.exists(p) for p in ('/kaihen', '/switch/NS2xUSBDirect', '/switch/ounceshell')):
                return 'switch2'
            if link.exists('/atmosphere'):
                return 'switch'
        finally:
            if own:
                link.close()
    except Exception:
        pass
    return 'switch2' if s.get('a_target') == 'switch2' else 'switch'


def console_name(target):
    return 'Switch 2' if target == 'switch2' else 'Switch'


RETROARCH_S2 = 'https://api.github.com/repos/NerdsMcGee/retroarch-s2/releases/latest'


class LogJob:
    """what send_robust needs of a job, for a step that only has a log"""
    stopped = False

    def __init__(self, log):
        self.on_line = log

    def on_progress(self, p):
        pass


_ra_s2_known = {}  # (the release last seen, and when: GitHub asked at most every 10 minutes)


def retroarch_s2(log=print):
    """RetroArch's port for the Switch 2 (github.com/NerdsMcGee/retroarch-s2), its latest release unzipped in the app's folder: its
    frontend (switch/retroarch/), its cores (retroarch/cores/<core>_libretro_libnx.nro, the Switch's names) and their assets.
    Returns the folder, laid out as the card. Without the internet: the newest release already here"""
    if _ra_s2_known and time.time() - _ra_s2_known['at'] < 600 and os.path.isdir(_ra_s2_known['folder']):
        return _ra_s2_known['folder']
    try:
        rel = gh.get(RETROARCH_S2)
    except (OSError, ValueError, gh.RateLimited):
        base = os.path.join(core.HOME, 'retroarch-s2')
        here = sorted((d for d in os.listdir(base) if os.path.isdir(os.path.join(base, d, 'retroarch', 'cores'))),
                      key=lambda d: os.path.getmtime(os.path.join(base, d))) if os.path.isdir(base) else []
        if not here:
            raise
        return os.path.join(base, here[-1])
    tag = rel.get('tag_name', 'latest')
    asset = next((a for a in rel.get('assets', []) if a.get('name', '').lower().endswith('.zip')), None)
    if not asset:
        raise RuntimeError(_L('retroarch-s2 {0} : pas de .zip dans la version', tag))
    base = os.path.join(core.HOME, 'retroarch-s2')
    folder = os.path.join(base, tag)
    if not os.path.isdir(os.path.join(folder, 'retroarch', 'cores')):
        z = os.path.join(base, asset['name'])
        if not os.path.isfile(z):
            log(_L('Téléchargement de RetroArch pour Switch 2 ({0}, {1})…\n', tag, asset['name']))
            fetch(asset['browser_download_url'], z, timeout=600)
        shutil.rmtree(folder + '.part', ignore_errors=True)
        with zipfile.ZipFile(z) as zf:
            zf.extractall(folder + '.part')
        inner = folder + '.part'
        while not os.path.isdir(os.path.join(inner, 'retroarch')) and len(os.listdir(inner)) == 1:  # (a zip holding one folder)
            inner = os.path.join(inner, os.listdir(inner)[0])
        if not os.path.isdir(os.path.join(inner, 'retroarch', 'cores')):
            raise RuntimeError(_L('retroarch-s2 {0} : pas de retroarch/cores/ dans {1}', tag, asset["name"]))
        shutil.move(inner, folder)
        shutil.rmtree(folder + '.part', ignore_errors=True)
    _ra_s2_known.update(folder=folder, at=time.time())
    return folder


# The emulators that are programs of their own (not RetroArch's cores): where their releases are for each console, the NRO's name
# there, and its place on the card (the menu, port/launcher/launcher.cpp, looks for it there)
APPS = {
    # (NX2 BreRun's release is « NX2 BreRun SW1 », in a folder of its own: the Switch 1 dumps. /switch/nx2-brerun/nx2-brerun.nro is
    # the player's lighter Switch 2 build, « SW2 », with Ocarina's mods, settings and saves: never written over from here)
    'brerun': {'name': 'NX2 BreRun SW1', 'repos': {'switch2': 'byizmysh/nx2-brerun'}, 'asset': r'nx2-brerun-v[\w.-]+\.nro',
               'card': '/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro'},
    'dolphin': {'name': 'Dolphin', 'repos': {'switch2': 'MegaCadeDev/dolphin-nx2', 'switch': 'NaGaa95/dolphin-nx'},
                'asset': r'dolphin[\w.-]*\.nro', 'card': '/switch/dolphin/dolphin.nro'},
    'sw2ps2': {'name': 'SW2PS2', 'repos': {'switch2': 'Rodpad/SW2PS2'}, 'asset': r'sw2ps2[\w.-]*\.nro',
               'card': '/switch/sw2ps2/sw2ps2.nro'},
    # the save manager (JKSV for Switch 2, kaiHEN): an installed game's saves restored from a backup in sdmc:/JKSV/ (saves.py)
    'jksv': {'name': 'JKSV-NS2', 'repos': {'switch2': 'Aster145/JKSV-NS2'}, 'asset': r'JKSV-NS2[\w.-]*\.nro',
             'card': '/switch/JKSV-NS2/JKSV-NS2.nro'},
    # (one release for both consoles, a file for each: the asset and its place on the card by console)
    'ppsspp': {'name': 'PPSSPP', 'repos': {'switch2': 'NaGaa95/ppsspp-nx', 'switch': 'NaGaa95/ppsspp-nx'},
               'asset': {'switch2': r'PPSSPP-NX2\.nro', 'switch': r'PPSSPP\.nro'},
               'card': {'switch2': '/switch/ppsspp-nx/PPSSPP-NX2.nro', 'switch': '/switch/ppsspp-nx/PPSSPP.nro'}},
    'vita3k': {'name': 'Vita3K', 'repos': {'switch2': 'NaGaa95/Vita3K-nx', 'switch': 'NaGaa95/Vita3K-nx'},
               'asset': {'switch2': r'Vita3K-NX2\.nro', 'switch': r'Vita3K\.nro'},
               'card': {'switch2': '/switch/vita3k/Vita3K-NX2.nro', 'switch': '/switch/vita3k/Vita3K.nro'}},
    # Switch 2 (kaiHEN) builds of their own, chosen in the menu's « Réglages » → Émulateur in place of RetroArch's core: melonDS NX2
    # (the DS) and mGBA NX2 (the Game Boys) started on the game; SW2SNES opened on the SNES's folder (it can't be given a game)
    'melonds': {'name': 'melonDS NX2', 'repos': {'switch2': 'Clutch0011/melonDS-NX2'}, 'asset': r'melonDS-NX2\.nro',
                'card': '/switch/melonDS-NX2/melonDS-NX2.nro'},
    # (no release on GitHub for now: its .nro given from the PC, « Installer depuis un .nro… »)
    'mgba': {'name': 'mGBA NX2', 'repos': {'switch2': 'wowilookgood/mgba'}, 'asset': r'mgba[\w.-]*\.nro', 'card': '/switch/mgba/mgba.nro'},
    'sw2snes': {'name': 'SW2SNES', 'repos': {'switch2': 'Rodpad/SW2SNES'}, 'asset': r'sw2snes\.nro', 'card': '/switch/sw2snes/sw2snes.nro'},
    # the Switch and Switch 2 dumps: N Launcher (its own loader; Super Mario Bros. Wonder and Mario Tennis Fever confirmed there) in place of
    # NX2 BreRun when the menu's Réglages say so (« Lanceur »); its library on SD:/Games, its update check off (written by the menu)
    # the ports' programs (« Portages »)
    'dusklight': {'name': 'Dusklight', 'repos': {'switch2': 'Tenno6/dusklight-ounce'}, 'asset': r'dusklight\.nro',
                  'card': '/switch/dusklight/dusklight.nro'},
    # (the other Switch 2 port of it: Alek's deko3d renderer, code mods, 120 Hz; in the same place: one or the other)
    'dusklight-nx2': {'name': 'Dusklight NX2', 'repos': {'switch2': 'Pyro1992/Dusklight-NX2'}, 'asset': r'dusklight[\w.-]*\.nro',
                      'card': '/switch/dusklight/dusklight.nro'},
    'n-launcher': {'name': 'N Launcher', 'repos': {'switch2': 'davidkalil10/n-launcher'}, 'asset': r'n-launcher\.nro',
                   'card': '/switch/n-launcher/n-launcher.nro'},
    # NX2 BreRun with Retro Switch's cheats (port/brerun/: Atmosphère's codes and a memory search in its in-game menu), built for the
    # Switch 2 by this repository's GitHub Actions; beside the player's own NX2 BreRun, in its folder (the same mods, saves and
    # settings), chosen in the menu's « Lanceur »
    'brerun-triches': {'name': 'NX2 BreRun (triches)', 'repos': {'switch2': 'TamaPoms/retro-switch'}, 'asset': r'nx2-brerun-triches\.nro',
                       'tag_prefix': 'brerun-triches-',  # (this repository's releases of it: not its others, zelda3-hd2d-…)
                       'card': '/switch/nx2-brerun/nx2-brerun-triches.nro'},
    # the Wii U: Cemu NX2, its games in its own folder (/switch/cemu/games), started on the one chosen
    'cemu': {'name': 'Cemu NX2', 'repos': {'switch2': 'TheAJLive/Cemu-NX2'}, 'asset': r'cemu[\w.-]*\.nro', 'card': '/switch/cemu/cemu.nro'},
    # M.U.G.E.N: Mugen-NX2, its characters and stages beside it (the player's packs, « Ajouter un pack… »)
    'mugen': {'name': 'Mugen-NX2', 'repos': {'switch2': 'MEGASLAVMAN/Mugen-NX2'}, 'asset': r'Mugen-NX2\.nro',
              'card': '/switch/Mugen-NX2/Mugen-NX2.nro'},
}


def app_card(app, target):
    """where an app's NRO goes on the card of the console target (APPS: one path, or one by console)"""
    c = APPS[app]['card']
    return c.get(target) or next(iter(c.values())) if isinstance(c, dict) else c


def app_asset(app, target):
    """the pattern of an app's NRO among its release's files, for the console target"""
    a = APPS[app]['asset']
    return a.get(target) or next(iter(a.values())) if isinstance(a, dict) else a
BRERUN = 'https://api.github.com/repos/byizmysh/nx2-brerun/releases/latest'


def newest_first(rels):
    """a repo's releases (drafts left out), the last published first: GitHub's own list has an order of its own
    (brerun-triches-…-10 after -9)"""
    return sorted((x for x in rels if not x.get('draft')), key=lambda x: x.get('published_at') or x.get('created_at') or '', reverse=True)
BRERUN_NRO = APPS['brerun']['card']


def brerun(log=print):
    """NX2 BreRun's latest release (release_nro)"""
    return release_nro('brerun', 'switch2', log)


# NX2 BreRun's release (1.2 and 1.3), as Retro Switch puts it on the card (each word checked before it's changed):
#  - a game of more than 150 000 files (Ocarina of Time 2026: 187 000) gets its mods: the file tables' limit, 400 000;
#  - Switch 1 Direct answers itself a game's request for its cache storage through the applet service (command 27, Epic's online
#    services in Professor Layton): sent to the system, it was refused for the title BreRun was started over and the game ended. The
#    cache is then the one BreRun keeps on the card. Its Direct loader's name follows its new content (.runtime/switch1-<sha>.nro:
#    the SHA-256 of the loader NRO embedded in BreRun's, with its assets);
#  - its name in the homebrew menu: « NX2 BreRun SW1 ».
# (1.3, 2026-12-29: the same instructions at other places, the loader at 0x1981860, its 0x35a038 bytes)
def _brerun_patch(limit_a, limit_b, cache, old_sha, new_sha, nacp):
    return [
        (limit_a, 'e23d89d2', 'e24f83d2'), (limit_a + 4, '4200a0f2', 'c200a0f2'),  # mov x2, #399999 (was 149999)
        (limit_b, '003e89d2', '005083d2'), (limit_b + 4, '4000a0f2', 'c000a0f2'),  # mov x0, #400000 (was 150000)
        (cache, '7f020071', 'ff5a0071'), (cache + 4, 'e01a567a', 'e41a5b7a'),  # cmd == 22 || cmd == 27 (was q && cmd == 22)
        (old_sha[0], old_sha[1].encode().hex(), new_sha.encode().hex()),  # the Direct loader's SHA-256
    ] + [(nacp + 0x300 * k, '00000000', b' SW1'.hex()) for k in range(12)]  # « NX2 BreRun » → « NX2 BreRun SW1 », 12 languages


BRERUN_PATCHES = {
    '82e6fa676515c6c83ea8d934745431b6ab4c2adf75d97859fb26e4140edd74da': ('1.2', _brerun_patch(
        0x21fc7c, 0x224980, 0x1ecdd38, (0xf534f0, '2b60623c7587994e550a2d705d23392f15b285183ed76e4498314970428cef32'),
        '1e61f6bca228dd7c86102a51463a74f28e206646442f2b693b0d2f71384f2724', 0x2795fb6)),
    '674404e41a9d0a0956811d5a8c181803848c3c5962b1ce50bf041b95cae1946c': ('1.3', _brerun_patch(
        0x2582ec, 0x25cff0, 0x1a120cc, (0xfacc68, '40ac350cdcb5e311a9cbe1b0e9cb94c50bdb9161adfc1d18ba1dd2a80e97f8b8'),
        'ed2daacac45f6bc936767dc4bbbe86c51f4e2f19be4872c59693cdf3d1fa86db', 0x2408fb6)),
}


def brerun_patched(nro, log=print):
    """the release's NRO as Retro Switch puts it on the card (BRERUN_PATCHES), beside it: its path. A version it doesn't know: sent
    as it is, said"""
    import hashlib
    data = bytearray(open(nro, 'rb').read())
    known = BRERUN_PATCHES.get(hashlib.sha256(data).hexdigest())
    if not known:
        log(_L("⚠ NX2 BreRun : ce n'est pas une version que Retro Switch sait corriger (1.2, 1.3 : 187 000 fichiers d'Ocarina, cache "
            "de Layton) ; elle est installée telle quelle\n"))
        return nro
    version, patch = known
    for at, old, new in patch:
        old, new = bytes.fromhex(old), bytes.fromhex(new)
        if data[at:at + len(old)] != old:
            raise RuntimeError(_L('NX2 BreRun {0} : les octets à {1:#x} ne sont pas ceux attendus', version, at))
        data[at:at + len(new)] = new
    out = nro[:-4] + '-retro-switch.nro'
    with open(out + '.part', 'wb') as f:
        f.write(data)
    os.replace(out + '.part', out)
    return out


def release_nro(app, target, log=print):
    """an emulator's latest release for the console (APPS): its NRO (dolphin.nro rather than another), checked by the SHA-256 GitHub
    gives for it, kept in the app's folder. Returns (its path, the version)"""
    import hashlib
    a = APPS[app]
    repo = a['repos'].get(target)
    if not repo:
        raise RuntimeError(_L("{0} n'existe que pour la {1} ; cette carte est celle d'une {2}", a['name'], console_name(next(iter(a['repos']))), console_name(target)))
    url = BRERUN if app == 'brerun' else f'https://api.github.com/repos/{repo}/releases/latest'
    try:
        if a.get('tag_prefix'):  # (its releases among this repository's others: by their tags, not its « latest »)
            raise urllib.error.HTTPError(url, 404, 'by its tags', {}, None)
        rel = gh.get(url)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        # (no « latest »: only test versions, or none) the newest that has the .nro
        try:
            rels = newest_first(gh.get(f'repos/{repo}/releases?per_page=100'))
        except urllib.error.HTTPError:
            rels = []
        rels = [x for x in rels if x.get('tag_name', '').startswith(a.get('tag_prefix', ''))]
        rel = next((x for x in rels if not x.get('draft') and any(re.fullmatch(app_asset(app, target), y.get('name', ''), re.I)
                                                                   for y in x.get('assets', []))), None)
        if not rel:
            raise RuntimeError(_L("{0} ({1}) n'a pas de version publiée sur GitHub : si tu as son .nro, « Installer depuis un .nro… »", a['name'], repo))
    tag = rel.get('tag_name', 'latest')
    card = app_card(app, target)
    nros = [x for x in rel.get('assets', []) if re.fullmatch(app_asset(app, target), x.get('name', ''), re.I)]
    asset = next((x for x in nros if x['name'].lower() == os.path.basename(card).lower()), nros[0] if nros else None)
    if not asset:
        raise RuntimeError(_L('{0} {1} ({2}) : pas de .nro dans la version', a['name'], tag, repo))
    folder = os.path.join(core.HOME, app, target, tag)
    nro = os.path.join(folder, os.path.basename(card))
    want = str(asset.get('digest') or '').removeprefix('sha256:').lower()

    def digest(p):
        h = hashlib.sha256()
        with open(p, 'rb') as f:
            for b in iter(lambda: f.read(1 << 20), b''):
                h.update(b)
        return h.hexdigest()
    if not (os.path.isfile(nro) and (not want or digest(nro) == want)):
        os.makedirs(folder, exist_ok=True)
        log(_L('Téléchargement de {0} ({1} {2}, {3})…\n', a['name'], repo, tag, asset['name']))
        fetch(asset['browser_download_url'], nro + '.part', timeout=600)
        if want and digest(nro + '.part') != want:
            os.remove(nro + '.part')
            raise RuntimeError(_L("{0} {1} : le fichier téléchargé n'a pas la somme SHA-256 de la version (téléchargement abîmé ?)", a['name'], tag))
        os.replace(nro + '.part', nro)
    return nro, tag


def install_core(s, sid, log=print):
    """the console's core onto the card (downloaded first if this PC hasn't it). A Switch 2's card: RetroArch's port for it, whole
    (its frontend, all its cores and their assets: a card has the one version), sent as a game is. The Switch's dumps: NX2 BreRun"""
    app = SYSTEM[sid].get('app')
    if app:
        return install_app(s, app, log)
    return _install_retroarch_core(s, sid, log)


def install_app_file(s, app, path, log=print):
    """an emulator's .nro the player has (one whose author publishes none: mGBA NX2), onto the card where the menu looks for it"""
    if not path.lower().endswith('.nro') or not os.path.isfile(path):
        raise RuntimeError(_L("{0} n'est pas un .nro", os.path.basename(path)))
    with open(path, 'rb') as f:
        head = f.read(0x20)
    if head[0x10:0x14] != b'NRO0':
        raise RuntimeError(_L("{0} n'est pas un programme Switch (.nro)", os.path.basename(path)))
    target = card_console(s)
    card = app_card(app, target)
    link = open_link(s)
    try:
        link.put(path, card)
    finally:
        link.close()
    import updates
    updates.installed(app, card, '', os.path.getsize(path))
    log(_L('{0} ({1}) mis sur la console : {2}\n', APPS[app]['name'], os.path.basename(path), card))
    return card


def install_app(s, app, log=print):
    """a program of its own (APPS) onto the card, its latest release for the card's console"""
    target = card_console(s)
    if target not in APPS[app]['repos']:
        raise RuntimeError(_L("{0} ne tourne que sur une Switch 2 avec kaiHEN : cette carte est celle d'une Switch", APPS[app]['name']))
    nro, tag = release_nro(app, target, log)
    if app == 'brerun':
        nro = brerun_patched(nro, log)
    card = app_card(app, target)
    link = open_link(s)
    try:
        link.put(nro, card)
    finally:
        link.close()
    import updates  # (known at once: the window shows it installed, up to date)
    updates.installed(app, card, tag, os.path.getsize(nro))
    a = APPS[app]
    log(_L('{0} {1} ({2}) installé pour la {3} : {4}. ', a['name'], tag, a['repos'][target], console_name(target), card)
        + (_L("Le menu Retro Switch a un onglet Switch qui l'ouvre, pour les jeux Switch 1. Les jeux Switch 2 (onglet Switch 2) s'ouvrent "
           "dans /switch/nx2-brerun/nx2-brerun.nro, ta version Switch 2 (SW2) : elle n'est pas touchée\n") if app == 'brerun' else
           _L("Il s'ouvre depuis le menu homebrew (R sur un jeu) ; ses sauvegardes sont dans /JKSV/\n") if app == 'jksv' else
           _L("Le menu Retro Switch a un onglet PS Vita : les jeux installés dans Vita3K, lancés directement\n") if app == 'vita3k' else
           _L("Pour t'en servir à la place de RetroArch : dans le menu, l'onglet de la console, − (Réglages) → Émulateur → ") + APPS[app]['name']
           + (_L(" (il s'ouvre sur le dossier des jeux SNES, tu choisis le jeu dedans)") if app == 'sw2snes' else _L(" (il démarre sur le jeu choisi)"))
           + "\n" if app in ('melonds', 'mgba', 'sw2snes') else
           _L("Le menu a un onglet M.U.G.E.N qui l'ouvre ; tes personnages et décors : « Ajouter un pack… », puis « Envoyer »\n") if app == 'mugen' else
           _L("Le menu a un onglet Wii U (ses jeux dans /switch/cemu/games) ; un .wud ou .wux a besoin de keys.txt (« BIOS… »), pas un .wua\n")
           if app == 'cemu' else
           _L("Pour tes jeux Switch 2 avec les triches : dans le menu, − sur l'onglet Switch 2 → Lanceur → NX2 BreRun (triches). En jeu, "
              "+ et − ensemble → Cheats : les codes (au format d'Atmosphère, dans /switch/nx2-brerun/contents/<title id>/cheats/) et "
              "« Search memory », qui cherche une valeur et en fait un code. Il n'ouvre que les jeux Switch 2\n") if app == 'brerun-triches' else
           _L("Pour ouvrir tes dumps Switch et Switch 2 avec lui à la place de NX2 BreRun : dans le menu, − sur l'onglet Switch 2 (ou Switch) → "
           "Lanceur → N Launcher. Le menu met sa bibliothèque sur SD:/Games et coupe sa recherche de mises à jour (la console reste hors ligne) ; "
           "le jeu se choisit dedans (Y sur un jeu : mémoire, mods)\n") if app == 'n-launcher' else
           _L("Le menu a un onglet Portages : Zelda : Twilight Princess s'y lance sur ton disque (GameCube ou Wii, européen, américain ou "
           "japonais : « Ajouter ton disque… », puis « Envoyer »). ") + (_L("Il remplace Dusklight s'il était là (même place). ") if app == 'dusklight-nx2'
           else _L("Son premier démarrage prépare ses shaders, environ 18 minutes, une seule fois : n'éteins pas la console pendant. "))
           + _L("Ses sauvegardes restent dans /switch/dusklight/, quelle que soit la version\n") if app in ('dusklight', 'dusklight-nx2') else
           _L("Le menu Retro Switch lui donne le jeu choisi\n"))
        + (_L("Le BIOS PS2 de ta console (scph….bin) va dans /bios/ps2 : bouton « BIOS (facultatif)… »\n") if app == 'sw2ps2' else '')
        + (_L("Il lui faut le firmware de la Vita : bouton « Firmware Vita » (le PC le télécharge chez Sony et le met sur la carte)\n")
           if app == 'vita3k' else ''))


def _install_retroarch_core(s, sid, log=print):
    if card_console(s) == 'switch2':  # (send_robust opens its own link)
        folder = retroarch_s2(log)
        have = [c for c in SYSTEM[sid]['cores'] if os.path.isfile(os.path.join(folder, 'retroarch', 'cores', f'{c}_libretro_libnx.nro'))]
        if not have:
            raise RuntimeError(_L("RetroArch pour Switch 2 n'a pas encore d'émulateur pour {0} ({1})", SYSTEM[sid]['name'], ', '.join(SYSTEM[sid]['cores'])))
        try:
            send_robust(s, folder, LogJob(log), '/', what=_L('RetroArch pour Switch 2 : '))
        except RuntimeError as e:
            # (its menu icons go last: the emulators there, a send stopped among them is said, not failed)
            link = open_link(s)
            try:
                there = all(link.exists(f'{CARD_CORES}/{f}') for f in os.listdir(os.path.join(folder, 'retroarch', 'cores')))
            except Exception:
                there = False
            finally:
                link.close()
            if not there:
                raise
            log(_L('⚠ Les émulateurs de RetroArch pour Switch 2 sont sur la carte, mais pas toutes les icônes de son menu ({0}). Les jeux se lancent ; pour les icônes, renvoie plus tard (ce qui est arrivé reste) ou passe par la carte dans le PC\n', e))
        link = open_link(s)
        try:
            retroarch_setup(s, link, log)
        finally:
            link.close()
        log(_L('{0} prêt sur la Switch 2 (et tous les émulateurs de RetroArch pour Switch 2)\n', have[0]))
        return
    local = download_core(sid, log=log)
    link = open_link(s)
    try:
        link.put(local, f'{CARD_CORES}/{os.path.basename(local)}')
        retroarch_setup(s, link, log)
    finally:
        link.close()
    log(_L('{0} installé dans {1}/\n', os.path.basename(local), CARD_CORES))


RA_CFG = '/retroarch/retroarch.cfg'
RA_FRONTEND = '/switch/retroarch/retroarch_switch.nro'


def retroarch_setup(s, link, log=print):
    """RetroArch set so it never asks for the internet: its first start offers to download what's missing (controller profiles, as its
    release has no autoconfig folder; icons, databases), and a console under kaiHEN stays offline. Its start screen is said seen
    (menu_show_start_screen, which that offer goes with), its autoconfig folder has a file, and its menu is in French when nothing
    chose its language. retroarch.cfg kept otherwise: only those keys are set in it"""
    tmp = os.path.join(tempfile.gettempdir(), 'retro-switch-retroarch.cfg')
    lines = []
    try:
        link.get(RA_CFG, tmp)
        with open(tmp, encoding='utf-8', errors='replace') as f:
            lines = f.read().splitlines()
    except Exception:
        pass
    keys = {re.split(r'\s*=', ln, 1)[0].strip(): i for i, ln in enumerate(lines) if '=' in ln}
    want = {'menu_show_start_screen': '"false"'}
    if 'user_language' not in keys:
        want['user_language'] = '"2"'  # (RETRO_LANGUAGE_FRENCH)
    changed = False
    for k, v in want.items():
        line = f'{k} = {v}'
        if k in keys:
            if lines[keys[k]].strip() != line:
                lines[keys[k]], changed = line, True
        else:
            lines.append(line)
            changed = True
    if changed:
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            f.write('\n'.join(lines) + '\n')
        link.put(tmp, RA_CFG)
    note = os.path.join(tempfile.gettempdir(), 'retro-switch-autoconfig.txt')
    if not link.exists('/retroarch/autoconfig/lisez-moi.txt'):
        with open(note, 'w', encoding='utf-8') as f:
            f.write("Profils de manettes de RetroArch. La manette de la Switch y est reconnue d'office : ce fichier n'est là que pour que "
                    "RetroArch ne propose pas de télécharger des profils (la console reste hors ligne). Mis par Retro Switch.\n")
        link.put(note, '/retroarch/autoconfig/lisez-moi.txt')
    if changed:
        log(_L('RetroArch réglé : il ne proposera plus de se connecter à Internet') + (_L(', menus en français') if 'user_language' in want else '') + '\n')
    # melonDS (DS) with its 3D on a thread of its own when nothing chose otherwise: much smoother on a console with several cores. The
    # menu's « Réglages » (−) changes it and the other options
    melon = '/retroarch/config/melonDS/melonDS.opt'
    if not link.exists(melon):
        opt = os.path.join(tempfile.gettempdir(), 'retro-switch-melonDS.opt')
        with open(opt, 'w', encoding='utf-8', newline='\n') as f:
            f.write('melonds_threaded_renderer = "enabled"\nmelonds_jit_enable = "enabled"\n')
        link.put(opt, melon)
        log(_L('melonDS (DS) réglé pour la fluidité : rendu 3D sur un cœur à part\n'))


# The PS Vita's firmware, as Vita3K needs it (its Switch port's firmware.cpp): Sony's three update files, under the names its
# installer looks for in sdmc:/switch/vita3k/install/. The PC fetches them from Sony (the console stays offline) and checks each
VITA_FIRMWARE = [
    ('PSP2UPDAT_preinst.PUP', 'firmware de pré-installation', 128798720, '339d1439eb329cfbd1a936f0a1563458e0555ef52975486b2844e24b6049e33e',
     'http://dus01.psp2.update.playstation.net/update/psp2/image/2022_0209/pre_efd1ef6c1cc2fe92e72e9e783e421237/PSP2UPDAT.PUP?dest=us'),
    ('PSVUPDAT.PUP', 'firmware 3.74', 133834240, '6ef6dc8da6db026f28647713e473486d770087a605c52a8d751bfca7478386cf',
     'http://dus01.psv.update.playstation.net/update/psv/image/2022_0209/rel_f2c7b12fe85496ec88a0391b514d6e3b/PSVUPDAT.PUP'),
    ('PSP2UPDAT_font.PUP', 'données système et polices', 56778752, 'c3c03fc7363dd573d90e5157629bf11551f434b283cc898d9ffc71dd716b791c',
     'http://dus01.psp2.update.playstation.net/update/psp2/image/2022_0209/sd_59dcf059d3328fb67be7e51f8aa33418/PSP2UPDAT.PUP?dest=us'),
]
VITA_INSTALL = '/switch/vita3k/install'


def _sha256(path):
    import hashlib
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def vita_firmware(s, log=print, paths=None, stop=lambda: False):
    """the PS Vita's firmware onto the card, in Vita3K's install/ folder: the files given (paths: PUPs the player has, told apart by
    their size and SHA-256), else Sony's, downloaded once on this PC. Vita3K installs them from its menu (Firmware → local files)"""
    folder = os.path.join(core.HOME, 'vita-firmware')
    os.makedirs(folder, exist_ok=True)
    have = {}
    for p in paths or []:
        size = os.path.getsize(p)
        for name, what, want_size, want_sha, _url in VITA_FIRMWARE:
            if size == want_size and _sha256(p) == want_sha:
                have[name] = p
        if not any(have.get(n) == p for n, *_ in VITA_FIRMWARE):
            log(_L('{0} : pas un des trois fichiers du firmware que Vita3K attend\n', os.path.basename(p)))
    for name, what, size, sha, url in VITA_FIRMWARE:
        if name in have:
            continue
        local = os.path.join(folder, name)
        if os.path.isfile(local) and os.path.getsize(local) == size and _sha256(local) == sha:
            have[name] = local
            continue
        if paths:
            continue  # (only the files given)
        log(_L('Téléchargement chez Sony : {0} ({1})…\n', what, core.size_text(size)))
        req = urllib.request.Request(url, headers={'User-Agent': f'retro-switch/{VERSION}'})
        with urllib.request.urlopen(req, timeout=60) as r, open(local + '.part', 'wb') as f:
            while True:
                if stop():
                    raise RuntimeError(_L('arrêté'))
                b = r.read(1 << 20)
                if not b:
                    break
                f.write(b)
        if os.path.getsize(local + '.part') != size or _sha256(local + '.part') != sha:
            os.remove(local + '.part')
            raise RuntimeError(_L("{0} : le fichier téléchargé n'est pas celui attendu (taille ou SHA-256) : réessaie", what))
        os.replace(local + '.part', local)
        have[name] = local
    link = open_link(s)
    sent = []
    try:
        try:
            there = link.listdir(VITA_INSTALL) if link.exists(VITA_INSTALL) else {}
        except Exception:
            there = {}
        for name, what, size, _sha, _url in VITA_FIRMWARE:
            if name not in have:
                continue
            card = f'{VITA_INSTALL}/{name}'
            if there.get(name) == size:
                log(_L('✓ {0} : déjà sur la carte\n', what))
            else:
                log(f'Envoi : {what} ({core.size_text(size)})…\n')
                link.put(have[name], card)
            sent.append(name)
    finally:
        link.close()
    missing = [what for name, what, *_ in VITA_FIRMWARE if name not in sent]
    if missing:
        log(_L('Il manque encore : {0}\n', ', '.join(missing)))
    else:
        log(_L('Firmware de la Vita sur la carte (/switch/vita3k/install/). Sur la console : ouvre Vita3K → Firmware → '
            '« Use local files » (fichiers déjà copiés) : il l\'installe, une fois pour toutes\n'))
    return sent


def emulator_of(s, sid, target):
    """what a console's games need on a card for the console target: [(what, its path on the card, where it comes from: a local path or
    None when it must be downloaded)]. RetroArch's: its core (and, on a Switch 2, its frontend and the core's info file)"""
    sysd = SYSTEM[sid]
    if sysd.get('app'):
        if target not in APPS[sysd['app']]['repos']:
            return []
        return [(APPS[sysd['app']]['name'], app_card(sysd['app'], target), None)]
    if target == 'switch2':
        folder = retroarch_s2(lambda line: None)
        cores = os.path.join(folder, 'retroarch', 'cores')
        core = next((c for c in sysd['cores'] if os.path.isfile(os.path.join(cores, f'{c}_libretro_libnx.nro'))), None)
        if not core:
            return []
        out = [('RetroArch', RA_FRONTEND, os.path.join(folder, 'switch', 'retroarch', 'retroarch_switch.nro')),
               (core, f'{CARD_CORES}/{core}_libretro_libnx.nro', os.path.join(cores, f'{core}_libretro_libnx.nro'))]
        info = os.path.join(folder, 'retroarch', 'info', f'{core}_libretro.info')
        if os.path.isfile(info):
            out.append((f'{core} (info)', f'/retroarch/info/{core}_libretro.info', info))
        return out
    return [(sysd['cores'][0], f'{CARD_CORES}/{core_file(sid)}', None)]


def check_emulators(s, log=print, only=None, fix=True):
    """each console that has games in the library (or only those given): its emulator on the card, put there when missing (fix), and
    RetroArch set not to ask for the internet. Returns [(console, what, there before, there now)]"""
    target = card_console(s)
    sids = only or [x['id'] for x in SYSTEMS if roms(s, x['id'])]
    rows, need = [], {}
    link = open_link(s)
    try:
        for sid in sids:
            sysd = SYSTEM[sid]
            if sysd.get('only') and sysd['only'] != target:
                continue
            try:
                parts = emulator_of(s, sid, target)
            except Exception as e:
                log(f"{sysd['name']} : {e}\n")
                continue
            if not parts:
                log(_L("✗ {0} : pas d'émulateur pour la {1}\n", sysd['name'], console_name(target)))
                continue
            for what, card, local in parts:
                there = link.exists(card)
                rows.append([sysd['name'], what, there, there])
                if not there:
                    need.setdefault(card, (sid, what, local))
        if fix and need:
            for card, (sid, what, local) in sorted(need.items(), key=lambda x: x[0].endswith('.info')):
                try:
                    if local is None:  # (downloaded first: an emulator of its own, or a Switch's RetroArch core)
                        link.close()
                        install_core(s, sid, log)
                        link = open_link(s)
                    else:
                        log(_L('Envoi de {0} ({1})…\n', what, core.size_text(os.path.getsize(local))))
                        link.put(local, card)
                except Exception as e:
                    log(f'✗ {what} : {e}\n')
            cards = {}
            for sid in sids:  # (what's there now)
                for what, card, _local in (emulator_of(s, sid, target) if not (SYSTEM[sid].get('only') and SYSTEM[sid]['only'] != target) else []):
                    cards[(SYSTEM[sid]['name'], what)] = card
            for r in rows:
                if not r[3] and (r[0], r[1]) in cards:
                    r[3] = link.exists(cards[(r[0], r[1])])
        if any(not SYSTEM[sid].get('app') for sid in sids):
            retroarch_setup(s, link, log)
    finally:
        link.close()
    for name, what, before, now in rows:
        log(f"{'✓' if now else '✗'} {name} : {what}" + (_L(' (installé maintenant)') if now and not before else '') +
            ('' if now else ' — manquant') + '\n')
    return rows


def launcher_sources_digest():
    """a digest of what the launcher is built from (port/launcher, its build script, stb): another version of Retro Switch over this
    one changes it, whatever the files' dates say"""
    import hashlib
    h = hashlib.sha256()
    files = [os.path.join(ROOT, 'tools', 'launcher', 'build_launcher.py')]
    for d in (os.path.join(ROOT, 'port', 'launcher'), os.path.join(ROOT, 'third_party', 'stb')):
        for base, _dirs, names in os.walk(d):
            files += [os.path.join(base, n) for n in names]
    for f in sorted(files):
        try:
            with open(f, 'rb') as fh:
                h.update(os.path.relpath(f, ROOT).replace(os.sep, '/').encode() + b'\0' + fh.read())
        except OSError:
            pass
    return h.hexdigest()


def launcher_build_path(target='switch'):
    return os.path.join(ROOT, 'build_launcher_switch2' if target == 'switch2' else 'build_launcher', 'sd', 'switch', 'retro-switch.nro')


def launcher_nro(target='switch'):
    """the launcher's .nro built here (tools/launcher/build_launcher.py) from the sources as they are now, or None (none, or one built
    from an older version's: its digest beside it differs). target: switch, or switch2 (ounce-devkit's)"""
    p = launcher_build_path(target)
    try:
        with open(p + '.sources', encoding='ascii') as f:
            same = f.read().strip() == launcher_sources_digest()
    except OSError:
        same = False
    return p if os.path.isfile(p) and same else None


def install_launcher(s, log=print):
    """the launcher built (when this version's isn't yet) and put on the card"""
    target = card_console(s)
    log(_L('Carte pour la {0} : le menu de la {1}\n', console_name(target), console_name(target)))
    nro = launcher_nro(target)
    if not nro:
        require_devkit(s, target)
        log(_L('Compilation du menu Retro Switch (cette version, pour la {0})…\n', console_name(target)))
        digest = launcher_sources_digest()
        r = subprocess.run([core.PYTHON, os.path.join(ROOT, 'tools', 'launcher', 'build_launcher.py'), '--target', target], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors='replace', env=core.build_env(s))
        log(r.stdout)
        p = launcher_build_path(target)
        if r.returncode != 0 or not os.path.isfile(p):
            first = next((ln.strip() for ln in r.stdout.splitlines() if 'error' in ln.lower()), '')  # (the compiler's first error, said)
            raise RuntimeError(_L("le menu n'a pas pu être compilé") + (f" : {first[-300:]}" if first else
                               _L(" (devkitPro installé ?") + (_L(" et ounce-devkit pour la Switch 2 ?)") if target == 'switch2' else ")")))
        with open(p + '.sources', 'w', encoding='ascii') as f:
            f.write(digest)
        nro = p
    link = open_link(s)
    try:
        link.put(nro, LAUNCHER_NRO)
        tmp = os.path.join(tempfile.gettempdir(), 'retro-switch-menu-version.txt')
        with open(tmp, 'w', encoding='ascii') as f:
            f.write(f'{launcher_sources_digest()} {target}')
        link.put(tmp, MENU_VERSION)  # (what check_menu compares: this version's, for this console)
        try:  # (the consoles' pictures in its column)
            send_console_pictures(s, link, log=log)
        except Exception as e:
            log(_L('⚠ Images des consoles pas envoyées : {0}\n', e))
        try:  # (the Recalbox themes translated: the menu's settings choose among them)
            import themes
            themes.send_themes(link, log)
        except Exception as e:
            log(_L('⚠ Thèmes du menu pas envoyés : {0}\n', e))
    finally:
        link.close()
    log(_L('Menu Retro Switch installé : {0}\n', LAUNCHER_NRO))


MENU_VERSION = '/retro-switch/launcher/version.txt'
_menu_checked = set()


def check_menu(s, link, log):
    """the menu on the card: said when it's another version's than this app's (its consoles, its fixes missing), once a session"""
    if id(s) in _menu_checked:
        return
    _menu_checked.add(id(s))
    try:
        tmp = os.path.join(tempfile.gettempdir(), 'retro-switch-menu-on-card.txt')
        link.get(MENU_VERSION, tmp)
        with open(tmp, encoding='ascii', errors='replace') as f:
            on_card = f.read().split()
    except Exception:
        on_card = []
    target = card_console(s, link)
    if on_card[:1] == [launcher_sources_digest()] and on_card[1:2] != [target]:
        log(_L('⚠ Le menu Retro Switch sur la carte est celui de la {0}, et cette carte est pour la {1} : page Console → « Installer le menu »\n', console_name(on_card[1] if len(on_card) > 1 else 'switch'), console_name(target)))
    elif on_card != [launcher_sources_digest(), target]:
        log(_L("ⓘ Le menu Retro Switch sur la console n'est pas celui de cette version (des consoles ou des corrections y manquent) : "
            "page Console → « Installer le menu », puis relance-le sur la console\n"))


# ---------------------------------------------------------------- 3DS games
def games(s):
    """[{key, name, publisher, title_id, icon (PNG base64), folder, built: {switch, switch2}}] for the games extracted in the games folder"""
    out = []
    for tid, (name, folder) in core.known_games(s['m_games']).items():
        info = core.game_info(folder)
        key = os.path.basename(folder)
        out.append({'key': key, 'name': info['name'] or name, 'publisher': info['publisher'], 'title_id': tid.upper(), 'icon': info['icon'] or '',
                    'folder': folder, 'source': folder, 'pending': False, 'mods': len(game_mods(s, key)),
                    'missing_sys': [t for t in needed_cached(folder) if t not in system_files()],
                    'built': {t: core.built_for(s['work'], key, t) for t in ('switch', 'switch2')}})
    return sorted(out, key=lambda g: g['name'].lower())


_needed = {}


def needed_cached(game_dir):
    """archives_needed, read again only when code.bin changes"""
    try:
        stamp = os.path.getmtime(os.path.join(game_dir, 'code.bin'))
    except OSError:
        return []
    if _needed.get(game_dir, (None,))[0] != stamp:
        _needed[game_dir] = (stamp, archives_needed(game_dir))
    return _needed[game_dir][1]


def dump_info(s, path):
    info = core.game_info(path, s.get('m_3ds_keys'))
    info['extras'] = core.nearby_extras(path) if info['kind'] == 'dump' else {}
    return info


class Job:
    """A chain of command lines run one after the other in a thread: every line they print goes to on_line, build_switch.py's progress
    to on_progress({'phase', 'fraction', 'label'}), and on_done(ok, message) once at the end. stop() ends the running one."""

    PHASE_LABELS = {'extract': 'Extraction du jeu', 'entries': 'Recherche du code', 'gen': 'Traduction du code en C', 'runtime': 'Compilation du moteur',
                    'game': 'Compilation du jeu', 'link': 'Assemblage du .nro', 'shaders': 'Shaders', 'ready': 'Prêt', 'send': 'Envoi à la console'}

    def __init__(self, s, on_line, on_progress, on_done):
        self.s, self.on_line, self.on_done = s, on_line, on_done
        self.proc = None
        self.stopped = False
        self.prefix = ''  # (several games: which one, before each label)
        on_progress0 = on_progress
        self.on_progress = lambda p: on_progress0(dict(p, label=self.prefix + p['label']) if p.get('label') else p)

    def stop(self):
        self.stopped = True
        if self.proc:
            core.kill_tree(self.proc)

    def run_argv(self, argv, phase=None, parse=None):
        if self.stopped:
            raise core.Cancelled()
        if phase:
            self.on_progress({'phase': phase, 'fraction': None, 'label': self.PHASE_LABELS.get(phase, phase)})
        self.on_line('$ ' + ' '.join(os.path.basename(a) if i < 3 else a for i, a in enumerate(argv)) + '\n')
        self.proc = core.popen(argv, env=core.build_env(self.s), cwd=ROOT)
        for line in self.proc.stdout:
            self.on_line(line)
            if parse:
                p = parse.feed(line)
                if p and 'phase' in p:
                    p['label'] = self.PHASE_LABELS.get(p['phase'], p['phase']) + (f" ({p['pass']})" if p.get('pass') else '')
                    self.on_progress(p)
        code = self.proc.wait()
        self.proc = None
        if self.stopped:
            raise core.Cancelled()
        if code:
            raise RuntimeError(_L('{0} a échoué (code {1})', os.path.basename(argv[2]) if len(argv) > 2 else argv[0], code))

    def start(self, steps):
        def go():
            try:
                for step in steps:
                    step(self)
                self.on_done(True, _L('Terminé'))
            except core.Cancelled:
                self.on_done(False, _L('Arrêté'))
            except Exception as e:
                self.on_done(False, str(e))
        threading.Thread(target=go, daemon=True).start()


def targets(s):
    return ['switch', 'switch2'] if s['a_target'] == 'both' else [s['a_target']]


class DevkitMissing(RuntimeError):
    """a build for a console whose devkit this PC hasn't: no game of the batch can be built, so the batch stops at the first"""


def require_devkit(s, target):
    """the Switch 2's devkit (ounce-devkit) there before a Switch 2 build, or what to do said once in place of an error a game"""
    if target == 'switch2' and core.ounce_missing(s):
        raise DevkitMissing(_L("le kit Switch 2 (ounce-devkit) n'est pas installé sur ce PC. Clique « Installer le kit Switch 2 » "
                            "(sous « Pour quelle console ? », ou dans Prérequis → ounce-devkit), attends la fin dans la console qui "
                            "s'ouvre, puis recompile"))


# ---- mods: a game's list (settings a_mods: {game: [paths]}), each a file (.zip, .ips, .bps, a texture pack) or a folder (Luma's layout:
# romfs/, code.ips, exheader.bin, textures). What they build in (code, exheader, RomFS) needs the game's dump: a game keeps where its dump
# was (source.json, written when it's extracted here), and a change of mods extracts it again. Texture packs go to the card alone.
def game_mods(s, key):
    return list((s.get('a_mods') or {}).get(key, []))


def set_game_mods(s, key, mods):
    d = dict(s.get('a_mods') or {})
    if mods:
        d[key] = list(mods)
    else:
        d.pop(key, None)
    s['a_mods'] = d
    save(s)


def emulator_mod_folders(title_id):
    """a game's mod in the 3DS emulators' folders, the newest first: what a 3DS homebrew run there wrote for it (a randomizer's seed:
    sdmc/luma/titles/<title id>/, code.ips, exheader.bin, romfs/) or a mod put there for the emulator (load/mods/<title id>/)"""
    home = os.path.expanduser('~')
    base = os.environ.get('APPDATA', '') if os.name == 'nt' else os.path.join(home, '.local', 'share')
    names = ('Azahar', 'Citra', 'Lime3DS') if os.name == 'nt' else ('azahar-emu', 'citra-emu', 'lime3ds-emu')
    tid = title_id.upper()
    found = []
    for n in names:
        for sub in (('sdmc', 'luma', 'titles'), ('load', 'mods')):
            parent = os.path.join(base, n, *sub)
            try:
                hit = next((e.path for e in os.scandir(parent) if e.is_dir() and e.name.upper() == tid), None)
            except OSError:
                continue
            if hit and any(os.scandir(hit)):
                newest = max((os.path.getmtime(os.path.join(r, f)) for r, _d, fs in os.walk(hit) for f in fs), default=0)
                found.append((newest, hit, n))
    return [(p, n, t) for t, p, n in sorted(found, reverse=True)]


def import_emulator_mod(s, key, title_id, log=print):
    """the newest of a game's mods in the emulators' folders (emulator_mod_folders), copied as it is now into the app's mods folder
    and put in the game's mods, in place of one taken from there before (a randomizer's new seed takes the old one's place: a copy,
    so a seed made since doesn't change the game behind the player's back). Returns the copy's path"""
    found = emulator_mod_folders(title_id)
    if not found:
        raise RuntimeError(_L('aucun mod pour {0} dans Azahar, Citra ou Lime3DS (sdmc/luma/titles/{1} ou load/mods/{2})', title_id, title_id, title_id))
    src, emu, when = found[0]
    label = f'{emu} {time.strftime("%Y-%m-%d %Hh%M", time.localtime(when))}'
    dest = os.path.join(core.HOME, 'mods', key, label)
    shutil.rmtree(dest, ignore_errors=True)
    shutil.copytree(src, dest)
    keep = []
    for m in game_mods(s, key):
        if os.path.normcase(os.path.dirname(m)) == os.path.normcase(os.path.join(core.HOME, 'mods', key)):
            shutil.rmtree(m, ignore_errors=True)  # (the one taken from the emulator before)
        else:
            keep.append(m)
    set_game_mods(s, key, keep + [dest])
    log(_L('{0} : mod importé de {1} ({2}) : {3}\n', key, emu, src, label))
    others = []
    for m in keep:
        try:
            if core.mod_summary(m, title_id).get('built'):
                others.append(m)
        except Exception:
            pass
    if others:
        log(_L('⚠ {0} a aussi {1} autre(s) mod(s) qui modifient son code : deux mods de code (un randomizer et un autre) écrivent souvent au même endroit. Retire les autres si le jeu plante\n', key, len(others)))
    return dest


def mod_info(path, title_id):
    """{'name', 'path', 'ok', 'error', 'built': [...], 'card': [...]}"""
    out = {'name': os.path.basename(os.path.normpath(path)), 'path': path, 'ok': False, 'error': '', 'built': [], 'card': []}
    if not title_id:
        out['error'] = _L('le Title ID du jeu est inconnu')
        return out
    try:
        out.update(core.mod_summary(path, title_id))
    except Exception as e:
        out['error'] = str(e)
    return out


def source_of(game_dir):
    """the dump a game folder was extracted from here (and its update, DLC), or {}"""
    try:
        with open(os.path.join(game_dir, 'source.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def remember_dump(game_dir, dump):
    """a dump added again for a game already here (extracted before the app knew where from): its folder learns it, so the next build
    extracts it again with its mods"""
    extras = core.nearby_extras(dump)
    with open(os.path.join(game_dir, 'source.json'), 'w', encoding='utf-8') as f:
        json.dump({'dump': dump, 'update': extras.get('update'), 'dlc': extras.get('dlc')}, f, indent=1)


def build_steps(s, source, key=None, send=None):
    """the steps of a 3DS game's build: source is a dump (extracted first) or a games folder; send: send it once built. With the game's
    mods (game_mods), as tools/switch/gui_material.py plans it: other mods than it was extracted with, extracted again; a game whose dump
    isn't known gets their card part (texture packs) alone."""
    send = s['a_send_after'] if send is None else send
    steps = []
    if os.path.isdir(source):
        game_dir = source
        key = os.path.basename(os.path.normpath(source))
        src = source_of(game_dir)
        dump = src.get('dump') if src.get('dump') and os.path.isfile(src.get('dump')) else None
        update, dlc = src.get('update'), src.get('dlc')
    else:
        info = core.game_info(source, s.get('m_3ds_keys'))
        key = key or info.get('short') or 'game'
        game_dir = os.path.join(s['m_games'], key)
        dump = source
        extras = core.nearby_extras(source)
        update, dlc = extras.get('update'), extras.get('dlc')
    mods = game_mods(s, key)

    def prepare(job):
        have = os.path.isfile(os.path.join(game_dir, 'code.bin'))
        extracted = False
        if dump and (not have or core.mods_marker(game_dir) != mods):
            job.run_argv(core.extract_argv(dump, game_dir, update, dlc, mods, keys=s.get('m_3ds_keys')), 'extract')
            with open(os.path.join(game_dir, 'source.json'), 'w', encoding='utf-8') as f:
                json.dump({'dump': dump, 'update': update, 'dlc': dlc}, f, indent=1)
            extracted = True
        elif not have:
            raise RuntimeError(_L("{0} : ni code.bin ni dump connu pour l'extraire", key))
        elif core.mods_marker(game_dir) != mods and core.mods_marker(game_dir, 'card_mods.txt') != mods:
            job.on_line(_L("{0} : dump d'origine inconnu : seuls les packs de textures des mods sont pris. Pour le reste, ajoute son dump (« Ajouter des dumps… ») : il est retenu pour ce jeu, puis recompile\n", key))
            job.run_argv(core.cardmods_argv(game_dir, mods), 'extract')
        if extracted or not os.path.isfile(os.path.join(game_dir, 'functions.txt')):
            for argv in core.entries_argvs(game_dir):
                job.run_argv(argv, 'entries')
    steps.append(prepare)
    for t in targets(s):
        def build(job, t=t):
            require_devkit(s, t)
            need = archives_needed(game_dir)
            if need and not set(need) <= set(system_files()):
                find_system_files(job.on_line)
            job.run_argv(core.build_argv(game_dir, target=t, work=s['work'], jobs=s.get('m_jobs')), 'gen', core.BuildProgress())
            if not send:
                try:
                    card_extras(s, key, core.ready_folder(s['work'], key, t), job.on_line)
                except Exception as e:
                    job.on_line(_L('{0} : jaquette non ajoutée ({1})\n', key, e))
        steps.append(build)
        if send:
            def send_it(job, t=t):
                send_game_now(s, key, t, job)
            steps.append(send_it)
    return steps


def many_steps(s, items, make):
    """one job for several games: make(item) gives each one's steps; a game that fails is said and the next goes on (Arrêter stops all)"""
    def run(job):
        failed = []
        for n, item in enumerate(items, 1):
            label = item[1] if isinstance(item, tuple) else item
            job.on_line(f'\n=== {n}/{len(items)} : {label}\n')
            job.prefix = f'{n}/{len(items)} {label} · '
            try:
                for step in make(item):
                    step(job)
            except (core.Cancelled, DevkitMissing):
                raise
            except Exception as e:
                failed.append(f'{label} ({e})')
                job.on_line(f'*** {label} : {e}\n')
        job.prefix = ''
        if failed:
            raise RuntimeError(_L('{0}/{1} réussis ; en échec : ', len(items) - len(failed), len(items)) + ', '.join(failed))
    return [run]


# ---------------------------------------------------------------- the 3DS's system files (Mii data, shared font)
def system_files():
    """the system archives imported (core.ARCHIVES: games/system_archives), their title IDs"""
    d = core.ARCHIVES
    return sorted(f[:-6] for f in os.listdir(d) if f.endswith('.romfs')) if os.path.isdir(d) else []


def archives_needed(game_dir):
    """the system archives a game's code names (dumps.archives_named: the Mii data, the bad-word list...)"""
    import dumps
    try:
        with open(os.path.join(game_dir, 'code.bin'), 'rb') as f:
            return dumps.archives_named(f.read())
    except OSError:
        return []


_SKIP = {'windows', 'program files', 'program files (x86)', 'programdata', '$recycle.bin', 'system volume information', 'appdata',
         'node_modules', '.git', 'msys64', 'devkitpro', 'retro-switch-build', 'steamapps'}


def system_file_places():
    """where a 3DS's system files may already be on this PC, the likeliest first: the 3DS emulators' own folders (Azahar's File > Set Up
    System Files leaves them there), then a few levels down in Downloads, the desktop, Documents and the drives' roots, any folder with a
    3DS NAND in it (a portable emulator's, a copy of one) or the system_archives folder of 3Dii U's builder, as the old version found them"""
    import dumps
    home = os.path.expanduser('~')
    base = os.environ.get('APPDATA', '') if os.name == 'nt' else os.path.join(home, '.local', 'share')
    names = ('Azahar', 'Citra', 'Lime3DS') if os.name == 'nt' else ('azahar-emu', 'citra-emu', 'lime3ds-emu')
    found = [p for p in (os.path.join(base, n) for n in names) if dumps.nand_titles(p)]

    def has(folder):
        return dumps.nand_titles(folder) or os.path.isfile(os.path.join(folder, '0004009b00010202.romfs'))
    tops = [(os.path.join(home, d), 3) for d in ('Downloads', 'Desktop', 'Documents', 'OneDrive', _L('Téléchargements'), 'Bureau')]
    if os.name == 'nt':
        tops += [(f'{c}:\\', 4) for c in 'CDEFGH' if os.path.isdir(f'{c}:\\')]
    mine = os.path.normcase(os.path.abspath(core.ARCHIVES))
    seen = set()
    for top, depth in tops:
        level = [top] if os.path.isdir(top) else []
        for _ in range(depth):
            below = []
            for folder in level:
                try:
                    subs = [e.path for e in os.scandir(folder) if e.is_dir(follow_symlinks=False) and e.name.lower() not in _SKIP]
                except OSError:
                    continue
                for sub in subs:
                    key = os.path.normcase(os.path.abspath(sub))
                    if key in seen or key == mine:
                        continue
                    seen.add(key)
                    if has(sub):
                        found.append(sub)
                    else:
                        below.append(sub)
            level = below
    return found


def find_system_files(log=print):
    """the system files from where this PC already has them (system_file_places), when none are imported yet; True once there"""
    import dumps
    if dumps.have_system_archives(core.ARCHIVES):
        return True
    for place in system_file_places():
        try:
            got = dumps.import_system_archives(place, core.ARCHIVES, tempfile.mkdtemp(prefix='retro-switch-sysarc-'))
        except Exception as e:
            log(_L('Fichiers système 3DS : {0} illisible ({1})\n', place, e))
            continue
        if got:
            log(_L('Fichiers système 3DS trouvés dans {0} : {1} importés\n', place, len(got)))
        if dumps.have_system_archives(core.ARCHIVES):
            return True
    return dumps.have_system_archives(core.ARCHIVES)


def system_files_folder(p):
    """what the player pointed at, or the folder in it that has the files (3Dii U's folder: games/system_archives)"""
    import dumps
    for c in (p, os.path.join(p, 'system_archives'), os.path.join(p, 'games', 'system_archives'),
              os.path.join(p, '3dii-u', 'games', 'system_archives')):
        if os.path.isdir(c) and (dumps.nand_titles(c) or any(f.endswith('.romfs') for f in os.listdir(c))):
            return c
    return p


# ---------------------------------------------------------------- the 3DS games' covers (the launcher's cover flow)
GAMETDB = 'https://art.gametdb.com/3ds/coverHQ/{region}/{code}.jpg'
GAMETDB_REGIONS = {'E': ('US', 'EN'), 'P': ('FR', 'EN', 'DE', 'ES', 'IT'), 'F': ('FR', 'EN'), 'J': ('JA',), 'K': ('KO',), 'W': ('ZH',)}
LIBRETRO_3DS = 'https://api.github.com/repos/libretro-thumbnails/Nintendo_-_Nintendo_3DS/git/trees/master?recursive=1'
LIBRETRO_RAW = 'https://raw.githubusercontent.com/libretro-thumbnails/Nintendo_-_Nintendo_3DS/master/'


def covers_dir():
    return os.path.join(core.HOME, 'covers')


def product_of(game_dir):
    """the game's product code (CTR-P-ATAP): product.txt, which the extraction writes, else read from its dump when it's known"""
    try:
        with open(os.path.join(game_dir, 'product.txt'), encoding='ascii') as f:
            return f.read().strip()
    except OSError:
        pass
    dump = source_of(game_dir).get('dump')
    if dump and os.path.isfile(dump):
        try:
            import dumps
            d = dumps.Dump(dump).read_names()
            d.f.close()
            if d.product:
                with open(os.path.join(game_dir, 'product.txt'), 'w', encoding='ascii') as f:
                    f.write(d.product)
                return d.product
        except Exception:
            pass
    return ''


def plain_words(name):
    """a game's name to compare with another's: lower case, no accents, no "the", words of letters and digits"""
    import unicodedata
    n = unicodedata.normalize('NFKD', name).encode('ascii', 'ignore').decode().lower().replace('&', ' and ')
    n = re.sub(r'\([^)]*\)|\[[^]]*\]', ' ', n)
    return ' '.join(w for w in re.findall(r'[a-z0-9]+', n) if w != 'the')


def libretro_index(repo='Nintendo_-_Nintendo_3DS'):
    """libretro's boxes for a console (its thumbnails' repository): {plain name: [file names]}, the list fetched once a month from
    GitHub. Without GitHub: the 3DS's as it was in December 2026 (app/data), for the others an error (their ROMs' own names then)"""
    path = os.path.join(covers_dir(), ('libretro_3ds' if repo == 'Nintendo_-_Nintendo_3DS' else 'libretro_' + repo) + '.json')
    try:
        if time.time() - os.path.getmtime(path) < 30 * 86400:
            with open(path, encoding='utf-8') as f:
                return json.load(f)
    except (OSError, ValueError):
        pass
    try:
        tree = gh.get(f'repos/libretro-thumbnails/{repo}/git/trees/master?recursive=1', ttl=0, timeout=60)
        names = [e.get('path', '')[14:] for e in tree.get('tree', []) if e.get('path', '').startswith('Named_Boxarts/')]
    except (OSError, ValueError, gh.RateLimited):  # (GitHub's API refused, or no connection: the list as it was in December 2026)
        if repo != 'Nintendo_-_Nintendo_3DS':
            raise
        with open(os.path.join(HERE, 'data', 'libretro_3ds_boxarts.txt'), encoding='utf-8') as f:
            names = [l.strip() for l in f]
    index = {}
    for n in names:
        if n.endswith('.png'):
            index.setdefault(plain_words(n[:-4]), []).append(n)
    os.makedirs(covers_dir(), exist_ok=True)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(index, f)
    return index


def region_rank(file):
    """the French box first: France's, then Europe's with French among its languages, Europe's, the world's, the USA's, the others; a
    beta, prototype, demo or hack's last"""
    f = file.lower()

    def region(r):  # (a region in a parenthesis of regions: "(USA, Europe)")
        return re.search(r'\((?:[a-z ]+, )*' + r + r'(?:, [a-z ]+)*\)', f) is not None
    french = re.search(r'\((?:[a-z]{2}(?:-[a-z]+)?,)*fr(?:,[a-z]{2}(?:-[a-z]+)?)*\)', f) is not None
    rank = (0 if region('france') else 1 if region('europe') and french else 2 if region('europe') or french else 3 if region('world')
            else 4 if region('usa') else 5)
    return rank + (10 if re.search(r'\((beta|proto|demo|sample|hack|pirate|unl)[^)]*\)', f) else 0)


def cover_3ds(s, key):
    """a 3DS game's cover, downloaded once into the covers folder: GameTDB's by its product code (as 3Dii U's builder had them), else
    libretro's by its name; '' when neither has it or there's no connection"""
    game_dir = os.path.join(s['m_games'], key)
    for ext in ('.jpg', '.png'):
        own = os.path.join(game_dir, 'cover' + ext)  # (one the player put there)
        if os.path.isfile(own):
            return own
    product = product_of(game_dir)
    code = product.rsplit('-', 1)[-1].upper() if product else ''
    if len(code) == 4 and code.isalnum():
        dest = os.path.join(covers_dir(), code + '.jpg')
        if os.path.isfile(dest):
            return dest
        for region in GAMETDB_REGIONS.get(code[3], ()) + ('EN', 'US', 'JA'):
            try:
                fetch(GAMETDB.format(region=region, code=code), dest, timeout=15)
                with open(dest, 'rb') as f:
                    if f.read(3) == b'\xff\xd8\xff':
                        return dest
                os.remove(dest)
            except urllib.error.HTTPError:
                continue
            except OSError:
                break
    smdh = core.smdh_of_folder(game_dir)
    if not smdh:
        return ''
    with open(smdh, 'rb') as f:
        name = core.smdh_names(f.read())[0]
    words = plain_words(name)
    if not words:
        return ''
    try:
        index = libretro_index()
    except Exception:
        return ''
    files = index.get(words)
    if not files:  # (near enough: most of the words the same)
        want = set(words.split())
        best = max(index, key=lambda k: len(want & set(k.split())) / len(want | set(k.split())), default='')
        if best and len(want & set(best.split())) / len(want | set(best.split())) >= 0.75:
            files = index[best]
    if not files:
        return ''
    file = sorted(files, key=region_rank)[0]
    dest = os.path.join(covers_dir(), 'libretro', file)
    if not os.path.isfile(dest):
        try:
            fetch(LIBRETRO_RAW + 'Named_Boxarts/' + urllib.parse.quote(file), dest, timeout=30)
        except OSError:
            return ''
    return dest


def card_extras(s, key, folder, log=print):
    """what goes on the card with a built game beside its build: the system files it needs (the build lays out those imported when
    it ran; ones imported since go too) and its cover, into the card's folder (folder: core.ready_folder)"""
    gd = os.path.join(folder, 'retro-switch', 'games', key)
    if not os.path.isdir(gd):
        return
    game_dir = os.path.join(s['m_games'], key)
    need = archives_needed(game_dir)
    if need and not set(need) <= set(system_files()):
        find_system_files(log)
    for tid in system_files():
        src, dst = os.path.join(core.ARCHIVES, tid + '.romfs'), os.path.join(gd, 'system_archives', tid + '.romfs')
        if not os.path.isfile(dst) or os.path.getsize(dst) != os.path.getsize(src):
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            shutil.copyfile(src, dst)
    missing = [t for t in need if t not in system_files()]
    if missing:
        what = _L('les données Mii') if '0004009b00010202' in missing else _L('des fichiers système')
        log(_L("⚠ {0} a besoin de {1} de la 3DS ({2}), introuvables sur ce PC : il s'arrêtera au démarrage. Page Prérequis → « Fichiers système 3DS » → « Importer depuis un dossier… » (le dossier d'Azahar ou de Citra, celui de l'ancienne version 3Dii U, ou CTRNAND/title de ta 3DS via GodMode9)\n", key, what, ', '.join(missing)))
    try:
        cover = cover_3ds(s, key)
    except Exception as e:
        cover, _ = '', log(f'{key} : jaquette introuvable ({e})\n')
    if cover:
        ext = os.path.splitext(cover)[1].lower()
        for old in ('cover.png', 'cover.jpg', 'cover.rgba'):
            p = os.path.join(gd, old)
            if os.path.isfile(p) and old != 'cover' + ext:
                os.remove(p)
        dst = os.path.join(gd, 'cover' + ext)
        if not os.path.isfile(dst) or os.path.getsize(dst) != os.path.getsize(cover):
            shutil.copyfile(cover, dst)


def card_folder(s, key):
    """where a built game's files for the card are on this PC (its .nro in switch/retro-switch/), for the first target it's built for"""
    for t in targets(s) + ['switch', 'switch2']:
        if core.built_for(s['work'], key, t):
            return core.ready_folder(s['work'], key, t)
    return ''


def link_kinds(s, tries):
    """the connections a send tries, in turn: the one chosen, then, for USB and Wi-Fi, the other one and back, as many as tries"""
    kind = s['a_link']
    if kind not in ('usb', 'ftp'):
        return [kind] * tries
    other = 'ftp' if kind == 'usb' else 'usb'
    return [kind if n % 2 == 0 else other for n in range(tries)]


def learn_address(s, link, log):
    """the console's Wi-Fi address, from the card (launcher/address.txt, which the menu writes while its FTP server listens), kept in
    the settings: the Wi-Fi a USB send falls back on goes there"""
    try:
        tmp = os.path.join(tempfile.gettempdir(), 'retro-switch-address.txt')
        link.get('/retro-switch/launcher/address.txt', tmp)
        with open(tmp, encoding='utf-8') as f:
            host, _, port = f.read().strip().partition(':')
    except Exception:
        return
    if host and re.fullmatch(r'[0-9.]+', host) and (host, port or '5000') != (s.get('ftp_host'), str(s.get('ftp_port'))):
        s['ftp_host'], s['ftp_port'] = host, port or '5000'
        save(s)
        log(_L('Adresse Wi-Fi de la console : {0}:{1}\n', host, port or 5000))


class NoRoom(RuntimeError):
    """the card hasn't room for what's to send: said before anything goes"""


def to_send(folder, skip=None, sent_log=None):
    """the bytes of a folder not on the card yet (its <folder>.sent.json, or sent_log, says what arrived; skip(rel): left out)"""
    try:
        with open(sent_log or folder.rstrip('/\\') + '.sent.json', encoding='utf-8') as f:
            sent = json.load(f)
    except (OSError, ValueError):
        sent = {}
    need = 0
    for p, rel, size in core.folder_files(folder, skip):
        if not (rel in sent and sent[rel][0] == size):
            need += size
    return need


def room_for(link, folder, skip=None, sent_log=None):
    """NoRoom when the card's free space, if the link tells it, is less than what's left to send"""
    free = getattr(link, 'free', lambda: None)()
    if free is None:
        return
    need = to_send(folder, skip, sent_log)
    if need > free:
        raise NoRoom(_L('pas assez de place sur la carte : il faut {0}, il reste {1}. Retire des jeux de la bibliothèque (ou de la carte), ou envoie-les en plusieurs fois', core.size_text(need), core.size_text(free)))


def send_robust(s, folder, job, remote_root='/', tries=4, what='', skip=None, sent_log=None):
    """a folder onto the card (remote_root), surviving a lost link: USB and Wi-Fi (FTP) take turns, the link closed and opened again
    between (which starts the console's side anew), what arrived already staying (<folder>.sent.json, or sent_log: the same for both).
    Returns (files, bytes, the link's name)"""
    t0 = time.time()
    kinds = link_kinds(s, tries)
    errors = []
    for attempt, kind in enumerate(kinds, 1):
        name = LINK_NAMES.get(kind, kind)
        job.on_progress({'phase': 'send', 'fraction': 0.0, 'label': f"Envoi ({name})"})
        link = None
        try:
            link = core.open_link(kind, s)
            if kind == 'usb':
                learn_address(s, link, job.on_line)
            check_menu(s, link, job.on_line)
            if attempt == 1:
                room_for(link, folder, skip, sent_log)

            def prog(rel, sent, total):
                job.on_progress({'phase': 'send', 'fraction': sent / max(1, total), 'label': f'Envoi ({name}) : {rel}' if rel else f'Envoi ({name})'})
            n, total = core.send_folder(link, folder, prog, lambda: job.stopped, remote_root=remote_root, skip=skip, log_path=sent_log)
            job.on_line(f'{what}{n} fichiers ({core.size_text(total)}) par {name} en {core.clock(time.time() - t0)}\n')
            for rel, why in getattr(link, 'refused', []):
                job.on_line(_L('⚠ La console a refusé {0} ({1}) : le reste est passé. Son nom peut gêner la carte de la console (un caractère spécial) : renomme le jeu sur le PC et renvoie ; launcher/usb-errors.txt sur la carte dit pourquoi\n', rel, why))
            return n, total, name
        except (core.Cancelled, NoRoom):
            raise
        except Exception as e:
            errors.append(f'{name} : {e}')
            if attempt == len(kinds) or job.stopped:
                raise RuntimeError(_L("pas envoyé ({0}). Relance Retro Switch sur la console puis renvoie : ce qui est déjà arrivé n'est pas renvoyé", ' ; '.join(errors))) from e
            nxt = LINK_NAMES.get(kinds[attempt], kinds[attempt])
            job.on_line(_L('{0} a échoué ({1}) : la connexion est réinitialisée, puis la suite par {2} dans 5 s (ce qui est déjà arrivé reste)\n', name, e, nxt))
        finally:
            if link is not None:
                try:
                    link.close()
                except Exception:
                    pass
        for _ in range(50):
            if job.stopped:
                raise core.Cancelled()
            time.sleep(0.1)


def send_game_now(s, key, target, job, tries=4):
    """a built game onto the card (send_robust), with what goes beside it (card_extras)"""
    folder = core.ready_folder(s['work'], key, target)
    if not core.built_for(s['work'], key, target):
        raise RuntimeError(_L("{0} n'est pas encore compilé pour la {1}", key, console_name(target)))
    other = {f'switch/retro-switch/{n}' for t in ('switch', 'switch2') if t != target for n in core.nro_names(key, t)}
    card = card_console(s)
    if card != target and s.get('a_target') == 'both':
        job.on_line(_L('{0} : version {1} gardée sur ce PC (la carte est pour la {2})\n', key, console_name(target), console_name(card)))
        return
    if card != target:
        job.on_line(_L('⚠ {0} : sa version {1} part sur une carte de {2}, qui ne la lancera pas : compile-le pour la {3} (« Pour quelle console ? »)\n', key, console_name(target), console_name(card), console_name(card)))
    try:
        card_extras(s, key, folder, job.on_line)
    except Exception as e:
        job.on_line(_L('{0} : fichiers système et jaquette non ajoutés ({1})\n', key, e))
    try:
        send_robust(s, folder, job, '/', tries, _L('envoyés : '), skip=lambda rel: rel in other)  # (the other console's NRO stays here)
    except RuntimeError as e:
        raise RuntimeError(_L('compilé, mais {0}. Ses fichiers pour la carte sont dans {1}', e, folder)) from e


def missing_steps(s, key):
    """the code the console reported missing, learnt, then the game built again"""
    game_dir = os.path.join(s['m_games'], key)

    def learn(job):
        found, added = core.console_missing(s['a_link'], s, game_dir)
        job.on_line((_L('Aucune adresse manquante sur la console.\n') if not found else _L('{0} adresse(s) nouvelle(s) ajoutée(s) au jeu.\n', added)))
    return [learn] + build_steps(s, game_dir)


def send_steps(s, key):
    def step(job):
        for t in targets(s):
            send_game_now(s, key, t, job)
    return [step]


def game_log(s, key):
    with open(os.path.join(s['m_games'], key, 'info.json'), encoding='utf-8') as f:
        tid = json.load(f)['program_id'].lower().removeprefix('0x').rjust(16, '0')
    link = open_link(s)
    try:
        return '\n'.join(core.read_game_log(link, tid, 400))
    finally:
        link.close()
