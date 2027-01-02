"""Triforge's mods on the Switch 2: those of its catalogue (github.com/Lejiww/Triforge-mods, the one its launcher's Browse page reads),
put on the card where the game looks for them. On a computer the launcher installs a mod into a profile; on the console there is no
launcher, but the game itself installs at its start every .tfmod it finds in its profile's Mods folder (ModPackages.InstallAll), into
Mods/<its id>/. So the app downloads the package (its SHA-256 checked against the catalogue's), sends it to
/switch/Triforge/Profile/Mods/, and takes the other versions of that mod off the card (the game would install them too). Taken off:
the package and the folder the game unpacked it in (its settings kept there with it).
What the app put there is kept in ~/.retro-switch/triforge-mods/installed.json ({id: version})."""
import hashlib
import json
import os
import re
import time
import urllib.request

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

CATALOG = 'https://raw.githubusercontent.com/Lejiww/Triforge-mods/main/index.json'
CARD_MODS = '/switch/Triforge/Profile/Mods'
TTL = 3600


def home():
    d = os.path.join(be.core.HOME, 'triforge-mods')
    os.makedirs(d, exist_ok=True)
    return d


def _installed():
    try:
        with open(os.path.join(home(), 'installed.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _save_installed(d):
    with open(os.path.join(home(), 'installed.json'), 'w', encoding='utf-8') as f:
        json.dump(d, f, indent=1)


def catalog(fresh=False):
    """the catalogue's mods (its index.json), kept an hour on the PC; what was kept when GitHub can't be reached"""
    path = os.path.join(home(), 'index.json')
    if not fresh and os.path.isfile(path) and time.time() - os.path.getmtime(path) < TTL:
        with open(path, encoding='utf-8') as f:
            return json.load(f).get('mods', [])
    try:
        req = urllib.request.Request(CATALOG, headers={'User-Agent': f'retro-switch/{be.VERSION}'})
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.loads(r.read().decode('utf-8'))
        with open(path + '.part', 'w', encoding='utf-8') as f:
            json.dump(data, f)
        os.replace(path + '.part', path)
        return data.get('mods', [])
    except Exception:
        if os.path.isfile(path):
            with open(path, encoding='utf-8') as f:
                return json.load(f).get('mods', [])
        raise


def _newest(m):
    vs = m.get('versions') or []
    return vs[0] if vs else None


def _short(text):
    """a mod's description, its first paragraph (the catalogue's are long: the rest is on its page)"""
    first = _first(text)
    return first if len(first) <= 320 else first[:317].rsplit(' ', 1)[0] + '…'


def _french():
    """the mods' names and the first paragraph of their descriptions in French (data/triforge_mods_fr.json): {id: {name, en, fr}}"""
    try:
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'data', 'triforge_mods_fr.json'), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _first(text):
    return re.split(r'\n\s*\n', (text or '').strip())[0]


def view(fresh=False):
    """the catalogue's mods for the window: {id, name, author, about, version, size, installed, needs_rom, website}. In French when
    the window is: the name, and the description when its author hasn't changed it since it was translated (else in English)"""
    import rs_i18n
    fr = _french() if rs_i18n.lang() == 'fr' else {}
    have = _installed()
    out = []
    for m in catalog(fresh):
        v = _newest(m)
        if not v:
            continue
        about = m.get('description') or ''
        name = m.get('name') or m['id']
        t = fr.get(m['id'])
        if t:
            name = t.get('name') or name
            if t.get('en') == _first(about) and t.get('fr'):
                about = t['fr']
        out.append({'id': m['id'], 'name': name, 'author': m.get('author') or '', 'about': _short(about),
                    'version': v.get('version', ''), 'size': int(v.get('size') or 0), 'installed': have.get(m['id'], ''),
                    'needs_rom': bool(re.search(r'\.nes\b|\bNES ROM\b', about)), 'website': m.get('website') or ''})
    return sorted(out, key=lambda x: (not x['installed'], x['name'].lower()))


def _sha256(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(1 << 20), b''):
            h.update(b)
    return h.hexdigest()


def _others_off(link, mid, keep):
    """the card's other packages of that mod (other versions: the game would install them too)"""
    if not hasattr(link, 'listdir'):
        return
    try:
        there = link.listdir(CARD_MODS) or {}
    except Exception:
        return
    for name in there:
        if name.lower().endswith('.tfmod') and name != keep and re.fullmatch(re.escape(mid) + r'-[\w.+-]+\.tfmod', name, re.I):
            link.rmtree(f'{CARD_MODS}/{name}')


def install(s, mid, job, _with=None):
    """the newest version of a catalogue's mod onto the card, and the mods it needs that aren't there yet; the game installs them at
    its next start"""
    import ports
    m = next((x for x in catalog() if x['id'] == mid), None)
    _with = set() if _with is None else _with
    _with.add(mid)
    for dep in (_newest(m) or {}).get('dependencies') or [] if m else []:
        did = dep.get('id') if isinstance(dep, dict) else re.match(r'\s*(\w*)', str(dep)).group(1)  # ("Id" or "Id>=1.2")
        if did and did not in _with and did not in _installed() and any(x['id'] == did for x in catalog()):
            job.on_line(_L('{0} a besoin du mod {1} : il est envoyé aussi\n', m.get('name', mid), did))
            install(s, did, job, _with)
    ports._need(m is not None and _newest(m), _L("Triforge : le mod {0} n'est pas (ou plus) dans le catalogue", mid))
    v = _newest(m)
    name = f"{m['id']}-{v['version']}.tfmod"
    stage = os.path.join(home(), 'stage')
    import shutil
    shutil.rmtree(stage, ignore_errors=True)
    dl = os.path.join(home(), 'downloads', name)
    if not (os.path.isfile(dl) and _sha256(dl) == v.get('sha256')):
        job.on_line(_L('Téléchargement du mod {0} {1} ({2:.1f} Mo)…\n', m.get('name', mid), v['version'], (v.get('size') or 0) / 1e6))
        ports.download(v['url'], dl)
        if v.get('sha256') and _sha256(dl) != v['sha256']:
            os.remove(dl)
            raise RuntimeError(_L("Triforge : le mod {0} téléchargé n'a pas la somme SHA-256 du catalogue (téléchargement abîmé ?)", mid))
    os.makedirs(os.path.join(stage, 'Mods'))
    shutil.copyfile(dl, os.path.join(stage, 'Mods', name))
    be.send_robust(s, os.path.join(stage, 'Mods'), job, CARD_MODS, what=_L('Mod {0} : ', m.get('name', mid)))
    link = be.open_link(s)
    try:
        _others_off(link, mid, name)
    finally:
        link.close()
    shutil.rmtree(stage, ignore_errors=True)
    have = _installed()
    have[mid] = v['version']
    _save_installed(have)
    send_words(s, job)
    job.on_line(_L("Le mod {0} {1} est sur la console : Triforge l'installe à son prochain démarrage (Options, Mods)\n", m.get('name', mid), v['version']))


def remove(s, mid, job):
    """a mod off the card: its packages and the folder the game made of it"""
    link = be.open_link(s)
    try:
        _others_off(link, mid, None)
        link.rmtree(f'{CARD_MODS}/{mid}')
    finally:
        link.close()
    have = _installed()
    have.pop(mid, None)
    _save_installed(have)
    job.on_line(_L('Le mod {0} est retiré de la console\n', mid))


CARD_FILES = '/switch/Triforge/home/Downloads'  # (HOME there: the game's file screen opens on its « Downloads »)
CARD_WORDS = '/switch/Triforge/ModLanguages'
# the mods' texts in French (port/triforge/full/mod_texts): the game reads the card's copy after its own, so a newer one applies
WORDS = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'port', 'triforge', 'full', 'Triforge.Switch2', 'ModLanguages', 'fr.po')


