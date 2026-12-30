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


def run(card, usb, console, press, frames=160, shots='', drive='TEST0001'):
    exe = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    last = os.path.join(card, 'retro-switch', 'launcher', f'last_{console}.txt')
    if os.path.exists(last):
        os.remove(last)  # (the list from its first game each time)
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press), RS_USB_DIR=usb or '/nonexistent', RS_USB_ID=drive,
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
    open(os.path.join(usb, 'Games', 'Zelda TotK [0400F2C0115B6001][v0].nup'), 'wb').write(b't' * 1000)
    # (a disc game: its .m3u and its discs, each a .cue with its .bin)
    psx = os.path.join(card, 'retro-switch/roms/psx')
    for n in (1, 2):
        open(os.path.join(psx, f'Dragoon (Disc {n}).cue'), 'w').write(f'FILE "Dragoon (Disc {n}).bin" BINARY\n  TRACK 01 MODE2/2352\n')
        open(os.path.join(psx, f'Dragoon (Disc {n}).bin'), 'wb').write(bytes([n]) * 2352)
    open(os.path.join(psx, 'Dragoon.m3u'), 'w').write('Dragoon (Disc 1).cue\nDragoon (Disc 2).cue\n')

    started = run(card, usb, 'switch2', ['20:a'], frames=40)  # (Mario Kart first: on the drive, not started)
    lst = os.path.join(card, 'retro-switch/launcher/usb.txt')
    listed = open(lst).read() if os.path.isfile(lst) else ''
    drive1 = open(os.path.join(card, 'retro-switch/launcher/usb/TEST0001.name')).read().strip() if os.path.isfile(
        os.path.join(card, 'retro-switch/launcher/usb/TEST0001.name')) else ''
    # (from the drive: the Switch 2 dump with its title id given to BreRun as its usb:/ path)
    from_usb = run(card, usb, 'switch2', ['20:right', '24:right', '30:a'], frames=44)
    want = 'usb:/0400f2c0115b6001/Games/Zelda TotK [0400F2C0115B6001][v0].nup'.encode().hex()
    # (the drive unplugged: its games still listed, as last seen; not started)
    gone = run(card, '', 'switch2', ['20:a'], frames=40, shots='30')
    listed_gone = open(lst).read()
    run(card, usb, 'switch2', ['20:x', '30:r', '40:a', '120:a'], frames=150, shots='35')  # (its page, R, A: back to the card)
    back = os.path.isfile(os.path.join(card, 'Games', 'Mario Kart.nup')) and open(os.path.join(card, 'Games', 'Mario Kart.nup'), 'rb').read() == big \
        and not os.path.exists(os.path.join(usb, 'Games', 'Mario Kart.nup'))
    run(card, usb, 'switch2', ['20:right', '26:x', '36:r', '46:a', '120:a'], frames=150)  # (Zelda: onto the drive)
    sent = os.path.isfile(os.path.join(usb, 'Games', 'Zelda.nup')) and not os.path.exists(os.path.join(card, 'Games', 'Zelda.nup'))
    listed2 = open(os.path.join(card, 'retro-switch/launcher/usb.txt')).read()
    open(os.path.join(card, 'retro-switch/launcher/usb_verify.txt'), 'w').write('off\n')  # (Réglages: fast copies)
    run(card, usb, 'psx', ['20:x', '30:r', '40:a', '120:a'], frames=150)  # (the disc game: all its files, copied without reading back)
    discs = sorted(os.listdir(os.path.join(usb, 'retro-switch/roms/psx'))) if os.path.isdir(os.path.join(usb, 'retro-switch/roms/psx')) else []
    left = sorted(os.listdir(psx))
    fails = 0
    # (a second drive: its own name, colour and mark)
    usb2 = tempfile.mkdtemp()
    os.makedirs(os.path.join(usb2, 'Games'))
    open(os.path.join(usb2, 'Games', 'Metroid.nup'), 'wb').write(b'm' * 100)
    run(card, usb2, 'switch2', [], frames=20, drive='TEST0002')
    d2 = os.path.join(card, 'retro-switch/launcher/usb/TEST0002')
    second = [open(d2 + e).read().strip() for e in ('.name', '.color', '.mark')] if os.path.isfile(d2 + '.name') else []
    both = open(lst).read()
    shutil.rmtree(usb2, ignore_errors=True)
    for ok, what in ((not started, f'a game on the drive (no title id in its name) is not started ({started})'),
                     ('/Games/Mario Kart.nup\tDisque 1' in listed and drive1 == 'Disque 1', f'usb.txt lists what is on the drive, with its name ({listed!r})'),
                     (len(from_usb) == 1 and '--nup=' + want in from_usb[0], f'a Switch 2 dump started from the drive by BreRun ({from_usb})'),
                     (not gone and '/Games/Mario Kart.nup' in listed_gone, 'the drive unplugged: its games still known, not started'),
                     (second == ['Disque 2', 'red', '2'] and 'Metroid.nup\tDisque 2' in both and 'Zelda.nup\tDisque 1' in both,
                      f'a second drive: its own name, colour and mark, both drives\' games listed ({second}, {both!r})'),
                     (back, 'R, A on its page: back on the card, the same bytes, gone from the drive'),
                     (sent and '/Games/Zelda.nup\tDisque 1' in listed2, f'a game of the card onto the drive, usb.txt says so ({listed2!r})'),
                     (discs == ['Dragoon (Disc 1).bin', 'Dragoon (Disc 1).cue', 'Dragoon (Disc 2).bin', 'Dragoon (Disc 2).cue', 'Dragoon.m3u']
                      and left == [], f'a .m3u with its discs and their tracks moved whole ({discs}, left {left})')):
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok
    for at, to in (('35', '/tmp/usb_panel.ppm'), ('30', '/tmp/usb_gone.ppm')):
        if os.path.isfile(os.path.join(card, f'switch_at{at}.ppm')):
            shutil.copyfile(os.path.join(card, f'switch_at{at}.ppm'), to)
    shutil.rmtree(card, ignore_errors=True)
    shutil.rmtree(usb, ignore_errors=True)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
