"""The cheat codes of the Switch 2 games, as NX2 BreRun (triches) keeps them (port/brerun/), read from the console, changed on the PC
and put back.

On the card, in the game's folder /switch/nx2-brerun/contents/<TitleID>/cheats/:
  <BuildID>.txt   the codes, as Atmosphère writes them: [Name] then lines of 8 hex digits ({Name}: the master code, always on).
                  One file per version of the game (its main module's build id, 16 hex digits)
  toggles.txt     which are on: [Name] then true or false
The PC keeps what it read and what was changed in ~/.retro-switch/switch-cheats/<TitleID>/ (the same two files), and sends both back.
A code made by the console's search keeps one value (type 0: 0TMR00AA AAAAAAAA VVVVVVVV, or two V words for 8 bytes): its value can be
changed here as a number; any code's lines can be changed as text."""
import os
import re
import shutil

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
DATA = '/switch/nx2-brerun/contents'
TID = re.compile(r'^0[14]0[0-9A-Fa-f]{13}$')
BUILD = re.compile(r'^[0-9A-Fa-f]{16}\.txt$')
WORD = re.compile(r'^[0-9A-Fa-f]{8}$')
NAME_MAX = 63  # (the console keeps 64 bytes of a name, its end included)


class CheatError(Exception):
    pass


def home():
    return os.path.join(core.HOME, 'switch-cheats')


def store(tid):
    return os.path.join(home(), tid.upper())


# ---------------------------------------------------------------- the files
def parse(text):
    """[{name, lines: [8 hex digits...], master}] in the file's order. Raises CheatError where Atmosphère wouldn't read it"""
    codes, cur = [], None
    for raw in (text or '').replace('\r', '').split('\n'):
        line = raw.strip()
        while line:
            if line[0] in '[{':
                close = ']' if line[0] == '[' else '}'
                end = line.find(close)
                if end < 0:
                    raise CheatError(_L("un nom de code n'est pas fermé : {0}", raw))
                cur = {'name': line[1:end] or '?', 'lines': [], 'master': close == '}'}
                codes.append(cur)
                line = line[end + 1:].strip()
            else:
                word, line = (line.split(None, 1) + [''])[:2]
                if not WORD.match(word):
                    raise CheatError(_L("« {0} » n'est pas une ligne de code (8 chiffres hexadécimaux)", word))
                if cur is None:
                    raise CheatError(_L('une ligne de code avant le premier nom'))
                cur['lines'].append(word.upper())
    return codes


def parse_toggles(text):
    """{name: on}"""
    out, name = {}, None
    for line in (text or '').replace('\r', '').split('\n'):
        line = line.strip()
        if line.startswith('[') and line.endswith(']'):
            name = line[1:-1]
        elif name is not None and line.lower() in ('true', 'false', '1', '0', 'on', 'off'):
            out[name] = line.lower() in ('true', '1', 'on')
            name = None
    return out


def dump(codes):
    out = []
    for c in codes:
        if not c['lines']:
            continue
        out.append(('{' if c.get('master') else '[') + c['name'] + ('}' if c.get('master') else ']'))
        words = c['lines']
        for i in range(0, len(words), 3):
            out.append(' '.join(words[i:i + 3]))
        out.append('')
    return '\n'.join(out) + ('\n' if out else '')


def dump_toggles(codes):
    return ''.join(f"[{c['name']}]\n{'true' if c.get('on') else 'false'}\n\n" for c in codes if not c.get('master') and c['lines'])


def one_value(code):
    """the value a code keeps when it keeps one (a type 0 code alone): (bytes, value, float?), else None"""
    w = code['lines']
    if not w or w[0][0] != '0':
        return None
    width = int(w[0][1], 16)
    if not ((width == 8 and len(w) == 4) or (width in (1, 2, 4) and len(w) == 3)):
        return None
    v = int(w[2] + w[3], 16) if width == 8 else int(w[2], 16)
    eq = code['name'].find(' = ')
    is_float = width == 4 and eq >= 0 and '.' in code['name'][eq:]  # (the console's search names a float's code with its decimals)
    return width, v, is_float


