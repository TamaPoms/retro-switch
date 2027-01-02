"""The ports (« Portages ») besides Zelda: Twilight Princess (a console of the library, backend.SYSTEMS 'tp'): games remade to run on a
Switch 2 under kaiHEN as programs of their own, each from the player's own copy of the game. Only those switch2homebrew.com lists as a
public build, whose release is a program to copy (no build on the PC), and whose game files go on the card as they are, or after a
step done here (a ROM's byte order, a .zip inside Balatro.exe, an .apk's libraries).

Each one: its latest release from GitHub (an .nro, or a .zip laid out as the card or as its folder), laid out as the card in
~/.retro-switch/ports/<id>/<version>/ and sent; then the player's files, from the file or folder they choose, sent where the program
looks for them (from where they are: a game's folder isn't copied on this PC first). The menu learns of each port from
/retro-switch/launcher/ports.txt, a line each (id|game|program|its .nro|what must be there|what it needs), written here."""
import hashlib
import json
import os
import re
import shutil
import urllib.error
import urllib.request
import zipfile

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
CARD_LIST = '/retro-switch/launcher/ports.txt'


def _ci(folder, name):
    """the entry of a folder named `name`, whatever its case (None if none)"""
    try:
        for n in os.listdir(folder):
            if n.lower() == name.lower():
                return os.path.join(folder, n)
    except OSError:
        pass
    return None


def _need(cond, msg):
    if not cond:
        raise RuntimeError(msg)


# ---------------------------------------------------------------- the player's files, port by port
# Each `plan(src, stage, log)` returns what to send: [(local folder, its place on the card, skip(rel) or None)]. `stage` is a folder
# of this PC for the files made here (renamed, converted, unpacked); the others go from where they are.
def _one(stage, data, remote_dir, name):
    """a file made here, to go as remote_dir/name"""
    d = os.path.join(stage, 'one')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    with open(os.path.join(d, name), 'wb') as f:
        f.write(data)
    return [(d, remote_dir, None)]


def _copy_one(stage, src, remote_dir, name):
    d = os.path.join(stage, 'one')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copyfile(src, os.path.join(d, name))
    return [(d, remote_dir, None)]


def _only(src, remote_dir):
    """a file as it is, from where it is (its own name)"""
    return [(os.path.dirname(src), remote_dir, core.Only({os.path.basename(src)}))]


def n64_z64(data):
    """an N64 ROM in its .z64 order (big endian): a .v64 (bytes swapped in pairs) or .n64 (little endian, by fours) turned round"""
    head = data[:4]
    if head == b'\x80\x37\x12\x40':
        return data
    if head == b'\x37\x80\x40\x12':
        b = bytearray(data)
        b[0::2], b[1::2] = data[1::2], data[0::2]
        return bytes(b)
    if head == b'\x40\x12\x37\x80':
        b = bytearray(len(data))
        for i in range(4):
            b[i::4] = data[3 - i::4]
        return bytes(b)
    raise RuntimeError(_L("ce n'est pas une ROM Nintendo 64 (.z64, .v64 ou .n64)"))


def plan_pd(src, stage, log):
    with open(src, 'rb') as f:
        data = n64_z64(f.read())
    _need(data[0x3B:0x3E] == b'NPD', _L("ce n'est pas Perfect Dark (le code du jeu dans la ROM est {0})", data[0x3B:0x3F].decode('latin-1')))
    _need(data[0x3E:0x3F] == b'E', _L("ce Perfect Dark n'est pas la version américaine (NTSC-U), la seule que ce portage prend"))
    if hashlib.md5(data).hexdigest() != '7f4171b0c8d17815be37913f535e4e93':
        log(_L("ⓘ Ce n'est pas la ROM américaine 1.0 avec laquelle le portage a été testé (une autre révision) : elle peut marcher quand même\n"))
    return _one(stage, data, '/switch/pd/data', 'pd.ntsc-final.z64')


def plan_mzm(src, stage, log):
    with open(src, 'rb') as f:
        data = f.read()
    code = data[0xAC:0xB0]
    _need(code[:3] == b'BMX', _L("ce n'est pas Metroid: Zero Mission (le code du jeu dans la ROM est {0})", code.decode('latin-1')))
    if code != b'BMXE':
        log(_L("ⓘ Ce n'est pas la version américaine, la mieux testée par l'auteur : les versions européenne et japonaise l'ont moins été\n"))
    return _copy_one(stage, src, '/switch/mzm', 'mzm.gba')


def plan_s3air(src, stage, log):
    size = os.path.getsize(src)
    with open(src, 'rb') as f:
        head = f.read(0x200)
    _need(size == 4 << 20 and head[0x100:0x104] == b'SEGA', _L("il faut la ROM Sonic & Knuckles + Sonic 3 (Sonic_Knuckles_wSonic3.bin, 4 Mo, celle de Steam)"))
    return _copy_one(stage, src, '/switch/sonic3air_switch/savedata', 'Sonic_Knuckles_wSonic3.bin')


def plan_soniccd(src, stage, log):
    folder = os.path.dirname(src) if os.path.isfile(src) else src
    data = _ci(folder, 'Data.rsdk')
    _need(data, _L("il faut le dossier de Sonic CD de Steam (avec Data.rsdk)"))
    out = _only(data, '/switch/SonicCD')
    videos = _ci(folder, 'videos')
    if videos and os.path.isdir(videos):
        out.append((videos, '/switch/SonicCD/videos', None))
    return out


def plan_uzdoom(src, stage, log):
    _need(src.lower().endswith('.wad'), _L("il faut un IWAD de Doom (doom.wad, doom2.wad, tnt.wad, plutonia.wad…)"))
    with open(src, 'rb') as f:
        _need(f.read(4) in (b'IWAD', b'PWAD'), _L("{0} n'est pas un fichier WAD de Doom", os.path.basename(src)))
    return _only(src, '/switch/uzdoom-nx2/iwads')


def plan_hl(src, stage, log):
    valve = src if os.path.basename(src).lower() == 'valve' else _ci(src, 'valve')
    _need(valve and _ci(valve, 'liblist.gam') and _ci(valve, 'pak0.pak'),
          _L("il faut le dossier de Half-Life de Steam (celui qui contient valve, avec pak0.pak et liblist.gam)"))
    log(_L("ⓘ Half-Life doit être la version d'avant la mise à jour des 25 ans (Steam : Propriétés → Bêtas → steam_legacy)\n"))
    return [(valve, '/switch/xash3d/valve', None)]


VC_FOLDERS = ['Audio', 'anim', 'data', 'models', 'mp3', 'skins', 'TEXT', 'txd']


def plan_vc(src, stage, log, keep=()):
    found = {n: _ci(src, n) for n in VC_FOLDERS}
    missing = [n for n, p in found.items() if not p]
    _need(not missing, _L("il faut le dossier de GTA Vice City de Steam (il y manque {0})", ', '.join(missing)))
    out = []
    for n, p in found.items():
        mine = {k[len(f'switch/gtavc/{n}/'):].lower() for k in keep if k.lower().startswith(f'switch/gtavc/{n.lower()}/')}
        # (the release's own files in data, models and TEXT replace the game's: theirs stay)
        out.append((p, f'/switch/gtavc/{n}', (lambda rel, m=mine: rel.lower() in m) if mine else None))
    return out


