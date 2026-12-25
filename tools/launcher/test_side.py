#!/usr/bin/env python3
"""The launcher's screen on the PC build: the consoles in a column at the left (their pictures from launcher/consoles/, the logo
above), the games beside them. ZL and ZR go from console to console, L R up and down ten games further, a tap on a console in the
column shows it, the left stick's click searches every console (its tab; kept as a collection from « Collections »).

    python tools/launcher/test_side.py [pictures dir]   (pictures: <id>.png to put in launcher/consoles/, for the screenshots)"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, console, press, typed=None, shots=None, frames=60):
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    for n in os.listdir(os.path.join(card, 'retro-switch', 'launcher')):  # (the last game played comes first: none, to count from the first)
        if n.startswith('last_'):
            os.remove(os.path.join(card, 'retro-switch', 'launcher', n))
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    if typed is not None:
        env['RECOMP_KEYBOARD'] = '|'.join(typed)
    if shots:
        env['RECOMP_SHOT_AT'] = ','.join(str(s) for s in shots)
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    return [line for line in r.stdout.splitlines() if line.startswith('[next load]')], r


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher/consoles', 'retroarch/cores', 'retro-switch/roms/nes', 'retro-switch/roms/snes', 'retro-switch/roms/md',
              'retro-switch/roms/gb', 'retro-switch/roms/psx'):
        os.makedirs(os.path.join(card, d))
    for c in ('mesen', 'snes9x', 'genesis_plus_gx', 'gambatte', 'pcsx_rearmed'):
        open(os.path.join(card, f'retroarch/cores/{c}_libretro_libnx.nro'), 'w').write('x')
    nes = [f'Jeu NES {i:02d}.nes' for i in range(1, 26)]
    for f in nes:
        open(os.path.join(card, 'retro-switch/roms/nes', f), 'w').write('x')
    for f in ('snes/Super Mario World.sfc', 'snes/Zelda - A Link to the Past.sfc', 'snes/Super Metroid.sfc', 'md/Sonic The Hedgehog.md',
              'md/Streets of Rage 2.md', 'gb/Super Mario Land.gb', 'gb/Tetris.gb', 'psx/Final Fantasy VII.cue'):
        open(os.path.join(card, 'retro-switch/roms', f), 'w').write('x')
    pictures = sys.argv[1] if len(sys.argv) > 1 else None
    if pictures:
        for n in os.listdir(pictures):
            shutil.copy(os.path.join(pictures, n), os.path.join(card, 'retro-switch/launcher/consoles', n))
    root = card
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    def game(lines):
        return lines[0].rsplit('"', 2)[-2].rsplit('/', 1)[-1] if lines else None

    # the order of the column: 3DS, Game Boy, NES, Super Nintendo, Mega Drive, PlayStation (systems()'s, those with games)
    # ZR twice from the Game Boy: the Super Nintendo; its first game
    got, r = run(card, 'gb', ['8:zr', '14:zr', '24:a'], shots=[20])
    check(game(got) == 'Super Mario World.sfc', f'ZR twice: two consoles further ({got})')
    got, _ = run(card, 'snes', ['8:zl', '14:a'])
    check(game(got) == 'Jeu NES 01.nes', f'ZL: the console before ({got})')
    # ten games further: R, down; back: L, up; right one more
    got, _ = run(card, 'nes', ['8:r', '12:down', '16:right', '20:a'], shots=[19])
    check(game(got) == 'Jeu NES 22.nes', f'R and down: ten games further each ({got})')
    got, _ = run(card, 'nes', ['8:r', '12:r', '16:r', '20:l', '24:a'])
    check(game(got) == 'Jeu NES 15.nes', f'L: ten back, the last game the furthest R goes ({got})')
    # a tap in the column: the Mega Drive's row (the fifth: rows of 68 from 172, no scroll with six consoles)
    os.environ['RECOMP_TOUCH'] = '8:150:' + str(172 + 4 * 68 + 30)
    got, _ = run(card, 'nes', ['20:a'])
    del os.environ['RECOMP_TOUCH']
    check(game(got) == 'Sonic The Hedgehog.md', f'a tap on a console in the column ({got})')
    # the left stick's click: a search on every console, its tab shown; A its first game (by title: Super Mario Land, then World)
    got, _ = run(card, 'nes', ['8:ls', '20:a'], ['mario'], shots=[16])
    check(game(got) == 'Super Mario Land.gb', f'a search: its tab, every console\'s games ({got})')
    got, _ = run(card, 'nes', ['8:ls', '14:right', '20:a'], ['mario'])
    check(game(got) == 'Super Mario World.sfc', f'its second game, another console\'s ({got})')
    # kept as a collection: B, « Garder la recherche comme collection » (the first row), its tab shown when the page closes
    run(card, 'nes', ['8:ls', '14:b', '20:a', '26:b', '32:b'], ['zelda'], shots=[24])
    text = open(os.path.join(card, 'retro-switch/launcher/collections.txt'), encoding='utf-8').read()
    check('[Zelda]' in text and 'cherche = zelda' in text, f'the search kept as a collection ({text!r})')
    got, _ = run(card, 'collection_zelda', ['10:a'], shots=[8])
    check(game(got) == 'Zelda - A Link to the Past.sfc', f'its tab, in the column ({got})')
    # the right stick's click: the column narrow (pictures alone, the square logo), kept for the next time; a tap on a picture there
    got, _ = run(card, 'snes', ['8:rs', '20:a'], shots=[16])
    column = open(os.path.join(card, 'retro-switch/launcher/column.txt')).read().strip()
    check(column == 'narrow' and game(got) == 'Super Mario World.sfc', f'RS: the column narrow, kept ({column}, {got})')
    os.environ['RECOMP_TOUCH'] = '8:56:' + str(172 + 4 * 68 + 30)
    got, _ = run(card, 'nes', ['20:a'], shots=[18])
    del os.environ['RECOMP_TOUCH']
    check(game(got) == 'Sonic The Hedgehog.md', f'a tap on a picture of the narrow column ({got})')
    run(card, 'nes', ['8:rs'])
    column = open(os.path.join(card, 'retro-switch/launcher/column.txt')).read().strip()
    check(column == 'full', f'RS again: the names back ({column})')
    print('pictures:', card)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