def _float_bits(f):
    import struct
    return struct.unpack('<I', struct.pack('<f', f))[0]


def _bits_float(b):
    import struct
    return struct.unpack('<f', struct.pack('<I', b))[0]


def shown_value(code):
    """the value as the player types it ('' when the code doesn't keep one)"""
    one = one_value(code)
    if not one:
        return ''
    width, v, is_float = one
    if is_float:
        f = _bits_float(v)
        return str(int(f)) if f == int(f) else f'{f:.3f}'
    return str(v)


def set_value(code, text):
    one = one_value(code)
    if not one:
        raise CheatError(_L("ce code ne garde pas une seule valeur : change ses lignes"))
    width, _old, is_float = one
    text = (text or '').strip().replace(',', '.')
    try:
        if is_float:
            v = _float_bits(float(text))
        else:
            v = int(text, 0) if text.lower().startswith('0x') else int(text)
    except ValueError:
        raise CheatError(_L("« {0} » n'est pas un nombre", text))
    if v < 0 or v >= 1 << (8 * width):
        raise CheatError(_L("{0} ne tient pas sur {1} octet(s)", text, width))
    if width == 8:
        code['lines'][2:4] = [f'{v >> 32:08X}', f'{v & 0xFFFFFFFF:08X}']
    else:
        code['lines'][2] = f'{v:08X}'
    # (a name the search made says the value: said again)
    if code['name'].startswith('Retro Switch: ') and ' = ' in code['name']:
        code['name'] = code['name'][:code['name'].index(' = ') + 3] + text


def check_name(codes, name, other=None):
    name = (name or '').strip()
    if not name:
        raise CheatError(_L("un code a besoin d'un nom"))
    if any(ch in name for ch in '[]{}\n'):
        raise CheatError(_L("un nom de code ne peut pas avoir [ ] { }"))
    if len(name.encode('utf-8')) > NAME_MAX:
        raise CheatError(_L('nom trop long ({0} octets au plus)', NAME_MAX))
    if any(c is not other and c['name'] == name for c in codes):
        raise CheatError(_L('« {0} » : un autre code a déjà ce nom', name))
    return name


def lines_of(text):
    words = (text or '').split()
    if not words:
        raise CheatError(_L('pas de ligne de code'))
    for w in words:
        if not WORD.match(w):
            raise CheatError(_L("« {0} » n'est pas une ligne de code (8 chiffres hexadécimaux)", w))
    return [w.upper() for w in words]


# ---------------------------------------------------------------- what the PC keeps
def games():
    """the games read from the console: [{tid, builds: [build id...]}]"""
    out = []
    if os.path.isdir(home()):
        for tid in sorted(os.listdir(home())):
            d = store(tid)
            if TID.match(tid) and os.path.isdir(d):
                builds = sorted(n[:-4] for n in os.listdir(d) if BUILD.match(n))
                if builds:
                    out.append({'tid': tid, 'builds': builds})
    return out


def load(tid, build):
    """[{name, lines, master, on, value}] of a build"""
    d = store(tid)
    try:
        with open(os.path.join(d, build + '.txt'), encoding='utf-8') as f:
            codes = parse(f.read())
    except FileNotFoundError:
        codes = []
    try:
        with open(os.path.join(d, 'toggles.txt'), encoding='utf-8') as f:
            on = parse_toggles(f.read())
    except FileNotFoundError:
        on = {}
    for c in codes:
        c['on'] = True if c['master'] else on.get(c['name'], False)
    return codes


def save(tid, build, codes):
    d = store(tid)
    os.makedirs(d, exist_ok=True)
    for name, text in ((build + '.txt', dump(codes)), ('toggles.txt', dump_toggles(codes))):
        tmp = os.path.join(d, name + '.part')
        with open(tmp, 'w', encoding='utf-8', newline='\n') as f:
            f.write(text)
        os.replace(tmp, os.path.join(d, name))
    with open(os.path.join(d, 'changed'), 'w') as f:
        f.write(build)


