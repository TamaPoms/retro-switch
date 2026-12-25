#!/usr/bin/env python3
"""The menu's background music on the PC build: the tracks for every console (music/all/) on a tab that has none of its own, a
console's own (music/<id>/) on its tab, one after the other (a .wav, an .mp3, an .ogg, decoded and queued), none once « Réglages »
turned it off.

    python tools/launcher/test_music.py <folder with a.wav, b.mp3, c.ogg>"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, console, press, frames):
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    log = os.path.join(card, 'pushed.txt')
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press), RECOMP_AUDIO_LOG=log)
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=180)
    tracks = [os.path.relpath(line.split(' ', 1)[1], card) for line in r.stdout.splitlines() if line.startswith('[music] ')]
    return tracks, int(open(log).read()) if os.path.isfile(log) else 0


def main():
    build_launcher.build(host=True)
    src = sys.argv[1]
    card = tempfile.mkdtemp()
    for d in ('retroarch/cores', 'retro-switch/roms/gb', 'retro-switch/roms/snes', 'retro-switch/launcher', 'retro-switch/music/all',
              'retro-switch/music/snes'):
        os.makedirs(os.path.join(card, d))
    for c in ('gambatte', 'snes9x'):
        open(os.path.join(card, 'retroarch', 'cores', f'{c}_libretro_libnx.nro'), 'w').close()
    open(os.path.join(card, 'retro-switch/roms/gb/Tetris.gb'), 'w').write('x')
    open(os.path.join(card, 'retro-switch/roms/snes/Zelda.sfc'), 'w').write('x')
    shutil.copy(os.path.join(src, 'a.wav'), os.path.join(card, 'retro-switch/music/all/a.wav'))
    shutil.copy(os.path.join(src, 'c.ogg'), os.path.join(card, 'retro-switch/music/all/c.ogg'))
    shutil.copy(os.path.join(src, 'b.mp3'), os.path.join(card, 'retro-switch/music/snes/b.mp3'))
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    # the Game Boy's tab: all's (3 s of a.wav: 180 frames at 60 a second, then c.ogg)
    tracks, pushed = run(card, 'gb', [], 260)
    check(tracks[:2] == ['retro-switch/music/all/a.wav', 'retro-switch/music/all/c.ogg'] and pushed > 48000 * 3,
          f"every console's tracks on a tab without its own, one after the other ({tracks}, {pushed} frames)")
    tracks, pushed = run(card, 'snes', [], 60)
    check(tracks[:1] == ['retro-switch/music/snes/b.mp3'] and pushed > 20000, f"the SNES's own on its tab ({tracks}, {pushed})")
    open(os.path.join(card, 'retro-switch/launcher/music.txt'), 'w').write('off\n')
    tracks, pushed = run(card, 'snes', [], 60)
    check(pushed == 0, f'none when turned off ({pushed})')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