DIABLO = ['diabdat.mpq', 'hellfire.mpq', 'hfmonk.mpq', 'hfmusic.mpq', 'hfvoice.mpq', 'hfbard.mpq', 'hfbarb.mpq']


def plan_diablo(src, stage, log):
    folder = os.path.dirname(src) if os.path.isfile(src) else src
    have = {n: _ci(folder, n) for n in DIABLO}
    _need(have['diabdat.mpq'], _L("il faut diabdat.mpq, de ton Diablo (CD ou GOG)"))
    found = sorted(p for p in have.values() if p)
    log(_L('Fichiers de Diablo trouvés : {0}\n', ', '.join(os.path.basename(p) for p in found)))
    return [(folder, '/switch/devilutionx', core.Only({os.path.basename(p) for p in found}))]


def plan_hp1(src, stage, log):
    system = _ci(src, 'System')
    _need(system and any(n.lower().endswith('.u') for n in os.listdir(system)),
          _L("il faut le dossier de Harry Potter à l'école des sorciers sur PC (celui qui contient System, avec HP.exe et les .u)"))
    return [(src, '/switch/flipendo/games/HP', None)]


def plan_balatro(src, stage, log):
    exe = src if os.path.isfile(src) else _ci(src, 'Balatro.exe')
    _need(exe and zipfile.is_zipfile(exe), _L("il faut Balatro.exe, du dossier du jeu sur Steam (il contient le jeu)"))
    out = os.path.join(stage, 'balatro')
    shutil.rmtree(out, ignore_errors=True)
    with zipfile.ZipFile(exe) as z:
        names = z.namelist()
        _need('main.lua' in names, _L("Balatro.exe ne contient pas le jeu (pas de main.lua)"))
        _safe(names)
        z.extractall(out)
    return [(out, '/switch/balatro/game', None)]


def plan_brotato(src, stage, log):
    pck = src if os.path.isfile(src) else _ci(src, 'Brotato.pck')
    _need(pck and pck.lower().endswith('.pck'), _L("il faut Brotato.pck, du dossier du jeu sur Steam (version 1.2.0.3)"))
    return _copy_one(stage, pck, '/switch/brotato', 'brotato.pck')


def plan_wc3(src, stage, log):
    data, info = _ci(src, 'Data'), _ci(src, '.build.info')
    _need(data and info, _L("il faut le dossier de Warcraft III: Reforged sur PC (avec Data et .build.info)"))
    with open(info, encoding='utf-8', errors='replace') as f:
        text = f.read()
    if '3.0.1.24371' not in text:
        log(_L("ⓘ Ce Warcraft III n'est pas la version 3.0.1.24371 pour laquelle le portage est fait : il peut refuser de démarrer\n"))
    return [(data, '/switch/reforged-nx/Data', None)] + _only(info, '/switch/reforged-nx')


def plan_gdash(src, stage, log):
    _need(zipfile.is_zipfile(src), _L("il faut l'APK Android de Geometry Dash (2.2.14x, arm64)"))
    out = os.path.join(stage, 'gdash')
    shutil.rmtree(out, ignore_errors=True)
    with zipfile.ZipFile(src) as z:
        names = z.namelist()
        _safe(names)
        libs = [n for n in names if n in ('lib/arm64-v8a/libcocos2dcpp.so', 'lib/arm64-v8a/libfmod.so')]
        _need(len(libs) == 2, _L("cet APK n'a pas les bibliothèques arm64 de Geometry Dash (lib/arm64-v8a/libcocos2dcpp.so et libfmod.so)"))
        for n in libs:
            with z.open(n) as i, open(os.path.join(_mk(out), os.path.basename(n)), 'wb') as o:
                shutil.copyfileobj(i, o)
        for n in names:
            if n.startswith('assets/') and not n.endswith('/'):
                dest = os.path.join(out, n.replace('/', os.sep))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(n) as i, open(dest, 'wb') as o:
                    shutil.copyfileobj(i, o)
    return [(out, '/switch/gdash', None)]


def plan_kaikart(src, stage, log):
    gid = be.disc_game_id(src)
    if gid is None and src.lower().endswith('.wbfs'):  # (a .wbfs: the disc's header one sector in)
        with open(src, 'rb') as f:
            head = f.read(0x206)
        gid = head[0x200:0x206].decode('ascii', 'replace') if head[:4] == b'WBFS' else None
    _need(gid == 'RMCP01', _L("il faut ton disque européen de Mario Kart Wii (RMCP01), non modifié ; celui-ci est {0}", gid or '?'))
    return _only(src, '/wiicompiled')


# ---------------------------------------------------------------- FF XIII-2: built on this PC (port/ff13-2-switch2/)
FF132_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'port', 'ff13-2-switch2')


def _tu_package(folder):
    """the title update's package (tu0000000b_..., STFS) in the folder or below it, else None"""
    for base, dirs, files in os.walk(folder):
        if base[len(folder):].count(os.sep) > 4:
            dirs[:] = []
        for f in files:
            if f.lower().startswith('tu0000000b'):
                return os.path.join(base, f)
    return None


def plan_ff132(src, stage, log):
    """the disc's files (default.xex, alba_data/ ...) and Title Update 6 (its package tu0000000b_00000000 in the same folder, or its
    .xexp): checked by game_files.py (Title ID, Media ID, version), the ten files kept for the build (home('ff132')/game), the
    update's files out of its package; all of it to /switch/fnxf_xiii-2/assets/"""
    import subprocess
    import sys
    disc = src if os.path.isdir(src) else os.path.dirname(src)
    isos = _isos(src)
    if isos and not _ci(disc, 'default.xex'):  # (the disc's image: its files taken out first, here on the PC)
        _need(len(isos) == 1, _L("FF XIII-2 : un seul disque, et ce dossier a {0} images .iso : garde celle du jeu", len(isos)))
        tu = _tu_package(disc)
        disc = _discs_from_isos(isos, stage, log, 0x53510806, 'FF XIII-2', 0x02E81F15)[0][1]
        if tu and not _tu_package(disc):
            shutil.copyfile(tu, os.path.join(disc, os.path.basename(tu)))
    _need(_ci(disc, 'default.xex') and _ci(disc, 'alba_data'),
          _L("il faut le dossier des fichiers de ton disque de FF XIII-2 (default.xex, alba_data, z0070.xex…), sorti de l'image"))
    tu = _tu_package(disc) or (disc if _ci(disc, 'default.xexp') else None)
    _need(tu, _L("il manque la mise à jour 6 : mets son fichier tu0000000b_00000000 dans le dossier du jeu (ou ses .xexp)"))
    game = os.path.join(home('ff132'), 'game')
    shutil.rmtree(game, ignore_errors=True)
    r = subprocess.run([sys.executable, '-I', os.path.join(FF132_DIR, 'game_files.py'), game, disc, tu],
                       capture_output=True, text=True, encoding='utf-8', errors='replace')
    for line in (r.stdout + r.stderr).splitlines():
        log(line + '\n')
    _need(r.returncode == 0, _L("FF XIII-2 : ces fichiers ne sont pas ceux que le portage attend (voir le journal)"))
    sends = [(disc, '/switch/fnxf_xiii-2/assets', lambda rel: os.path.basename(rel).lower().startswith('tu0000000b'))]
    update = os.path.join(game, 'update')
    if os.path.isdir(update):  # (the update's files, from its package: over the disc's)
        top = next((d for d, _, fs in os.walk(update) if any(f.lower() == 'default.xexp' for f in fs)), update)
        sends.append((top, '/switch/fnxf_xiii-2/assets', None))
    return sends