def changed(tid):
    return os.path.exists(os.path.join(store(tid), 'changed'))


def view(tid, build):
    """what the window shows of a build's codes"""
    out = []
    for i, c in enumerate(load(tid, build)):
        one = one_value(c)
        out.append({'index': i, 'name': c['name'], 'master': c['master'], 'on': c['on'], 'lines': ' '.join(c['lines']),
                    'value': shown_value(c), 'simple': bool(one), 'bytes': one[0] if one else 0})
    return out


def change(tid, build, index, name=None, value=None, lines=None, on=None):
    codes = load(tid, build)
    if not 0 <= index < len(codes):
        raise CheatError(_L("ce code n'est plus là"))
    c = codes[index]
    if c['master'] and (on is not None or name is not None):
        raise CheatError(_L('le code principal est toujours actif, et garde son nom'))
    if name is not None:
        c['name'] = check_name(codes, name, c)
    if lines is not None:
        c['lines'] = lines_of(lines)
    if value is not None:
        set_value(c, value)
    if on is not None:
        c['on'] = bool(on)
    save(tid, build, codes)


def add(tid, build, name, lines, on=True):
    codes = load(tid, build)
    codes.append({'name': check_name(codes, name), 'lines': lines_of(lines), 'master': False, 'on': bool(on)})
    if sum(1 for c in codes if not c['master']) > 127:
        raise CheatError(_L('127 codes au plus par version du jeu'))
    save(tid, build, codes)


def remove(tid, build, index):
    codes = load(tid, build)
    if 0 <= index < len(codes):
        del codes[index]
        save(tid, build, codes)


# ---------------------------------------------------------------- the console
def read_console(s, log=lambda m: None):
    """every Switch 2 game's codes on the card, copied here (what the PC had changed and not sent is replaced). Returns how many games"""
    import randomizer
    link = be.open_link(s)
    found = 0
    try:
        for tid, size in sorted(link.listdir(DATA).items()):
            if size is not None or not TID.match(tid):
                continue
            files = link.listdir(f'{DATA}/{tid}/cheats')
            builds = [n for n, sz in files.items() if sz is not None and BUILD.match(n)]
            if not builds:
                continue
            d = store(tid)
            tmp = d + '.reading'
            shutil.rmtree(tmp, ignore_errors=True)
            os.makedirs(tmp)
            for n in builds + (['toggles.txt'] if 'toggles.txt' in files else []):
                text = randomizer._read_card(link, f'{DATA}/{tid}/cheats/{n}')
                if text is None:
                    raise CheatError(_L('{0} ne se lit pas sur la console', f'{DATA}/{tid}/cheats/{n}'))
                if n != 'toggles.txt':
                    parse(text)  # (one Atmosphère wouldn't read: said now)
                with open(os.path.join(tmp, n), 'w', encoding='utf-8', newline='\n') as f:
                    f.write(text)
            shutil.rmtree(d, ignore_errors=True)
            os.replace(tmp, d)
            found += 1
            log(_L('{0} : {1} fichier(s) de codes\n', tid, len(builds)))
    finally:
        link.close()
    return found


def send(s, tid, job=None):
    """a game's codes back onto the card (all its builds, and toggles.txt)"""
    import randomizer
    d = store(tid)
    names = [n for n in os.listdir(d) if BUILD.match(n) or n == 'toggles.txt']
    link = be.open_link(s)
    try:
        for n in sorted(names):
            with open(os.path.join(d, n), encoding='utf-8') as f:
                randomizer._write_card(link, f'{DATA}/{tid}/cheats/{n}', f.read())
            if job:
                job.on_line(_L('{0} mis sur la console\n', f'{DATA}/{tid}/cheats/{n}'))
    finally:
        link.close()
    try:
        os.remove(os.path.join(d, 'changed'))
    except OSError:
        pass
    return len(names)
