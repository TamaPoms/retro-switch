#!/usr/bin/env python3
"""« Direct » on the PC build (after the player's Retro Switch Direct): with NX2 BreRun (triches) chosen for the Switch 2 tab, A gives it
the .nup at once (--nup=<its path in hex> room=<the game's loader.cfg's, else 384>); with NX2 Flow chosen for the Switch tab, its game
loader is given the .nsp or .xci (menu= the launcher); A + X, or a <dump>.menu file, opens the launcher's menu as before; without
nx2-game.nro, NX2 Flow is opened alone.

    python tools/launcher/test_direct.py"""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402
from test_psp_vita import run  # noqa: E402


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'Games', 'switch/nx2-brerun/contents/0400486024DEC000', 'switch/nx2-flow'):
        os.makedirs(os.path.join(card, d))
    zelda = 'Games/Zelda OoT [0400486024DEC000].nup'
    for f in ('switch/nx2-brerun/nx2-brerun.nro', 'switch/nx2-brerun/nx2-brerun-triches.nro', 'switch/nx2-flow/nx2-flow.nro',
              'switch/nx2-flow/nx2-game.nro', zelda, 'Games/Animal Crossing [01006F8002326000].nsp'):
        open(os.path.join(card, f), 'w').write('x')
    open(os.path.join(card, 'switch/nx2-brerun/contents/0400486024DEC000/loader.cfg'), 'w').write('slot=1\nroom=768\nexefs=auto\n')
    open(os.path.join(card, 'retro-switch/cores.txt'), 'w').write(
        f'switch2 = {card}/switch/nx2-brerun/nx2-brerun-triches.nro\nswitch = {card}/switch/nx2-flow/nx2-flow.nro\n')
    brerun = f'{card}/switch/nx2-brerun/nx2-brerun-triches.nro'
    hexed = (card + '/' + zelda).encode('utf-8').hex()
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    got = run(card, 'switch2', ['20:a'])
    check(got and got[0].endswith(f'("{brerun}" --nup={hexed} room=768)'), f'a Switch 2 dump: BreRun (triches) given it, its loader room ({got})')
    got = run(card, 'switch2', ['20:a', '20:x'])
    check(got and got[0].endswith(f'("{brerun}")'), f'A + X: BreRun opened alone, its menu ({got})')
    open(os.path.join(card, zelda + '.menu'), 'w').write('')
    got = run(card, 'switch2', ['20:a'])
    check(got and got[0].endswith(f'("{brerun}")'), f'a .menu file beside the dump: its menu ({got})')
    os.remove(os.path.join(card, zelda + '.menu'))
    os.remove(os.path.join(card, 'switch/nx2-brerun/contents/0400486024DEC000/loader.cfg'))
    got = run(card, 'switch2', ['20:a'])
    check(got and got[0].endswith(f'--nup={hexed} room=384)'), f"no loader.cfg: BreRun's first room, 384 ({got})")
    flow = f'{card}/switch/nx2-flow/nx2-game.nro'
    got = run(card, 'switch', ['20:a'])  # (menu= only for a launcher that is an .nro: on the console, not this PC build)
    check(got and got[0].endswith(f'("{flow}" "{card}/Games/Animal Crossing [01006F8002326000].nsp")'),
          f"a Switch dump: NX2 Flow's game loader given it ({got})")
    os.remove(os.path.join(card, 'switch/nx2-flow/nx2-game.nro'))
    got = run(card, 'switch', ['20:a'])
    check(got and got[0].endswith(f'("{card}/switch/nx2-flow/nx2-flow.nro")'), f'no nx2-game.nro: NX2 Flow opened alone ({got})')
    print('PASS' if not fails else f'{fails} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
