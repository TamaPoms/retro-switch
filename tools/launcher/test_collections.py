#!/usr/bin/env python3
"""The launcher's collections on the PC build: one made on the console (« Collections », B: a name, then a search), its tab after the
consoles with every game of every console whose name has the word, launched as its own console launches it; a search more, a game
added by hand and one taken out; renamed; deleted. collections.txt as the PC can write it, accents aside.

    python tools/launcher/test_collections.py"""
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import build_launcher  # noqa: E402

EXE = os.path.join(build_launcher.ROOT, 'build_launcher_host', 'retro-switch')


def run(card, console, press, typed=None, shots=None):
    open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt'), 'w').write(console + '\n')
    env = dict(os.environ, RECOMP_FRAMES='90', RECOMP_SHOT_EVERY='100000', RECOMP_PRESS=','.join(press))
    if typed is not None:
        env['RECOMP_KEYBOARD'] = '|'.join(typed)
    if shots:
        env['RECOMP_SHOT_AT'] = ','.join(str(s) for s in shots)
    r = subprocess.run([EXE, card], env=env, cwd=card, capture_output=True, text=True, timeout=120)
    return [line for line in r.stdout.splitlines() if line.startswith('[next load]')], r


def collections(card):
    try:
        return open(os.path.join(card, 'retro-switch', 'launcher', 'collections.txt'), encoding='utf-8').read()
    except OSError:
        return ''