def _xex_info(path):
    """(Title ID, Media ID, disc number) from a .xex's header (its execution info), or None"""
    import struct
    try:
        with open(path, 'rb') as f:
            head = f.read(0x10000)
    except OSError:
        return None
    if head[:4] != b'XEX2':
        return None
    for k in range(min(struct.unpack_from('>I', head, 0x14)[0], 64)):
        key, value = struct.unpack_from('>II', head, 0x18 + 8 * k)
        if key == 0x00040006 and value + 24 <= len(head):
            media, _v, _b, title = struct.unpack_from('>IIII', head, value)
            return title, media, head[value + 18]
    return None


def _isos(src):
    """the Xbox 360 disc images chosen: the file itself, or the .iso in the folder (not below)"""
    if os.path.isfile(src):
        return [src] if src.lower().endswith('.iso') else []
    return [os.path.join(src, n) for n in sorted(os.listdir(src)) if n.lower().endswith('.iso') and os.path.isfile(os.path.join(src, n))]


def _discs_from_isos(isos, stage, log, title, name, media1):
    """each image's game said (Title ID, Media ID, disc), refused if not the title; its files taken out into stage/disc<n>
    (what a run that stopped already took out is kept). [(info, folder)], disc 1 first"""
    import xiso
    found = []
    for iso in isos:
        try:
            info = xiso.disc_info(iso)
        except (xiso.NotXbox, OSError) as e:
            raise RuntimeError(_L("{0} : ce n'est pas une image de disque Xbox 360 lisible ({1})", os.path.basename(iso), e))
        log(_L('{0} : {1} : Title ID {2:08X}, Media ID {3:08X}, disque {4} sur {5}\n', name, os.path.basename(iso), info[0], info[1],
               info[2] or 1, info[3] or 1))
        _need(info[0] == title, _L("{0} n'est pas {1} (Title ID {2:08X}, celui du jeu : {3:08X})", os.path.basename(iso), name, info[0], title))
        _need((info[2] or 1) != 1 or info[1] == media1,
              _L("{0} : une autre édition de {1} (Media ID {2:08X}) : le portage attend celle au Media ID {3:08X}",
                 os.path.basename(iso), name, info[1], media1))
        found.append((info, iso))
    found.sort(key=lambda f: f[0][2])
    out = []
    for info, iso in found:
        d = os.path.join(stage, f'disc{info[2] or 1}')
        size = sum(z for _r, _s, z in xiso.files(iso)[0])
        free = shutil.disk_usage(stage).free
        _need(free > size - _tree_size(d) + (256 << 20),
              _L('pas assez de place sur le PC pour sortir les fichiers de {0} : {1:.1f} Go à écrire dans {2}, {3:.1f} Go de libre',
                 os.path.basename(iso), (size - _tree_size(d)) / 1e9, stage, free / 1e9))
        log(_L('{0} : les fichiers de {1} sortis de l\'image ({2:.1f} Go)…\n', name, os.path.basename(iso), size / 1e9))
        step = [0]

        def progress(done, total, step=step, iso=iso):
            if total and done * 10 // total > step[0]:
                step[0] = done * 10 // total
                log(_L('   {0} : {1} %\n', os.path.basename(iso), step[0] * 10))
        xiso.extract(iso, d, progress)
        out.append((info, d))
    return out


def _tree_size(d):
    return sum(os.path.getsize(os.path.join(b, f)) for b, _d, fs in os.walk(d) for f in fs) if os.path.isdir(d) else 0


ZELDA3 = '/switch/zelda3-hd2d'
ZELDA3_USA = '6d4f10a8b10e10dbe624cb23cf03b88bb8252973'  # (the USA ROM without its 512-byte header: SHA-1, as hd2d/prepare.py checks it)


def plan_zelda3(src, stage, log):
    """Zelda 3 HD-2D: the player's ROM made into the game's data here on the PC, by the game's own tools (in its package:
    prepare/hd2d/prepare.py, Pillow and PyYAML): from the USA ROM zelda3_assets.dat (the game), from a ROM in another language
    zelda3_language_<code>.dat (its texts, chosen in the game's settings); either to /switch/zelda3-hd2d/"""
    import subprocess
    import sys
    with open(src, 'rb') as f:
        data = f.read()
    rom = data[0x200:] if len(data) & 0xFFFFF == 0x200 else data
    _need(hashlib.sha1(rom).hexdigest() == ZELDA3_USA or (len(rom) == 1 << 20 and b'ZELDA' in rom[0x7FC0:0x7FD5].upper()),
          _L("ce n'est pas une ROM Super Nintendo de Zelda: A Link to the Past (1 Mo, .sfc ou .smc)"))
    usa = hashlib.sha1(rom).hexdigest() == ZELDA3_USA
    if not usa:
        log(_L("ⓘ Ce n'est pas la ROM américaine (celle dont le jeu est fait) : elle donne les textes de sa langue, à choisir dans "
               "les réglages du jeu. Il faut aussi la ROM américaine une fois\n"))
    r = record('zelda3hd')
    pkg = os.path.join(home('zelda3hd'), 'downloads', os.path.basename(r.get('asset', '')))
    _need(r.get('asset') and os.path.isfile(pkg), _L("installe d'abord Zelda 3 HD-2D : ses outils, qui préparent la ROM, sont dans sa version"))
    # (the tools kept for this release: prepare.py makes itself a .venv beside them the first time, if this Python lacks Pillow)
    tools = os.path.join(home('zelda3hd'), 'tools', re.sub(r'[^\w.-]', '_', r['asset'].split('/')[0]))
    out = os.path.join(stage, 'out')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    for f in ('zelda3_assets.dat',):
        if os.path.isfile(os.path.join(tools, f)):
            os.remove(os.path.join(tools, f))
    with zipfile.ZipFile(pkg) as z:
        inside = next((d for d in ('switch/zelda3-hd2d/prepare/', 'prepare/') if d + 'hd2d/prepare.py' in z.namelist()), 'prepare/')
        names = [n for n in z.namelist() if n.startswith(inside) and not n.endswith('/')]
        _safe([n[len(inside):] for n in names])
        for n in names:
            dest = os.path.join(tools, *n[len(inside):].split('/'))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(n) as i, open(dest, 'wb') as o:
                shutil.copyfileobj(i, o)
    _need(os.path.isfile(os.path.join(tools, 'hd2d', 'prepare.py')), _L("Zelda 3 HD-2D : pas d'outils de préparation dans sa version"))
    log(_L('Zelda 3 HD-2D : préparation de {0} (les graphismes, les cartes et le son, par les outils du jeu)…\n', os.path.basename(src)))
    p = subprocess.Popen([sys.executable, os.path.join(tools, 'hd2d', 'prepare.py'), os.path.abspath(src)], cwd=out, stdout=subprocess.PIPE,
                         stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
                         env=dict(os.environ, PYTHONUTF8='1', PYTHONWARNINGS='ignore'))
    lines = []
    for line in p.stdout:
        lines.append(line)
        if line.strip() and 'Warning' not in line:
            log('   ' + line.rstrip() + '\n')
    _need(p.wait() == 0, _L('Zelda 3 HD-2D : la préparation a échoué. Ses dernières lignes :\n{0}', ''.join(lines[-12:])))
    made = os.path.join(tools, 'zelda3_assets.dat')  # (compile_resources writes ../zelda3_assets.dat from assets/)
    if usa and os.path.isfile(made):
        shutil.move(made, os.path.join(out, 'zelda3_assets.dat'))
    got = sorted(f for f in os.listdir(out) if f.startswith('zelda3_') and f.endswith('.dat'))
    _need(got and (not usa or 'zelda3_assets.dat' in got), _L("Zelda 3 HD-2D : la préparation n'a rien laissé"))
    log(_L('Zelda 3 HD-2D : {0}\n', ', '.join(got)))
    return [(out, ZELDA3, None)]


