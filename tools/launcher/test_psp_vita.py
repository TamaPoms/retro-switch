#!/usr/bin/env python3
"""The launcher's PSP and PS Vita tabs on the PC build, on a card laid out in a folder: PPSSPP given the game's path, Vita3K the title id
of a game it installed (its name read in its param.sfo), and the packages not installed yet as one entry that opens Vita3K alone.

    python tools/launcher/test_psp_vita.py"""
import os
import struct
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402


def sfo(title):
    """a param.sfo (PSF) with TITLE and TITLE_ID"""
    entries = [('TITLE', title.encode() + b'\0'), ('TITLE_ID', b'PCSB00245\0')]
    keys = b''.join(k.encode() + b'\0' for k, _ in entries)
    keys += b'\0' * (-len(keys) % 4)
    data, table, ko, do = b'', b'', 0, 0
    for k, v in entries:
        size = (len(v) + 3) // 4 * 4
        table += struct.pack('<HHIII', ko, 0x0204, len(v), size, do)
        ko += len(k) + 1
        data += v.ljust(size, b'\0')
        do += size
    key_start = 20 + len(table)
    return b'\0PSF' + struct.pack('<IIII', 0x101, key_start, key_start + len(keys), len(entries)) + table + keys + data


def run(card, console, press):
    exe = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    env = dict(os.environ, RECOMP_FRAMES='80', RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    r = subprocess.run([exe, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    return [line for line in r.stdout.splitlines() if line.startswith('[next load]')]


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'switch/ppsspp-nx/games', 'switch/vita3k/install', 'switch/vita3k/vita/ux0/app/PCSB00245/sce_sys'):
        os.makedirs(os.path.join(card, d))
    open(os.path.join(card, 'switch', 'ppsspp-nx', 'PPSSPP.nro'), 'w').write('x')
    open(os.path.join(card, 'switch', 'ppsspp-nx', 'games', 'Daxter (Europe).iso'), 'w').write('x')
    open(os.path.join(card, 'switch', 'vita3k', 'Vita3K.nro'), 'w').write('x')
    open(os.path.join(card, 'switch', 'vita3k', 'vita', 'ux0', 'app', 'PCSB00245', 'sce_sys', 'param.sfo'), 'wb').write(sfo('Persona 4 Golden'))
    open(os.path.join(card, 'switch', 'vita3k', 'install', 'Gravity Rush.vpk'), 'w').write('x')
    psp = run(card, 'psp', ['20:a'])
    vita = run(card, 'vita', ['20:a'])  # (the installed game, by its name, before the entry « Installer 1 jeu »)
    pending = run(card, 'vita', ['20:right', '26:a'])
    root = card
    fails = 0
    for ok, what in ((psp and psp[0].endswith(f'"{root}/switch/ppsspp-nx/PPSSPP.nro" "{root}/switch/ppsspp-nx/games/Daxter (Europe).iso")'),
                      f'PPSSPP given the game ({psp})'),
                     (vita and vita[0].endswith(f'"{root}/switch/vita3k/Vita3K.nro" -g PCSB00245)'), f'Vita3K given the installed game ({vita})'),
                     (pending and pending[0].endswith(f'"{root}/switch/vita3k/Vita3K.nro")'), f'the packages to install: Vita3K alone ({pending})')):
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
