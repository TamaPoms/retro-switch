"""The Ocarina of Time randomizer (the Switch 2 remake, title 0400486024DEC000): OOTRR (github.com/ootrando/ootrr, GPL-3), its
release for this PC downloaded and checked by its SHA256SUMS.txt, driven through `ootrr serve --stdio` (its own HTTP API over a pipe,
no port opened). Every option it has, in French (data/ootrr_fr.json, OOTRR's English kept for a text it gains later).

A seed: generated (its .ootrr file, the solution, the settings string), built into a mod from the user's .nup (OOTRR checks it's the
game's v1.1.1), then put on the card at SD:/switch/nx2-brerun/contents/0400486024DEC000/romfs/: NX2 BreRun lays that folder over the
game at every launch (a .nup always starts with LayeredFS), with nothing to switch on. The card holds one seed: a new one takes the old
one's place there, every one stays on this PC (~/.retro-switch/randomizer/seeds/<date>_<seed>/) to be put back."""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
import urllib.request
import zipfile

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
REPO = 'ootrando/ootrr'
TITLE = '0400486024DEC000'
UPDATE = '0400486024DEC800'  # (an update's title: the game's + 0x800)
MOD_NAME = 'OOTRR'
# NX2 BreRun's folder for the game: the seed goes in as one of its mod packs (mods/OOTRR/romfs/), listed in its Mods screen (Y → Mods)
# and turned on in profiles/selection.txt (the packs on, one name a line, by priority). Retro Switch 0.1 put it in the game's loose
# romfs/ folder, which BreRun applies too but doesn't list: taken off when found beside our mark
CARD_DATA = f'/switch/nx2-brerun/contents/{TITLE}'
CARD_PACK = f'{CARD_DATA}/mods/{MOD_NAME}'
CARD_ROMFS = CARD_PACK + '/romfs'
OLD_ROMFS = CARD_DATA + '/romfs'
CARD_SELECTION = CARD_DATA + '/profiles/selection.txt'
CARD_MARK = CARD_DATA + '/retro-switch-rando.txt'  # (which seed the card holds: a send cut short goes on, a new seed clears first)
# the game's saves under NX2 BreRun's Direct loader: saves/direct/slot-N/ (slot 1, or the one selection.txt's first line /slot=N binds).
# Each seed has its own: they go to this PC with it when it leaves the card (seeds/<seed>/saves/), back when it comes back, and the slot
# is empty for a seed that has none (a new game). The game's own saves, from before any seed, wait in randomizer/saves-jeu/
CARD_SAVES = CARD_DATA + '/saves/direct'
GAME_EXTS = ('.nup', '.nx')
KEEP_BUILT = 5  # (the newest seeds keep their built mod; an older one is built again from its .ootrr when put back)
FR = {}


def home():
    return os.path.join(core.HOME, 'randomizer')


def french():
    if not FR:
        try:
            with open(os.path.join(be.HERE, 'data', 'ootrr_fr.json'), encoding='utf-8') as f:
                FR.update(json.load(f))
        except (OSError, ValueError):
            pass
    return FR


def fr(text):
    return french().get(text, text) if isinstance(text, str) else text


# ---------------------------------------------------------------- OOTRR itself
NIGHTLY = 'nightly-build'  # (OOTRR's nightly release: its tag never changes, its files are remade)


def _version_key(name):
    return [int(x) if x.isdigit() else x for x in re.split(r'[.\-]', name.lstrip('v'))]


def asset_name(tag):
    """OOTRR's release for this PC"""
    v = tag.lstrip('v')
    return f'OOTRR-{v}-windows-x64-portable.zip' if os.name == 'nt' else f'OOTRR-{v}-linux-x86_64.tar.gz'


def _find_exe(folder):
    want = 'ootrr.exe' if os.name == 'nt' else 'ootrr'
    for base, _d, files in os.walk(folder):
        if want in files:
            return os.path.join(base, want)
    return None


def _sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def ootrr_exe(s, log=print):
    """OOTRR's program: the one chosen in the settings (a_ootrr), else its latest release kept in ~/.retro-switch/ootrr/<version>/
    (downloaded the first time, its SHA-256 checked against the release's SHA256SUMS.txt). Without the internet: the newest one here.
    a_ootrr_nightly: its nightly build instead (the release « nightly-build », remade from its nightly branch: what comes next, the
    keyrings for one, less tested), in ~/.retro-switch/ootrr/<its version, 1.0.0-nightly.…>/"""
    mine = (s.get('a_ootrr') or '').strip()
    if mine:
        if not os.path.isfile(mine):
            raise RuntimeError(_L('OOTRR choisi dans les réglages introuvable : {0}', mine))
        return mine
    root = os.path.join(core.HOME, 'ootrr')
    nightly = bool(s.get('a_ootrr_nightly'))
    try:
        req = urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases/' + ('tags/' + NIGHTLY if nightly else 'latest'),
                                     headers={'User-Agent': f'retro-switch/{be.VERSION}', 'Accept': 'application/vnd.github+json'})
        with urllib.request.urlopen(req, timeout=30) as r:
            rel = json.load(r)
    except Exception as e:
        here = sorted((d for d in os.listdir(root) if ('nightly' in d) == nightly and _find_exe(os.path.join(root, d))),
                      key=_version_key, reverse=True) if os.path.isdir(root) else []
        if here:
            log(_L('GitHub injoignable ({0}) : OOTRR {1} déjà sur ce PC\n', e, here[0]))
            return _find_exe(os.path.join(root, here[0]))
        found = shutil.which('ootrr')
        if found:
            return found
        raise RuntimeError(_L("OOTRR n'est pas encore sur ce PC et GitHub ne répond pas ({0}) : il faut Internet sur le PC la première fois", e))
    tag = rel.get('tag_name') or 'latest'
    if nightly:  # (one release, always the same tag: the version in its files' names)
        got = [re.fullmatch(r'OOTRR-(.+)-windows-x64-portable\.zip', a.get('name', '')) for a in rel.get('assets', [])]
        tag = next((m.group(1) for m in got if m), '')
        if not tag:
            raise RuntimeError(_L("OOTRR nightly : pas de version dans la release {0} (github.com/{1}/releases)", NIGHTLY, REPO))
    folder = os.path.join(root, tag)
    exe = _find_exe(folder)
    if exe:
        return exe
    assets = {a['name']: a for a in rel.get('assets', [])}
    name = asset_name(tag)
    if name not in assets:
        raise RuntimeError(_L('OOTRR {0} : pas de {1} dans la version (github.com/{2}/releases)', tag, name, REPO))
    os.makedirs(root, exist_ok=True)
    arch = os.path.join(root, name)
    log(_L("Téléchargement d'OOTRR {0} ({1})…\n", tag, name))
    be.fetch(assets[name]['browser_download_url'], arch, timeout=600)
    wants = {str(assets[name].get('digest') or '').removeprefix('sha256:').lower()} - {''}  # (GitHub's, and the release's list)
    if 'SHA256SUMS.txt' in assets:
        sums = os.path.join(root, f'SHA256SUMS-{tag}.txt')
        be.fetch(assets['SHA256SUMS.txt']['browser_download_url'], sums)
        with open(sums, encoding='utf-8') as f:
            wants |= {p[0].lower() for p in (line.split() for line in f) if len(p) == 2 and p[1].lstrip('*') == name}
    got = _sha256(arch)
    if not wants or wants != {got}:
        os.remove(arch)
        why = _L("la version n'en donne pas") if not wants else _L('téléchargement abîmé ?')
        raise RuntimeError(_L('OOTRR {0} : la somme SHA-256 du fichier téléchargé ne correspond pas à celle de la version ({1})', tag, why))
    log(_L('OOTRR {0} vérifié (SHA-256 {1}…)\n', tag, got[:16]))
    part = folder + '.part'
    shutil.rmtree(part, ignore_errors=True)
    os.makedirs(part)
    if name.endswith('.zip'):
        with zipfile.ZipFile(arch) as z:
            for m in z.namelist():
                dest = os.path.realpath(os.path.join(part, m))
                if not dest.startswith(os.path.realpath(part) + os.sep):
                    raise RuntimeError(_L("OOTRR {0} : chemin refusé dans l'archive ({1})", tag, m))
            z.extractall(part)
    else:
        with tarfile.open(arch) as t:
            try:
                t.extractall(part, filter='data')
            except TypeError:  # (a Python without extraction filters: the names checked here)
                for m in t.getmembers():
                    if m.name.startswith('/') or '..' in m.name.split('/') or m.issym() or m.islnk():
                        raise RuntimeError(_L("OOTRR {0} : chemin refusé dans l'archive ({1})", tag, m.name))
                t.extractall(part)
    os.remove(arch)
    shutil.rmtree(folder, ignore_errors=True)
    os.replace(part, folder)
    exe = _find_exe(folder)
    if not exe:
        raise RuntimeError(_L("OOTRR {0} : pas de programme ootrr dans l'archive", tag))
    if os.name != 'nt':
        os.chmod(exe, 0o755)
    return exe


