"""Retro Switch, the PC app's work without its window (retro_switch.py draws it, and tests drive this directly).

- 3DS games: a dump read (tools/switch/gui_core.game_info), extracted into the games folder, its code found and recompiled for the Switch,
  the Switch 2 or both (tools/switch/build_switch.py), then sent to the console's card.
- The older consoles: a library of ROMs on this PC (<library>/<console>/), their covers from libretro's thumbnails, RetroArch's core for
  each console downloaded from libretro's build server, all sent to the card (/retro-switch/roms/<console>/, /retroarch/cores/).
- The console: its card reached by USB (the Retro Switch launcher open, a cable), Wi-Fi (FTP), the card in this PC, or a folder.

Settings live with the build tools' (~/.retro-switch/gui.json); this app's own keys start with a_."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'tools', 'switch'))
sys.path.insert(0, os.path.join(ROOT, 'core'))
import gui_core as core  # noqa: E402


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
    {'id': 'gb', 'name': 'Game Boy', 'exts': ['.gb', '.gbc', '.sgb', '.zip'], 'cores': ['gambatte', 'sameboy', 'gearboy', 'mgba'],
     'thumbs': {'.gbc': 'Nintendo_-_Game_Boy_Color', '': 'Nintendo_-_Game_Boy'}, 'color': '#78A014'},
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
]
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


def roms(s, sid):
    """[{file, title, size, cover}] in the library for a console, cover: the picture's path or ''"""
    d = system_dir(s, sid)
    out = []
    if not os.path.isdir(d):
        return out
    exts = SYSTEM[sid]['exts']
    for n in sorted(os.listdir(d), key=str.lower):
        p = os.path.join(d, n)
        base, ext = os.path.splitext(n)
        if not os.path.isfile(p) or ext.lower() not in exts:
            continue
        cover = next((c for c in (os.path.join(d, 'covers', base + e) for e in ('.png', '.jpg')) if os.path.isfile(c)), '')
        out.append({'file': n, 'title': base.replace('_', ' '), 'size': os.path.getsize(p), 'cover': cover})
    return out


def add_roms(s, sid, paths):
    """copies of the files into the library; returns (added, refused names)"""
    d = system_dir(s, sid)
    os.makedirs(d, exist_ok=True)
    added, refused = 0, []
    for p in paths:
        ext = os.path.splitext(p)[1].lower()
        if not os.path.isfile(p) or ext not in SYSTEM[sid]['exts']:
            refused.append(os.path.basename(p))
            continue
        dst = os.path.join(d, os.path.basename(p))
        if not (os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(p)):
            shutil.copy2(p, dst)
        added += 1
    return added, refused


def remove_rom(s, sid, file):
    d = system_dir(s, sid)
    base = os.path.splitext(file)[0]
    for p in [os.path.join(d, file)] + [os.path.join(d, 'covers', base + e) for e in ('.png', '.jpg')]:
        if os.path.isfile(p):
            os.remove(p)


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


def fetch_covers(s, sid, log=print, stop=lambda: False):
    """the boxes' pictures from libretro's thumbnails for the ROMs without one (by the ROM's name, as No-Intro names them)"""
    got = missing = 0
    for r in roms(s, sid):
        if stop():
            break
        if r['cover']:
            continue
        base, ext = os.path.splitext(r['file'])
        thumbs = SYSTEM[sid]['thumbs']
        repo = thumbs.get(ext.lower(), thumbs[''])
        url = THUMBS_URL.format(repo=repo, name=urllib.parse.quote(thumb_name(base)))
        try:
            fetch(url, os.path.join(system_dir(s, sid), 'covers', base + '.png'))
            got += 1
        except Exception:
            missing += 1
    log(f'Jaquettes : {got} trouvées' + (f', {missing} introuvables (le nom de la ROM doit être celui de No-Intro)' if missing else '') + '\n')
    return got, missing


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
    log(f'Téléchargement de {name} (libretro)…\n')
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