TRIFORGE = '/switch/Triforge'


def plan_triforge(src, stage, log):
    """Triforge: the player's ROM (French, American or another version Triforge knows) made into zelda3_assets.dat here on
    the PC by the game's own converter (prepare/Triforge.RomData.exe in its package, a Windows program that needs no .NET),
    to /switch/Triforge/ beside the .nro. The saves (sram.dat, sram.bak) and settings there are left as they are"""
    import subprocess
    with open(src, 'rb') as f:
        data = f.read()
    rom = data[0x200:] if len(data) & 0xFFFFF == 0x200 else data
    _need(len(rom) == 1 << 20 and b'ZELDA' in rom[0x7FC0:0x7FD5].upper(),
          _L("ce n'est pas une ROM Super Nintendo de Zelda: A Link to the Past (1 Mo, .sfc ou .smc)"))
    _need(os.name == 'nt', _L("Triforge : son convertisseur de ROM est un programme Windows ; lance l'app sur Windows"))
    r = record('triforge')
    pkg = os.path.join(home('triforge'), 'downloads', os.path.basename(r.get('asset', '')))
    _need(r.get('asset') and os.path.isfile(pkg), _L("installe d'abord Triforge : son convertisseur, qui prépare la ROM, est dans sa version"))
    tools = _mk(os.path.join(home('triforge'), 'tools', re.sub(r'[^\w.-]', '_', r['asset'].split('/')[0])))
    exe = os.path.join(tools, 'Triforge.RomData.exe')
    if not os.path.isfile(exe):
        with zipfile.ZipFile(pkg) as z:
            _need('prepare/Triforge.RomData.exe' in z.namelist(), _L("Triforge : pas de convertisseur dans sa version"))
            with z.open('prepare/Triforge.RomData.exe') as i, open(exe + '.part', 'wb') as o:
                shutil.copyfileobj(i, o)
        os.replace(exe + '.part', exe)
    out = os.path.join(stage, 'out')
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    log(_L('Triforge : préparation de {0} (par le convertisseur du jeu)…\n', os.path.basename(src)))
    p = subprocess.Popen([exe, os.path.abspath(src), out], cwd=tools, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         stdin=subprocess.DEVNULL, text=True, encoding='utf-8', errors='replace',
                         creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    lines = []
    for line in p.stdout:
        lines.append(line)
        if line.strip():
            log('   ' + line.rstrip() + '\n')
    _need(p.wait() == 0, _L('Triforge : la préparation a échoué (ROM refusée ?). Ses dernières lignes :\n{0}', ''.join(lines[-12:])))
    got = sorted(f for f in os.listdir(out) if f.startswith('zelda3_assets'))
    _need('zelda3_assets.dat' in got, _L("Triforge : la préparation n'a rien laissé"))
    for f in os.listdir(out):
        if f not in got:
            os.remove(os.path.join(out, f))
    log(_L('Triforge : {0}\n', ', '.join(got)))
    return [(out, TRIFORGE, None)]


def plan_ff13(src, stage, log):
    """Gungnir (FF XIII): the contents of the player's three discs, disc 1 first (Media ID 602A3E5A), then discs 2 and 3 without
    the files disc 1 (or 2) already has, all to /switch/fnxf_xiii/assets/. The folder chosen: disc 1's, or one holding the three"""
    def disc_of(d):
        x = _ci(d, 'default.xex')
        i = _xex_info(x) if x else None
        return (i, d) if i else None
    isos = _isos(src)
    if isos:  # (the discs' images: their files taken out first, here on the PC)
        found = [((t, m, n), d) for (t, m, n, _c), d in _discs_from_isos(isos, stage, log, 0x535107E4, 'FF XIII', 0x602A3E5A)]
    else:
        found = [disc_of(src)] if _ci(src, 'default.xex') else [disc_of(os.path.join(src, n)) for n in sorted(os.listdir(src))
                                                                   if os.path.isdir(os.path.join(src, n))]
    discs = sorted((f for f in found if f), key=lambda f: f[0][2])
    _need(discs, _L("il faut le dossier des fichiers de tes disques de FF XIII (default.xex, white_data…), ou un dossier avec les trois"))
    for (title, media, n), d in discs:
        log(_L('FF XIII : {0} : Title ID {1:08X}, Media ID {2:08X}, disque {3}\n', os.path.basename(d), title, media, n))
    _need(all(t == 0x535107E4 for (t, _m, _n), _d in discs),
          _L("ce n'est pas Final Fantasy XIII Xbox 360 (Title ID 535107E4)"))
    _need(any(m == 0x602A3E5A for (_t, m, _n), _d in discs),
          _L("il faut le disque 1 de Final Fantasy XIII de l'édition du portage (Media ID 602A3E5A)"))
    if len(discs) < 3:
        log(_L("ⓘ FF XIII : {0} disque(s) sur 3. Pour les autres : le même bouton, avec un dossier qui contient les trois (ce qui est déjà sur la console n'est pas renvoyé)\n", len(discs)))
    sends, seen = [], set()
    for (_t, _m, _n), d in discs:
        names = set()
        for base, _dirs, files in os.walk(d):
            for f in files:
                names.add(os.path.relpath(os.path.join(base, f), d).replace(os.sep, '/').lower())
        skip = (lambda before: (lambda rel: rel.replace(os.sep, '/').lower() in before))(set(seen))
        sends.append((d, '/switch/fnxf_xiii/assets', skip))
        seen |= names
    return sends


def _wsl_path(p):
    m = re.match(r'^([A-Za-z]):[\\/](.*)$', p)
    return f"/mnt/{m.group(1).lower()}/{m.group(2).replace(chr(92), '/')}" if m else p


def build_install(s, p, job):
    """FF XIII-2: built here by port/ff13-2-switch2/build.sh (on Windows in WSL, as root: no password to type), from the files
    « Ajouter ton jeu » kept, then onto the card"""
    import subprocess
    pid = p['id']
    game = os.path.join(home(pid), 'game')
    _need(all(os.path.isfile(os.path.join(game, f'{n}.{e}')) for n in ('default', 'z0070', 'z0130', 'z0160', 'z0161') for e in ('xex', 'xexp')),
          _L("Ajoute d'abord ton jeu (« Ajouter ton jeu (dossier)… ») : le portage se compile à partir de tes fichiers"))
    card = os.path.join(home(pid), 'card')
    q = lambda x: "'" + _wsl_path(x).replace("'", "'\\''") + "'"
    cmd = (f"cd {q(FF132_DIR)} && bash build.sh all GAME={q(game)} && rm -rf {q(card)} && mkdir -p {q(card)} && "
           f"cp -r \"$HOME/ff13-2-switch2/out/sd/.\" {q(card)}/")
    if os.name == 'nt':
        _need(shutil.which('wsl.exe'), _L("WSL n'est pas installé : dans un terminal Windows, « wsl --install -d Ubuntu-24.04 », puis redémarre le PC"))
        listed = subprocess.run(['wsl.exe', '-l', '-q'], capture_output=True).stdout.replace(b'\x00', b'').decode('utf-8', 'replace').split()
        _need(listed, _L("WSL n'a pas encore de Linux : dans un terminal Windows, « wsl --install -d Ubuntu-24.04 »"))
        args = ['wsl.exe', '-u', 'root', '-e', 'bash', '-lc', cmd]
    else:
        args = ['bash', '-lc', cmd]
    job.on_line(_L("FF XIII-2 : compilation sur ce PC (WSL). La première fois : les outils, puis le code du jeu, plusieurs heures ; "
                   "les fois suivantes, ce qui a changé seulement. Le PC peut servir à autre chose pendant ce temps.\n"))
    tail = []
    # (wsl.exe writes its own messages in UTF-16 unless WSL_UTF8 is set: « w », a NUL, « s »… cut the line short in the log)
    proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            env=dict(os.environ, WSL_UTF8='1'))  # (no keyboard: a question ends, never waits)
    for raw in proc.stdout:
        if b'\x00' in raw:
            raw = raw.replace(b'\x00', b'')
        line = re.sub(r'\x1b\[[0-9;]*m', '', raw.decode('utf-8', 'replace')).rstrip('\r\n')
        tail = (tail + [line])[-12:]
        job.on_line(line + '\n')
    _need(proc.wait() == 0, _L('FF XIII-2 : la compilation a échoué ({0}). Ses dernières lignes :\n{1}', proc.returncode, '\n'.join(tail)))
    nro = p['nro']
    _need(os.path.isfile(os.path.join(card, nro.lstrip('/').replace('/', os.sep))), _L('FF XIII-2 : pas de {0} après la compilation', nro))
    be.send_robust(s, card, job, '/', what='FF XIII-2 : ', sent_log=os.path.join(home(pid), 'card.sent.json'))
    import randomizer as rando
    link = be.open_link(s)
    try:
        rando._write_card(link, CARD_LIST, card_list(rando._read_card(link, CARD_LIST), p, nro))
    finally:
        link.close()
    send_image(s, pid, job)
    tag = 'build-' + _sha256(os.path.join(FF132_DIR, 'ff13-2-switch2.patch'))[:8]
    r = record(pid)
    r.update({'tag': tag, 'nro': nro})
    _save_record(pid, r)
    import updates
    updates.installed(pid, nro, tag, os.path.getsize(os.path.join(card, nro.lstrip('/').replace('/', os.sep))))
    job.on_line(_L("FF XIII-2 compilé et sur la console ({0}). Le menu Retro Switch le montre dans l'onglet Portages. "
                   "Son premier démarrage compile les shaders du jeu (plusieurs minutes, une fois)\n", nro))


