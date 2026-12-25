#!/usr/bin/env python3
"""The menu's layouts on the PC build: the shelf (the games in their cases, the first and default), the covers' flow, the cartridges
(Skraper's pictures of them, else made), the grid (cases
five by two, a page of ten) and the icons; Y goes to the next, kept in launcher/view.txt (an old « covers » or « icons » kept). The grid:
right one game, R or down ten (the next page), a tap on a case chooses it, a second one starts it.

    python tools/launcher/test_shelf.py [covers dir]   (pictures named after the games, for the screenshots)"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, press, shots=None, frames=60, touch=None):
    for n in os.listdir(os.path.join(card, 'retro-switch', 'launcher')):
        if n.startswith('last_'):
            os.remove(os.path.join(card, 'retro-switch', 'launcher', n))
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write('snes\n')
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    if shots:
        env['RECOMP_SHOT_AT'] = ','.join(str(s) for s in shots)
    if touch:
        env['RECOMP_TOUCH'] = touch
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    got = [line for line in r.stdout.splitlines() if line.startswith('[next load]')]
    return got[0].rsplit('"', 2)[-2].rsplit('/', 1)[-1] if got else None


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'retroarch/cores', 'retro-switch/roms/snes/covers'):
        os.makedirs(os.path.join(card, d))
    open(os.path.join(card, 'retroarch/cores/snes9x_libretro_libnx.nro'), 'w').write('x')
    covers = sys.argv[1] if len(sys.argv) > 1 else None
    names = sorted(os.path.splitext(n)[0] for n in os.listdir(covers)) if covers else [f'Jeu {i:02d}' for i in range(1, 13)]
    for n in names:
        open(os.path.join(card, 'retro-switch/roms/snes', n + '.sfc'), 'w').write('x')
        if covers:
            shutil.copy(os.path.join(covers, n + '.jpg'), os.path.join(card, 'retro-switch/roms/snes/covers', n + '.jpg'))
    view = os.path.join(card, 'retro-switch/launcher/view.txt')
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    got = run(card, ['8:right', '12:right', '30:a'], shots=[28])
    check(not os.path.exists(view) and got == names[2] + '.sfc', f'the shelf by default: right twice, the third ({got})')
    run(card, ['8:y'])
    check(open(view).read().strip() == 'covers', 'Y: the covers next')
    run(card, ['8:y'])
    check(open(view).read().strip() == 'carts', 'Y: the cartridges next')
    run(card, ['8:y'])
    check(open(view).read().strip() == 'grid', 'Y: the grid next')
    got = run(card, ['8:right', '12:r', '30:a'], shots=[28])
    check(got == names[11] + '.sfc', f'the grid: one right, ten further: the second page ({got})')
    # a tap on the third case of the second row (page 1): chosen; a second tap: started
    # (cell 7: x from 348 + 2 x 184, y from 126 + 210: its middle 800, 437)
    got = run(card, [], touch='10:800:437,20:800:437')
    check(got == names[7] + '.sfc', f'a tap on a case of the grid, then again: started ({got})')
    run(card, ['8:y'])
    check(open(view).read().strip() == 'icons', 'Y: the icons next')
    run(card, ['8:y'])
    check(open(view).read().strip() == 'shelf', 'Y: the shelf again')
    print('pictures:', card)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