class OotrrError(RuntimeError):
    pass


class Server:
    """`ootrr serve --stdio`: OOTRR's HTTP API, one request after the other over its stdin and stdout. Its first line says hello with
    the token it wants in every request (the one given in OOTRR_STDIO_TOKEN)"""

    def __init__(self, exe, log=print):
        self.exe = exe
        self.token = secrets.token_hex(16)
        argv = [sys.executable, exe] if exe.endswith('.py') else [exe]  # (a .py: the tests' stand-in)
        env = dict(os.environ, OOTRR_STDIO_TOKEN=self.token)
        self.p = subprocess.Popen(argv + ['serve', '--stdio'], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=env, cwd=os.path.dirname(os.path.abspath(exe)))
        self.lock = threading.Lock()
        self.errors = []
        threading.Thread(target=self._drain, daemon=True).start()
        hello = self.p.stdout.readline().decode('utf-8', 'replace').strip()
        if hello != f'OOTRR stdio {self.token}':
            self.close()
            raise OotrrError(_L('OOTRR ne répond pas comme prévu ({0}{1})', hello or 'rien', ' ; ' + self.errors[-1] if self.errors else ''))

    def _drain(self):
        for line in self.p.stderr:
            self.errors = (self.errors + [line.decode('utf-8', 'replace').rstrip()])[-50:]

    def alive(self):
        return self.p.poll() is None

    def call(self, method, path, body=None, wait=None):
        """the answer's JSON; OotrrError with OOTRR's own message when it refuses. wait: at most so many seconds for a request under
        way (the window's own asks: it mustn't freeze while a seed is made)"""
        data = json.dumps(body).encode('utf-8') if body is not None else b''
        head = f'{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:1\r\nX-OOTRR-Token: {self.token}\r\n'
        if method == 'POST':
            head += f'Origin: http://127.0.0.1:1\r\nContent-Type: application/json\r\nContent-Length: {len(data)}\r\n'
        if not self.lock.acquire(timeout=-1 if wait is None else wait):
            raise OotrrError(_L("OOTRR est occupé (une seed est en cours) : réessaie quand elle est finie"))
        try:
            if not self.alive():
                raise OotrrError(_L('OOTRR s\'est arrêté') + (f" ({self.errors[-1]})" if self.errors else ''))
            self.p.stdin.write(head.encode('ascii') + b'\r\n' + data)
            self.p.stdin.flush()
            status = self.p.stdout.readline().decode('latin-1')
            if not status:
                raise OotrrError(_L('OOTRR s\'est arrêté') + (f" ({self.errors[-1]})" if self.errors else ''))
            length = 0
            while True:
                line = self.p.stdout.readline().decode('latin-1').strip()
                if not line:
                    break
                k, _, v = line.partition(':')
                if k.strip().lower() == 'content-length':
                    length = int(v.strip())
            raw = self.p.stdout.read(length) if length else b''
        finally:
            self.lock.release()
        try:
            code = int(status.split()[1])
        except (IndexError, ValueError):
            raise OotrrError(_L("réponse illisible d'OOTRR : {0}", status.strip()))
        try:
            out = json.loads(raw.decode('utf-8')) if raw else {}
        except ValueError:
            out = {'error': raw.decode('utf-8', 'replace')[:300]}
        if code >= 400:
            raise OotrrError(out.get('error') if isinstance(out, dict) and out.get('error') else f'erreur {code}')
        return out

    def close(self):
        try:
            self.p.stdin.close()
        except OSError:
            pass
        try:
            self.p.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.p.kill()


_server = {}
_server_lock = threading.Lock()


def server(s, log=print):
    """the running OOTRR (started once, again if it stopped)"""
    with _server_lock:
        srv = _server.get('it')
        if srv is None or not srv.alive():
            srv = _server['it'] = Server(ootrr_exe(s, log), log)
        return srv


def stop_server():
    srv = _server.pop('it', None)
    if srv:
        srv.close()


# ---------------------------------------------------------------- its options, in French
def schema(s, log=print, fresh=False):
    """OOTRR's options (GET /api/schema), in French, kept in randomizer/schema.json (asked again when OOTRR is another version).
    Starts OOTRR (downloaded the first time)"""
    srv = server(s, log)
    cache = os.path.join(home(), 'schema.json')
    if not fresh and os.path.isfile(cache):
        try:
            with open(cache, encoding='utf-8') as f:
                sch = json.load(f)
            if sch.get('_exe') == srv.exe and sch.get('_fr') == len(french()):
                return sch
        except (OSError, ValueError):
            pass
    sch = in_french(srv.call('GET', '/api/schema'))
    try:
        sch['color_parts'] = color_parts_fr(srv.call('GET', '/api/info').get('color_parts') or [])
    except OotrrError:
        sch['color_parts'] = []
    sch['_exe'], sch['_fr'] = srv.exe, len(french())
    os.makedirs(home(), exist_ok=True)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump(sch, f, ensure_ascii=False)
    return sch


# Link's colors (OOTRR's Cosmetics page: /api/info's color_parts, the build's colors and color_parts), in French
COLOR_GROUPS = {'Kokiri tunic': 'Tunique Kokiri', 'Goron tunic': 'Tunique Goron', 'Zora tunic': 'Tunique Zora', 'Equipment': 'Équipement',
                'Other': 'Autres'}
