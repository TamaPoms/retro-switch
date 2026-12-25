"""port/launcher/lang_en.inc, the menu's English, from port/launcher/lang_en.json ({French: English}): run after changing the .json
(the build runs it too). python tools/launcher/make_lang.py"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, '..', '..', 'port', 'launcher', 'lang_en.json')
OUT = os.path.join(HERE, '..', '..', 'port', 'launcher', 'lang_en.inc')


def c_string(s):
    out = '"'
    for ch in s:
        if ch in '"\\':
            out += '\\' + ch
        elif ch == '\n':
            out += '\\n'
        elif ch == '\t':
            out += '\\t'
        else:
            out += ch
    return out + '"'


def text():
    with open(SRC, encoding='utf-8') as f:
        table = json.load(f)
    return ('// Made by tools/launcher/make_lang.py from lang_en.json: not to be changed by hand\n'
            + ''.join(f'{{{c_string(k)}, {c_string(v)}}},\n' for k, v in sorted(table.items()) if v and v != k))


def make():
    t = text()
    try:
        with open(OUT, encoding='utf-8') as f:
            if f.read() == t:
                return False
    except OSError:
        pass
    with open(OUT, 'w', encoding='utf-8', newline='\n') as f:
        f.write(t)
    return True


if __name__ == '__main__':
    print('lang_en.inc', 'made' if make() else 'up to date')