def send_roms(s, sid, progress=None, stop=lambda: False):
    """the console's ROMs and their covers onto the card; returns (files, bytes)"""
    d = system_dir(s, sid)
    if not os.path.isdir(d):
        return 0, 0
    link = open_link(s)
    try:
        import console_link
        files = [(p, r, sz) for p, r, sz in core.folder_files(d)]
        total = sum(sz for _p, _r, sz in files)
        base = [0]

        def each(rel, done, size):
            if stop():
                raise core.Cancelled()
            if progress:
                progress(rel, base[0] + done, total)
        for p, rel, sz in files:
            remote = f'{CARD_ROMS}/{sid}/{rel}'
            if isinstance(link, console_link.CardLink):
                dst = link._p(remote)
                if os.path.exists(dst) and os.path.getsize(dst) == sz:
                    base[0] += sz
                    continue
            link.put(p, remote, lambda done, size, rel=rel: each(rel, done, size))
            base[0] += sz
        return len(files), total
    finally:
        link.close()


def install_core(s, sid, log=print):
    """the console's core onto the card (downloaded first if this PC hasn't it)"""
    local = download_core(sid, log=log)
    link = open_link(s)
    try:
        link.put(local, f'{CARD_CORES}/{os.path.basename(local)}')
    finally:
        link.close()
    log(f'{os.path.basename(local)} installé dans {CARD_CORES}/\n')


def launcher_nro():
    """the launcher's .nro built here (tools/launcher/build_launcher.py), or None"""
    p = os.path.join(ROOT, 'build_launcher', 'sd', 'switch', 'retro-switch.nro')
    return p if os.path.isfile(p) else None


def install_launcher(s, log=print):
    nro = launcher_nro()
    if not nro:
        log('Compilation du menu Retro Switch…\n')
        r = subprocess.run([core.PYTHON, os.path.join(ROOT, 'tools', 'launcher', 'build_launcher.py')], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors='replace', env=core.build_env(s))
        log(r.stdout)
        nro = launcher_nro()
        if not nro:
            raise RuntimeError("le menu n'a pas pu être compilé (devkitPro installé ?)")
    link = open_link(s)
    try:
        link.put(nro, LAUNCHER_NRO)
    finally:
        link.close()
    log(f'Menu Retro Switch installé : {LAUNCHER_NRO}\n')


# ---------------------------------------------------------------- 3DS games
def games(s):
    """[{key, name, publisher, title_id, icon (PNG base64), folder, built: {switch, switch2}}] for the games extracted in the games folder"""
    out = []
    for tid, (name, folder) in core.known_games(s['m_games']).items():
        info = core.game_info(folder)
        key = os.path.basename(folder)
        out.append({'key': key, 'name': info['name'] or name, 'publisher': info['publisher'], 'title_id': tid.upper(), 'icon': info['icon'] or '',
                    'folder': folder, 'source': folder, 'pending': False, 'mods': len(game_mods(s, key)),
                    'built': {t: os.path.isdir(core.ready_folder(s['work'], key, t)) for t in ('switch', 'switch2')}})
    return sorted(out, key=lambda g: g['name'].lower())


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
            raise RuntimeError(f'{os.path.basename(argv[2]) if len(argv) > 2 else argv[0]} a échoué (code {code})')

    def start(self, steps):
        def go():
            try:
                for step in steps:
                    step(self)
                self.on_done(True, 'Terminé')
            except core.Cancelled:
                self.on_done(False, 'Arrêté')
            except Exception as e:
                self.on_done(False, str(e))
        threading.Thread(target=go, daemon=True).start()


def targets(s):
    return ['switch', 'switch2'] if s['a_target'] == 'both' else [s['a_target']]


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


