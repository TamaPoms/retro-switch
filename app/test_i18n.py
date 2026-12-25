"""The app's English: every text of the window (Main.qml's app.tr) and every message (rs_i18n's _L) has one in
app/data/i18n/en.json, with the same values ({0}, {1}...); French stays as written. Run: python app/test_i18n.py"""
import ast
import glob
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'tools', 'switch'))
import rs_i18n  # noqa: E402

fails = []


def check(ok, what):
    print(('ok   ' if ok else 'FAIL ') + what)
    if not ok:
        fails.append(what)


def window_texts():
    src = open(os.path.join(HERE, 'ui', 'Main.qml'), encoding='utf-8').read()
    return [json.loads('"' + m.group(1) + '"') for m in re.finditer(r'app\.tr\("((?:[^"\\]|\\.)*)", app\.lang\)', src)]


def messages():
    out = []
    files = [f for f in glob.glob(os.path.join(HERE, '*.py')) if not os.path.basename(f).startswith(('test_', 'fake_'))]
    files.append(os.path.join(HERE, '..', 'tools', 'switch', 'gui_core.py'))
    for f in files:
        for n in ast.walk(ast.parse(open(f, encoding='utf-8').read())):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == '_L' and n.args:
                a = n.args[0]
                if isinstance(a, ast.Constant) and isinstance(a.value, str):
                    out.append(a.value)
    return out


# (texts that are the same in English, or not to be translated: a shell script, a file's own header)
SAME = re.compile(r'^(Retro Switch|USB|Switch|Switch 2|SD|v|AAACA|devkitPro|×| ×|Mods|Port|file:///|Wi-Fi|Wi-Fi \(FTP\)|Console|Install |Mods…'
                  r'|set -eu.*|# Retro Switch.*|Pack \(\*\.zip\)|Archive zip.*|Images \(.*|BIOS \(.*|Firmware \(.*|Ocarina of Time \(\*.*'
                  r'|Mods \(.*|Musiques.*|Base GameTDB.*|Programme Switch.*|Sauvegarde JKSV.*|Jeux 3DS \(.*|Tous les fichiers.*)$', re.S)
table = rs_i18n.table('en')
texts = window_texts() + messages()
missing = sorted({t for t in texts if t not in table and not SAME.match(t)})
check(not missing, f'every text of the window and message has its English ({len(set(texts))} texts; missing: {missing[:8]})')
bad = [k for k, v in table.items() if sorted(re.findall(r'\{\d+[^}]*\}', k)) != sorted(re.findall(r'\{\d+[^}]*\}', v))]
check(not bad, f"the English keeps each message's values ({bad[:5]})")
rs_i18n.set_lang('fr')
check(rs_i18n.t('{0} jeu(x) ajouté(s)', 3) == '3 jeu(x) ajouté(s)' and rs_i18n.tr('Jaquettes') == 'Jaquettes', 'French: as written')
rs_i18n.set_lang('en')
check(rs_i18n.t('{0} jeu(x) ajouté(s)', 3) == '3 game(s) added' and rs_i18n.tr('Jaquettes') == 'Box art'
      and rs_i18n.tr('un texte sans traduction') == 'un texte sans traduction', 'English: translated, and French where there is none')
rs_i18n.set_lang('fr')
print('PASS' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
