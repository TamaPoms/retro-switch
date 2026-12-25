"""The menu's background music: tracks the player chooses on the PC, for every console (« Toutes les consoles ») or for one, kept in
~/.retro-switch/music/ laid out as on the card (/retro-switch/music/all/, /retro-switch/music/<the menu's tab>/) and sent there; the menu
plays a tab's own, else all's (port/launcher/music.cpp). The menu reads MP3, Ogg Vorbis and WAV (16 bits): those are copied as they are;
any other kind is refused with what to do. The Switch's library console is two tabs in the menu (Switch, Switch 2): its tracks go to
both."""
import os
import shutil

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
CARD = '/retro-switch/music'
KINDS = ('.mp3', '.ogg', '.wav')
ALL = 'all'


def home():
    return os.path.join(core.HOME, 'music')


def tabs(target):
    """the menu's folders for a choice: all, or a library console's tabs (be.menu_ids: the Switch's two)"""
    return [ALL] if target == ALL else be.menu_ids(target)


def tracks(target):
    """[{name, size, sizeText}] chosen for every console (target 'all') or for a library console"""
    d = os.path.join(home(), tabs(target)[0])
    out = []
    for n in sorted(os.listdir(d) if os.path.isdir(d) else [], key=str.lower):
        if n.lower().endswith(KINDS):
            size = os.path.getsize(os.path.join(d, n))
            out.append({'name': n, 'size': size, 'sizeText': core.size_text(size)})
    return out


def _wav_ok(path):
    """a WAV the menu reads: PCM, 16 bits, one or two channels"""
    import struct
    with open(path, 'rb') as f:
        if f.read(4) != b'RIFF' or (f.read(4) and f.read(4) != b'WAVE'):
            return False
        while True:
            h = f.read(8)
            if len(h) < 8:
                return False
            kind, size = h[:4], struct.unpack('<I', h[4:])[0]
            if kind == b'fmt ':
                fmt, ch, _rate, _br, _al, bits = struct.unpack('<HHIIHH', f.read(16))
                return fmt == 1 and bits == 16 and ch in (1, 2)
            f.seek(size + (size & 1), 1)


def add(target, paths, log=print):
    """tracks copied for every console or for one; refused (with why) those the menu can't read. Returns (added, refused)"""
    added, refused = 0, []
    for p in paths:
        name = os.path.basename(p)
        ext = os.path.splitext(name)[1].lower()
        if ext not in KINDS:
            refused.append(_L('{0} : le menu lit les MP3, OGG et WAV ; convertis-le en MP3 (Audacity, VLC…)', name))
            continue
        if ext == '.wav' and not _wav_ok(p):
            refused.append(_L('{0} : un WAV de 16 bits est attendu ; convertis-le en MP3', name))
            continue
        for tab in tabs(target):
            d = os.path.join(home(), tab)
            os.makedirs(d, exist_ok=True)
            shutil.copy2(p, os.path.join(d, name))
        added += 1
        log(_L('Musique « {0} » pour {1}\n', name, 'toutes les consoles' if target == ALL else be.SYSTEM[target]['name']))
    for r in refused:
        log(_L('refusée : {0}\n', r))
    return added, refused


def remove(target, name):
    for tab in tabs(target):
        try:
            os.remove(os.path.join(home(), tab, name))
        except FileNotFoundError:
            pass
    _forget_sent([f'{tab}/{name}' for tab in tabs(target)])


def _forget_sent(rels):
    import json
    log = home() + '.sent.json'
    try:
        with open(log, encoding='utf-8') as f:
            sent = json.load(f)
    except (OSError, ValueError):
        return
    for r in rels:
        sent.pop(r, None)
    with open(log, 'w', encoding='utf-8') as f:
        json.dump(sent, f)


def send(s, job):
    """the tracks onto the card (those there and unchanged left), and those taken off in the app taken off it. Returns the files sent"""
    os.makedirs(home(), exist_ok=True)
    link = be.open_link(s)
    gone = 0
    try:  # (the card's music folder is the app's: what isn't on the PC any more goes)
        for tab, size in link.listdir(CARD).items():
            if size is not None:
                continue
            for n in link.listdir(f'{CARD}/{tab}'):
                if not os.path.isfile(os.path.join(home(), tab, n)):
                    link.rmtree(f'{CARD}/{tab}/{n}')
                    gone += 1
    finally:
        link.close()
    files = 0
    if any(fs for _b, _d, fs in os.walk(home())):
        files, _total, _name = be.send_robust(s, home(), job, CARD, what=_L('Musique du menu : '))
    if gone:
        job.on_line(_L('{0} musique(s) retirée(s) de la console\n', gone))
    return files