def _mk(d):
    os.makedirs(d, exist_ok=True)
    return d


def _safe(names):
    for n in names:
        if n.startswith(('/', '\\')) or '..' in n.replace('\\', '/').split('/') or ':' in n:
            raise RuntimeError(_L('chemin refusé dans le .zip ({0})', n))


# ---------------------------------------------------------------- the ports
# game, program, repo, the release's file (patterns, first found wins), its .nro on the card (where the release puts it), what the
# menu checks is there before saying the game's ready, the player's files (pick: a file or a folder; exts for a file), the plan
PORTS = [
    {'id': 'ff132', 'game': 'Final Fantasy XIII-2', 'program': 'fnxf_xiii-2 (Switch 2)', 'repo': 'recomp-nx/fnxf_xiii-2', 'build': True,
     'nro': '/switch/fnxf_xiii-2/fnxf_xiii-2.nro', 'data': '/switch/fnxf_xiii-2/assets/default.xex', 'pick': 'folder', 'plan': plan_ff132,
     'needs': "le dossier de ton disque de FF XIII-2 (Xbox 360, européen) : son image .iso ou ses fichiers, avec le fichier de sa mise à jour 6 (tu0000000b_00000000) dedans",
     'notes': "Le jeu Xbox 360 recompilé (recomp-nx), avec la couche Switch 2 de Gungnir. Il se compile sur ce PC avec WSL, à partir de "
              "tes fichiers : d'abord « Ajouter ton jeu », puis « Compiler et installer ». Expérimental : pas encore essayé sur console."},
    {'id': 'triforge', 'game': 'Zelda: A Link to the Past', 'program': 'Triforge', 'repo': 'TamaPoms/retro-switch',
     'tag_prefix': 'triforge-full-', 'url': 'https://github.com/Lejiww/Triforge', 'assets': [r'triforge-full-switch2\.zip'],
     'nro': '/switch/Triforge/Triforge.nro', 'data': '/switch/Triforge/zelda3_assets.dat', 'pick': 'file', 'exts': ['.sfc', '.smc'],
     'plan': plan_triforge, 'pc_files': ['prepare', 'pc', 'LICENSE-Triforge.txt', 'LICENSE-host-GPL-3.0.txt'],
     'needs': "ta ROM de Zelda: A Link to the Past (Super Nintendo, .sfc ou .smc ; la française convient)",
     'notes': "Le vrai Triforge de Lejiww (1.15.0) : ses menus, ses effets HD (eau, lumières, reflets, météo), ses options, "
              "compilé pour la Switch 2 par Retro Switch (port/triforge) sur MonoGame et .NET 10. Menus en français. Ta ROM "
              "française convient. Réglages et sauvegardes dans /switch/Triforge/Profile. Expérimental : pas encore joué jusqu'au bout sur console."},
    {'id': 'zelda3hd', 'game': 'Zelda: A Link to the Past', 'program': 'Zelda 3 HD-2D', 'repo': 'TamaPoms/retro-switch',
     'tag_prefix': 'zelda3-hd2d-', 'url': 'https://github.com/promptnpray/zelda-a-link-to-the-past-3d-remaster', 'assets': [r'zelda3-hd2d-switch2\.zip'], 'nro': '/switch/zelda3-hd2d/zelda3-hd2d.nro',
     'data': '/switch/zelda3-hd2d/zelda3_assets.dat', 'pick': 'file', 'exts': ['.sfc', '.smc'], 'plan': plan_zelda3,
     'needs': "ta ROM américaine de Zelda: A Link to the Past (Super Nintendo, .sfc ou .smc) ; une ROM française en plus pour les textes en français",
     'notes': "A Link to the Past en vrai 3D avec les personnages en pixel art (promptnpray, sur snesrev/zelda3), compilé pour la "
              "Switch 2 par Retro Switch (port/zelda3-hd2d). Menus en français si la console l'est ; textes du jeu en français avec ta "
              "ROM française. Réglages : clic sur le stick gauche (si ça rame : Résolution 3D à 75 % ou 50 %, Lueur et profondeur sur NON)."},
    {'id': 'ff13', 'game': 'Final Fantasy XIII', 'program': 'Gungnir', 'repo': 'RAM-1EL/gungnir',
     'assets': [r'(?i)gungnir-[\w.-]*\.zip'], 'nro': '/switch/fnxf_xiii/fnxf_xiii.nro', 'data': '/switch/fnxf_xiii/assets/default.xex',
     'pick': 'folder', 'plan': plan_ff13,
     'needs': "tes trois disques de FF XIII (Xbox 360, disque 1 Media ID 602A3E5A) : un dossier avec leurs trois images .iso, ou avec les dossiers de leurs fichiers",
     'notes': "Le portage Switch 2 de fnxf_xiii (recomp-nx) par RAMIEL. 60 i/s en 720p en portable. Son premier démarrage compile "
              "les shaders du jeu (environ 8 minutes, une fois). Environ 17 Go sur la carte."},
    {'id': 'kaikart', 'game': 'Mario Kart Wii', 'program': 'KaiKart', 'repo': '6rimson/KaiKart',
     'assets': [r'(?i)kaikart.*\.zip', r'(?i)kaikart[\w.-]*\.nro'], 'nro': '/switch/KaiKart.nro', 'data': '',
     'pick': 'file', 'exts': ['.iso', '.wbfs'], 'plan': plan_kaikart,
     'needs': "ton disque européen de Mario Kart Wii (RMCP01, .iso ou .wbfs)",
     'notes': "Mario Kart Wii et Retro Rewind, jusqu'à 4 en écran partagé. Son lanceur prépare le jeu sur la console à partir de ton disque."},
    {'id': 'pd', 'game': 'Perfect Dark', 'program': 'perfectdark-switch2', 'repo': 'OverkillLabs3/perfectdark-switch2',
     'assets': [r'(?i)perfectdark.*\.zip'], 'nro': '/switch/perfectdark.nro', 'data': '/switch/pd/data/pd.ntsc-final.z64',
     'pick': 'file', 'exts': ['.z64', '.n64', '.v64'], 'plan': plan_pd,
     'needs': "ta ROM américaine de Perfect Dark (Nintendo 64)",
     'notes': "1080p, 120 Hz en portable. Une ROM .n64 ou .v64 est remise dans l'ordre .z64 ici."},
    {'id': 'mzm', 'game': 'Metroid: Zero Mission', 'program': 'Metroid: Zero Mission NX', 'repo': 'JJTapiaXX/Metroid-Zero-Mission-NX',
     'assets': [r'(?i)metroid-zero-mission-nx-[\d.]+\.zip', r'(?i).*\.zip', r'(?i)mzm[\w.-]*\.nro'], 'nro': '/switch/mzm/mzmnx.nro', 'data': '/switch/mzm/mzm.gba',
     'pick': 'file', 'exts': ['.gba'], 'plan': plan_mzm, 'tested': True,
     'needs': "ta ROM de Metroid: Zero Mission (Game Boy Advance, américaine de préférence)",
     'notes': "Testé sur Switch 2 par l'auteur (version américaine). Écran large, succès RetroAchievements."},
    {'id': 's3air', 'game': 'Sonic 3 & Knuckles', 'program': 'Sonic 3 A.I.R.', 'repo': 'NerdsMcGee/sonic3air-s2',
     'assets': [r'(?i).*\.zip', r'(?i)sonic3air[\w.-]*\.nro'], 'nro': '/switch/sonic3air_switch/sonic3air.nro',
     'data': '/switch/sonic3air_switch/savedata/Sonic_Knuckles_wSonic3.bin', 'pick': 'file', 'exts': ['.bin'], 'plan': plan_s3air,
     'tested': True, 'needs': "ta ROM Sonic_Knuckles_wSonic3.bin (celle de Steam)",
     'notes': "Le remaster fait par les fans. Testé sur Switch 2 : 1080p, jouable."},
    {'id': 'soniccd', 'game': 'Sonic CD', 'program': 'Sonic CD (RSDKv3)', 'repo': 'oracleofseasons/RSDKv3-Decompilation-Switch2',
     'assets': [r'(?i).*\.zip', r'(?i)soniccd[\w.-]*\.nro'], 'nro': '/switch/SonicCD/SonicCD.nro', 'data': '/switch/SonicCD/Data.rsdk',
     'pick': 'folder', 'plan': plan_soniccd, 'tested': True,
     'needs': "le dossier de ton Sonic CD de Steam (Data.rsdk, et videos)",
     'notes': "Testé sur Switch 2 : menus, sauvegarde, vidéo d'intro, jeu."},
    {'id': 'cavestory', 'game': 'Cave Story', 'program': 'NXEngine-evo', 'repo': 'ya-v-ia/ounce-nxengine-evo',
     'assets': [r'(?i)(ounce-)?nxengine[\w.-]*\.nro', r'(?i).*\.zip'], 'nro': '/switch/nxengine-evo/NXEngine-Evo.nro', 'data': '',
     'pick': '', 'plan': None, 'needs': '',
     'notes': "Le jeu (gratuit) est dans le programme : rien d'autre à ajouter."},
    {'id': 'uzdoom', 'game': 'Doom', 'program': 'UZDoom NX2', 'repo': 'DidierSardine/UZDoom-NX2',
     'assets': [r'(?i)uzdoom.*\.zip'], 'nro': '/switch/uzdoom-nx2/uzdoom-nx2.nro', 'data': '',
     'pick': 'file', 'exts': ['.wad'], 'plan': plan_uzdoom, 'needs': '',
     'notes': "Freedoom est fourni : il se joue tout de suite. Tes IWAD (Doom, Doom II…) vont dans iwads/, tes mods dans mods/."},
    {'id': 'smw', 'game': 'Super Mario War', 'program': 'Super Mario War', 'repo': 'HunterMario/supermariowar-oz',
     'assets': [r'(?i).*\.zip', r'(?i).*\.nro'], 'nro': '/switch/supermariowar/smw.nro', 'data': '', 'pick': '', 'plan': None, 'needs': '',
     'notes': "Le jeu de fans, gratuit et complet : rien d'autre à ajouter. Le multijoueur en ligne est expérimental."},
    {'id': 'hl', 'game': 'Half-Life', 'program': 'Half-Life (Xash3D)', 'repo': 'OverkillLabs3/halflife-switch2',
     'assets': [r'(?i)halflife.*\.zip'], 'nro': '/switch/halflife.nro', 'data': '/switch/xash3d/valve/pak0.pak',
     'pick': 'folder', 'plan': plan_hl,
     'needs': "le dossier de ton Half-Life de Steam, version d'avant les 25 ans (steam_legacy)",
     'notes': "1080p, 120 Hz en portable, visée à la souris des Joy-Con 2."},
    {'id': 'vc', 'game': 'GTA Vice City', 'program': 'reVC', 'repo': 'OverkillLabs3/vicecity-switch2',
     'assets': [r'(?i)vicecity.*\.zip'], 'nro': '/switch/vicecity.nro', 'data': '/switch/gtavc/models',
     'pick': 'folder', 'plan': plan_vc, 'keep_release': True,
     'needs': "le dossier de ton GTA Vice City de Steam",
     'notes': "1080p, 120 Hz en portable. Les fichiers du portage dans data, models et TEXT gardent leur place (ils remplacent ceux du jeu)."},
    {'id': 'diablo', 'game': 'Diablo', 'program': 'DevilutionX NX2', 'repo': 'cyberpunkych/DevilutionX-NX2',
     'assets': [r'(?i)devilutionx.*\.nro'], 'nro': '/switch/devilutionx/DevilutionX-Switch2.nro', 'data': '/switch/devilutionx/diabdat.mpq',
     'pick': 'folder', 'plan': plan_diablo,
     'needs': "le dossier de ton Diablo (CD ou GOG), avec diabdat.mpq ; Hellfire en plus s'il y est",
     'notes': "Diablo, et son extension Hellfire si ses fichiers sont là."},
    {'id': 'hp1', 'game': "Harry Potter à l'école des sorciers", 'program': 'Flipendo', 'repo': 'cyberpunkych/hp1-nx2',
     'assets': [r'(?i)flipendo.*\.nro'], 'nro': '/switch/flipendo/Flipendo-Switch2.nro', 'data': '/switch/flipendo/games/HP/System',
     'pick': 'folder', 'plan': plan_hp1,
     'needs': "le dossier de ton Harry Potter à l'école des sorciers sur PC (2001)",
     'notes': "Le jeu PC de 2001, sur le moteur SurrealEngine."},
    {'id': 'balatro', 'game': 'Balatro', 'program': 'Balatro (LÖVE)', 'repo': 'OverkillLabs3/balatro-switch2',
     'assets': [r'(?i)balatro.*\.zip'], 'nro': '/switch/balatro.nro', 'data': '/switch/balatro/game/main.lua',
     'pick': 'file', 'exts': ['.exe'], 'plan': plan_balatro,
     'needs': "Balatro.exe, du dossier de ton Balatro de Steam",
     'notes': "Le jeu est sorti de Balatro.exe ici, sur le PC. Écran tactile et souris des Joy-Con 2."},
    {'id': 'brotato', 'game': 'Brotato', 'program': 'Ouncetato', 'repo': 'asuasu/ouncetato',
     'assets': [r'(?i).*\.zip'], 'nro': '/switch/brotato/brotato.nro', 'data': '/switch/brotato/brotato.pck',
     'pick': 'file', 'exts': ['.pck'], 'plan': plan_brotato,
     'needs': "Brotato.pck, du dossier de ton Brotato de Steam (1.2.0.3)",
     'notes': "Avec tous les DLC. Le coop à deux est testé."},
    {'id': 'wc3', 'game': 'Warcraft III: Reforged', 'program': 'ReforgedNX2', 'repo': 'portyport/ReforgedNX2',
     'assets': [r'(?i)reforged\.nro'], 'nro': '/switch/reforged-nx/reforged.nro', 'data': '/switch/reforged-nx/.build.info',
     'pick': 'folder', 'plan': plan_wc3,
     'needs': "le dossier de ton Warcraft III: Reforged sur PC (version 3.0.1.24371)",
     'notes': "Reign of Chaos et The Frozen Throne. Bêta d'après son auteur : jouable, quelques bugs."},
    {'id': 'gdash', 'game': 'Geometry Dash', 'program': 'gdash_ounce', 'repo': 'bigbigrat18/gdash_ounce',
     'assets': [r'(?i)gdash_ounce\.nro'], 'nro': '/switch/gdash/gdash_ounce.nro', 'data': '/switch/gdash/libcocos2dcpp.so',
     'pick': 'file', 'exts': ['.apk'], 'plan': plan_gdash,
     'needs': "l'APK Android de ton Geometry Dash (2.2.14x, arm64)",
     'notes': "Les bibliothèques et les assets sont sortis de l'APK ici, sur le PC."},
]
PORT = {p['id']: p for p in PORTS}