def send_words(s, job):
    """the mods' French onto the card (ModLanguages/fr.po beside the game), if it changed since it was last sent"""
    import shutil
    if not os.path.isfile(WORDS):
        return
    mark = os.path.join(home(), 'words.sent')
    now = _sha256(WORDS)
    try:
        if open(mark).read().strip() == now:
            return
    except OSError:
        pass
    stage = os.path.join(home(), 'words')
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    shutil.copyfile(WORDS, os.path.join(stage, 'fr.po'))
    try:
        be.send_robust(s, stage, job, CARD_WORDS, what=_L('Mods en français : '))
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    with open(mark, 'w') as f:
        f.write(now)


def send_rom(s, path, job):
    """the player's NES ROM where the game's file screen shows it first, for the mods that ask for one (Link to the First, Zelda II)"""
    import ports
    import shutil
    ports._need(os.path.isfile(path), _L("Fichier introuvable : {0}", path))
    with open(path, 'rb') as f:
        head = f.read(4)
    ports._need(head == b'NES\x1a', _L("{0} n'est pas une ROM NES (.nes avec son en-tête iNES)", os.path.basename(path)))
    stage = os.path.join(home(), 'rom')
    shutil.rmtree(stage, ignore_errors=True)
    os.makedirs(stage)
    shutil.copyfile(path, os.path.join(stage, os.path.basename(path)))
    try:
        be.send_robust(s, stage, job, CARD_FILES, what=_L('ROM NES : '))
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    job.on_line(_L("{0} est sur la console : quand le mod la demande, choisis-la dans « Téléchargements »\n", os.path.basename(path)))