def mod_info(path, title_id):
    """{'name', 'path', 'ok', 'error', 'built': [...], 'card': [...]}"""
    out = {'name': os.path.basename(os.path.normpath(path)), 'path': path, 'ok': False, 'error': '', 'built': [], 'card': []}
    if not title_id:
        out['error'] = 'le Title ID du jeu est inconnu'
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
            raise RuntimeError(f"{key} : ni code.bin ni dump connu pour l'extraire")
        elif core.mods_marker(game_dir) != mods and core.mods_marker(game_dir, 'card_mods.txt') != mods:
            job.on_line(f"{key} : dump d'origine inconnu : seuls les packs de textures des mods sont pris. Pour le reste, ajoute son dump (« Ajouter des dumps… ») : il est retenu pour ce jeu, puis recompile\n")
            job.run_argv(core.cardmods_argv(game_dir, mods), 'extract')
        if extracted or not os.path.isfile(os.path.join(game_dir, 'functions.txt')):
            for argv in core.entries_argvs(game_dir):
                job.run_argv(argv, 'entries')
    steps.append(prepare)
    for t in targets(s):
        def build(job, t=t):
            job.run_argv(core.build_argv(game_dir, target=t, work=s['work'], jobs=s.get('m_jobs')), 'gen', core.BuildProgress())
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
            except core.Cancelled:
                raise
            except Exception as e:
                failed.append(f'{label} ({e})')
                job.on_line(f'*** {label} : {e}\n')
        job.prefix = ''
        if failed:
            raise RuntimeError(f'{len(items) - len(failed)}/{len(items)} réussis ; en échec : ' + ', '.join(failed))
    return [run]


def card_folder(s, key):
    """where a built game's files for the card are on this PC (its .nro in switch/retro-switch/), for the first target it's built for"""
    for t in targets(s) + ['switch', 'switch2']:
        f = core.ready_folder(s['work'], key, t)
        if os.path.isdir(f):
            return f
    return ''


def send_game_now(s, key, target, job, tries=3):
    """a built game onto the card. The link lost on the way (the Switch not answering in time, USB's "délai de temporisation de
    sémaphore"): opened again and the send goes on, what arrived already staying, a few times before giving up"""
    folder = core.ready_folder(s['work'], key, target)
    if not os.path.isdir(folder):
        raise RuntimeError(f"{key} n'est pas encore compilé pour {'la Switch 2' if target == 'switch2' else 'la Switch'}")
    t0 = time.time()
    for attempt in range(1, tries + 1):
        job.on_progress({'phase': 'send', 'fraction': 0.0, 'label': f"Envoi ({LINK_NAMES.get(s['a_link'], s['a_link'])})"})
        link = None
        try:
            link = open_link(s)

            def prog(rel, sent, total):
                job.on_progress({'phase': 'send', 'fraction': sent / max(1, total), 'label': f'Envoi : {rel}' if rel else 'Envoi'})
            n, total = core.send_folder(link, folder, prog, lambda: job.stopped)
            job.on_line(f'{n} fichiers envoyés ({core.size_text(total)}) en {core.clock(time.time() - t0)}\n')
            return
        except core.Cancelled:
            raise
        except Exception as e:
            if attempt == tries or job.stopped:
                raise RuntimeError(f"compilé, mais pas envoyé : {e}. Relance Retro Switch sur la console puis « Envoyer » (ce qui est "
                                   f"déjà arrivé n'est pas renvoyé). Ses fichiers pour la carte sont dans {folder}") from e
            job.on_line(f"La console ne répond plus ({e}) : nouvel essai dans 10 s, ce qui est déjà arrivé reste\n")
        finally:
            if link is not None:
                try:
                    link.close()
                except Exception:
                    pass
        for _ in range(100):
            if job.stopped:
                raise core.Cancelled()
            time.sleep(0.1)


def missing_steps(s, key):
    """the code the console reported missing, learnt, then the game built again"""
    game_dir = os.path.join(s['m_games'], key)

    def learn(job):
        found, added = core.console_missing(s['a_link'], s, game_dir)
        job.on_line(('Aucune adresse manquante sur la console.\n' if not found else f'{added} adresse(s) nouvelle(s) ajoutée(s) au jeu.\n'))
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
