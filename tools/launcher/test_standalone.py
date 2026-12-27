#!/usr/bin/env python3
"""The emulators of their own on the PC build: melonDS NX2 chosen for the DS in « Réglages » (Émulateur), then the game started in it
(its path after the .nro's); SW2SNES opened alone (it can't be given a game); the Wii U's games started in Cemu NX2; M.U.G.E.N's entry
(its characters and stages counted) opening Mugen-NX2; the Switch 2 dumps opened by NX2 BreRun, then by N Launcher once chosen (its
library put on SD:/Games, its update check off, the rest of its menu.cfg kept); the « Portages » tab: Dusklight started on the disc beside
it, and with none, opened alone; the ports the PC app lists in ports.txt, opened alone.

    python tools/launcher/test_standalone.py"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, console, press, frames=80):
    launcher = os.path.join(card, 'retro-switch', 'launcher')
    for n in os.listdir(launcher):
        if n.startswith('last_'):
            os.remove(os.path.join(launcher, n))
    open(os.path.join(launcher, 'console.txt'), 'w').write(console + '\n')
    env = dict(os.environ, RECOMP_FRAMES=str(frames), RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    return [line for line in r.stdout.splitlines() if line.startswith('[next load]')]


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retroarch/cores', 'retro-switch/roms/nds', 'retro-switch/roms/snes', 'retro-switch/launcher', 'switch/melonDS-NX2',
              'switch/sw2snes', 'switch/cemu/games', 'Games', 'switch/nx2-brerun', 'switch/n-launcher', 'switch/Mugen-NX2/chars/Ryu', 'switch/Mugen-NX2/chars/Ken', 'switch/Mugen-NX2/stages'):
        os.makedirs(os.path.join(card, d))
    for c in ('melonds', 'snes9x'):
        open(os.path.join(card, 'retroarch', 'cores', f'{c}_libretro_libnx.nro'), 'w').close()
    for p in ('switch/melonDS-NX2/melonDS-NX2.nro', 'switch/sw2snes/sw2snes.nro', 'switch/cemu/cemu.nro', 'switch/Mugen-NX2/Mugen-NX2.nro',
              'switch/Mugen-NX2/stages/kfm.def', 'retro-switch/roms/nds/Mario Kart DS.nds', 'retro-switch/roms/snes/Zelda.sfc',
              'switch/cemu/games/Zelda BotW.wua', 'Games/Super Mario Bros Wonder.nup', 'switch/nx2-brerun/nx2-brerun.nro',
              'switch/n-launcher/n-launcher.nro'):
        open(os.path.join(card, p), 'w').write('x')
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    got = run(card, 'nds', ['20:a'])
    check(got and 'melonds_libretro_libnx.nro' in got[0], f'the DS by RetroArch first ({got})')
    # − (the DS's page), right twice on « Émulateur »: melonds → desmume (absent: not listed) → melonDS NX2, B, then A
    run(card, 'nds', ['20:minus', '30:right', '34:right', '44:b'])
    cores = open(os.path.join(card, 'retro-switch', 'cores.txt')).read()
    got = run(card, 'nds', ['20:a'])
    check('melonDS-NX2.nro' in cores and got and '/switch/melonDS-NX2/melonDS-NX2.nro"' in got[0] and 'Mario Kart DS.nds"' in got[0],
          f'melonDS NX2 chosen in « Réglages », the game started in it ({cores.strip()!r}, {got})')
    run(card, 'snes', ['20:minus', '30:right', '34:right', '44:b'])
    got = run(card, 'snes', ['20:a'])
    settings = open(os.path.join(card, 'switch', 'sw2snes', 'settings.json')).read()
    open(os.path.join(card, 'switch', 'sw2snes', 'settings.json'), 'w').write('{"volume": 80, "romDir": "sdmc:/roms/snes", "x": 1}')
    run(card, 'snes', ['20:a'])
    settings2 = open(os.path.join(card, 'switch', 'sw2snes', 'settings.json')).read()
    check(got and got[0].endswith('("' + card + '/switch/sw2snes/sw2snes.nro")') and
          settings == '{"romDir":"' + card + '/retro-switch/roms/snes"}\n' and settings2 == '{"volume": 80, "romDir": "' + card +
          '/retro-switch/roms/snes", "x": 1}', f'SW2SNES opened alone, on the SNES folder ({got}, {settings!r}, {settings2!r})')
    got = run(card, 'wiiu', ['20:a'])
    check(got and '/switch/cemu/cemu.nro" "' in got[0] and 'Zelda BotW.wua"' in got[0], f"a Wii U game started in Cemu NX2 ({got})")
    got = run(card, 'mugen', ['20:a'])
    check(got and got[0].endswith('/switch/Mugen-NX2/Mugen-NX2.nro")'), f"M.U.G.E.N's entry: Mugen-NX2 opened ({got})")
    got = run(card, 'switch2', ['20:a'])
    check(got and got[0].endswith('/switch/nx2-brerun/nx2-brerun.nro")'), f'a Switch 2 dump: NX2 BreRun opened ({got})')
    open(os.path.join(card, 'switch', 'n-launcher', 'menu.cfg'), 'w').write('language=en\ngames=/switch/n-launcher/input\n')
    run(card, 'switch2', ['20:minus', '30:right', '44:b'])  # (− on the Switch 2's tab, « Lanceur » → N Launcher)
    got = run(card, 'switch2', ['20:a'])
    cfg = open(os.path.join(card, 'switch', 'n-launcher', 'menu.cfg')).read()
    check(got and got[0].endswith('("' + card + '/switch/n-launcher/n-launcher.nro")') and
          cfg == 'language=en\ngames=/Games\ncheck_updates=0\n', f'N Launcher chosen: opened alone, on SD:/Games, offline ({got}, {cfg!r})')
    # NX2 BreRun with the cheats (port/brerun/), beside the player's own: the Switch 2 tab's « Lanceur », after N Launcher
    open(os.path.join(card, 'switch', 'nx2-brerun', 'nx2-brerun-triches.nro'), 'w').write('x')
    run(card, 'switch2', ['20:minus', '30:right', '44:b'])
    got = run(card, 'switch2', ['20:a'])
    check(got and '/switch/nx2-brerun/nx2-brerun-triches.nro" --nup=' in got[0] and got[0].endswith(' room=384)'),
          f'NX2 BreRun (triches) chosen as the Switch 2 launcher: the .nup given to it, Direct ({got})')
    got = run(card, 'switch2', ['20:a', '20:x'])
    check(got and got[0].endswith('("' + card + '/switch/nx2-brerun/nx2-brerun-triches.nro")'), f'A + X: opened alone, its menu ({got})')
    os.makedirs(os.path.join(card, 'switch', 'dusklight'))
    open(os.path.join(card, 'switch', 'dusklight', 'dusklight.nro'), 'wb').write(b'NRO')
    got = run(card, 'ports', ['20:a'])
    check(got and got[0].endswith('("' + card + '/switch/dusklight/dusklight.nro")'), f'Portages, no disc: Dusklight opened alone ({got})')
    open(os.path.join(card, 'switch', 'dusklight', 'Zelda TP (USA).rvz'), 'wb').write(b'RVZ')
    got = run(card, 'ports', ['20:a'])
    check(got and got[0].endswith('("' + card + '/switch/dusklight/dusklight.nro" "' + card + '/switch/dusklight/Zelda TP (USA).rvz")'),
          f'Portages: Dusklight started on the disc ({got})')
    # the ports the PC app lists in ports.txt: one whose .nro is there opened alone, one whose .nro isn't left out
    import shutil
    shutil.rmtree(os.path.join(card, 'switch', 'dusklight'))
    open(os.path.join(card, 'switch', 'perfectdark.nro'), 'wb').write(b'NRO')
    with open(os.path.join(card, 'retro-switch', 'launcher', 'ports.txt'), 'w') as f:
        f.write('pd|Perfect Dark|perfectdark-switch2|/switch/perfectdark.nro|/switch/pd/data/pd.ntsc-final.z64|ta ROM\n'
                'hl|Half-Life|Xash3D|/switch/halflife.nro||\nbroken line\n')
    got = run(card, 'ports', ['20:a'])
    check(got and got[0].endswith('("' + card + '/switch/perfectdark.nro")'), f'Portages: a port of ports.txt opened alone ({got})')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
