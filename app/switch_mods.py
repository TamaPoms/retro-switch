"""Mods for the Switch games NX2 BreRun runs (the library's Switch console: its dumps, .nsp .xci .nsz .nup).

BreRun keeps a game's mods in its folder for the game, <its data folder>/contents/<TitleID>/ (NX2 BreRun SW1's for the Switch 1 games,
/switch/nx2-brerun-sw1/; SW2's for the Switch 2 ones, /switch/nx2-brerun/), as its FAQ says:
  mods/<pack>/romfs/...         a resource pack (textures, models, text, sounds...), turned on in profiles/selection.txt (one name a
                                line, the later winning where two packs have the same file; a first line /slot=N binds a save slot)
  exefs_patches/<pack>/*.ips    code patches (named by the module's Build ID) for its LayeredFS mode
  downloads/ips/<pack>/*.ips    the same for its Direct mode: imported in BreRun (Y > IPS patches > Import from SD card), left off there
The app unpacks a mod (.zip, .7z, .rar or folder) on the PC, finds what of it is for the game (romfs/ in any of the layouts BreRun knows:
romfs/, <TitleID>/romfs/, atmosphere/contents/<TitleID>/romfs/...; .ips, .ips32 and IPSwitch .pchtxt patches), keeps it in
~/.retro-switch/switch-mods/<TitleID>/card/ laid out as on the card, and sends it there: the packs on in BreRun's selection at once,
in the app's order, the player's other packs (another tool's, OOTRR's) kept as they were. A mod taken off in the app is taken off the
card (retro-switch-mods.txt there: the packs the app put). Cheats and replaced executables (exefs/main...) are left out: BreRun doesn't
take them from a pack."""
import json
import os
import re
import shutil
import struct
import subprocess
import tempfile
import zipfile

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
SW1_DATA, SW2_DATA = '/switch/nx2-brerun-sw1', '/switch/nx2-brerun'
TID = re.compile(r'^0[14]0[0-9A-Fa-f]{13}$')
BUILD_ID = re.compile(r'^[0-9A-Fa-f]{16,64}$')
PATCH_EXTS = ('.ips', '.ips32', '.pchtxt')
MARK = 'retro-switch-mods.txt'


class ModError(Exception):
    pass


def home():
    return os.path.join(core.HOME, 'switch-mods')


# ---- the game: its title id (its dump's name, else its NSP's ticket, else the one the player typed) and BreRun's folder for it
def nsp_tid(path):
    """an NSP's (or NSZ's) title id, from its files' names (PFS0): its ticket's name is its rights id, the title id then the key's
    generation. None if it hasn't one"""
    try:
        with open(path, 'rb') as f:
            head = f.read(16)
            if len(head) < 16 or head[:4] != b'PFS0':
                return None
            n, table = struct.unpack_from('<II', head, 4)
            if n > 4096 or table > 1 << 20:
                return None
            f.seek(16 + 24 * n)
            names = f.read(table).split(b'\0')
    except OSError:
        return None
    for nm in names:
        nm = nm.decode('ascii', 'replace')
        if nm.lower().endswith(('.tik', '.cert')) and re.match(r'^[0-9a-fA-F]{32}\.', nm):
            return nm[:16].upper()
    return None


def base_tid(tid):
    """an update's or a DLC's title id → its game's (…800 → …000; a DLC's: the next thousand's, one bit off)"""
    base = tid.upper()[:-3] + '000'
    return base[:-4] + format(int(base[-4], 16) & 0xE, 'X') + base[-3:]


def game_tid(s, file):
    typed = (s.get('a_switch_tids') or {}).get(file)
    if typed:
        return typed
    m = be.TITLE_ID.search(file)
    if m:
        return base_tid(m.group(1))
    path = os.path.join(be.system_dir(s, 'switch'), file)
    if file.lower().endswith(('.nsp', '.nsz')):
        t = nsp_tid(path)
        if t:
            return base_tid(t)
    return None


def set_tid(s, file, tid):
    tid = (tid or '').strip().upper()
    if tid and not TID.match(tid):
        raise ModError(_L("« {0} » n'est pas un title id : 16 chiffres et lettres de A à F, qui commencent par 0100 (Switch 1) ou 0400 (Switch 2), comme BreRun l'affiche (Y sur le jeu)", tid))
    d = dict(s.get('a_switch_tids') or {})
    if tid:
        d[file] = tid
    else:
        d.pop(file, None)
    s['a_switch_tids'] = d
    be.save(s)