COLOR_LABELS = {
    'kokiri': 'Tunique', 'kokiri_cloth': 'Tissage', 'kokiri_ropes': 'Cordons et col', 'kokiri_pants': 'Pantalon (enfant)',
    'kokiri_shirt': 'Maillot de corps', 'kokiri_belt': 'Ceintures (et bottes enfant)', 'feathers': 'Plumes', 'goron': 'Tunique',
    'goron_trim': 'Bordure dorée', 'goron_belt': 'Ceinture', 'goron_beads': 'Perles', 'zora': 'Tunique', 'zora_pattern': 'Motif',
    'zora_ropes': 'Cordons', 'zora_belt': 'Écharpe de ceinture', 'zora_shirt': 'Maillot de corps', 'zora_scales': 'Bordure d\'écailles',
    'zora_feather': 'Plume', 'boots': 'Bottes', 'gloves': 'Gants', 'leather_trim': 'Bordures de cuir rouge', 'kokiri_sword': 'Épée Kokiri',
    'kokiri_hilt': 'Garde de l\'épée Kokiri', 'kokiri_blade': 'Lame de l\'épée Kokiri', 'kokiri_sheath': 'Fourreau de l\'épée Kokiri',
    'master_sword': 'Poignée de l\'Épée de légende', 'master_blade': 'Lame de l\'Épée de légende',
    'master_sheath': 'Fourreau de l\'Épée de légende', 'master_sheath_gold': 'Or du fourreau de l\'Épée de légende',
    'biggoron_sword': 'Poignée de l\'Épée de Biggoron', 'biggoron_gold': 'Or de l\'Épée de Biggoron',
    'biggoron_blade': 'Lame de l\'Épée de Biggoron', 'biggoron_sheath': 'Fourreau de l\'Épée de Biggoron',
    'deku_shield': 'Bouclier Mojo', 'hylian_shield': 'Bouclier hylien', 'hylian_trim': 'Bordure du bouclier hylien',
    'mirror_shield': 'Bouclier miroir', 'mirror_face': 'Miroir du bouclier miroir', 'boomerang': 'Joyau du boomerang',
    'gauntlets': 'Joyaux des gantelets', 'silver_gauntlets': 'Gantelets d\'argent', 'golden_gauntlets': 'Gantelets d\'or',
    'goron_bracelet': 'Bracelet Goron', 'bracelet_gem': 'Joyau du bracelet Goron', 'hair': 'Cheveux', 'eyebrows': 'Sourcils',
    'eyes': 'Yeux', 'navi': 'Navi', 'hearts': 'Cœurs de vie'}
COLOR_MODES = ('off', 'random', 'shared', 'custom')


def color_parts_fr(parts):
    """OOTRR's color parts [{id, label, group, parent?}] in French (its English where the list hasn't the part)"""
    return [dict(p, label=COLOR_LABELS.get(p.get('id'), p.get('label', p.get('id'))), group=COLOR_GROUPS.get(p.get('group'), p.get('group', '')))
            for p in parts if p.get('id')]


def cosmetics_of(st):
    """the look chosen: {colors: off|random|shared|custom, parts: {part: #rrggbb|original|random}, title_logo}"""
    c = dict(st.get('cosmetics') or {})
    c['colors'] = c.get('colors') if c.get('colors') in COLOR_MODES else 'off'
    c['parts'] = {k: v for k, v in (c.get('parts') or {}).items() if isinstance(v, str) and re.fullmatch(r'#[0-9a-fA-F]{6}|original|random', v)}
    c['title_logo'] = c.get('title_logo', True) is not False
    return c


def cosmetics_body(cos, known=None):
    """the build request's part for the look (only the parts this OOTRR knows)"""
    cos = cosmetics_of({'cosmetics': cos})
    out = {'title_logo': cos['title_logo'], 'colors': cos['colors']}
    if cos['colors'] != 'off':
        parts = {k: v for k, v in cos['parts'].items() if known is None or k in known}
        if parts:
            out['color_parts'] = parts
    return out


def cosmetics_text(cos):
    """the look in a few words (the seeds list)"""
    cos = cosmetics_of({'cosmetics': cos})
    mode = {'off': '', 'random': _L('couleurs au hasard'), 'shared': _L('une teinte au hasard'), 'custom': 'couleurs choisies'}[cos['colors']]
    n = len(cos['parts']) if cos['colors'] != 'off' else 0
    return mode + (f" ({n} partie{'s' if n > 1 else ''} choisie{'s' if n > 1 else ''})" if n and cos['colors'] != 'custom' else
                   f" ({n})" if n else '')


