#!/usr/bin/env python3
"""The menu's themes on the PC build: « Retro Switch » by default; « Réglages » (−), « Thème du menu » (the first row of the page for
every console) chooses one of /retro-switch/themes/<id>/ (theme.txt: name=…), written in launcher/theme.txt; its consoles' pictures,
logos and backgrounds are shown; Y puts « Retro Switch » back. A theme gone from the card: « Retro Switch » again.

    python tools/launcher/test_themes.py [translated themes]   (folders made by app/themes.py, for the screenshots; else a made one)"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, console, press, shots=None, frames=60):
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    if shots:
        env['RECOMP_SHOT_AT'] = ','.join(str(s) for s in shots)
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    return [line for line in r.stdout.splitlines() if line.startswith('[next load]')], r


def made_theme(folder, name, colour):
    from PIL import Image
    for sub in ('consoles', 'logos', 'backgrounds'):
        os.makedirs(os.path.join(folder, sub))
    for mid in ('snes', 'md'):
        Image.new('RGBA', (180, 120), colour + (255,)).save(os.path.join(folder, 'consoles', mid + '.png'))
        Image.new('RGBA', (360, 60), (255, 255, 255, 255)).save(os.path.join(folder, 'logos', mid + '.png'))
        Image.new('RGB', (1280, 720), colour).save(os.path.join(folder, 'backgrounds', mid + '.jpg'))
    open(os.path.join(folder, 'theme.txt'), 'w', encoding='utf-8').write(f'name={name}\nfrom={name}\n')


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'retro-switch/themes', 'retroarch/cores', 'retro-switch/roms/snes', 'retro-switch/roms/md',
              'retro-switch/roms/psx', 'retro-switch/roms/gba'):
        os.makedirs(os.path.join(card, d))
    for c in ('snes9x', 'genesis_plus_gx', 'pcsx_rearmed', 'mgba'):
        open(os.path.join(card, f'retroarch/cores/{c}_libretro_libnx.nro'), 'w').write('x')
    for f in ('snes/Super Mario World.sfc', 'snes/Super Metroid.sfc', 'snes/Zelda - A Link to the Past.sfc', 'md/Sonic The Hedgehog.md',
              'psx/Final Fantasy VII.cue', 'gba/Golden Sun.gba'):
        open(os.path.join(card, 'retro-switch/roms', f), 'w').write('x')
    given = sys.argv[1] if len(sys.argv) > 1 else None
    if given:
        for n in sorted(os.listdir(given)):
            shutil.copytree(os.path.join(given, n), os.path.join(card, 'retro-switch/themes', n))
    else:
        made_theme(os.path.join(card, 'retro-switch/themes/alpha'), 'Alpha', (200, 40, 40))
        made_theme(os.path.join(card, 'retro-switch/themes/beta'), 'Beta', (40, 40, 200))
    first = sorted(os.listdir(os.path.join(card, 'retro-switch/themes')), key=lambda n: open(
        os.path.join(card, 'retro-switch/themes', n, 'theme.txt'), encoding='utf-8').read().split('\n')[0][5:].lower())[0]
    theme_txt = os.path.join(card, 'retro-switch/launcher/theme.txt')
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    def chosen():
        return open(theme_txt).read().strip() if os.path.exists(theme_txt) else ''

    # by default: none (« Retro Switch »)
    run(card, 'snes', [], shots=[10])
    check(chosen() == '', 'by default, Retro Switch')
    # −, L (the page for every console), the theme's row (its first), right: the first theme by name; B; its pictures, logos and background shown
    got, _ = run(card, 'snes', ['8:minus', '11:l', '14:right', '18:b', '40:a'], shots=[12, 30])
    check(chosen() == first, f'the first theme chosen ({chosen()} for {first})')
    check(got and got[0].endswith('Super Mario World.sfc")'), f'the games as before ({got})')
    run(card, 'md', ['8:rs'], shots=[31])  # (narrow, the theme's)
    run(card, 'md', ['8:rs'])
    # Y on its row: Retro Switch again
    run(card, 'snes', ['8:minus', '11:l', '14:y', '18:b'])
    check(chosen() == '', f'Y: Retro Switch again ({chosen()!r})')
    # a theme taken off the card: Retro Switch
    open(theme_txt, 'w').write('gone\n')
    got, r = run(card, 'snes', ['10:a'], shots=[8])
    check(got and r.returncode == 0, 'a theme gone: the menu as usual')
    print('pictures:', card)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