def data_root(file, tid):
    """the BreRun that runs the dump: SW2 for a .nup or a Switch 2 title (04…), SW1 for the rest (as the menu's tabs split them)"""
    return SW2_DATA if file.lower().endswith('.nup') or (tid or '').startswith('04') else SW1_DATA


def card_dir(file, tid):
    return f'{data_root(file, tid)}/contents/{tid}'


# ---- what the PC keeps of a game's mods
def store(tid):
    return os.path.join(home(), tid)


def _list_path(tid):
    return os.path.join(store(tid), 'mods.json')


def read_list(tid):
    """[{name, kind: 'romfs' | 'patch', on, source}] in their order (the later wins)"""
    try:
        with open(_list_path(tid), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return []


def write_list(tid, mods):
    os.makedirs(store(tid), exist_ok=True)
    with open(_list_path(tid) + '.part', 'w', encoding='utf-8') as f:
        json.dump(mods, f, ensure_ascii=False, indent=1)
    os.replace(_list_path(tid) + '.part', _list_path(tid))


def pack_dirs(tid, m):
    """a mod's folders under card/ (as on the card)"""
    if m['kind'] == 'romfs':
        return [f"mods/{m['name']}"]
    return [f"exefs_patches/{m['name']}", f"downloads/ips/{m['name']}"]


def _files(folder):
    return [os.path.join(b, f) for b, _d, fs in os.walk(folder) for f in fs]


def game_mods(s, file):
    """the popup's page for a dump: its title id, its BreRun, its mods"""
    tid = game_tid(s, file)
    out = {'file': file, 'tid': tid or '', 'typed': bool((s.get('a_switch_tids') or {}).get(file)), 'mods': []}
    if not tid:
        return out
    out['brerun'] = 'NX2 BreRun SW2' if data_root(file, tid) == SW2_DATA else 'NX2 BreRun SW1'
    out['folder'] = card_dir(file, tid)
    for m in read_list(tid):
        files = [p for d in pack_dirs(tid, m)[:1] for p in _files(os.path.join(store(tid), 'card', d))]
        out['mods'].append(dict(m, files=len(files), size=core.size_text(sum(os.path.getsize(p) for p in files))))
    return out


# ---- a mod read: unpacked, then what of it is for the game
def unpack(src, log=print):
    """src (a folder, .zip, .7z or .rar) as a folder of its own (a temporary copy for an archive: the caller removes it). Returns
    (folder, temporary)"""
    if os.path.isdir(src):
        return src, False
    tmp = tempfile.mkdtemp(prefix='retro-switch-swmod-')
    try:
        if zipfile.is_zipfile(src):
            with zipfile.ZipFile(src) as z:
                for m in z.infolist():
                    out = os.path.realpath(os.path.join(tmp, m.filename))
                    if not out.startswith(os.path.realpath(tmp) + os.sep) and out != os.path.realpath(tmp):
                        raise ModError(_L('chemin refusé dans le .zip ({0})', m.filename))
                    if m.flag_bits & 1:
                        raise ModError(_L('{0} a un mot de passe : décompresse-le toi-même, puis choisis le dossier', os.path.basename(src)))
                z.extractall(tmp)
        elif src.lower().endswith(('.7z', '.rar')):
            try:
                arc = core_mods().archive_tool()
            except Exception:
                raise ModError(_L("lire un {0} demande tar.exe (Windows 10 et après l'ont) : sinon décompresse-le avec 7-Zip et choisis le dossier", os.path.splitext(src)[1]))
            r = subprocess.run([arc, '-tf', src], capture_output=True, text=True, encoding='utf-8', errors='replace')
            if r.returncode:
                raise ModError(f'{os.path.basename(src)} illisible : {(r.stderr or "").strip()[:200]}')
            for n in r.stdout.splitlines():
                out = os.path.realpath(os.path.join(tmp, n.strip()))
                if n.strip() and not (out.startswith(os.path.realpath(tmp) + os.sep) or out == os.path.realpath(tmp)):
                    raise ModError(_L('chemin refusé dans {0} ({1})', os.path.basename(src), n.strip()))
            log(_L('Décompression de {0}…\n', os.path.basename(src)))
            r = subprocess.run([arc, '-xf', src, '-C', tmp], capture_output=True, text=True, errors='replace')
            if r.returncode:
                raise ModError(_L('{0} pas décompressé : {1}', os.path.basename(src), (r.stderr or "").strip()[:200]))
        elif src.lower().endswith(PATCH_EXTS):
            shutil.copy2(src, os.path.join(tmp, os.path.basename(src)))
        else:
            raise ModError(_L("{0} n'est pas un mod : choisis son .zip, .7z, .rar, son dossier, ou un patch .ips / .pchtxt", os.path.basename(src)))
    except Exception:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    return tmp, True


def core_mods():
    import mods
    return mods


def _tids_in(rel):
    return [p.upper() for p in rel.split('/') if TID.match(p)]


def find(folder, tid):
    """what of an unpacked mod is for the game: {'romfs': [(its folder, label)], 'patches': {label: [files]}, 'left': [what's left
    out, in words], 'others': [other games' title ids]}"""
    romfs, patches, left, others = [], {}, set(), set()
    if os.path.basename(folder.rstrip('/\\')).lower() == 'romfs':  # (the romfs/ folder itself chosen)
        return {'romfs': [(folder, '')], 'patches': {}, 'left': [], 'others': []}
    for base, dirs, files in os.walk(folder):
        dirs.sort(key=str.lower)  # (its variants in their names' order)
        rel = os.path.relpath(base, folder).replace('\\', '/')
        rel = '' if rel == '.' else rel
        ids = _tids_in(rel)
        mine = not ids or ids[-1] == tid
        if ids and not mine:
            others.add(ids[-1])
        low = os.path.basename(base).lower()
        if low == 'romfs' and rel:
            if mine:
                romfs.append((base, rel))
            dirs[:] = []  # (what's in a romfs/ is the game's files)
            continue
        if low == 'cheats' and mine:
            left.add(_L('codes de triche (cheats/)'))
            dirs[:] = []
            continue
        if low == 'exefs' and mine and any(f.lower() in ('main', 'main.npdm', 'rtld') or f.lower().startswith('subsdk') for f in files):
            left.add(_L('exécutables remplacés (exefs/)'))
        for f in files:
            if f.lower().endswith(PATCH_EXTS) and mine:
                stem = os.path.splitext(f)[0]
                if f.lower().endswith(('.ips', '.ips32')) and not BUILD_ID.match(stem):
                    left.add(_L("patch {0} (son nom n'est pas un Build ID)", f))
                    continue
                parts = [p for p in rel.split('/') if p and p.lower() not in ('atmosphere', 'exefs_patches', 'exefs', 'contents',
                                                                               'titles', 'ips') and not TID.match(p)]
                patches.setdefault(parts[-1] if parts else '', []).append(os.path.join(base, f))
    # (a folder made of the game's files with no romfs/ above: taken for the mod's romfs/ when its top has no other kind of thing)
    if not romfs and not patches and not others:
        top = [n for n in os.listdir(folder) if not n.startswith('.')]
        if top and all(os.path.isdir(os.path.join(folder, n)) for n in top) and \
                not any(n.lower() in ('atmosphere', 'switch', 'contents', 'exefs', 'cheats') for n in top):
            romfs.append((folder, ''))
            left.add(_L('pas de dossier romfs/ : ses dossiers sont pris pour celui du jeu'))
    return {'romfs': romfs, 'patches': patches, 'left': sorted(left), 'others': sorted(others)}


def clean_name(name):
    name = re.sub(r'[\x00-\x1f/\\:*?"<>|]+', ' ', name)
    name = re.sub(r'\s+', ' ', name).strip(' .')
    return name[:80] or 'Mod'


def unique(name, taken):
    out, n = name, 2
    low = {t.lower() for t in taken}
    while out.lower() in low:
        out, n = f'{name} {n}', n + 1
    return out


def add(s, file, src, log=print):
    """a mod (.zip, .7z, .rar, folder, patch) for the dump: kept on the PC as on the card. Returns the names it made"""
    tid = game_tid(s, file)
    if not tid:
        raise ModError(_L("ce jeu n'a pas encore de title id : son nom n'en a pas ([0100…]) ; mets celui que BreRun affiche (Y sur le jeu)"))
    src = src.rstrip('/\\')
    base = clean_name(re.sub(r'\.(zip|7z|rar|ips32|ips|pchtxt)$', '', os.path.basename(src), flags=re.I))
    folder, temp = unpack(src, log)
    try:
        got = find(folder, tid)
        if not got['romfs'] and not got['patches']:
            if got['others']:
                raise ModError(_L('ce mod est fait pour un autre jeu ({0}) : ce jeu-ci est {1}', ', '.join(got['others']), tid))
            raise ModError(_L("rien pour le jeu dans ce mod : ni dossier romfs/, ni patch .ips / .pchtxt"))
        for m in [m for m in read_list(tid) if m.get('source') == src]:  # (the same mod chosen again: it takes its own place)
            remove(s, file, m['name'])
        mods = read_list(tid)
        taken = [m['name'] for m in mods]
        made = []
        card = os.path.join(store(tid), 'card')
        for path, label in got['romfs']:
            extra = '/'.join(p for p in label.split('/') if p and p.lower() not in ('atmosphere', 'contents', 'titles', 'romfs')
                             and not TID.match(p) and p.lower() != base.lower())
            name = unique(clean_name(f'{base} - {extra.replace("/", " - ")}' if extra and len(got['romfs']) > 1 else base), taken)
            dest = os.path.join(card, 'mods', name)
            shutil.rmtree(dest, ignore_errors=True)
            shutil.copytree(path, os.path.join(dest, 'romfs'))
            up = os.path.dirname(path)  # (its about.txt, BreRun's description of it: beside romfs/, or higher up in the mod)
            while True:
                about = os.path.join(up, 'about.txt')
                if os.path.isfile(about) and os.path.getsize(about) < 16384:
                    shutil.copy2(about, os.path.join(dest, 'about.txt'))
                    break
                if os.path.normpath(up) == os.path.normpath(folder) or len(up) <= len(folder):
                    break
                up = os.path.dirname(up)
            taken.append(name)
            made.append({'name': name, 'kind': 'romfs', 'on': len(got['romfs']) == 1, 'source': src})
        for label, files in sorted(got['patches'].items()):
            name = unique(clean_name(f'{base} - {label}' if label and label.lower() != base.lower() else base), taken)
            for d in (os.path.join(card, 'exefs_patches', name), os.path.join(card, 'downloads', 'ips', name)):
                shutil.rmtree(d, ignore_errors=True)
                os.makedirs(d)
                for p in files:
                    shutil.copy2(p, os.path.join(d, os.path.basename(p)))
            taken.append(name)
            made.append({'name': name, 'kind': 'patch', 'on': True, 'source': src})
        write_list(tid, mods + made)
        n_files = sum(len(_files(os.path.join(card, 'mods', m['name']))) for m in made if m['kind'] == 'romfs')
        log(_L('Mod « {0} » pour {1} : ', base, tid) + ', '.join(
            (f"pack « {m['name']} »" if m['kind'] == 'romfs' else f"patchs « {m['name']} »") for m in made) +
            (f' ({n_files} fichiers)' if n_files else '') + '\n')
        if len(got['romfs']) > 1:
            log(_L("Ce mod a {0} variantes : allume celle que tu veux (une seule, d'habitude)\n", len(got['romfs'])))
        for x in got['left']:
            log(_L('Pas repris : {0}\n', x))
        return [m['name'] for m in made]
    finally:
        if temp:
            shutil.rmtree(folder, ignore_errors=True)


def _forget_sent(tid, prefixes):
    """the send record's lines for these folders taken off (sent again if they come back)"""
    log = os.path.join(store(tid), 'card.sent.json')
    try:
        with open(log, encoding='utf-8') as f:
            sent = json.load(f)
    except (OSError, ValueError):
        return
    keep = {k: v for k, v in sent.items() if not any(k == p or k.startswith(p + '/') for p in prefixes)}
    with open(log, 'w', encoding='utf-8') as f:
        json.dump(keep, f)


def set_on(s, file, name, on):
    tid = game_tid(s, file)
    mods = read_list(tid)
    for m in mods:
        if m['name'] == name:
            m['on'] = bool(on)
    write_list(tid, mods)


def move(s, file, name, delta):
    """a mod earlier (delta -1) or later (+1) in the order: the later wins where two have the same file"""
    tid = game_tid(s, file)
    mods = read_list(tid)
    i = next((k for k, m in enumerate(mods) if m['name'] == name), None)
    if i is None:
        return
    j = max(0, min(len(mods) - 1, i + delta))
    mods.insert(j, mods.pop(i))
    write_list(tid, mods)


def remove(s, file, name):
    """a mod taken off the PC (and off the card at the next send)"""
    tid = game_tid(s, file)
    mods = read_list(tid)
    gone = [m for m in mods if m['name'] == name]
    write_list(tid, [m for m in mods if m['name'] != name])
    for m in gone:
        for d in pack_dirs(tid, m):
            shutil.rmtree(os.path.join(store(tid), 'card', d), ignore_errors=True)
        _forget_sent(tid, pack_dirs(tid, m))


def selection_with(text, ours, on):
    """BreRun's profiles/selection.txt with our packs (ours: all the app's names) as the app has them: those on last, in its order (they
    win over the others), the others the player turned on kept before them as they were, a first /slot=N kept"""
    lines = [x.rstrip('\r') for x in (text or '').split('\n')]
    head = lines[:1] if lines and re.fullmatch(r'/slot=[1-9]', lines[0]) else []
    low = {n.lower() for n in ours}
    others = [x for x in lines[len(head):] if x and x.lower() not in low]
    out = head + others + list(on)
    return '\n'.join(out) + '\n' if out else ''


def send(s, file, job, again=False):
    """the dump's mods onto the card: their files (those already there left), BreRun's selection, the packs taken off in the app gone"""
    import randomizer
    tid = game_tid(s, file)
    if not tid:
        raise ModError(_L("ce jeu n'a pas de title id"))
    remote = card_dir(file, tid)
    mods = read_list(tid)
    card = os.path.join(store(tid), 'card')
    os.makedirs(card, exist_ok=True)
    if again:
        try:
            os.remove(os.path.join(store(tid), 'card.sent.json'))
        except OSError:
            pass
    link = be.open_link(s)
    try:
        before = randomizer._read_card(link, f'{remote}/{MARK}') or ''
        names = {m['name'] for m in mods}
        for old in (x.strip() for x in before.splitlines()):
            if old and old not in names and not old.startswith('#'):
                for d in (f'mods/{old}', f'exefs_patches/{old}', f'downloads/ips/{old}'):
                    link.rmtree(f'{remote}/{d}')
                job.on_line(_L('Mod « {0} » retiré de la console\n', old))
    finally:
        link.close()
    files = 0
    if _files(card):
        files, _total, _name = be.send_robust(s, card, job, remote, what='Mods : ')
    link = be.open_link(s)
    try:
        sel = f'{remote}/profiles/selection.txt'
        now = randomizer._read_card(link, sel)
        on = [m['name'] for m in mods if m['kind'] == 'romfs' and m.get('on')]
        want = selection_with(now, [m['name'] for m in mods if m['kind'] == 'romfs'] + _old_names(before), on)
        if want != (now or '') and (want or now is not None):
            randomizer._write_card(link, sel, want)
        randomizer._write_card(link, f'{remote}/{MARK}', _L('# Retro Switch : les mods que l\'app a mis ici (les autres ne sont pas touchés)\n') +
                               ''.join(m['name'] + '\n' for m in mods))
    finally:
        link.close()
    brerun = 'NX2 BreRun SW2' if data_root(file, tid) == SW2_DATA else 'NX2 BreRun SW1'
    if mods:
        job.on_line(_L('{0} pack(s) allumé(s) dans {1} ({2}) : Y sur le jeu → Mods les montre sur On\n', len(on), brerun, remote))
    if any(m['kind'] == 'patch' for m in mods):
        job.on_line(_L("Patchs de code : pris tels quels en LayeredFS ; en Direct (le mode de base), importe-les une fois dans BreRun : Y sur "
                    "le jeu → IPS patches → Import from SD card → downloads/ips/<le mod>, puis A pour l'allumer\n"))
    return files


def _old_names(mark):
    return [x.strip() for x in (mark or '').splitlines() if x.strip() and not x.startswith('#')]