def home(pid=''):
    return os.path.join(core.HOME, 'ports', pid) if pid else os.path.join(core.HOME, 'ports')


def record(pid):
    try:
        with open(os.path.join(home(pid), 'state.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_record(pid, r):
    os.makedirs(home(pid), exist_ok=True)
    with open(os.path.join(home(pid), 'state.json'), 'w', encoding='utf-8') as f:
        json.dump(r, f, ensure_ascii=False, indent=1)


def view():
    """the ports for the window: what each is, what it needs, what's done"""
    out = []
    for p in PORTS:
        r = record(p['id'])
        out.append({'id': p['id'], 'game': _L(p['game']), 'program': p['program'], 'repo': p['repo'], 'url': p.get('url') or f"https://github.com/{p['repo']}",
                    'needs': _L(p['needs']) if p['needs'] else '', 'notes': _L(p['notes']), 'pick': p['pick'],
                    'exts': p.get('exts', []), 'tested': bool(p.get('tested')), 'installed': r.get('tag', ''), 'build': bool(p.get('build')),
                    'data': r.get('data', ''), 'ready': bool(r.get('tag')) and (not p['data'] or bool(r.get('data'))),
                    'image': image(p['id']) if os.path.isfile(image(p['id'])) else ''})
    return out


# ---------------------------------------------------------------- a port's picture in the menu
CARD_PICTURES = '/retro-switch/launcher/ports'


def image(pid):
    return os.path.join(home(pid), 'image.jpg')


def set_image(s, pid, src, job):
    """the player's picture for the port (« Image… »): made small (a JPEG, be.small_cover), kept here, sent where the menu looks
    for it (/retro-switch/launcher/ports/<id>.jpg)"""
    _need(pid in PORT, pid)
    os.makedirs(home(pid), exist_ok=True)
    be.small_cover(src, image(pid))
    send_image(s, pid, job)


def set_image_url(s, pid, url, job):
    """the picture at a link (downloaded on the PC, as a cover from a link is), as the port's"""
    src = be.picture_from_url(url, job.on_line, _L('Image de {0} : téléchargement de {1}\n', _L(PORT[pid]['game']), url))
    set_image(s, pid, src, job)


def send_image(s, pid, job):
    if not os.path.isfile(image(pid)):
        return
    d = os.path.join(home(pid), 'picture')
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d)
    shutil.copyfile(image(pid), os.path.join(d, pid + '.jpg'))
    be.send_robust(s, d, job, CARD_PICTURES, what=_L('Image de {0} : ', _L(PORT[pid]['game'])))
    shutil.rmtree(d, ignore_errors=True)


# ---------------------------------------------------------------- the release
def latest_release(repo, prefix=None):
    """the repo's newest release (a list: the « latest » one; without it, all of them, newest first). prefix: only the releases whose
    tag starts with it (this repository's own, as zelda3-hd2d-…), newest first"""
    if prefix:
        return [r for r in be.newest_first(be.gh.get(f'repos/{repo}/releases?per_page=100', min(be.gh.TTL, be.gh.FRESH))) if r.get('tag_name', '').startswith(prefix)]
    try:
        return [be.gh.get(f'repos/{repo}/releases/latest')]
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    return be.newest_first(be.gh.get(f'repos/{repo}/releases'))


def pick_asset(p, rels):
    """(the release, its file) of the newest release with a file the port's patterns name (the first pattern first)"""
    for rel in rels:
        for pat in p['assets']:
            # (a release's sources, « …-source.zip », never the program: 1.4 of Metroid: Zero Mission NX lists its first)
            got = [a for a in rel.get('assets', []) if re.fullmatch(pat, a.get('name', '')) and not re.search(r'(?i)[-_.]src\b|source', a.get('name', ''))]
            if got:
                return rel, got[0]
    raise RuntimeError(_L("{0} ({1}) n'a pas de version publiée sur GitHub avec son programme", p['program'], p['repo']))


def lay_out(p, archive, out):
    """the release's file laid out as the card in `out`: an .nro in its place; a .zip with a switch/ folder as it is, else the
    folder that holds its .nro as /switch/<that folder> (at its top: the port's folder). Returns (the .nro on the card, every file
    on the card as 'switch/…')"""
    shutil.rmtree(out, ignore_errors=True)
    os.makedirs(out)
    if archive.lower().endswith('.nro'):
        dest = os.path.join(out, p['nro'].lstrip('/').replace('/', os.sep))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copyfile(archive, dest)
        return p['nro'], [p['nro'].lstrip('/')]
    _need(zipfile.is_zipfile(archive), _L("{0} : la version n'est ni un .nro ni un .zip", p['program']))
    with zipfile.ZipFile(archive) as z:
        names = [n for n in z.namelist() if not n.endswith('/')]
        _safe(names)
        top = sorted({n.split('/')[0] for n in names})
        if len(top) == 1 and '/' in names[0] and top[0].lower() != 'switch' and any(n.split('/')[1].lower() == 'switch' for n in names if n.count('/') > 1):
            strip = top[0] + '/'  # (one folder holding switch/: its inside)
        else:
            strip = ''
        rel = {n: n[len(strip):] for n in names if n.startswith(strip)}
        # (what the release holds for the PC alone, such as a converter that runs here, stays off the card)
        pc = [x.lower() for x in p.get('pc_files', [])]
        rel = {n: r for n, r in rel.items() if r.split('/')[0].lower() not in pc}
        if any(r.split('/')[0].lower() == 'switch' for r in rel.values()):
            place = dict(rel)
        else:
            nros = [r for r in rel.values() if r.lower().endswith('.nro')]
            _need(nros, _L("{0} : pas de .nro dans la version", p['program']))
            nro = next((r for r in nros if os.path.basename(r).lower() == os.path.basename(p['nro']).lower()), nros[0])
            parent = os.path.dirname(nro)
            if parent:
                folder = '/switch/' + os.path.basename(parent)
                place = {n: folder.lstrip('/') + '/' + r[len(parent) + 1:] for n, r in rel.items() if r.startswith(parent + '/')}
            else:
                folder = os.path.dirname(p['nro'])
                place = {n: folder.lstrip('/') + '/' + r for n, r in rel.items()}
        for n, r in place.items():
            dest = os.path.join(out, r.replace('/', os.sep))
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with z.open(n) as i, open(dest, 'wb') as o:
                shutil.copyfileobj(i, o)
    files = sorted(place.values())
    nros = [f for f in files if f.lower().endswith('.nro')]
    _need(nros, _L("{0} : pas de .nro dans la version", p['program']))
    nro = next((f for f in nros if '/' + f == p['nro']), None) or next(
        (f for f in nros if os.path.basename(f).lower() == os.path.basename(p['nro']).lower()), nros[0])
    return '/' + nro, files


def card_list(text, p, nro, lang_title=None):
    """ports.txt with the port's line (in place of an old one)"""
    lines = [x for x in (text or '').splitlines() if x.strip() and not x.startswith(p['id'] + '|')]
    needs = _L(p['needs']) if p['needs'] else ''
    lines.append('|'.join([p['id'], lang_title or _L(p['game']), p['program'], nro, p['data'], needs.replace('|', '/')]))
    return '\n'.join(lines) + '\n'


def install(s, pid, job):
    """the port's latest release onto the card, and its line in the menu's list"""
    import randomizer as rando  # (its small helpers for a text file of the card)
    p = PORT[pid]
    if be.card_console(s) != 'switch2':
        job.on_line(_L("⚠ Ce portage ne tourne que sur une Switch 2 avec kaiHEN, et la carte ne semble pas en être une\n"))
    if p.get('build'):
        return build_install(s, p, job)
    rel, asset = pick_asset(p, latest_release(p['repo'], p['tag_prefix']) if p.get('tag_prefix') else latest_release(p['repo']))
    tag = rel.get('tag_name', 'latest')
    folder = home(pid)
    dl = os.path.join(folder, 'downloads', asset['name'])
    want = str(asset.get('digest') or '').removeprefix('sha256:').lower()
    if not (os.path.isfile(dl) and (not want or _sha256(dl) == want) and record(pid).get('asset') == f"{tag}/{asset['name']}"):
        job.on_line(_L('Téléchargement de {0} ({1} {2}, {3})…\n', p['program'], p['repo'], tag, asset['name']))
        download(asset['browser_download_url'], dl)
        if want and _sha256(dl) != want:
            os.remove(dl)
            raise RuntimeError(_L("{0} {1} : le fichier téléchargé n'a pas la somme SHA-256 de la version (téléchargement abîmé ?)", p['program'], tag))
    card = os.path.join(folder, 'card')
    nro, files = lay_out(p, dl, card)
    be.send_robust(s, card, job, '/', what=f"{p['program']} : ", sent_log=os.path.join(folder, 'card.sent.json'))
    link = be.open_link(s)
    try:
        rando._write_card(link, CARD_LIST, card_list(rando._read_card(link, CARD_LIST), p, nro))
    finally:
        link.close()
    send_image(s, pid, job)
    r = record(pid)
    r.update({'tag': tag, 'asset': f"{tag}/{asset['name']}", 'nro': nro, 'files': files})
    _save_record(pid, r)
    import updates
    updates.installed(pid, nro, tag, os.path.getsize(os.path.join(card, nro.lstrip('/').replace('/', os.sep))),
                      repo=p['repo'] + ('#' + p['tag_prefix'] if p.get('tag_prefix') else ''), rel=rel)
    job.on_line(_L('{0} {1} sur la console ({2}). ', p['program'], tag, nro)
                + (_L("Il te reste à ajouter {0} : « Ajouter ton jeu… »\n", _L(p['needs'])) if p['data'] and not r.get('data') else
                   _L("Le menu Retro Switch le montre dans l'onglet Portages\n")))


def add_game(s, pid, src, job):
    """the player's files for the port, where it looks for them on the card"""
    p = PORT[pid]
    _need(p['plan'], _L("{0} n'a besoin d'aucun fichier", p['program']))
    _need(os.path.exists(src), _L('introuvable : {0}', src))
    stage = os.path.join(home(pid), 'stage')
    os.makedirs(stage, exist_ok=True)
    r = record(pid)
    kw = {'keep': r.get('files', [])} if p.get('keep_release') else {}
    sends = p['plan'](src, stage, job.on_line, **kw)
    for i, (local, remote, skip) in enumerate(sends):
        be.send_robust(s, local, job, remote, what=f"{p['game']} : ", skip=skip, sent_log=os.path.join(home(pid), f'data{i}.sent.json'))
    r['data'] = os.path.basename(src.rstrip('/\\'))
    _save_record(pid, r)
    shutil.rmtree(stage, ignore_errors=True)
    job.on_line(_L('{0} : ton jeu est sur la console. ', p['game']) +
                (_L("Le menu Retro Switch le montre dans l'onglet Portages\n") if r.get('tag') else
                 _L('Il manque encore le programme : « Installer {0} »\n', p['program'])))


def download(url, dest):
    """a file from the web, in pieces (a release of hundreds of MB isn't held whole)"""
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    req = urllib.request.Request(url, headers={'User-Agent': f'retro-switch/{be.VERSION}'})
    with urllib.request.urlopen(req, timeout=60) as r, open(dest + '.part', 'wb') as f:
        shutil.copyfileobj(r, f, 1 << 20)
    os.replace(dest + '.part', dest)


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()
