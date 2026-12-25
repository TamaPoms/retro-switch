#!/usr/bin/env python3
"""The launcher's « Réglages » (−) on the PC build: buttons pressed by script on a card laid out in a folder, then what it wrote checked.
RetroArch's file keeps its other lines, a core's options go to config/<its name>/<its name>.opt, the emulator chosen to cores.txt, Y puts
a setting back to its default.

    python tools/launcher/test_settings.py"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402


def main():
    build_launcher.build(host=True)
    exe = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')
    card = tempfile.mkdtemp()
    for d in ('retroarch/cores', 'retro-switch/roms/nds', 'retro-switch/launcher'):
        os.makedirs(os.path.join(card, d))
    for c in ('melonds', 'desmume'):
        open(os.path.join(card, 'retroarch', 'cores', f'{c}_libretro_libnx.nro'), 'w').close()
    open(os.path.join(card, 'retro-switch', 'roms', 'nds', 'Mario Kart DS.nds'), 'w').write('x')
    open(os.path.join(card, 'retroarch', 'retroarch.cfg'), 'w').write('video_driver = "vulkan"\nfps_show = "false"\n')
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write('nds\n')
    # − opens the DS's page: emulator → melonDS, threaded renderer → yes, JIT → no then Y (default); R: every console's page,
    # its 15th row (FPS, after « Thème du menu », « Ordre des jeux », « FTP », the two of the music and « Langue ») → yes
    press = ['30:minus', '40:right', '50:down', '52:right', '60:down', '62:a', '70:y', '80:r']
    press += [f'{90 + 2 * i}:down' for i in range(14)] + ['122:a', '136:b']
    env = dict(os.environ, RECOMP_FRAMES='160', RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    subprocess.run([exe, card], env=env, cwd=card, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    opt = open(os.path.join(card, 'retroarch', 'config', 'melonDS', 'melonDS.opt')).read()
    cfg = open(os.path.join(card, 'retroarch', 'retroarch.cfg')).read()
    cores = open(os.path.join(card, 'retro-switch', 'cores.txt')).read()
    # the menu's own rows: the games' order by year, the FTP off (launcher/sort.txt, ftp.txt); Y: the order by name again
    press = ['10:minus', '16:r', '20:down', '24:right', '28:down', '32:right', '40:b']
    env = dict(os.environ, RECOMP_FRAMES='50', RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    subprocess.run([exe, card], env=env, cwd=card, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    launcher = os.path.join(card, 'retro-switch', 'launcher')
    sort1, ftp1 = (open(os.path.join(launcher, n)).read().strip() for n in ('sort.txt', 'ftp.txt'))
    env['RECOMP_PRESS'] = '10:minus,16:r,20:down,24:y,40:b'
    subprocess.run([exe, card], env=env, cwd=card, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    sort2 = open(os.path.join(launcher, 'sort.txt')).read().strip()
    fails = 0
    for ok, what in ((sort1 == 'year' and ftp1 == 'off' and sort2 == 'name',
                      f"the menu's rows: the order by year, the FTP off, Y: by name again ({sort1}, {ftp1}, {sort2})"),
                     (opt == 'melonds_threaded_renderer = "enabled"\n', f'a core option written, one put back to its default ({opt!r})'),
                     (cfg == 'video_driver = "vulkan"\nfps_show = "true"\n', f"RetroArch's file: the line changed in place, the others kept ({cfg!r})"),
                     (cores.strip().endswith('nds = ' + card + '/retroarch/cores/melonds_libretro_libnx.nro'), f'the emulator chosen ({cores!r})')):
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
