"""The menu's English: every L("…") of launcher.cpp, and the RetroArch settings' labels and help (ra_settings.cpp, shown through L),
have their English in port/launcher/lang_en.json, with the same %d / %s; lang_en.inc is made from it; « Langue / Language » in the
settings starts the menu again in the other language. Run: python tools/launcher/test_lang.py"""
import json
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402
import make_lang  # noqa: E402

SRC = os.path.join(HERE, '..', '..', 'port', 'launcher')
fails = []


def check(ok, what):
    print(('ok   ' if ok else 'FAIL ') + what)
    if not ok:
        fails.append(what)


def literals(text):
    return ''.join(re.findall(r'"((?:[^"\\\n]|\\.)*)"', text)).encode('utf-8').decode('unicode_escape').encode('latin-1').decode('utf-8')


def menu_texts():
    src = ''.join(open(os.path.join(SRC, f), encoding='utf-8').read() for f in ('launcher.cpp', 'usb_store.cpp'))
    out = [literals(m.group(1)) for m in re.finditer(r'\bL\(((?:\s*"(?:[^"\\\n]|\\.)*")+)\s*\)', src)]
    ra = re.sub(r'//[^\n]*', '', open(os.path.join(SRC, 'ra_settings.cpp'), encoding='utf-8').read())
    # (a setting: {key, label, help, ...}; a choice: {value, label}: the labels and the help)
    for m in re.finditer(r'\{\s*"[^"]*"\s*,((?:\s*"(?:[^"\\\n]|\\.)*")+)\s*(?:,((?:\s*"(?:[^"\\\n]|\\.)*")+))?', ra):
        out.append(literals(m.group(1)))
        if m.group(2) and re.search(r'[a-zà-ÿ]{3}', literals(m.group(2))):
            out.append(literals(m.group(2)))
    return out


table = json.load(open(os.path.join(SRC, 'lang_en.json'), encoding='utf-8'))
SAME = re.compile(r'^(Nintendo 3DS|Game Boy.*|Super Nintendo|Master System|Game Gear|Mega Drive.*|Nintendo (DS|64)|Dreamcast|PC Engine|Arcade|Atari .*'
                  r'|Switch( 2)?|Wii( U)?|PS Vita|PlayStation.*|GameCube|PSP|M\.U\.G\.E\.N|Dusklight|melonDS.*|mGBA.*|N Launcher|NX2 BreRun.*|Dolphin'
                  r'|Cemu NX2|Mugen-NX2|PPSSPP|Vita3K|SW2PS2|Retro Switch|ZL \+ ZR|Top/Bottom|Left/Right|Hybrid .*|Top Only|Bottom Only'
                  r'|Bottom/Top|Right/Left|Mouse|Touch|Joystick|Toggle|Hold|English|French|German|Spanish|Italian|Japanese|DS|DSi|OFF|ON|Auto'
                  r'|GBA|GBC|SGB|GB - .*|GBC - .*|GBC only|.* \(.*\)$|Snes9x.*|Mesen|No Stretching|Disabled|Composite.*|S-Video.*|RGB.*|Default'
                  r'|Nes Classic|NES Classic Mini|Original Hardware.*|Sony CXA2025AS|FCEUmm|8:7 PAR|PP|Genesis Plus GX|Uncorrected|PicoDrive|PAR|CRT|Mupen64Plus-Next'
                  r'|GLideN64|16:9 adjusted|Memory Pak|Rumble Pak|Transfer Pak|True|False|PCSX-ReARMed|Flycast|Beetle PCE Fast|Gambatte|mGBA'
                  r'|4:3|16:9|1x|2x|3x|4x|\d+ %|.*\d.*x.*|Europe \(50 Hz\))$')
texts = menu_texts()
missing = sorted({t for t in texts if t not in table and not SAME.match(t) and re.search(r'[a-zà-ÿ]{3}', t)})
check(not missing, f'every text of the menu has its English ({len(set(texts))} texts; missing: {missing[:10]})')
fmt = lambda s: sorted(re.findall(r'%(?:zu|d|s|u|x)', s))
bad = [k for k, v in table.items() if v and fmt(k) != fmt(v)]
check(not bad, f'the English keeps each text\'s %d and %s ({bad[:4]})')
check(make_lang.text() == open(os.path.join(SRC, 'lang_en.inc'), encoding='utf-8').read(), 'lang_en.inc is made from lang_en.json')

# « Langue / Language »: − (the console's page), L (every console's), down to its row (the sixth), right: English, the menu again
build_launcher.build(host=True)
exe = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')
card = tempfile.mkdtemp()
os.makedirs(os.path.join(card, 'retro-switch', 'launcher'))
os.makedirs(os.path.join(card, 'retro-switch', 'roms', 'snes'))
os.makedirs(os.path.join(card, 'retroarch', 'cores'))
open(os.path.join(card, 'retro-switch', 'roms', 'snes', 'Jeu.sfc'), 'wb').write(b'\0')
open(os.path.join(card, 'retroarch', 'cores', 'snes9x_libretro_libnx.nro'), 'wb').write(b'NRO')
open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write('snes\n')
press = ['20:minus', '30:l'] + [f'{40 + 2 * i}:down' for i in range(5)] + ['60:right']
env = dict(os.environ, RECOMP_FRAMES='90', RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press), RECOMP_LANG='fr')
r = subprocess.run([exe, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
loads = [line for line in r.stdout.splitlines() if line.startswith('[next load]')]
lang = open(os.path.join(card, 'retro-switch', 'launcher', 'lang.txt')).read().strip() if os.path.isfile(
    os.path.join(card, 'retro-switch', 'launcher', 'lang.txt')) else ''
check(lang == 'en' and loads and exe in loads[0], f'« Langue / Language » → English: written, the menu started again ({lang!r}, {loads})')
print('PASS' if not fails else f'{len(fails)} FAILED')
sys.exit(1 if fails else 0)
