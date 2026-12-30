#!/usr/bin/env python3
"""The USB drive in the launcher's PC build (a folder as the drive: RS_USB_DIR): a game on the drive listed with the USB mark, not
started (said why), brought back to the card by R on its page (copied, read back, taken off the drive); a game of the card sent to the
drive the same way, a ROM's .m3u with its discs; usb.txt (what the PC app reads) listing what's on the drive.

    python tools/launcher/test_usb_store.py"""
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402


def run(card, usb, console, press, frames=160, shots=''):
    exe = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press), RS_USB_DIR=usb,
               RECOMP_SHOT_AT=shots)
    r = subprocess.run([exe, card], env=env, cwd=card, capture_output=True, text=True, timeout=180)
    return [line for line in r.stdout.splitlines() if line.startswith('[next load]')]


def main():
    build_launcher.build(host=True)
    card, usb = tempfile.mkdtemp(), tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'Games', 'switch/nx2-brerun', 'retro-switch/roms/psx'):
        os.makedirs(os.path.join(card, d))
    os.makedirs(os.path.join(usb, 'Games'))
    open(os.path.join(card, 'switch/nx2-brerun/nx2-brerun.nro'), 'w').write('x')
    big = os.urandom(3 << 20)
    open(os.path.join(usb, 'Games', 'Mario Kart.nup'), 'wb').write(big)
    open(os.path.join(card, 'Games', 'Zelda.nup'), 'wb').write(b'z' * 1000)
    # (a disc game: its .m3u and its discs, each a .cue with its .bin)
    psx = os.path.join(card, 'retro-switch/roms/psx')
    for n in (1, 2):
        open(os.path.join(psx, f'Dragoon (Disc {n}).cue'), 'w').write(f'FILE "Dragoon (Disc {n}).bin" BINARY\n  TRACK 01 MODE2/2352\n')
        open(os.path.join(psx, f'Dragoon (Disc {n}).bin'), 'wb').write(bytes([n]) * 2352)
    open(os.path.join(psx, 'Dragoon.m3u'), 'w').write('Dragoon (Disc 1).cue\nDragoon (Disc 2).cue\n')

    started = run(card, usb, 'switch2', ['20:a'], frames=40)  # (Mario Kart first: on the drive, not started)
    listed = open(os.path.join(card, 'retro-switch/launcher/usb.txt')).read() if os.path.isfile(os.path.join(card, 'retro-switch/launcher/usb.txt')) else ''
    run(card, usb, 'switch2', ['20:x', '30:r', '40:a', '120:a'], frames=150, shots='35')  # (its page, R, A: back to the card)
    back = os.path.isfile(os.path.join(card, 'Games', 'Mario Kart.nup')) and open(os.path.join(card, 'Games', 'Mario Kart.nup'), 'rb').read() == big \
        and not os.path.exists(os.path.join(usb, 'Games', 'Mario Kart.nup'))
    run(card, usb, 'switch2', ['20:right', '26:x', '36:r', '46:a', '120:a'], frames=150)  # (Zelda: onto the drive)
    sent = os.path.isfile(os.path.join(usb, 'Games', 'Zelda.nup')) and not os.path.exists(os.path.join(card, 'Games', 'Zelda.nup'))
    listed2 = open(os.path.join(card, 'retro-switch/launcher/usb.txt')).read()
    run(card, usb, 'psx', ['20:x', '30:r', '40:a', '120:a'], frames=150)  # (the disc game: all its files)
    discs = sorted(os.listdir(os.path.join(usb, 'retro-switch/roms/psx'))) if os.path.isdir(os.path.join(usb, 'retro-switch/roms/psx')) else []
    left = sorted(os.listdir(psx))
    fails = 0
    for ok, what in ((not started, f'a game on the drive is not started ({started})'),
                     (listed.strip() == '/Games/Mario Kart.nup', f'usb.txt lists what is on the drive ({listed!r})'),
                     (back, 'R, A on its page: back on the card, the same bytes, gone from the drive'),
                     (sent and listed2.strip() == '/Games/Zelda.nup', f'a game of the card onto the drive, usb.txt says so ({listed2!r})'),
                     (discs == ['Dragoon (Disc 1).bin', 'Dragoon (Disc 1).cue', 'Dragoon (Disc 2).bin', 'Dragoon (Disc 2).cue', 'Dragoon.m3u']
                      and left == [], f'a .m3u with its discs and their tracks moved whole ({discs}, left {left})')):
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok
    shot = os.path.join(card, 'switch_at35.ppm')
    if os.path.isfile(shot):
        shutil.copyfile(shot, '/tmp/usb_panel.ppm')
    shutil.rmtree(card, ignore_errors=True)
    shutil.rmtree(usb, ignore_errors=True)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