def cached_schema():
    """the options as last asked (randomizer/schema.json), None if never"""
    try:
        with open(os.path.join(home(), 'schema.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def in_french(sch):
    """the schema with every label, tip and reason in French (OOTRR's English where the dictionary hasn't it: `english` counts them)"""
    sch = json.loads(json.dumps(sch))
    missing = set()

    def t(o, k):
        v = o.get(k)
        if isinstance(v, str) and v:
            o[k] = fr(v)
            if o[k] == v and re.search(r'[a-z]{3}', v) and v not in french():
                missing.add(v)
    for g in sch.get('groups', []):
        t(g, 'label'), t(g, 'tip')
    for st in sch.get('settings', []):
        for k in ('label', 'tip', 'min_label', 'needs_text'):
            t(st, k)
        for ch in st.get('choices', []):
            t(ch, 'label'), t(ch, 'tip'), t(ch, 'why')
    for p in sch.get('presets', []):
        t(p, 'name'), t(p, 'tip')
    sch['english'] = sorted(missing)
    return sch


def defaults(sch):
    return {st['id']: st.get('default') for st in sch.get('settings', [])}


def preset_values(sch, pid):
    """a preset's values over the defaults (one of OOTRR's, or one of the user's: perso:<name>), without the values this OOTRR
    refuses (refused())"""
    v = defaults(sch)
    for p in sch.get('presets', []) + my_presets():
        if p.get('id') == pid:
            v.update(p.get('settings') or {})
    return cleaned(sch, v)[0]


def cleaned(sch, values):
    """(the values with those this OOTRR refuses put back to their default, the settings so changed)"""
    ref = refused(sch)
    out, changed = dict(values), []
    for st in sch.get('settings', []):
        sid = st['id']
        if sid in ref and not value_ok(ref, sid, out.get(sid), st.get('default')):
            out[sid] = st.get('default')
            changed.append(sid)
    return out, changed


# ---------------------------------------------------------------- what this OOTRR can't do yet
# Its refusals, one a line: "shuffle_scrubs is low, which this build cannot shuffle yet (only off works)", "... (only vanilla, dungeon
# work)", "... cannot apply yet (only the default works)". Read from its presets' "unsupported" lists, and learnt from a seed it refused
REFUSAL = re.compile(r'^\s*([a-z0-9_]+) is (.+?), which this build cannot (?:shuffle|place|apply) yet \(only (.+?) works?\)\s*$')


def refusals(text):
    """[(setting, value, [the values it takes] or None for only its default)]"""
    out = []
    for line in str(text).splitlines():
        m = REFUSAL.match(line)
        if m:
            only = None if m.group(3).strip() == 'the default' else [x.strip() for x in re.split(r',| and ', m.group(3)) if x.strip()]
            out.append((m.group(1), m.group(2).strip(), only))
    return out


def _learnt_path():
    return os.path.join(home(), 'refused.json')


def learnt():
    try:
        with open(_learnt_path(), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def learn(sch, text):
    """a seed OOTRR refused: what it can't do kept, for this OOTRR (refused.json, by its program)"""
    got = refusals(text)
    if not got or sch is None:
        return got
    all_ = learnt()
    mine = all_.setdefault(sch.get('_exe', ''), {})
    for sid, val, only in got:
        e = mine.setdefault(sid, {'bad': [], 'only': None})
        if val not in e['bad']:
            e['bad'].append(val)
        e['only'] = only
    os.makedirs(home(), exist_ok=True)
    with open(_learnt_path(), 'w', encoding='utf-8') as f:
        json.dump(all_, f, ensure_ascii=False, indent=1)
    return got


def refused(sch):
    """{setting: {'bad': [values seen refused], 'only': [values it takes] or None (its default only)}}"""
    out = {}
    for p in sch.get('presets', []):
        for sid, val, only in refusals('\n'.join(p.get('unsupported') or [])):
            e = out.setdefault(sid, {'bad': [], 'only': only})
            e['bad'].append(val)
    for sid, e in learnt().get(sch.get('_exe', ''), {}).items():
        o = out.setdefault(sid, {'bad': [], 'only': e.get('only')})
        o['bad'] += [v for v in e.get('bad', []) if v not in o['bad']]
        o['only'] = e.get('only')
    return out


def value_ok(ref, sid, value, default):
    e = ref.get(sid)
    if not e:
        return True
    if e.get('only') is None:
        return value == default
    return str(value) in e['only'] or str(value).lower() in [x.lower() for x in e['only']]


def refusal_why(sch, sid):
    """why a value can't be picked, in French"""
    e = refused(sch).get(sid) or {}
    st = next((x for x in sch.get('settings', []) if x['id'] == sid), {})
    if e.get('only') is None:
        return _L("Pas encore pris en charge par cette version d'OOTRR : seul le réglage par défaut marche.")
    names = {c['id']: c.get('label', c['id']) for c in st.get('choices', [])}
    return _L("Pas encore pris en charge par cette version d'OOTRR (seulement : ") + ', '.join(f"« {names.get(v, v)} »" for v in e['only']) + ')'


def refusal_text(sch, text):
    """OOTRR's refusal of a seed's settings, in French with the options' names"""
    got = refusals(text)
    if not got:
        return text
    st = {x['id']: x for x in (sch or {}).get('settings', [])}
    lines = []
    for sid, val, only in got:
        s = st.get(sid, {})
        names = {c['id']: c.get('label', c['id']) for c in s.get('choices', [])}
        what = _L('« {0} » sur « {1} »', s.get('label', sid), names.get(val, val))
        lines.append(f"  • {what} : " + (_L('seul le réglage par défaut marche') if only is None else
                                         'seulement ' + ', '.join(f"« {names.get(v, v)} »" for v in only)))
    return _L("Cette version d'OOTRR ne sait pas encore faire :\n") + '\n'.join(lines) + \
        _L("\nCes choix sont maintenant grisés dans la page ; change-les et recommence.")


# ---------------------------------------------------------------- the user's own presets
def _mine_path():
    return os.path.join(home(), 'presets.json')


def my_presets():
    """the user's presets: [{'id': 'perso:<name>', 'name', 'tip', 'settings', 'mine': True}]"""
    try:
        with open(_mine_path(), encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        return []
    return [dict(p, id='perso:' + p['name'], mine=True, tip=p.get('tip') or _L('Ton préréglage, enregistré le {0}', p.get('date', '')))
            for p in got if p.get('name')]


def save_preset(name, values):
    """the options as a preset of the user's (the same name: replaced). Returns its id"""
    name = ' '.join(str(name).split())[:40]
    if not name:
        raise ValueError(_L('donne un nom au préréglage'))
    got = [p for p in my_presets() if p['name'] != name]
    got.append({'name': name, 'date': time.strftime('%Y-%m-%d %H:%M'), 'settings': values})
    os.makedirs(home(), exist_ok=True)
    with open(_mine_path(), 'w', encoding='utf-8') as f:
        json.dump([{k: p[k] for k in ('name', 'date', 'settings') if k in p} for p in got], f, ensure_ascii=False, indent=1)
    return 'perso:' + name


def delete_preset(pid):
    got = [p for p in my_presets() if p['id'] != pid]
    with open(_mine_path(), 'w', encoding='utf-8') as f:
        json.dump([{k: p[k] for k in ('name', 'date', 'settings') if k in p} for p in got], f, ensure_ascii=False, indent=1)


def _holds(dep, values):
    v = values.get(dep.get('on'))
    if 'is' in dep:
        return v == dep['is']
    if 'not' in dep:
        return v != dep['not']
    if 'in' in dep:
        return v in dep['in']
    return True


def applies(st, values):
    """a setting counts (its deps hold): the page shows only those"""
    return all(_holds(d, values) for d in st.get('deps', []))


def choice_ok(ch, values):
    """(free to pick, why not)"""
    needs = ch.get('needs')
    if not needs or any(all(_holds(d, values) for d in alt) for alt in needs):
        return True, ''
    return False, ch.get('why', '')


def view(sch, values, niche=False):
    """the page's groups, each with the settings that apply now: their value, and for a choice which ones can be picked"""
    out = []
    by_group = {}
    ref = refused(sch)
    for st in sch.get('settings', []):
        if st.get('legacy') or st.get('unsupported') or (not niche and st.get('tag') == 'niche'):
            continue
        if not applies(st, values):
            continue
        v = values.get(st['id'], st.get('default'))
        row = {k: st.get(k) for k in ('id', 'label', 'tip', 'kind', 'min', 'max', 'step', 'times', 'min_label', 'max_items')}
        row['value'] = v
        row['step'] = st.get('step') or 1
        row['times'] = st.get('times') or 0
        if st.get('max_by') and isinstance(values.get(st['max_by']), int):
            row['max'] = min(st.get('max', 0), values[st['max_by']])
        if st.get('kind') in ('choice', 'multi'):
            chs = []
            for ch in st.get('choices', []):
                if ch.get('hidden'):
                    continue
                ok, why = choice_ok(ch, values)
                if ok and not value_ok(ref, st['id'], ch['id'], st.get('default')):
                    ok, why = False, refusal_why(sch, st['id'])
                on = (ch['id'] == v) if st['kind'] == 'choice' else (ch['id'] in (v or []))
                chs.append({'id': ch['id'], 'label': ch.get('label', ch['id']), 'tip': ch.get('tip', ''), 'ok': ok, 'why': why, 'on': on})
            row['choices'] = chs
        if st.get('kind') == 'list':
            row['text'] = '\n'.join(v or [])
        row['warn'] = ''
        if st.get('kind') != 'multi' and not value_ok(ref, st['id'], v, st.get('default')):
            row['warn'] = '⚠ ' + refusal_why(sch, st['id']) + _L(' : choisis une autre valeur.')
        elif st['id'] == 'key_rings' and v not in ('off', None) and values.get('shuffle_smallkeys') == 'vanilla':
            row['warn'] = (_L("⚠ Sans effet pour l'instant : les trousseaux ne marchent que si « Petites clés » (plus bas) n'est pas sur "
                           "« Place d'origine »."))
        by_group.setdefault(st.get('group'), []).append(row)
    for g in sch.get('groups', []):
        if by_group.get(g['id']):
            out.append({'id': g['id'], 'label': g.get('label', g['id']), 'tip': g.get('tip', ''), 'settings': by_group.pop(g['id'])})
    for gid, rows in by_group.items():  # (a group the schema didn't name)
        out.append({'id': gid, 'label': fr(str(gid).capitalize()), 'tip': '', 'settings': rows})
    return out


def set_value(sch, values, sid, value):
    """one setting changed, as the page sends it (a number as a float, a list as text), checked against the schema"""
    st = next((x for x in sch.get('settings', []) if x['id'] == sid), None)
    if st is None:
        raise KeyError(sid)
    kind = st.get('kind')
    if kind == 'toggle':
        value = bool(value)
    elif kind == 'number':
        value = int(round(float(value)))
        lo, hi = st.get('min', value), st.get('max', value)
        if st.get('max_by') and isinstance(values.get(st['max_by']), int):
            hi = min(hi, values[st['max_by']])
        value = max(lo, min(hi, value))
    elif kind == 'choice':
        if value not in [c['id'] for c in st.get('choices', [])]:
            raise ValueError(f'{sid} : choix inconnu {value}')
    elif kind == 'multi':
        known = [c['id'] for c in st.get('choices', [])]
        value = [c for c in known if c in set(value or [])]
    elif kind == 'list':
        lines = value.splitlines() if isinstance(value, str) else list(value or [])
        value = [x.strip() for x in lines if x.strip()][:st.get('max_items') or 500]
    values = dict(values, **{sid: value})
    for other in sch.get('settings', []):  # (a number held under another one: the bridge's count under the pieces in the pool)
        if other.get('max_by') == sid and isinstance(values.get(other['id']), int) and isinstance(value, int):
            values[other['id']] = min(values[other['id']], value)
    return values


def toggle_choice(values, sid, cid):
    """a multi setting's box ticked or unticked"""
    have = list(values.get(sid) or [])
    return have + [cid] if cid not in have else [x for x in have if x != cid]


# ---------------------------------------------------------------- what the page remembers
def state_path():
    return os.path.join(home(), 'settings.json')


def load_state(sch=None):
    try:
        with open(state_path(), encoding='utf-8') as f:
            st = json.load(f)
    except (OSError, ValueError):
        st = {}
    st.setdefault('preset', 'default')
    st.setdefault('seed', '')
    st.setdefault('spoiler', True)
    st.setdefault('race', False)
    st.setdefault('niche', False)
    st['cosmetics'] = cosmetics_of(st)
    if sch is not None:
        known = {x['id'] for x in sch.get('settings', [])}
        vals = preset_values(sch, st['preset'])
        vals.update({k: v for k, v in (st.get('values') or {}).items() if k in known})
        st['values'] = vals
    return st


def save_state(st):
    os.makedirs(home(), exist_ok=True)
    with open(state_path(), 'w', encoding='utf-8') as f:
        json.dump(st, f, ensure_ascii=False, indent=1)


def encode(s, values, log=print, wait=5):
    """the settings string (OOTRR's, to share or keep)"""
    return server(s, log).call('POST', '/api/settings/encode', {'settings': values}, wait).get('settings_string', '')


def decode(s, text, log=print, wait=5):
    """the values of a settings string"""
    return server(s, log).call('POST', '/api/settings/decode', {'settings_string': text.strip()}, wait).get('settings', {})


# ---------------------------------------------------------------- the game
def find_game(s):
    """(the game, its separate update or None): the .nup chosen in the settings (a_oot_game), else the one in the Switch library
    whose name has the title id [0400486024dec000]. A dump in 7-Zip parts (.nup.001…) is joined once into randomizer/"""
    lib = be.system_dir(s, 'switch')
    names = sorted(os.listdir(lib)) if os.path.isdir(lib) else []
    update = next((os.path.join(lib, n) for n in names if UPDATE.lower() in n.lower() and n.lower().endswith(GAME_EXTS)), None)
    mine = (s.get('a_oot_game') or '').strip()
    if mine:
        if not os.path.exists(mine):
            raise RuntimeError(_L("le jeu choisi n'existe plus : {0}", mine))
        return mine, update
    for n in names:
        if TITLE.lower() in n.lower() and n.lower().endswith(GAME_EXTS):
            return os.path.join(lib, n), update
    parts = [n for n in names if TITLE.lower() in n.lower() and be.SPLIT.match(n) and n.lower().endswith('.001')
             and be.SPLIT.match(n).group(1).lower().endswith(GAME_EXTS)]
    if parts:
        return joined(lib, parts[0]), update
    other = [n for n in names if TITLE.lower() in n.lower()]
    if other:
        raise RuntimeError(_L('OOTRR lit le jeu en .nup (ou un dossier extrait), pas {0} : ajoute le .nup du jeu à la bibliothèque Switch, ou choisis-le dans le randomizer', other[0]))
    raise RuntimeError(_L("Ocarina of Time (Switch 2, [0400486024dec000]) n'est pas dans la bibliothèque Switch : ajoute son .nup (onglet "
                       "Consoles rétro, Switch / Switch 2) ou choisis-le dans le randomizer"))


def joined(lib, first):
    """a dump's 7-Zip parts as one file, kept in randomizer/ (made again if the parts change)"""
    parts = [os.path.join(lib, n) for n in [first] + be.split_parts(lib, first)]
    whole = os.path.join(home(), be.SPLIT.match(first).group(1))
    size = sum(os.path.getsize(p) for p in parts)
    if os.path.isfile(whole) and os.path.getsize(whole) == size:
        return whole
    os.makedirs(home(), exist_ok=True)
    with open(whole + '.part', 'wb') as out:
        for p in parts:
            with open(p, 'rb') as f:
                shutil.copyfileobj(f, out, 16 << 20)
    os.replace(whole + '.part', whole)
    return whole


# ---------------------------------------------------------------- seeds
def seeds_dir():
    return os.path.join(home(), 'seeds')


def slug(text):
    t = re.sub(r'[^A-Za-z0-9_-]+', '-', text).strip('-')[:32]
    return t or 'seed'


def entry_dir(eid):
    if not re.fullmatch(r'[\w.-]+', eid or ''):
        raise ValueError(eid)
    return os.path.join(seeds_dir(), eid)


def info(eid):
    with open(os.path.join(entry_dir(eid), 'info.json'), encoding='utf-8') as f:
        return json.load(f)


def write_info(eid, i):
    with open(os.path.join(entry_dir(eid), 'info.json'), 'w', encoding='utf-8') as f:
        json.dump(i, f, ensure_ascii=False, indent=1)


def card_folder(eid):
    """the seed's mod laid out as the card: switch/nx2-brerun/contents/<title>/romfs/"""
    return os.path.join(entry_dir(eid), 'card')


def built(eid):
    adopt(eid)
    return os.path.isdir(os.path.join(card_folder(eid) + CARD_ROMFS.replace('/', os.sep)))


def found_romfs(work):
    """the mod's romfs OOTRR wrote under work: <name>/romfs, or (OOTRR 0.9.1: it adds the title id) <title id>/<name>/romfs, or any
    <name>/romfs deeper; None if there's none"""
    for p in (os.path.join(work, MOD_NAME, 'romfs'), os.path.join(work, TITLE, MOD_NAME, 'romfs')):
        if os.path.isdir(p):
            return p
    for base, dirs, _files in os.walk(work):
        if 'romfs' in dirs and os.path.basename(base) == MOD_NAME:
            return os.path.join(base, 'romfs')
    return None


def _romfs_from_zip(work):
    """the romfs taken out of the .zip OOTRR also makes (when it made only that), under work/_zip; None if there's none"""
    zips = [os.path.join(b, f) for b, _d, fs in os.walk(work) for f in fs if f.lower().endswith('.zip')]
    for z in zips:
        out = os.path.join(work, '_zip')
        shutil.rmtree(out, ignore_errors=True)
        with zipfile.ZipFile(z) as zf:
            names = [n for n in zf.namelist() if '/romfs/' in '/' + n.replace('\\', '/')]
            if not names:
                continue
            for n in names:
                rel = n.replace('\\', '/')
                rel = rel[rel.index('romfs/') if rel.startswith('romfs/') else rel.index('/romfs/') + 1:]
                dest = os.path.join(out, *rel.split('/'))
                if '..' in rel.split('/'):
                    continue
                if n.endswith('/'):
                    os.makedirs(dest, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(n) as src, open(dest, 'wb') as f:
                    shutil.copyfileobj(src, f)
        if os.path.isdir(os.path.join(out, 'romfs')):
            return os.path.join(out, 'romfs')
    return None


def adopt(eid):
    """a mod OOTRR finished, still in the seed's build folder (laid out where an older Retro Switch didn't look): moved into its card
    folder. True when it did"""
    card = card_folder(eid)
    dest = card + CARD_ROMFS.replace('/', os.sep)
    old = card + OLD_ROMFS.replace('/', os.sep)
    if not os.path.isdir(dest) and os.path.isdir(old):  # (laid out by Retro Switch 0.1: the game's loose romfs/)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        os.replace(old, dest)
        if os.path.exists(card + '.sent.json'):
            os.remove(card + '.sent.json')
        return True
    work = os.path.join(entry_dir(eid), 'build')
    if os.path.isdir(dest) or not os.path.isdir(work):
        return False
    romfs = found_romfs(work) or _romfs_from_zip(work)
    if not romfs:
        return False
    shutil.rmtree(card, ignore_errors=True)
    os.makedirs(os.path.dirname(dest))
    os.replace(romfs, dest)
    shutil.rmtree(work, ignore_errors=True)  # (the .zip OOTRR makes as well: 130 Mo not needed)
    if os.path.exists(card + '.sent.json'):
        os.remove(card + '.sent.json')
    try:
        i = info(eid)
        i['size'] = sum(os.path.getsize(os.path.join(b, f)) for b, _d, fs in os.walk(card) for f in fs)
        write_info(eid, i)
    except (OSError, ValueError, KeyError):
        pass
    return True


def current():
    try:
        with open(os.path.join(home(), 'current.json'), encoding='utf-8') as f:
            return json.load(f).get('id')
    except (OSError, ValueError):
        return None


def set_current(eid):
    os.makedirs(home(), exist_ok=True)
    with open(os.path.join(home(), 'current.json'), 'w', encoding='utf-8') as f:
        json.dump({'id': eid, 'date': time.strftime('%Y-%m-%d %H:%M')}, f)


def history():
    """every seed made, the newest first"""
    out = []
    d = seeds_dir()
    on = current()
    for n in sorted(os.listdir(d), reverse=True) if os.path.isdir(d) else []:
        try:
            i = info(n)
        except (OSError, ValueError):
            continue
        i['id'] = n
        i['built'] = built(n)
        i['current'] = n == on
        i['look'] = cosmetics_text(i.get('cosmetics'))
        i['saves'] = len(_local_files(saves_home(n)))
        i['spoiler_file'] = os.path.join(entry_dir(n), 'solution.txt') if os.path.isfile(os.path.join(entry_dir(n), 'solution.txt')) else ''
        out.append(i)
    return out


def spoiler_text(sp, i):
    """the solution in French words: where each item is, then the order to find what's needed (OOTRR's names of places and items)"""
    lines = [f"Ocarina of Time Randomizer (OOTRR) — seed « {i.get('seed', '')} »", _L('Créée le {0}', i.get('date', '')),
             _L('Réglages : {0}', i.get('settings_string', '')), '']
    if not sp or not sp.get('available'):
        lines.append(_L('Pas de solution pour cette seed (seed de course, ou solution non demandée).'))
        return '\n'.join(lines) + '\n'

    def row(r):
        loc, item = r[0], r[1]
        label = r[2] if len(r) > 2 and r[2] else loc
        return f'  {label} : {item}'
    steps = sp.get('playthrough') or []
    if steps:
        lines.append(_L('== Parcours (ce qu\'il faut trouver, dans l\'ordre)'))
        for n, step in enumerate(steps, 1):
            lines.append(_L('Étape {0}', n))
            lines += [row(r) for r in step]
        lines.append('')
    lines.append(_L('== Tous les emplacements'))
    lines += [row(r) for r in sorted(sp.get('locations') or [], key=lambda r: (r[2] if len(r) > 2 and r[2] else r[0]))]
    if sp.get('loot_pool'):
        lines += ['', _L('== Réserve d\'objets'), sp['loot_pool']]
    return '\n'.join(lines) + '\n'


def generate(s, values, seed='', spoiler=True, race=False, preset='', log=print, job=None):
    """a new seed (POST /api/generate): its folder in seeds/, the .ootrr file OOTRR builds the mod from, the solution. Returns its id.
    job: stopping it stops OOTRR (started again for the next ask)"""
    log(_L("Création de la seed…\n"))
    t0 = time.time()
    srv = server(s, log)
    if job is not None:
        job.proc = srv.p
    try:
        g = srv.call('POST', '/api/generate', {'settings': values, 'seed': seed or '', 'spoiler': bool(spoiler), 'race': bool(race)})
    except OotrrError as e:
        if job is not None and job.stopped:
            raise core.Cancelled()
        sch = cached_schema()
        if learn(sch, str(e)):
            raise OotrrError(refusal_text(sch, str(e)))
        raise
    finally:
        if job is not None:
            job.proc = None
    if not g.get('seed_text'):
        raise OotrrError(_L('OOTRR n\'a pas rendu de seed'))
    for w in g.get('warnings') or []:
        log(f'OOTRR : {w}\n')
    name = g.get('seed') or seed or 'seed'
    eid = f"{time.strftime('%Y-%m-%d_%H%M%S')}_{slug(name)}"
    d = entry_dir(eid)
    os.makedirs(d)
    with open(os.path.join(d, 'seed.ootrr'), 'w', encoding='utf-8') as f:
        f.write(g['seed_text'])
    i = {'seed': name, 'date': time.strftime('%Y-%m-%d %H:%M'), 'preset': preset, 'race': bool(race),
         'settings_string': g.get('settings_string', ''), 'settings': g.get('settings') or values,
         'placements': g.get('placement_count', 0), 'checksum': g.get('checksum', ''), 'file_name': g.get('file_name', '')}
    write_info(eid, i)
    sp = g.get('spoiler') or {}
    with open(os.path.join(d, 'solution.json'), 'w', encoding='utf-8') as f:
        json.dump(sp, f, ensure_ascii=False)
    with open(os.path.join(d, 'solution.txt'), 'w', encoding='utf-8') as f:
        f.write(spoiler_text(sp, i))
    if g.get('report'):
        with open(os.path.join(d, 'rapport.txt'), 'w', encoding='utf-8') as f:
            f.write(g['report'])
    log(_L('Seed « {0} » : {1} objets placés en {2}\n', name, i['placements'], core.clock(time.time() - t0)))
    return eid


def build(s, eid, job, cosmetics=None):
    """the seed's mod made from the game (POST /api/build, its job followed), laid out as the card. cosmetics: the look (Link's
    colors, the title line), kept with the seed (None: the one it was built with last, else none)"""
    game, update = find_game(s)
    d = entry_dir(eid)
    try:
        before = info(eid).get('cosmetics')
    except (OSError, ValueError):
        before = None
    cos = cosmetics_of({'cosmetics': cosmetics if cosmetics is not None else before})
    sch = cached_schema() or {}
    known = {p['id'] for p in sch.get('color_parts') or []} or None
    with open(os.path.join(d, 'seed.ootrr'), encoding='utf-8') as f:
        seed_text = f.read()
    work = os.path.join(d, 'build')
    shutil.rmtree(work, ignore_errors=True)
    os.makedirs(work)
    job.on_line(_L('Fabrication du mod depuis {0}', os.path.basename(game)) + (_L(' (+ mise à jour {0})', os.path.basename(update)) if update else '') + '…\n')
    body = {'seed_text': seed_text, 'game_dir': os.path.abspath(game), 'host': 'eden', 'mod_dir': os.path.abspath(work),
            'install': True, 'mod_name': MOD_NAME}
    body.update(cosmetics_body(cos, known))
    if cos['colors'] != 'off':
        job.on_line(_L('Couleurs de Link : {0}\n', cosmetics_text(cos)))
    if update:
        body['update_dir'] = os.path.abspath(update)
    srv = server(s, job.on_line)
    jid = srv.call('POST', '/api/build', body).get('job_id')
    job.proc = srv.p  # (stopping the step stops OOTRR and its build)
    if jid is None:
        raise OotrrError(_L('OOTRR n\'a pas lancé la fabrication du mod'))
    said = set()
    while True:
        if job.stopped:
            raise core.Cancelled()
        try:
            j = srv.call('GET', f'/api/jobs/{jid}')
        except OotrrError:
            if job.stopped:
                raise core.Cancelled()
            raise
        for n, st in enumerate(j.get('steps') or []):
            key = (n, st.get('state'))
            if key not in said and st.get('state') in ('done', 'failed', 'unavailable'):
                said.add(key)
                label = st.get('label', '')
                m = re.fullmatch(r'Seed file checked, (\d+) placements', label)
                label = _L('Seed vérifiée, {0} objets placés', m.group(1)) if m else fr(label)
                job.on_line(f"  {'✓' if st['state'] == 'done' else '✗'} {label}\n")
        job.on_progress({'phase': 'rando', 'fraction': (j.get('percent') or 0) / 100, 'label': _L('Mod du randomizer · {0} %', j.get('percent') or 0)})
        if j.get('finished'):
            break
        time.sleep(0.5)
    job.proc = None
    if j.get('state') != 'done':
        raise OotrrError(_L("le mod n'a pas pu être fabriqué : {0}", j.get('message') or j.get('state')))
    romfs = found_romfs(work) or _romfs_from_zip(work)
    if not romfs:
        raise OotrrError(_L('OOTRR a fini sans dossier romfs dans {0}', work))
    card = card_folder(eid)
    shutil.rmtree(card, ignore_errors=True)
    dest = card + CARD_ROMFS.replace('/', os.sep)
    os.makedirs(os.path.dirname(dest))
    os.replace(romfs, dest)
    shutil.rmtree(work, ignore_errors=True)
    for p in (card + '.sent.json',):
        if os.path.exists(p):
            os.remove(p)
    size = sum(os.path.getsize(os.path.join(b, f)) for b, _d, fs in os.walk(card) for f in fs)
    i = info(eid)
    i['size'] = size
    i['cosmetics'] = cos
    i['built_at'] = f'{time.time():.3f}'  # (which build of the seed the card holds: a new one clears the old one's files)
    write_info(eid, i)
    if j.get('message') and j['message'] != 'ok':
        with open(os.path.join(d, 'rapport-mod.txt'), 'w', encoding='utf-8') as f:
            f.write(j['message'])
    job.on_line(_L('Mod prêt : {0}\n', core.size_text(size)))
    prune(keep=eid)


def prune(keep=None, n=KEEP_BUILT):
    """the built mods of older seeds let go (their .ootrr stays: putting one back builds it again)"""
    on = current()
    kept = 0
    for i in history():
        if not i['built']:
            continue
        if i['id'] in (keep, on) or kept < n:
            kept += 1
            continue
        shutil.rmtree(card_folder(i['id']), ignore_errors=True)


def card_mark(link):
    """the seed the card holds (CARD_MARK), None if none"""
    words = (_read_card(link, CARD_MARK) or '').split()
    return words[0] if words else None


def _read_card(link, remote):
    """a small text file of the card, None if it isn't there"""
    tmp = tempfile.mktemp(suffix='.txt')
    try:
        link.get(remote, tmp)
        with open(tmp, encoding='utf-8', errors='replace') as f:
            return f.read()
    except Exception:
        return None
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _write_card(link, remote, text):
    tmp = tempfile.mktemp(suffix='.txt')
    try:
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        link.put(tmp, remote)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def selection_with(text, on):
    """BreRun's profiles/selection.txt with the pack OOTRR on (last: it wins over the other packs) or off; its first line kept when it
    binds a save slot (/slot=N), the other packs as they were"""
    lines = [x.rstrip('\r') for x in (text or '').split('\n')]
    head = lines[:1] if lines and re.fullmatch(r'/slot=[1-9]', lines[0]) else []
    packs = [x for x in lines[len(head):] if x and x != MOD_NAME]
    out = head + packs + ([MOD_NAME] if on else [])
    return '\n'.join(out) + '\n' if out else ''


def set_pack(link, on):
    """the pack OOTRR turned on (or off) in BreRun's selection for the game"""
    now = _read_card(link, CARD_SELECTION)
    want = selection_with(now, on)
    if want != (now or ''):
        if want or now is not None:
            _write_card(link, CARD_SELECTION, want)


def clear_card(link, log, on=None):
    """the seed on the card taken off (its pack, its line in BreRun's selection, its mark). on: the seed it held (None: none of ours)"""
    link.rmtree(CARD_PACK)
    if on:  # (Retro Switch 0.1 put the seed in the game's loose romfs/: ours when our mark is there)
        link.rmtree(OLD_ROMFS)
    try:
        set_pack(link, False)
    except Exception:
        pass
    try:
        link.rmtree(CARD_MARK)
    except Exception:
        pass
    for i in history():  # (what any seed had sent is gone from the card)
        p = card_folder(i['id']) + '.sent.json'
        if os.path.exists(p):
            os.remove(p)
    if on:
        log(_L('Seed {0} retirée de la carte (elle reste sur ce PC)\n', on))


def save_slot(link):
    """the BreRun save slot the game uses: the one selection.txt binds (/slot=N), else 1"""
    first = (_read_card(link, CARD_SELECTION) or '').split('\n')[0].strip()
    m = re.fullmatch(r'/slot=([1-9])', first)
    return int(m.group(1)) if m else 1


def saves_home(eid):
    """where this PC keeps a seed's saves (None: the game's own, without a seed)"""
    return os.path.join(entry_dir(eid), 'saves') if eid else os.path.join(home(), 'saves-jeu')


def _card_files(link, remote):
    """{path under remote: size} of the files in a folder of the card and the folders in it"""
    out = {}
    for name, size in link.listdir(remote).items():
        if size is None:
            for rel, sz in _card_files(link, remote + '/' + name).items():
                out[name + '/' + rel] = sz
        else:
            out[name] = size
    return out


def _local_files(folder):
    return {os.path.relpath(os.path.join(b, f), folder).replace(os.sep, '/'): os.path.getsize(os.path.join(b, f))
            for b, _d, fs in os.walk(folder) for f in fs} if os.path.isdir(folder) else {}


def _whose(eid):
    return _L('de la seed « {0} »', info(eid).get('seed', eid)) if eid and os.path.isdir(entry_dir(eid)) else _L('du jeu sans seed')


def swap_saves(link, log, leaving, coming):
    """the saves of the game in BreRun's slot taken to this PC for `leaving` (a seed, None: the game without one) and the slot emptied,
    then `coming`'s put there (when it has some). An empty slot leaves `leaving`'s copy as it was; the copy is checked file by file
    before anything goes from the card, and the one before it kept (saves.prev). leaving == coming: only put back, into an empty slot
    (a send cut short before it did)"""
    if not hasattr(link, 'listdir'):
        log(_L('ⓘ Ce lien ne sait pas lister la carte : les sauvegardes du jeu restent où elles sont\n'))
        return
    slot = f'{CARD_SAVES}/slot-{save_slot(link)}'
    first = not os.path.isdir(saves_home(None))  # (the first time: what the slot holds then is the game's as well)
    os.makedirs(saves_home(None), exist_ok=True)
    files = _card_files(link, slot)
    if files and leaving != coming:
        dest = saves_home(leaving)
        new = dest + '.new'
        shutil.rmtree(new, ignore_errors=True)
        for rel in files:
            out = os.path.join(new, rel.replace('/', os.sep))
            os.makedirs(os.path.dirname(out), exist_ok=True)
            link.get(slot + '/' + rel, out)
        if _local_files(new) != files:
            shutil.rmtree(new, ignore_errors=True)
            raise RuntimeError(_L("les sauvegardes du jeu n'ont pas pu être copiées sur ce PC en entier : rien n'a été changé sur la carte"))
        if os.path.isdir(dest):
            shutil.rmtree(dest + '.prev', ignore_errors=True)
            os.replace(dest, dest + '.prev')
        if first and leaving:  # (saves made before Retro Switch kept them apart: the game's own may be among them)
            shutil.copytree(new, saves_home(None), dirs_exist_ok=True)
        os.replace(new, dest)
        link.rmtree(slot)
        log(_L('💾 Sauvegardes {0} gardées sur ce PC ({1} fichiers), retirées de la carte\n', _whose(leaving), len(files)))
        files = {}
    if files or link.exists(slot):  # (a slot there that listed empty: left alone, a listing that failed can't be told from it)
        return
    back = _local_files(saves_home(coming))
    if not back:
        if leaving != coming and coming:
            log(_L('💾 Pas encore de sauvegarde pour cette seed : emplacement {0} vide, commence une nouvelle partie\n', save_slot(link)))
        return
    src = saves_home(coming)
    for rel in sorted(back):
        link.put(os.path.join(src, rel.replace('/', os.sep)), slot + '/' + rel)
    log(_L('💾 Sauvegardes {0} remises sur la carte ({1} fichiers)\n', _whose(coming), len(back)))


def install(s, eid, job):
    """the seed onto the card, in the old one's place (built first if it isn't any more)"""
    if not built(eid):
        build(s, eid, job)
    if be.card_console(s) != 'switch2':
        job.on_line(_L("⚠ La carte ne semble pas être celle de la Switch 2 (kaiHEN) : le randomizer se joue avec NX2 BreRun sur la Switch 2\n"))
    link = be.open_link(s)
    try:
        on = card_mark(link)
        stamp = f"{eid} {info(eid).get('built_at', '')}".strip()
        swap_saves(link, job.on_line, on, eid)
        if on != eid:
            clear_card(link, job.on_line, on)
            _write_card(link, CARD_MARK, stamp + '\n')
        elif (_read_card(link, CARD_MARK) or '').strip() != stamp:  # (this seed, built again: its old files go)
            link.rmtree(CARD_PACK)
            link.rmtree(OLD_ROMFS)
            if os.path.exists(card_folder(eid) + '.sent.json'):
                os.remove(card_folder(eid) + '.sent.json')
            _write_card(link, CARD_MARK, stamp + '\n')
        elif link.exists(OLD_ROMFS):  # (this seed, sent by Retro Switch 0.1 to the loose romfs/: moved to its pack)
            link.rmtree(OLD_ROMFS)
            if os.path.exists(card_folder(eid) + '.sent.json'):
                os.remove(card_folder(eid) + '.sent.json')
        try:
            if link.exists(OLD_ROMFS):
                job.on_line(_L("ⓘ Il y a aussi un dossier {0} sur la carte (un autre mod ?) : NX2 BreRun l'applique avant le pack OOTRR\n", OLD_ROMFS))
        except Exception:
            pass
    finally:
        link.close()
    be.send_robust(s, card_folder(eid), job, '/', what='Randomizer : ')
    link = be.open_link(s)
    try:
        set_pack(link, True)
    finally:
        link.close()
    set_current(eid)
    i = info(eid)
    i['installed'] = time.strftime('%Y-%m-%d %H:%M')
    write_info(eid, i)
    job.on_line(_L('Seed « {0} » sur la console : dans NX2 BreRun, Y sur Ocarina of Time → Mods montre « {1} » sur On. Lance le jeu et commence une nouvelle partie pour cette seed.\n', i.get('seed'), MOD_NAME))


def recolor(s, eid, cosmetics, job):
    """the seed's mod made again with another look (the same seed), then put on the console"""
    build(s, eid, job, cosmetics)
    install(s, eid, job)


BRERUN_LOGS = [(CARD_DATA + '/log.txt', 'journal du jeu'), (CARD_DATA + '/crash.txt', 'dernier plantage'),
               (CARD_DATA + '/crash.prev.txt', 'plantage d\'avant'), ('/switch/nx2-brerun/launch-errors.log', 'erreurs de lancement')]


BRERUN_HINTS = [
    (r'\[mods\] active RomFS view', "✓ NX2 BreRun a bien appliqué le pack de mods au jeu"),
    (r'using unmodified RomFS: Could not read the base RomFS tables',
     "✗ NX2 BreRun a lancé le jeu SANS le mod : en mode Direct il ne sait pas lire la table des fichiers du jeu, trop grande pour lui "
     "(Ocarina of Time 2026 a environ 187 000 fichiers, sa limite est de 150 000). Ce n'est ni la seed ni l'envoi. Essaie le mode "
     "LayeredFS (ZL sur le jeu dans NX2 BreRun ; il faut un jeu Switch 2 installé comme hôte, et ses sauvegardes sont à part), ou "
     "attends une version de NX2 BreRun qui relève cette limite"),
    (r'using unmodified RomFS: (.*)', "✗ NX2 BreRun a lancé le jeu SANS le mod : {0}"),
    (r'A mod conflicts with a file or directory in the game', "✗ un fichier du mod a le nom d'un dossier du jeu (ou l'inverse)"),
    (r'exceed the RomFS limits', "✗ le jeu et le mod ensemble dépassent les limites de NX2 BreRun"),
]


def brerun_hints(text):
    """what NX2 BreRun's log says of the mods, in French"""
    out = []
    for pat, say in BRERUN_HINTS:
        m = re.search(pat, text or '')
        if m and not (out and pat.startswith('using unmodified RomFS: (')):
            out.append(say.format(*m.groups()))
    return out


def brerun_logs(s, job):
    """NX2 BreRun's logs for the game (what it did with the mods at launch, a crash) copied to this PC, randomizer/brerun-logs/<date>/,
    the end of each shown. Returns the folder"""
    out = os.path.join(home(), 'brerun-logs', time.strftime('%Y-%m-%d_%H%M%S'))
    os.makedirs(out, exist_ok=True)
    link = be.open_link(s)
    got = 0
    try:
        for remote, what in BRERUN_LOGS:
            text = _read_card(link, remote)
            if text is None:
                job.on_line(_L('— {0} : pas sur la carte ({1})\n', what, remote))
                continue
            got += 1
            with open(os.path.join(out, os.path.basename(remote)), 'w', encoding='utf-8') as f:
                f.write(text)
            for h in brerun_hints(text):
                job.on_line(h + "\n")
            lines = [x for x in text.splitlines() if x.strip()]
            mods = [x for x in lines if re.search(r'mod|romfs|OOTRR|layered|pack', x, re.I)]
            job.on_line(_L('— {0} ({1} lignes), ce qui parle des mods :\n', what, len(lines)) + ''.join(f"   {x}\n" for x in mods[-25:]) +
                        ("   (rien)\n" if not mods else '') + "   fin :\n" + ''.join(f"   {x}\n" for x in lines[-12:]))
        for remote in (CARD_SELECTION, CARD_MARK):
            text = _read_card(link, remote)
            job.on_line(f"— {remote} : " + (repr(text) if text is not None else 'absent') + "\n")
        try:
            files = link.sw.walk(CARD_ROMFS) if hasattr(link, 'sw') else None
        except Exception:
            files = None
        if files is None and hasattr(link, '_p'):
            p = link._p(CARD_ROMFS)
            files = {os.path.relpath(os.path.join(b, f), p): 0 for b, _d, fs in os.walk(p) for f in fs} if os.path.isdir(p) else {}
        if files is not None:
            job.on_line(_L('— {0} : {1} fichiers sur la carte\n', CARD_ROMFS, len(files)))
    finally:
        link.close()
    job.on_line(_L('Copiés dans {0}\n', out) if got else _L("Aucun journal de NX2 BreRun sur la carte pour ce jeu : lance-le une fois depuis NX2 BreRun\n"))
    return out


def uninstall(s, job):
    """the card back to the game as it is"""
    link = be.open_link(s)
    try:
        on = card_mark(link)
        swap_saves(link, job.on_line, on, None)
        clear_card(link, job.on_line, on or current())
    finally:
        link.close()
    try:
        os.remove(os.path.join(home(), 'current.json'))
    except OSError:
        pass


def forget(eid):
    """a seed gone from this PC"""
    if eid == current():
        raise RuntimeError(_L("cette seed est celle de la console : retire-la de la console d'abord, ou installes-en une autre"))
    shutil.rmtree(entry_dir(eid))
