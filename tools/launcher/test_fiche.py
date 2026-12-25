#!/usr/bin/env python3
"""The game's page on the PC build (X on a game): what Skraper's info says of it, its box turned over (Y), another game (left,
right), A starts the one shown, B back to the list; X there opens its manual (notices/<ROM>/, the PC app's pages), B back to the page.

    python tools/launcher/test_fiche.py [Skraper's files made by app/extras.py, a console's folder]   (for the screenshots)"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, press, shots=None, frames=70):
    for n in os.listdir(os.path.join(card, 'retro-switch', 'launcher')):
        if n.startswith('last_'):
            os.remove(os.path.join(card, 'retro-switch', 'launcher', n))
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write('snes\n')
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    if shots:
        env['RECOMP_SHOT_AT'] = ','.join(str(s) for s in shots)
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    got = [line for line in r.stdout.splitlines() if line.startswith('[next load]')]
    return got[0].rsplit('"', 2)[-2].rsplit('/', 1)[-1] if got else None


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    snes = os.path.join(card, 'retro-switch/roms/snes')
    for d in ('retro-switch/launcher', 'retroarch/cores'):
        os.makedirs(os.path.join(card, d))
    open(os.path.join(card, 'retroarch/cores/snes9x_libretro_libnx.nro'), 'w').write('x')
    given = sys.argv[1] if len(sys.argv) > 1 else None
    if given:
        shutil.copytree(given, snes, ignore=shutil.ignore_patterns('media', 'gamelist.xml'))
    else:
        os.makedirs(os.path.join(snes, 'info'))
        for n in ('Aladdin', 'F-Zero (USA)', 'Mega Man X'):
            open(os.path.join(snes, n + '.sfc'), 'w').write('x')
        with open(os.path.join(snes, 'info', 'F-Zero (USA).txt'), 'w', encoding='utf-8') as f:
            f.write('name=F-Zero\nyear=1990\ngenre=Course\nplayers=1\ndesc\nCourse futuriste.\n')
        os.makedirs(os.path.join(snes, 'notices', 'F-Zero (USA)'))
        for k in (1, 2):  # (no « done »: an older app's sending, its pages counted)
            open(os.path.join(snes, 'notices', 'F-Zero (USA)', f'{k:03d}.jpg'), 'w').write('x')
    games = sorted(n for n in os.listdir(snes) if n.endswith('.sfc'))
    fz = games.index('F-Zero (USA).sfc')
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    to_fz = [f'{4 + 2 * k}:right' for k in range(fz)]
    got = run(card, to_fz + ['20:x', '30:y', '50:a'], shots=[28, 46])
    check(got == 'F-Zero (USA).sfc', f'X: its page, Y turns its box, A starts it ({got})')
    got = run(card, to_fz + ['20:x', '26:right', '32:a'])
    check(got == games[fz + 1], f'right on the page: the next game, A starts it ({got})')
    got = run(card, to_fz + ['20:x', '26:b', '30:left', '36:a'])
    check(got == games[fz - 1], f'B: back to the list, where the game was ({got})')
    got = run(card, to_fz + ['20:x', '26:x', '32:right', '36:y', '42:b', '50:a'], shots=[40])
    check(got == 'F-Zero (USA).sfc', f'X on the page: its manual, B back to the page, A starts it ({got})')
    got = run(card, to_fz + ['20:x', '26:left', '30:x', '36:a'])
    check(got == games[fz - 1], f'a game without a manual: X does nothing there ({got})')
    print('pictures:', card)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
