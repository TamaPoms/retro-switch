#!/usr/bin/env python3
"""The launcher's two Switch tabs on the PC build: the Switch 1 dumps of SD:/Games/ under « Switch », opening NX2 BreRun SW1
(/switch/nx2-brerun-sw1/), the Switch 2 ones (a .nup, or a [04…] title id) under « Switch 2 », opening NX2 BreRun SW2
(/switch/nx2-brerun/); without SW1 on the card, the Switch tab opens the BreRun there.

    python tools/launcher/test_brerun_tabs.py"""
import os
import shutil
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402
from test_psp_vita import run  # noqa: E402


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'Games', 'switch/nx2-brerun', 'switch/nx2-brerun-sw1'):
        os.makedirs(os.path.join(card, d))
    for f in ('switch/nx2-brerun/nx2-brerun.nro', 'switch/nx2-brerun-sw1/nx2-brerun-sw1.nro',
              'Games/Professor Layton.xci', 'Games/Zelda OoT.nup', 'Games/Mario Kart World [0400000000000000][v0].nsp'):
        open(os.path.join(card, f), 'w').write('x')
    root = card
    sw1 = run(card, 'switch', ['20:a'])
    sw2 = run(card, 'switch2', ['20:a'])
    sw2b = run(card, 'switch2', ['20:right', '26:a'])
    shutil.rmtree(os.path.join(card, 'switch', 'nx2-brerun-sw1'))
    alone = run(card, 'switch', ['20:a'])
    fails = 0
    for ok, what in ((sw1 and sw1[0].endswith(f'"{root}/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro")'), f'a Switch 1 dump: SW1 ({sw1})'),
                     (sw2 and sw2[0].endswith(f'"{root}/switch/nx2-brerun/nx2-brerun.nro")'), f'a Switch 2 dump: SW2 ({sw2})'),
                     (sw2b and sw2b[0].endswith(f'"{root}/switch/nx2-brerun/nx2-brerun.nro")'), f'the other Switch 2 dump: SW2 ({sw2b})'),
                     (alone and alone[0].endswith(f'"{root}/switch/nx2-brerun/nx2-brerun.nro")'), f'no SW1: the usual BreRun ({alone})')):
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