def main():
    build_launcher.build(host=True)
    card = tempfile.mkdtemp()
    for d in ('retro-switch/launcher', 'retroarch/cores', 'retro-switch/roms/nes', 'retro-switch/roms/snes', 'retro-switch/roms/gb', 'Games',
              'switch/nx2-brerun-sw1'):
        os.makedirs(os.path.join(card, d))
    for f in ('retroarch/cores/mesen_libretro_libnx.nro', 'retroarch/cores/snes9x_libretro_libnx.nro', 'retroarch/cores/gambatte_libretro_libnx.nro',
              'switch/nx2-brerun-sw1/nx2-brerun-sw1.nro',
              'retro-switch/roms/nes/Super Mario Bros. (Europe).nes', 'retro-switch/roms/nes/Duck Tales 1.nes',
              'retro-switch/roms/snes/Super Mario World.sfc', 'retro-switch/roms/snes/Zelda no Densetsu.sfc',
              'retro-switch/roms/gb/The Legend of Zelda - Link\'s Awakening.gb', 'retro-switch/roms/gb/Tetris.gb',
              'Games/Super Mario Odyssey.xci'):
        open(os.path.join(card, f), 'w').write('x')
    root = card
    fails = 0

    def check(ok, what):
        nonlocal fails
        print(('ok   ' if ok else 'FAIL ') + what)
        fails += not ok

    # made on the console: B, « Nouvelle collection… », its name, a search; closed (its tab shown), A: its first game, in its core
    made, r = run(card, 'nes', ['10:b', '16:a', '22:b', '28:b', '40:a'], ['Mario', 'mario'], shots=[20, 34])
    text = collections(card)
    check('[Mario]' in text and 'cherche = mario' in text, f'made on the console, written ({text!r})')
    check(made and made[0].endswith(f'"{root}/retroarch/cores/mesen_libretro_libnx.nro" "{root}/retro-switch/roms/nes/Super Mario Bros. (Europe).nes")'),
          f'its tab, its first game started by its own console\'s core ({made})')
    check(open(os.path.join(card, 'retro-switch', 'launcher', 'console.txt')).read().strip() == 'collection_mario', 'its tab kept as the last shown')

    # its third game, a Switch dump (by title: Super Mario Bros., Super Mario Odyssey, Super Mario World): BreRun SW1
    dump, _ = run(card, 'collection_mario', ['10:right', '16:a'])
    check(dump and dump[0].endswith(f'"{root}/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro")'), f'a Switch dump in it: BreRun ({dump})')

    # on its tab, B opens it: « Ajouter une recherche… » (Nom, Recherche, Ajouter…: the third row), zelda; the chosen game taken out
    run(card, 'collection_mario', ['10:b', '16:down', '20:down', '24:a', '30:b', '34:b'], ['zelda'])
    text = collections(card)
    check('cherche = mario' in text and 'cherche = zelda' in text, f'a second search ({text!r})')

    # from the NES's tab, Duck Tales chosen (first by title): B, the collection, « Ajouter le jeu choisi » (row 5: after Nom, the two
    # searches, « Ajouter une recherche… » and « Ajouter un genre… »)
    run(card, 'nes', ['10:b', '16:a', '22:down', '26:down', '30:down', '34:down', '36:down', '40:a', '46:b', '52:b'])
    text = collections(card)
    check('jeu = nes/Duck Tales 1.nes' in text, f'a game added by hand ({text!r})')

    # a game a search found taken out: on the collection's tab, Link's Awakening chosen, B, « Retirer le jeu choisi » (row 4)
    os.remove(os.path.join(card, 'retro-switch', 'launcher', 'last_collection_mario.txt'))  # (by title: Duck Tales first, Link's Awakening fifth)
    run(card, 'collection_mario', ['6:right', '9:right', '12:right', '15:right', '20:b', '24:down', '28:down', '32:down', '36:down', '38:down',
                                   '42:a', '48:b', '54:b'], shots=[44])
    text = collections(card)
    check("sans = gb/The Legend of Zelda - Link's Awakening.gb" in text, f'a game taken out of what a search found ({text!r})')

    # renamed from the list (Y), then a collection the PC wrote, accents aside: « pokémon » finds « Pokemon », « ÉTÉ » finds « été »
    run(card, 'nes', ['10:b', '16:y', '22:b'], ['Nintendo'])
    text = collections(card)
    check('[Nintendo]' in text and '[Mario]' not in text, f'renamed ({text!r})')
    for f in ('retro-switch/roms/gb/Pokemon - Version Rouge (France).gb', 'retro-switch/roms/snes/Un été au soleil.sfc'):
        open(os.path.join(card, f), 'w').write('x')
    with open(os.path.join(card, 'retro-switch', 'launcher', 'collections.txt'), 'a', encoding='utf-8') as f:
        f.write('\n[Pokémon]\ncherche = pokémon\ncherche = ÉTÉ\n')
    poke, _ = run(card, 'collection_pokemon', ['10:a'])
    check(poke and poke[0].endswith(f'"{root}/retroarch/cores/gambatte_libretro_libnx.nro" "{root}/retro-switch/roms/gb/Pokemon - Version Rouge (France).gb")'),
          f'a collection written on the PC, accents aside ({poke})')
    ete, _ = run(card, 'collection_pokemon', ['10:right', '16:a'])
    check(ete and ete[0].endswith('Un été au soleil.sfc")'), f'an accented capital found by its small letter ({ete})')

    # a genre's collection (« genre = plates »: the games whose info, Skraper's, says Plates-formes), written on the PC; the games by year
    for console, base, genre, year in (('snes', 'Super Mario World', 'Plates-formes', '1990'), ('nes', 'Duck Tales 1', 'Plates-formes / Action', '1989'),
                                       ('gb', 'Tetris', 'Réflexion', '1989')):
        os.makedirs(os.path.join(card, 'retro-switch/roms', console, 'info'), exist_ok=True)
        with open(os.path.join(card, 'retro-switch/roms', console, 'info', base + '.txt'), 'w', encoding='utf-8') as f:
            f.write(f'name={base}\nyear={year}\ngenre={genre}\ndesc\nUn jeu.\n')
    with open(os.path.join(card, 'retro-switch', 'launcher', 'collections.txt'), 'a', encoding='utf-8') as f:
        f.write('\n[Plates-formes]\ngenre = plates\n')
    open(os.path.join(card, 'retro-switch', 'launcher', 'sort.txt'), 'w').write('year\n')
    plat, _ = run(card, 'collection_plates_formes', ['10:a'])
    plat2, _ = run(card, 'collection_plates_formes', ['10:right', '16:right', '22:a'])
    os.remove(os.path.join(card, 'retro-switch', 'launcher', 'sort.txt'))
    check(plat and plat[0].endswith('Duck Tales 1.nes")') and plat2 and plat2[0].endswith('Super Mario World.sfc")'),
          f'a genre\'s collection, by year: its two games, Tetris left out ({plat}, {plat2})')

    # deleted: X twice on its row in the list (Nintendo, the first)
    run(card, 'nes', ['10:b', '16:x', '22:x', '28:b'])
    text = collections(card)
    check('[Nintendo]' not in text and '[Pokémon]' in text, f'deleted, the other one kept ({text!r})')
    print('pictures:', card)
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
