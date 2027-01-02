#!/usr/bin/env python3
"""The PC app without a console or devkitPro: its ROM library, sending to a card (a folder laid out as one), a job's steps and progress,
a game's ready folder sent, and every page of the window drawn offscreen without a QML error. Exit code 0 if all passed."""
import io
import json
import os
import time
import zipfile
import urllib.parse
import re
import shutil
import subprocess
import sys
import tempfile
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
os.environ['HOME'] = os.environ['USERPROFILE'] = tempfile.mkdtemp(prefix='rs-home-')  # (settings of its own: ~/.retro-switch/gui.json)
import backend as be  # noqa: E402
be.gh.TTL = 0  # (every test asks its stand-in GitHub again: nothing kept from the one before)
core = be.core

failed = []


def check(ok, what):
    print(('ok  : ' if ok else 'FAIL: ') + what)
    if not ok:
        failed.append(what)


def main():
    tmp = tempfile.mkdtemp(prefix='rs-test-')
    s = be.settings()
    s.update({'a_library': os.path.join(tmp, 'lib'), 'a_link': 'folder', 'm_dest': os.path.join(tmp, 'card'), 'work': os.path.join(tmp, 'work'),
              'm_games': os.path.join(tmp, 'games')})
    be.save(s)
    # the library
    src = os.path.join(tmp, 'in')
    os.makedirs(src)
    for n, size in (('Super Mario World (USA).sfc', 4096), ('Sonic.md', 2048), ('readme.txt', 10)):
        with open(os.path.join(src, n), 'wb') as f:
            f.write(os.urandom(size))
    added, refused = be.add_roms(s, 'snes', [os.path.join(src, n) for n in ('Super Mario World (USA).sfc', 'Sonic.md', 'readme.txt')])
    check(added == 2 and len(refused) == 1 and refused[0].startswith('readme.txt') and [r['file'] for r in be.roms(s, 'md')] == ['Sonic.md'],
          f'add_roms: a ROM of another console to its own, the rest refused ({added}, {refused})')
    check(be.add_roms(s, 'md', [os.path.join(src, 'Sonic.md')])[0] == 1, 'a Mega Drive ROM')
    r = be.roms(s, 'snes')
    check(len(r) == 1 and r[0]['title'] == 'Super Mario World (USA)' and not r[0]['cover'], f'roms lists it with its title ({r})')
    os.makedirs(os.path.join(be.system_dir(s, 'snes'), 'covers'))
    shutil.copy(os.path.join(src, 'readme.txt'), os.path.join(be.system_dir(s, 'snes'), 'covers', 'Super Mario World (USA).png'))
    check(be.roms(s, 'snes')[0]['cover'].endswith('.png'), 'its cover is found beside it')
    check(be.thumb_name('A: B/C?') == 'A_ B_C_', 'thumbnail names as libretro writes them')
    # sent to the card
    seen = []

    class FakeJob:  # (what send_roms uses of a job)
        stopped = False

        def on_progress(self, p):
            seen.append((p.get('label'), p.get('fraction')))

        def on_line(self, line):
            pass
    n, total = be.send_roms(s, 'snes', FakeJob())
    card = s['m_dest']
    check(n == 2 and os.path.isfile(os.path.join(card, 'retro-switch', 'roms', 'snes', 'Super Mario World (USA).sfc')) and
          os.path.isfile(os.path.join(card, 'retro-switch', 'roms', 'snes', 'covers', 'Super Mario World (USA).png')),
          'send_roms puts the ROMs and covers in /retro-switch/roms/<console>/')
    check(seen and seen[-1][1] == 1, 'with its progress to the whole size')
    # the covers alone: a new cover in another format (.jpg) sent, the old .png taken off the card (the menu takes a .png first), the ROM
    # left; the record the covers keep not sent
    open(os.path.join(src, 'new.jpg'), 'wb').write(b'jpg' * 10)
    be.set_cover_file(s, 'snes', 'Super Mario World (USA).sfc', os.path.join(src, 'new.jpg'))
    rom_on_card = os.path.join(card, 'retro-switch', 'roms', 'snes', 'Super Mario World (USA).sfc')
    os.utime(rom_on_card, (1, 1))
    n, total = be.send_covers(s, 'snes', FakeJob())
    on_card = sorted(os.listdir(os.path.join(card, 'retro-switch', 'roms', 'snes', 'covers')))
    check(n == 1 and on_card == ['Super Mario World (USA).jpg'] and os.path.getmtime(rom_on_card) == 1,
          f'send_covers: the covers alone, an old one of another format taken off ({n} {on_card})')
    # the consoles' pictures in the menu's column: RetroArch's icon from the PC's RetroArch (made 128 high), else from GitHub; one of the
    # player's in its place; sent with the console's games, not again when the card has it
    from PIL import Image as _Im
    _md0 = be.MENU_DEFAULTS
    be.MENU_DEFAULTS = os.path.join(tmp, 'no-defaults')  # (RetroArch's icons: for a console without Retro Switch's own picture)
    icons = os.path.join(be.core.HOME, 'retroarch-s2', 'switch2-v9', 'retroarch', 'assets', 'xmb', 'systematic', 'png')
    os.makedirs(icons, exist_ok=True)
    _Im.new('RGBA', (256, 256), (200, 200, 190, 255)).save(os.path.join(icons, 'Nintendo - Super Nintendo Entertainment System.png'))
    pic = be.console_picture('snes', fetch=False)
    with _Im.open(pic) as _im:
        check(_im.size == (128, 128) and _im.mode == 'RGBA', f"a console's picture: RetroArch's icon, made small ({pic} {_im.size})")
    import io as _io2
    _png = _io2.BytesIO(); _Im.new('RGBA', (200, 100), (0, 0, 255, 128)).save(_png, 'PNG')

    class _R(_io2.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): self.close()
    _asked = []
    _uo2 = be.urllib.request.urlopen
    be.urllib.request.urlopen = lambda req, timeout=20: (_asked.append(req.full_url), _R(_png.getvalue()))[1]
    try:
        gb = be.console_picture('gb')
    finally:
        be.urllib.request.urlopen = _uo2
    check(gb and _asked and 'xmb/systematic/png/Nintendo%20-%20Game%20Boy.png' in _asked[0], f'from GitHub when the PC has none ({_asked})')
    _Im.new('RGB', (600, 300), (255, 0, 0)).save(os.path.join(src, 'mine.jpg'))
    be.set_console_picture('snes', os.path.join(src, 'mine.jpg'))
    with _Im.open(be.console_picture('snes')) as _im:
        check(_im.size == (256, 128) and _im.getpixel((128, 64))[0] > 240 and _im.getpixel((128, 64))[1] < 15, f"one of the player's in its place ({_im.size})")
    be.send_roms(s, 'snes', FakeJob())
    on_card = os.path.join(card, 'retro-switch', 'launcher', 'consoles', 'snes.png')
    check(os.path.isfile(on_card) and os.path.getsize(on_card) == os.path.getsize(be.console_picture('snes')), 'sent with its games')
    import console_link as _cl
    _link = _cl.CardLink(card)
    check(be.send_console_pictures(s, _link, ['snes'], lambda l: None) == 0, 'not again when the card has it')
    be.set_console_picture('snes', None)
    check(be.console_picture('snes', fetch=False).endswith(os.path.join('retroarch', 'snes.png')), "RetroArch's again")
    be.MENU_DEFAULTS = _md0
    # Retro Switch's own pictures and backgrounds for the menu's tabs (data/menu/), the player's in their place, sent, Retro Switch's back
    _bgs = os.path.join(card, 'retro-switch', 'launcher', 'backgrounds')
    check(be.console_picture('snes', fetch=False) == os.path.join(be.MENU_DEFAULTS, 'consoles', 'snes.png')
          and be.background_of('ports') == os.path.join(be.MENU_DEFAULTS, 'backgrounds', 'ports.jpg'), "Retro Switch's own picture and background")
    _Im.new('RGB', (1920, 1200), (10, 200, 10)).save(os.path.join(src, 'wall.png'))
    be.set_background('switch2', os.path.join(src, 'wall.png'))
    with _Im.open(be.background_of('switch2')) as _im:
        _ok = _im.size == (1280, 720) and _im.getpixel((640, 360))[1] > 180
    _link = _cl.CardLink(card)
    be.send_console_pictures(s, _link, ['switch', 'switch2'], lambda l: None)
    _sent = os.path.getsize(os.path.join(_bgs, 'switch2.jpg')) == os.path.getsize(be.background_of('switch2')) and os.path.isfile(os.path.join(_bgs, 'switch.jpg'))
    be.set_background('switch2', None)
    be.send_console_pictures(s, _link, ['switch2'], lambda l: None)
    check(_ok and _sent and be.background_of('switch') == os.path.join(be.MENU_DEFAULTS, 'backgrounds', 'switch.jpg')
          and os.path.getsize(os.path.join(_bgs, 'switch2.jpg')) == os.path.getsize(os.path.join(be.MENU_DEFAULTS, 'backgrounds', 'switch2.jpg')),
          "a background of the player's for the Switch 2's tab, sent; Retro Switch's back on the card when taken away")
    be.remove_rom(s, 'snes', 'Super Mario World (USA).sfc')
    # the Switch's two tabs in the menu: a picture for each
    _Im.new('RGB', (200, 100), (0, 0, 255)).save(os.path.join(src, 'sw2.png'))
    be.set_console_picture('switch2', os.path.join(src, 'sw2.png'))
    _mine = lambda mid: os.path.isfile(os.path.join(be.console_pictures_dir(), mid + '.png'))
    check(_mine('switch2') and not _mine('switch'), "the Switch 2's tab its own picture, the Switch's not touched")
    be.set_console_picture('switch2', None)
    # the menu's collections: read from the card (their ids as the menu makes them), a picture for one sent, taken off when taken away
    os.makedirs(os.path.join(card, 'retro-switch', 'launcher'), exist_ok=True)
    open(os.path.join(card, 'retro-switch', 'launcher', 'collections.txt'), 'w', encoding='utf-8').write(
        '\ufeff[Pokémon]\ncherche = pokemon\n\n[Mario Kart !]\njeu = snes/Super Mario Kart.sfc\ngenre = Course\n[Œuvres]\n')
    _cols = be.read_collections(s, lambda l: None)
    check([(c['name'], c['id'], c['rules']) for c in _cols] == [('Pokémon', 'collection_pokemon', 1), ('Mario Kart !', 'collection_mario_kart', 2),
                                                               ('Œuvres', 'collection_oeuvres', 0)] and be.known_collections() == _cols,
          f"the menu's collections read from the card, their ids as the menu's ({_cols})")
    be.set_console_picture('collection_pokemon', os.path.join(src, 'sw2.png'))
    _pics = os.path.join(card, 'retro-switch', 'launcher', 'consoles')
    _n = be.send_collection_pictures(s, lambda l: None)
    _there = os.path.isfile(os.path.join(_pics, 'collection_pokemon.png'))
    be.set_console_picture('collection_pokemon', None)
    be.send_collection_pictures(s, lambda l: None)
    check(_n == 1 and _there and not os.path.exists(os.path.join(_pics, 'collection_pokemon.png')),
          "a collection's picture sent, and taken off the card when taken away")
    # a Recalbox theme translated for the menu: its consoles' folders (megadrive the Mega Drive's), an include and $system, an SVG logo,
    # a console picture, a background; the clear edges of the logo taken off; a folder or a .zip of it; sent; taken away
    import themes as _th
    import zipfile as _zf
    rb = os.path.join(src, 'MyTheme')
    for d in ('snes/art', 'megadrive/art', 'art', 'kodi'):
        os.makedirs(os.path.join(rb, d), exist_ok=True)
    open(os.path.join(rb, 'main.xml'), 'w').write('<theme><view name="system, basic"><image name="background"><path>./art/$system.jpg</path></image></view></theme>')
    for d in ('snes', 'megadrive'):
        open(os.path.join(rb, d, 'theme.xml'), 'w').write(
            '<theme><formatVersion>4</formatVersion><include>./../main.xml</include>'
            '<view name="system"><image name="logo"><path>./art/logo.svg</path></image>'
            '<image name="console" extra="true" path="./art/console.png" /></view></theme>')
        open(os.path.join(rb, d, 'art', 'logo.svg'), 'w').write(
            '<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="400"><rect x="100" y="100" width="800" height="200" fill="#ff0000"/></svg>')
        _Im.new('RGBA', (300, 200), (0, 255, 0, 255)).save(os.path.join(rb, d, 'art', 'console.png'))
        _Im.new('RGB', (1920, 1080), (0, 0, 200)).save(os.path.join(rb, 'art', d + '.jpg'))
    open(os.path.join(rb, 'kodi', 'theme.xml'), 'w').write('<theme/>')
    open(os.path.join(rb, 'theme.xml'), 'w').write('<theme name="Mon thème"></theme>')
    out, name, got = _th.import_theme(rb, lambda l: None)
    with _Im.open(os.path.join(out, 'logos', 'md.png')) as _l, _Im.open(os.path.join(out, 'backgrounds', 'snes.jpg')) as _b, \
            _Im.open(os.path.join(out, 'consoles', 'snes.png')) as _c:
        check(name == 'Mon thème' and sorted(got) == ['md', 'snes'] and _l.size[0] == 360 and 86 <= _l.size[1] <= 94 and _b.size == (1280, 720) and
              _c.size == (192, 128) and _b.getpixel((640, 360))[2] > 180,
              f"a Recalbox theme translated: logo trimmed and fitted, background filled, console picture ({name} {got} {_l.size} {_c.size})")
    zp = os.path.join(src, 'Autre.zip')
    with _zf.ZipFile(zp, 'w') as z:
        for base, _d, files in os.walk(rb):
            for n in files:
                z.write(os.path.join(base, n), os.path.join('Autre', os.path.relpath(os.path.join(base, n), rb)))
    _th.import_theme(zp, lambda l: None)
    check([t['name'] for t in _th.themes()] == ['Mon thème'] and len(os.listdir(_th.themes_dir())) == 1,
          f'a .zip of it: the same name, put in its place ({_th.themes()})')
    _link = _cl.CardLink(card)
    n_sent = _th.send_themes(_link, lambda l: None)
    tid = _th.themes()[0]['id']
    check(n_sent == 7 and os.path.isfile(os.path.join(card, 'retro-switch', 'themes', tid, 'theme.txt')) and
          _th.send_themes(_link, lambda l: None) == 0, f'sent to the card, not again ({n_sent})')
    empty = os.path.join(src, 'Vide'); os.makedirs(os.path.join(empty, 'snes')); open(os.path.join(empty, 'snes', 'theme.xml'), 'w').write('<theme/>')
    try:
        _th.import_theme(empty, lambda l: None)
        said = ''
    except ValueError as e:
        said = str(e)
    check('aucune console' in said, f'a theme with nothing the menu can show: said ({said!r})')
    _th.remove_theme(tid); _th.remove_from_card(_link, tid)
    check(_th.themes() == [] and not os.path.exists(os.path.join(card, 'retro-switch', 'themes', tid)), 'taken away, from the card too')
    check(be.roms(s, 'snes') == [] and not [n for n in os.listdir(os.path.join(be.system_dir(s, 'snes'), 'covers')) if n != 'sources.json'],
          'remove_rom takes its cover too')
    # a job: lines, progress, the end
    lines, progs, done = [], [], threading.Event()
    result = {}
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))

    def step(j):
        j.run_argv([sys.executable, '-c', 'print("runtime: 3 files")\nprint("  1/3")\nprint("  3/3")'], 'gen', be.core.BuildProgress())
    job.start([step])
    done.wait(30)
    check(result.get('ok') is True, f'a job runs its steps ({result})')
    check(any(p.get('phase') == 'runtime' and p.get('fraction') == 1.0 for p in progs), 'build_switch.py\'s lines read as progress')
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start([lambda j: j.run_argv([sys.executable, '-c', 'import sys; sys.exit(3)'])])
    done.wait(30)
    check(result.get('ok') is False and 'code 3' in result.get('msg', ''), 'a step that fails ends it with the reason')
    # a game's ready folder sent
    ready = be.core.ready_folder(s['work'], 'mygame', 'switch')
    os.makedirs(os.path.join(ready, 'switch', 'retro-switch'))
    os.makedirs(os.path.join(ready, 'retro-switch', 'games', 'mygame'))
    open(os.path.join(ready, 'switch', 'retro-switch', 'mygame.nro'), 'wb').write(b'NRO0' * 100)
    open(os.path.join(ready, 'retro-switch', 'games', 'mygame', 'code.bin'), 'wb').write(b'\0' * 1000)
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start([lambda j: be.send_game_now(s, 'mygame', 'switch', j)])
    done.wait(30)
    check(result.get('ok') and os.path.isfile(os.path.join(card, 'switch', 'retro-switch', 'mygame.nro')) and
          os.path.isfile(os.path.join(card, 'retro-switch', 'games', 'mygame', 'code.bin')), 'a built game sent to the card')
    # built for the Switch 2 too: one card folder, the Switch 2's NRO beside the Switch's; a Switch 2's card gets its own only
    open(os.path.join(ready, 'switch', 'retro-switch', 'mygame-switch2.nro'), 'wb').write(b'NRO2' * 100)
    check(be.core.built_for(s['work'], 'mygame', 'switch2') and be.core.built_for(s['work'], 'mygame', 'switch'),
          'built for both consoles: seen in the one card folder')
    shutil.rmtree(os.path.join(card, 'switch'))
    os.makedirs(os.path.join(card, 'kaihen'))
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start([lambda j: be.send_game_now(dict(s, a_target='switch2'), 'mygame', 'switch2', j)])
    done.wait(30)
    shutil.rmtree(os.path.join(card, 'kaihen'))
    check(result.get('ok') and os.path.isfile(os.path.join(card, 'switch', 'retro-switch', 'mygame-switch2.nro')) and
          not os.path.isfile(os.path.join(card, 'switch', 'retro-switch', 'mygame.nro')),
          f"a game built for the Switch 2 sent to its card, the Switch's NRO left here ({result})")
    os.remove(os.path.join(ready, 'switch', 'retro-switch', 'mygame-switch2.nro'))
    # the link lost once on the way: opened again, and the send goes on
    shutil.rmtree(os.path.join(card, 'switch'))
    real, tries = be.core.open_link, []

    def flaky(kind, s_):
        tries.append(kind)
        if len(tries) == 1:
            raise OSError('le délai de temporisation de sémaphore a expiré')
        return real(kind, s_)
    be.core.open_link = flaky
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start([lambda j: be.send_game_now(s, 'mygame', 'switch', j)])
    done.wait(60)
    be.core.open_link = real
    check(result.get('ok') and len(tries) == 2 and os.path.isfile(os.path.join(card, 'switch', 'retro-switch', 'mygame.nro')),
          f'a send cut once goes on ({result}, {len(tries)} tries)')
    check(be.link_kinds(dict(s, a_link='usb'), 4) == ['usb', 'ftp', 'usb', 'ftp'] and be.link_kinds(dict(s, a_link='ftp'), 3) == ['ftp', 'usb', 'ftp']
          and be.link_kinds(dict(s, a_link='sd'), 2) == ['sd', 'sd'], 'USB and Wi-Fi take turns')
    check(be.targets(dict(s, a_target='both')) == ['switch', 'switch2'], 'both consoles: two builds')
    # which console the card is for: kaiHEN's folder says a Switch 2, Atmosphère's a Switch, else the setting
    check(be.card_console(dict(s, a_target='switch2')) == 'switch2' and be.card_console(dict(s, a_target='both')) == 'switch',
          'a card with neither: the setting')
    os.makedirs(os.path.join(card, 'atmosphere'))
    check(be.card_console(dict(s, a_target='switch2')) == 'switch', "Atmosphère's card: the Switch")
    os.makedirs(os.path.join(card, 'kaihen', 'bin'))
    check(be.card_console(dict(s, a_target='switch')) == 'switch2', "kaiHEN's card: the Switch 2, whatever the setting")

    class Ns2UsbDirect:  # (NS2xUSBDirect: kaiHEN's and Atmosphère's folders hidden)
        name = 'USB (Nintendo Switch 2)'

        def exists(self, p):
            return False
    check(be.card_console(dict(s, a_target='switch'), Ns2UsbDirect()) == 'switch2', 'NS2xUSBDirect over USB: the Switch 2')
    lines.clear()
    open(os.path.join(tmp, 'v.txt'), 'w').write(be.launcher_sources_digest() + ' switch')
    link = be.open_link(s)
    link.put(os.path.join(tmp, 'v.txt'), be.MENU_VERSION)
    be._menu_checked.clear()
    be.check_menu(s, link, lines.append)
    check(any('celui de la Switch,' in l and 'pour la Switch 2' in l for l in lines), f"the Switch's menu on a Switch 2's card: said ({lines})")
    lines.clear()
    open(os.path.join(tmp, 'v.txt'), 'w').write(be.launcher_sources_digest() + ' switch2')
    link.put(os.path.join(tmp, 'v.txt'), be.MENU_VERSION)
    be._menu_checked.clear()
    be.check_menu(s, link, lines.append)
    link.close()
    check(lines == [], f"this version's Switch 2 menu on it: nothing to say ({lines})")
    lines.clear()
    shutil.rmtree(os.path.join(card, 'switch'), ignore_errors=True)
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start([lambda j: be.send_game_now(dict(s, a_target='both'), 'mygame', 'switch', j)])
    done.wait(30)
    check(result.get('ok') and not os.path.exists(os.path.join(card, 'switch', 'retro-switch', 'mygame.nro')) and
          any('gardée sur ce PC' in l for l in lines), f"both consoles' builds: the Switch's stays off a Switch 2's card ({lines[-2:]})")
    shutil.rmtree(os.path.join(card, 'kaihen'))
    shutil.rmtree(os.path.join(card, 'atmosphere'))
    # the menu built from an older version's sources is built again
    root0, be.ROOT = be.ROOT, os.path.join(src, 'rootcopy')
    os.makedirs(os.path.join(be.ROOT, 'port', 'launcher'))
    open(os.path.join(be.ROOT, 'port', 'launcher', 'launcher.cpp'), 'w').write('v1')
    nro = os.path.join(be.ROOT, 'build_launcher', 'sd', 'switch', 'retro-switch.nro')
    os.makedirs(os.path.dirname(nro))
    open(nro, 'wb').write(b'NRO')
    check(be.launcher_nro() is None, 'a menu built without its sources digest: built again')
    open(nro + '.sources', 'w').write(be.launcher_sources_digest())
    check(be.launcher_nro() == nro, 'built from these sources: sent as it is')
    open(os.path.join(be.ROOT, 'port', 'launcher', 'launcher.cpp'), 'w').write('v2')
    check(be.launcher_nro() is None, 'another version over it: built again')
    be.ROOT = root0
    # a Switch 2's card: RetroArch's port for it, whole, from its latest release
    import io
    import zipfile as zf_
    pkg = io.BytesIO()
    with zf_.ZipFile(pkg, 'w') as z:
        z.writestr('switch/retroarch/retroarch_switch.nro', b'FE')
        z.writestr('retroarch/cores/mupen64plus_next_libretro_libnx.nro', b'N64')
        z.writestr('retroarch/assets/x.png', b'A')
    rel = json.dumps({'tag_name': 'v9', 'assets': [{'name': 'retroarch-switch2-v9.zip', 'browser_download_url': 'https://x/r.zip'}]}).encode()
    open0, fetch0 = be.urllib.request.urlopen, be.fetch
    be.urllib.request.urlopen = lambda req, timeout=30: io.BytesIO(rel)
    be.fetch = lambda url, dest, timeout=60: (os.makedirs(os.path.dirname(dest), exist_ok=True), open(dest, 'wb').write(pkg.getvalue()))
    try:
        be.install_core(dict(s, a_target='switch2'), 'n64', lambda l: None)
    finally:
        be.urllib.request.urlopen, be.fetch = open0, fetch0
    check(os.path.isfile(os.path.join(card, 'retroarch', 'cores', 'mupen64plus_next_libretro_libnx.nro')) and
          os.path.isfile(os.path.join(card, 'switch', 'retroarch', 'retroarch_switch.nro')), 'Switch 2: RetroArch for it on the card')
    # Windows: the steps run under python.exe, not pythonw.exe (or each compiler run opens a terminal)
    pd = os.path.join(src, 'py')
    os.makedirs(pd, exist_ok=True)
    for n in ('python.exe', 'pythonw.exe'):
        open(os.path.join(pd, n), 'w').close()
    win, be.core.WIN = be.core.WIN, True
    check(be.core.console_python(os.path.join(pd, 'pythonw.exe')) == os.path.join(pd, 'python.exe'), 'pythonw gives way to python.exe')
    be.core.WIN = win
    # a POPStarter .vcd: a .bin and its .cue, the 2 s lead-in taken off the tracks' times
    vcd_dir = os.path.join(src, 'vcd')
    os.makedirs(vcd_dir)
    hdr = bytearray(0x100000)
    hdr[0:10] = bytes([0x41, 0, 0xA0, 0, 0, 0, 0, 0x01, 0x20, 0])
    hdr[10:20] = bytes([0x41, 0, 0xA1, 0, 0, 0, 0, 0x02, 0, 0])
    hdr[20:30] = bytes([0x41, 0, 0xA2, 0, 0, 0, 0, 0x00, 0x40, 0])
    hdr[30:40] = bytes([0x41, 0, 0x01, 0x00, 0x02, 0x00, 0, 0x00, 0x02, 0x00])
    hdr[40:50] = bytes([0x01, 0, 0x02, 0x00, 0x32, 0x00, 0, 0x00, 0x34, 0x00])
    disc = os.urandom(2352 * 100)
    open(os.path.join(vcd_dir, 'SCES_030.44.Ape Quest CD1.VCD'), 'wb').write(bytes(hdr) + disc)
    added, refused = be.add_roms(s, 'psx', [os.path.join(vcd_dir, 'SCES_030.44.Ape Quest CD1.VCD')])
    lib_ps = be.system_dir(s, 'psx')
    cue = open(os.path.join(lib_ps, 'Ape Quest CD1.cue')).read()
    check(added == 1 and open(os.path.join(lib_ps, 'Ape Quest CD1.bin'), 'rb').read() == disc, f'a .vcd: its disc as a .bin ({added} {refused})')
    check('TRACK 02 AUDIO\n    INDEX 00 00:30:00\n    INDEX 01 00:32:00' in cue and 'INDEX 01 00:00:00' in cue, f'and its .cue ({cue})')
    # a ROM of another console goes to its own: a .gbc in Game Boy's
    open(os.path.join(src, 'Zelda DX (France).gbc'), 'wb').write(b'\0' * 64)
    be.add_roms(s, 'gb', [os.path.join(src, 'Zelda DX (France).gbc')])
    check([r['file'] for r in be.roms(s, 'gbc')] == ['Zelda DX (France).gbc'] and not be.roms(s, 'gb'), 'a .gbc goes to Game Boy Color')
    shutil.rmtree(be.system_dir(s, 'gbc'))
    shutil.rmtree(lib_ps)
    # PlayStation: a lone .bin gets a .cue; a .cue whose track was renamed is mended; a .zip is opened; a .7z refused with why
    pz = os.path.join(src, 'pz')
    os.makedirs(pz)
    open(os.path.join(pz, 'Tomba (France).bin'), 'wb').write(b'\1' * 2352)
    open(os.path.join(pz, 'Ape (France).bin'), 'wb').write(b'\2' * 2352)
    open(os.path.join(pz, 'Ape (France).cue'), 'w').write('FILE "Ape.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
    import zipfile
    with zipfile.ZipFile(os.path.join(pz, 'Spyro.zip'), 'w') as z:
        z.writestr('Spyro (France).cue', 'FILE "Spyro (France).bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
        z.writestr('Spyro (France).bin', b'\3' * 2352)
    open(os.path.join(pz, 'Crash.7z'), 'wb').write(b'7z')
    said = []
    added, refused = be.add_roms(s, 'psx', [os.path.join(pz, n) for n in ('Tomba (France).bin', 'Ape (France).cue', 'Spyro.zip', 'Crash.7z')], said.append)
    lib_ps = be.system_dir(s, 'psx')
    listed = sorted(r['file'] for r in be.roms(s, 'psx'))
    check(added == 3 and listed == ['Ape (France).cue', 'Spyro (France).cue', 'Tomba (France).cue'] and len(refused) == 1 and '.7z' in refused[0],
          f'lone .bin, renamed track, .zip, .7z ({added} {listed} {refused} {said})')
    check(be.cue_tracks(os.path.join(lib_ps, 'Ape (France).cue')) == ['Ape (France).bin'] and
          os.path.isfile(os.path.join(lib_ps, 'Ape (France).bin')), 'the renamed track mended')
    # a cover chosen by hand stays when the covers are fetched again
    open(os.path.join(src, 'box.png'), 'wb').write(b'png')
    be.set_cover_file(s, 'psx', 'Tomba (France).cue', os.path.join(src, 'box.png'))
    idx1, fetch1 = be.libretro_index, be.fetch
    be.libretro_index = lambda repo='': {'tomba': ['Tomba! (France).png']}
    be.fetch = lambda url, dest, timeout=60: (_ for _ in ()).throw(AssertionError('fetched: ' + url))
    be.fetch_covers(s, 'psx', lambda l: None)
    found = be.cover_search('psx', 'Tomba')
    be.libretro_index, be.fetch = idx1, fetch1
    check(open(os.path.join(lib_ps, 'covers', 'Tomba (France).png'), 'rb').read() == b'png', 'a cover chosen by hand stays')
    check(found == [{'repo': 'Sony_-_PlayStation', 'name': 'Tomba! (France)'}], f'cover_search ({found})')
    # a cover from a link: downloaded (a .webp here), made a small JPEG, named after the ROM, the .png chosen before taken away
    import io as _io
    from PIL import Image as _Img
    _buf = _io.BytesIO(); _Img.new('RGB', (1200, 1600), (200, 30, 30)).save(_buf, 'WEBP'); _webp = _buf.getvalue()
    class _Resp(_io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): self.close()
    _asked = []
    def _open(req, timeout=30):
        _asked.append(req.full_url)
        return _Resp(b'<!DOCTYPE html><html>page</html>' if 'page' in req.full_url else _webp)
    _uo = be.urllib.request.urlopen
    be.urllib.request.urlopen = _open
    try:
        be.set_cover_url(s, 'psx', 'Tomba (France).cue', ' https://example.org/tomba.webp ', lambda l: None)
        try:
            be.set_cover_url(s, 'psx', 'Tomba (France).cue', 'https://example.org/page', lambda l: None)
            html_said = ''
        except ValueError as e:
            html_said = str(e)
        try:
            be.set_cover_url(s, 'psx', 'Tomba (France).cue', 'C:/Images/tomba.png', lambda l: None)
            bad_said = ''
        except ValueError as e:
            bad_said = str(e)
    finally:
        be.urllib.request.urlopen = _uo
    _jpg = os.path.join(lib_ps, 'covers', 'Tomba (France).jpg')
    with _Img.open(_jpg) as _im:
        _size, _fmt = _im.size, _im.format
    check(_size == (450, 600) and _fmt == 'JPEG' and not os.path.exists(os.path.join(lib_ps, 'covers', 'Tomba (France).png')),
          f'a cover from a link: a small JPEG named after the ROM ({_size} {_fmt})')
    check(be._sources('psx', s)[1].get('Tomba (France)') == 'manual:url:https://example.org/tomba.webp', 'where it came from kept')
    # a site that refuses the app (403): said, with the way round (the picture copied in the browser, pasted)
    def _refuse(req, timeout=30):
        raise be.urllib.error.HTTPError(req.full_url, 403, 'Forbidden', {}, None)
    be.urllib.request.urlopen = _refuse
    try:
        be.set_cover_url(s, 'psx', 'Tomba (France).cue', 'https://shop.example/duck-tales.jpg', lambda l: None)
        refused_said = ''
    except ValueError as e:
        refused_said = str(e)
    finally:
        be.urllib.request.urlopen = _uo
    check('403' in refused_said and "Coller l'image copiée" in refused_said, f'a site that refuses: said ({refused_said!r})')
    _pasted = os.path.join(src, 'pasted.png'); _Img.new('RGB', (300, 400), (0, 90, 200)).save(_pasted)
    be.set_cover_picture(s, 'psx', 'Tomba (France).cue', _pasted, 'manual:clipboard')
    with _Img.open(_jpg) as _im:
        _px = _im.getpixel((10, 10))
    check(abs(_px[2] - 200) < 8 and be._sources('psx', s)[1].get('Tomba (France)') == 'manual:clipboard', f'a pasted picture as the cover ({_px})')
    check("Copier l'adresse de l'image" in html_said and 'http' in bad_said and len(_asked) == 2,
          f'a web page, a path: refused, said ({html_said!r} {bad_said!r} {_asked})')
    shutil.rmtree(lib_ps)
    # PlayStation: a game on several discs, one entry (its .m3u); a .cue brings its tracks
    src_ps = os.path.join(src, 'ps')
    os.makedirs(src_ps)
    for n in (1, 2, 3, 4):
        base = f'Legend of Dragoon, The (France) (Disc {n})'
        open(os.path.join(src_ps, base + '.bin'), 'wb').write(b'\0' * 2352)
        open(os.path.join(src_ps, base + '.cue'), 'w').write(f'FILE "{base}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n')
    open(os.path.join(src_ps, 'Ape Escape (France).chd'), 'wb').write(b'\0' * 100)
    added, refused = be.add_roms(s, 'psx', [os.path.join(src_ps, f'Legend of Dragoon, The (France) (Disc {n}).cue') for n in (1, 2, 3, 4)] +
                                 [os.path.join(src_ps, 'Ape Escape (France).chd')])
    listed = [r['file'] for r in be.roms(s, 'psx')]
    check(added == 5 and listed == ['Ape Escape (France).chd', 'Legend of Dragoon, The (France).m3u'], f'four discs: one game ({listed})')
    lib_ps = be.system_dir(s, 'psx')
    check(os.path.isfile(os.path.join(lib_ps, 'Legend of Dragoon, The (France) (Disc 3).bin')), "a .cue's track came with it")
    check(be.playlist(os.path.join(lib_ps, 'Legend of Dragoon, The (France).m3u'))[0].endswith('(Disc 1).cue'), 'the discs in order')
    lod = next(r for r in be.roms(s, 'psx') if r['file'].endswith('.m3u'))
    check(lod['size'] == 4 * 2352 + sum(os.path.getsize(os.path.join(lib_ps, f'Legend of Dragoon, The (France) (Disc {n}).cue')) for n in (1, 2, 3, 4)) +
          os.path.getsize(os.path.join(lib_ps, 'Legend of Dragoon, The (France).m3u')), 'its size: all its discs')
    be.remove_rom(s, 'psx', 'Legend of Dragoon, The (France).m3u')
    check(sorted(os.listdir(lib_ps)) == ['Ape Escape (France).chd'], f'taken away: all its discs ({os.listdir(lib_ps)})')
    shutil.rmtree(lib_ps)
    # the retro consoles' boxes: the French one when libretro has it
    lib_gb = os.path.join(s['a_library'], 'gb')
    os.makedirs(os.path.join(lib_gb, 'covers'), exist_ok=True)
    for n in ('Tetris (USA).gb', 'Wario Land (USA).gb', 'Kirby (USA).gb'):
        open(os.path.join(lib_gb, n), 'wb').write(b'\0' * 1024)
    open(os.path.join(lib_gb, 'covers', 'Tetris (USA).png'), 'wb').write(b'old')   # (fetched by an older version)
    open(os.path.join(lib_gb, 'covers', 'Kirby (USA).jpg'), 'wb').write(b'mine')   # (the player's)
    idx0, fetch0, fetched = be.libretro_index, be.fetch, []
    be.libretro_index = lambda repo='': {'tetris': ['Tetris (USA).png', 'Tetris (France).png'], 'wario land': ['Wario Land (Europe) (En,Fr,De).png', 'Wario Land (USA).png'],
                                         'kirby': ['Kirby (France).png']} if repo == 'Nintendo_-_Game_Boy' else {}

    def fake_fetch(url, dest, timeout=60):
        fetched.append(urllib.parse.unquote(url.rsplit('/', 1)[1]))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest, 'wb').write(b'new')
    be.fetch = fake_fetch
    be.fetch_covers(s, 'gb', lambda l: None)
    be.libretro_index, be.fetch = idx0, fetch0
    check(sorted(fetched) == ['Tetris (France).png', 'Wario Land (Europe) (En,Fr,De).png'], f'French boxes, the old one changed, the player\'s kept ({fetched})')
    check(open(os.path.join(lib_gb, 'covers', 'Kirby (USA).jpg'), 'rb').read() == b'mine', "the player's box untouched")
    shutil.rmtree(lib_gb)  # (its pictures aren't pictures: the pages drawn later would say so)
    # covers by name: libretro's names compared with the game's
    check(be.plain_words('The Legend of Zelda: A Link Between Worlds') == be.plain_words('Legend of Zelda, The - A Link Between Worlds (Europe) (En,Fr,De,Es,It)'),
          'names compared without "the" and punctuation')
    check(be.plain_words('Pokémon Moon') == 'pokemon moon', 'and without accents')
    check(sorted(['X (USA).png', 'X (Europe) (En,Fr).png'], key=be.region_rank)[0] == 'X (Europe) (En,Fr).png', 'Europe first')
    # the system files: a game that names the Mii data, none imported, then some in 3Dii U's folder
    import struct
    arch0, be.core.ARCHIVES = be.core.ARCHIVES, os.path.join(src, 'arch')
    gm = os.path.join(s['m_games'], 'miigame')
    os.makedirs(gm, exist_ok=True)
    open(os.path.join(gm, 'code.bin'), 'wb').write(b'\0' * 64 + struct.pack('<II', 0x0004009B, 0x00010202) + b'\0' * 64)
    check(be.archives_needed(gm) == ['0004009b00010202'], 'a game naming the Mii data')
    old = os.path.join(src, 'old3diiu', 'games', 'system_archives')
    os.makedirs(old)
    open(os.path.join(old, '0004009b00014002.romfs'), 'wb').write(b'IVFC')
    check(be.system_files_folder(os.path.join(src, 'old3diiu')) == old, "3Dii U's folder: its system_archives")
    card_g = os.path.join(src, 'cardg')
    os.makedirs(os.path.join(card_g, 'retro-switch', 'games', 'miigame'))
    said = []
    be.card_extras(s, 'miigame', card_g, said.append)
    check(any('données Mii' in l for l in said), f'a game without its Mii data says so ({said})')
    os.makedirs(be.core.ARCHIVES)
    open(os.path.join(be.core.ARCHIVES, '0004009b00010202.romfs'), 'wb').write(b'IVFC' + b'\0' * 60)
    said.clear()
    be.card_extras(s, 'miigame', card_g, said.append)
    check(os.path.isfile(os.path.join(card_g, 'retro-switch', 'games', 'miigame', 'system_archives', '0004009b00010202.romfs')) and
          not any('données Mii' in l for l in said), 'imported since the build: it goes with the game')
    be.core.ARCHIVES = arch0
    shutil.rmtree(gm)
    # a randomizer's seed made in Azahar: copied as a mod, a newer one in its place
    home0 = os.environ.get('HOME')
    os.environ['HOME'] = os.path.join(src, 'home')
    seed = os.path.join(src, 'home', '.local', 'share', 'azahar-emu', 'sdmc', 'luma', 'titles', '0004000000033600')
    os.makedirs(os.path.join(seed, 'romfs'))
    open(os.path.join(seed, 'code.ips'), 'wb').write(b'PATCHEOF')
    open(os.path.join(seed, 'exheader.bin'), 'wb').write(bytes(2048))
    try:
        first = be.import_emulator_mod(s, 'oot', '0004000000033600', lambda l: None)
        open(os.path.join(seed, 'code.ips'), 'wb').write(b'PATCH\0\0\0\0\x01AEOF')
        os.utime(os.path.join(seed, 'code.ips'), (time.time() + 120, time.time() + 120))
        second = be.import_emulator_mod(s, 'oot', '0004000000033600', lambda l: None)
        check(be.game_mods(s, 'oot') == [second] and first != second and not os.path.isdir(first) and
              open(os.path.join(second, 'code.ips'), 'rb').read().endswith(b'AEOF'), f'a new seed in the old one\'s place ({be.game_mods(s, "oot")})')
    finally:
        os.environ['HOME'] = home0 or ''
        be.set_game_mods(s, 'oot', [])
    # a dump added again for a game already here: remembered for its mods
    gdir = os.path.join(src, 'g1')
    os.makedirs(gdir, exist_ok=True)
    fake = os.path.join(src, 'g1.3ds')
    open(fake, 'w').close()
    be.remember_dump(gdir, fake)
    check(be.source_of(gdir).get('dump') == fake, 'a game here learns its dump')
    # mods, kept per game
    be.set_game_mods(s, 'mygame', [os.path.join(src, 'readme.txt')])
    check(be.game_mods(be.settings(), 'mygame') == [os.path.join(src, 'readme.txt')], 'a game\'s mods are kept')
    check('error' in be.mod_info(os.path.join(src, 'readme.txt'), '0004000000055D00'), 'a mod read (or why not)')
    be.set_game_mods(s, 'mygame', [])
    check(be.game_mods(be.settings(), 'mygame') == [], 'and taken off')
    # several games: one failing doesn't stop the next
    ran = []

    def make(k):
        def st(j):
            ran.append(k)
            if k == 'b':
                raise RuntimeError('boom')
        return [st]
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start(be.many_steps(s, ['a', 'b', 'c'], make))
    done.wait(30)
    check(ran == ['a', 'b', 'c'] and result.get('ok') is False and '2/3' in result.get('msg', ''), f'several games, one failing ({result})')
    # a Switch 2 build without its devkit: said once, the batch stops at the first game
    ran.clear()

    def make2(k):
        def st(j):
            ran.append(k)
            be.require_devkit(dict(s, devkitpro=os.path.join(tmp, 'no-devkitpro')), 'switch2')
        return [st]
    done.clear()
    job = be.Job(s, lines.append, progs.append, lambda ok, msg: (result.update(ok=ok, msg=msg), done.set()))
    job.start(be.many_steps(s, ['a', 'b', 'c'], make2))
    done.wait(30)
    check(ran == ['a'] and result.get('ok') is False and 'ounce-devkit' in result.get('msg', ''), f'no Switch 2 devkit: the batch stops at once ({result})')
    fake = os.path.join(tmp, 'dkp')
    for f in (('libounce', 'lib', 'libnx.a'), ('libounce', 'switch2_rules'), ('portlibs', 'switch2', 'lib', 'libEGL.a')):
        os.makedirs(os.path.join(fake, *f[:-1]), exist_ok=True)
        open(os.path.join(fake, *f), 'w').close()
    be.require_devkit(dict(s, devkitpro=fake), 'switch2')
    be.require_devkit(dict(s, devkitpro=os.path.join(tmp, 'no-devkitpro')), 'switch')
    check(not core.ounce_missing(dict(s, devkitpro=fake)), 'the Switch 2 devkit found where it is')
    # its installer on Windows: install.sh's steps, the key fetched by the app
    saved = core.WIN, core.fetch
    core.WIN, core.fetch = True, lambda u, d, st=None: (open(d, 'w').write('key'), d)[1]
    try:
        cmd = core.ounce_command()
        sh = open(os.path.join(tempfile.gettempdir(), 'retro-switch-ounce', 'install-ounce.sh'), encoding='utf-8').read()
    finally:
        core.WIN, core.fetch = saved
    check(cmd.startswith('sh ') and core.OUNCE_KEY in sh and 'pacman -Sy --needed --noconfirm' in sh and '[ounce]' in sh and
          subprocess.run(['bash', '-n', '-c', sh]).returncode == 0, 'the Switch 2 devkit installer script')
    # the Switch's dumps for NX2 BreRun: a hard link into the library, a split dump as one game, SD:/Games/ on a Switch 2's card only
    sw_in = os.path.join(tmp, 'switch-dumps')
    os.makedirs(sw_in)
    open(os.path.join(sw_in, 'Mario Kart 8 Deluxe.nsp'), 'wb').write(b'P' * 3000)
    for part in ('001', '002', '003'):
        open(os.path.join(sw_in, f'Donkey Kong Bananza.nup.{part}'), 'wb').write(b'N' * 1000)
    n, bad = be.add_roms(s, 'gb', [os.path.join(sw_in, 'Mario Kart 8 Deluxe.nsp'), os.path.join(sw_in, 'Donkey Kong Bananza.nup.002')])
    lib_sw = be.system_dir(s, 'switch')
    got = {r['title']: r['size'] for r in be.roms(s, 'switch')}
    check(n == 2 and not bad and got == {'Mario Kart 8 Deluxe': 3000, 'Donkey Kong Bananza': 3000} and
          sorted(os.listdir(lib_sw)) == ['Donkey Kong Bananza.nup.001', 'Donkey Kong Bananza.nup.002', 'Donkey Kong Bananza.nup.003',
                                         'Mario Kart 8 Deluxe.nsp'], f'Switch dumps: to their console, a split one whole ({n}, {bad}, {got})')
    check(os.stat(os.path.join(lib_sw, 'Mario Kart 8 Deluxe.nsp')).st_nlink == 2, 'a dump comes in as a hard link (not copied)')
    try:
        be.send_roms(s, 'switch', FakeJob())
        refused = False
    except RuntimeError as e:
        refused = 'Switch 2' in str(e)
    check(refused, "Switch dumps refused for a Switch's card")
    os.makedirs(os.path.join(card, 'kaihen'), exist_ok=True)
    n, total = be.send_roms(s, 'switch', FakeJob())
    check(n == 4 and os.path.isfile(os.path.join(card, 'Games', 'Donkey Kong Bananza.nup.003')) and
          os.path.isfile(os.path.join(card, 'Games', 'Mario Kart 8 Deluxe.nsp')), f"Switch dumps sent to SD:/Games/ ({n})")
    be.remove_rom(s, 'switch', 'Donkey Kong Bananza.nup.001')
    check([r['title'] for r in be.roms(s, 'switch')] == ['Mario Kart 8 Deluxe'], 'a split dump removed whole')
    # NX2 BreRun: its release's NRO, checked by GitHub's SHA-256, onto the card
    import hashlib
    body = b'NRO0' * 64
    rel = {'tag_name': 'v9.9', 'assets': [{'name': 'nx2-brerun-v9.9.zip', 'browser_download_url': 'z'},
                                          {'name': 'nx2-brerun-v9.9.nro', 'browser_download_url': 'n',
                                           'digest': 'sha256:' + hashlib.sha256(body).hexdigest()}]}

    class Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            pass
    real_open, real_fetch, home0 = be.urllib.request.urlopen, be.fetch, be.core.HOME
    be.urllib.request.urlopen = lambda req, timeout=0: Resp(json.dumps(rel).encode())
    be.fetch = lambda url, dest, timeout=0: open(dest, 'wb').write(body if url == 'n' else b'bad')
    be.core.HOME = os.path.join(tmp, 'home')
    try:
        be.install_core(s, 'switch', lines.append)
        ok_install = (open(os.path.join(card, 'switch', 'nx2-brerun-sw1', 'nx2-brerun-sw1.nro'), 'rb').read() == body and
                      not os.path.exists(os.path.join(card, 'switch', 'nx2-brerun', 'nx2-brerun.nro')))  # (SW2's place: not touched)
        rel['assets'][1]['digest'] = 'sha256:' + '0' * 64
        rel['tag_name'] = 'v9.10'
        try:
            be.brerun(lines.append)
            spoiled = False
        except RuntimeError as e:
            spoiled = 'SHA-256' in str(e)
    finally:
        be.urllib.request.urlopen, be.fetch, be.core.HOME = real_open, real_fetch, home0
    check(ok_install and spoiled, 'NX2 BreRun installed from its release, a download that fails its SHA-256 refused')
    shutil.rmtree(os.path.join(card, 'kaihen'))
    # the Switch's covers: the eShop's pictures through titledb, by title id or name
    db = {'1': {'id': '0100152000022000', 'name': 'Mario Kart™ 8 Deluxe', 'iconUrl': 'https://img/mk8.jpg'},
          '2': {'id': '040074A01BF12000', 'name': 'Donkey Kong Bananza', 'iconUrl': 'https://img/dk.jpg'},
          '3': {'id': None, 'name': 'Donkey Kong Bananza Démo', 'iconUrl': 'https://img/demo.jpg', 'isDemo': True}}
    open(os.path.join(sw_in, 'Donkey Kong Bananza [040074A01BF13001][DLC].nsp'), 'wb').write(b'D' * 10)
    be.add_roms(s, 'switch', [os.path.join(sw_in, 'Donkey Kong Bananza [040074A01BF13001][DLC].nsp')])
    fetched = []

    def fake_fetch(url, dest, timeout=0):
        fetched.append(url)
        if 'titledb' in url:
            open(dest, 'w', encoding='utf-8').write(json.dumps(db))
        else:
            open(dest, 'wb').write(b'\xff\xd8' + b'J' * 1000)
    be.fetch, home0 = fake_fetch, be.core.HOME
    be.core.HOME = os.path.join(tmp, 'home-titledb')
    try:
        got, missing = be.fetch_covers(s, 'switch', lines.append)
        found = be.cover_search('switch', 'donkey kong')
    finally:
        be.fetch, be.core.HOME = real_fetch, home0
    covers = {r['title']: bool(r['cover']) for r in be.roms(s, 'switch')}
    check(got == 2 and missing == 0 and all(covers.values()) and 'https://img/mk8.jpg' in fetched and 'https://img/dk.jpg' in fetched and
          found and found[0]['name'] == 'Donkey Kong Bananza', f"Switch covers from titledb, by name and title id ({got}, {missing}, {covers}, {found[:2]})")
    # GameCube and Wii: Dolphin, its own program; an .iso stays in the console it was given to (three have it)
    open(os.path.join(sw_in, 'Super Mario Sunshine (Europe).rvz'), 'wb').write(b'G' * 500)
    open(os.path.join(sw_in, 'Mario Kart Wii (Europe).wbfs'), 'wb').write(b'W' * 500)
    open(os.path.join(sw_in, 'Zelda (Europe).iso'), 'wb').write(b'I' * 500)
    n, bad = be.add_roms(s, 'gc', [os.path.join(sw_in, 'Super Mario Sunshine (Europe).rvz'), os.path.join(sw_in, 'Mario Kart Wii (Europe).wbfs')])
    n2, bad2 = be.add_roms(s, 'snes', [os.path.join(sw_in, 'Zelda (Europe).iso')])
    check(n == 2 and not bad and [r['title'] for r in be.roms(s, 'wii')] == ['Mario Kart Wii (Europe)'] and n2 == 0 and
          'GameCube' in bad2[0] and 'Wii' in bad2[0], f'GameCube and Wii discs, an .iso not guessed ({n}, {bad}, {bad2})')
    rel = {'tag_name': 'v1.2', 'assets': [{'name': 'dolphin-debug.nro', 'browser_download_url': 'x'},
                                          {'name': 'dolphin.nro', 'browser_download_url': 'n', 'digest': 'sha256:' + hashlib.sha256(body).hexdigest()}]}
    asked = []
    be.urllib.request.urlopen = lambda req, timeout=0: (asked.append(req.full_url), Resp(json.dumps(rel).encode()))[1]
    be.fetch = lambda url, dest, timeout=0: open(dest, 'wb').write(body if url == 'n' else b'bad')
    be.core.HOME = os.path.join(tmp, 'home')
    try:
        be.install_core(s, 'wii', lines.append)  # (the card: a Switch's)
        os.makedirs(os.path.join(card, 'kaihen'))
        be.install_core(s, 'gc', lines.append)
    finally:
        be.urllib.request.urlopen, be.fetch, be.core.HOME = real_open, real_fetch, home0
        shutil.rmtree(os.path.join(card, 'kaihen'), ignore_errors=True)
    check(['NaGaa95/dolphin-nx' in asked[0], 'MegaCadeDev/dolphin-nx2' in asked[1]] == [True, True] and
          open(os.path.join(card, 'switch', 'dolphin', 'dolphin.nro'), 'rb').read() == body, f"Dolphin: dolphin-nx for a Switch, dolphin-nx2 for a Switch 2 ({asked})")
    # PlayStation 2: SW2PS2's own folders (/roms/ps2, /bios/ps2), a split .iso its, any BIOS name
    for part in ('001', '002'):
        open(os.path.join(sw_in, f'Final Fantasy X (France).iso.{part}'), 'wb').write(b'2' * 700)
    open(os.path.join(sw_in, 'SCPH-70004_BIOS_V12_EUR_200.BIN'), 'wb').write(b'B' * 64)
    n, bad = be.add_roms(s, 'snes', [os.path.join(sw_in, 'Final Fantasy X (France).iso.002')])
    check(n == 1 and [(r['title'], r['size']) for r in be.roms(s, 'ps2')] == [('Final Fantasy X (France)', 1400)],
          f'a split .iso goes to the PlayStation 2, whole ({n}, {bad}, {be.roms(s, "ps2")})')
    os.makedirs(os.path.join(card, 'kaihen'))
    try:
        be.install_bios(s, 'ps2', [os.path.join(sw_in, 'SCPH-70004_BIOS_V12_EUR_200.BIN')], lines.append)
        be.send_roms(s, 'ps2', FakeJob())
    finally:
        shutil.rmtree(os.path.join(card, 'kaihen'))
    check(os.path.isfile(os.path.join(card, 'bios', 'ps2', 'SCPH-70004_BIOS_V12_EUR_200.BIN')) and
          os.path.isfile(os.path.join(card, 'roms', 'ps2', 'Final Fantasy X (France).iso.002')), "PlayStation 2: BIOS and games in SW2PS2's folders")
    # PSP and PS Vita: PPSSPP and Vita3K, their own programs (a file for each console in one release); a PSP disc told from a PS2 one
    # (its UMD's PSP_GAME folder, in an .iso or a .cso), the Vita's firmware recognised and put where Vita3K installs it from
    import zlib

    def iso_with(*names):
        sec = [bytearray(2048) for _ in range(24)]
        sec[16][0:6] = b'\x01CD001'
        root = bytearray(34)
        root[0] = 34
        root[2:6] = (20).to_bytes(4, 'little')
        root[10:14] = (2048).to_bytes(4, 'little')
        sec[16][156:190] = root
        o = 0
        for nm in names:
            rec = bytearray(33 + len(nm) + (1 - len(nm) % 2))
            rec[0], rec[32] = len(rec), len(nm)
            rec[2:6] = (21).to_bytes(4, 'little')
            rec[10:14] = (32).to_bytes(4, 'little')
            rec[33:33 + len(nm)] = nm
            sec[20][o:o + len(rec)] = rec
            o += len(rec)
        sec[21][:32] = b'BOOT2 = cdrom0:\\SLES_123.45;1\r\n'.ljust(32)
        return b''.join(bytes(x) for x in sec)

    def cso_of(data, block=2048):
        n = len(data) // block
        out, index = bytearray(), []
        start = 24 + 4 * (n + 1)
        for i in range(n):
            index.append(start + len(out))
            c = zlib.compressobj(9, zlib.DEFLATED, -15)
            z = c.compress(data[i * block:(i + 1) * block]) + c.flush()
            out += z
        index.append(start + len(out))
        head = b'CISO' + (24).to_bytes(4, 'little') + len(data).to_bytes(8, 'little') + block.to_bytes(4, 'little') + bytes([1, 0, 0, 0])
        return head + b''.join(i.to_bytes(4, 'little') for i in index) + bytes(out)
    psp_iso, ps2_iso = iso_with(b'PSP_GAME', b'UMD_DATA.BIN'), iso_with(b'SYSTEM.CNF;1')
    open(os.path.join(sw_in, 'Daxter (Europe).iso'), 'wb').write(psp_iso)
    open(os.path.join(sw_in, 'Patapon (Europe).cso'), 'wb').write(cso_of(psp_iso))
    open(os.path.join(sw_in, 'Okami (Europe).cso'), 'wb').write(cso_of(ps2_iso))
    open(os.path.join(sw_in, 'Persona 4 Golden.vpk'), 'wb').write(b'PK\x03\x04' + b'v' * 300)
    n, bad = be.add_roms(s, 'snes', [os.path.join(sw_in, 'Daxter (Europe).iso'), os.path.join(sw_in, 'Persona 4 Golden.vpk')])
    n2, bad2 = be.add_roms(s, 'psp', [os.path.join(sw_in, 'Patapon (Europe).cso'), os.path.join(sw_in, 'Okami (Europe).cso')])
    check(n == 2 and n2 == 2 and [r['title'] for r in be.roms(s, 'psp')] == ['Daxter (Europe)', 'Patapon (Europe)'] and
          'Okami (Europe)' in [r['title'] for r in be.roms(s, 'ps2')] and [r['title'] for r in be.roms(s, 'vita')] == ['Persona 4 Golden'] and
          be.disc_console(os.path.join(sw_in, 'Okami (Europe).cso')) == 'ps2',
          f"PSP discs read in their .iso or .cso, a PS2 .cso sent to the PS2, a .vpk to the PS Vita ({n}, {bad}, {n2}, {bad2}, {be.roms(s, 'psp')})")
    bodies = {nm: nm.encode() * 40 for nm in ('PPSSPP.nro', 'PPSSPP-NX2.nro', 'Vita3K.nro', 'Vita3K-NX2.nro')}
    rels = {repo: {'tag_name': 'v2', 'assets': [{'name': nm, 'browser_download_url': nm, 'digest': 'sha256:' + hashlib.sha256(b).hexdigest()}
                                               for nm, b in bodies.items() if nm.lower().startswith(repo[:3])]}
            for repo in ('ppsspp', 'vita3k')}
    asked = []
    be.urllib.request.urlopen = lambda req, timeout=0: (asked.append(req.full_url),
                                                       Resp(json.dumps(rels['ppsspp' if 'ppsspp' in req.full_url else 'vita3k']).encode()))[1]
    be.fetch = lambda url, dest, timeout=0: open(dest, 'wb').write(bodies[url])
    be.core.HOME = os.path.join(tmp, 'home-psp')
    try:
        be.install_core(s, 'psp', lines.append)  # (a Switch's card)
        be.install_core(s, 'vita', lines.append)
        os.makedirs(os.path.join(card, 'kaihen'))
        be.install_core(s, 'psp', lines.append)
        be.install_core(s, 'vita', lines.append)
        parts = be.emulator_of(s, 'psp', 'switch2') + be.emulator_of(s, 'vita', 'switch')
        be.send_roms(s, 'psp', FakeJob())
        be.send_roms(s, 'vita', FakeJob())
    finally:
        be.urllib.request.urlopen, be.fetch, be.core.HOME = real_open, real_fetch, home0
        shutil.rmtree(os.path.join(card, 'kaihen'), ignore_errors=True)
    on = lambda *f: open(os.path.join(card, *f), 'rb').read()
    check(on('switch', 'ppsspp-nx', 'PPSSPP.nro') == bodies['PPSSPP.nro'] and on('switch', 'ppsspp-nx', 'PPSSPP-NX2.nro') == bodies['PPSSPP-NX2.nro'] and
          on('switch', 'vita3k', 'Vita3K.nro') == bodies['Vita3K.nro'] and on('switch', 'vita3k', 'Vita3K-NX2.nro') == bodies['Vita3K-NX2.nro'] and
          all('NaGaa95/' in u for u in asked if 'retroarch-assets' not in u) and [c for _w, c, _l in parts] == ['/switch/ppsspp-nx/PPSSPP-NX2.nro', '/switch/vita3k/Vita3K.nro'] and
          os.path.isfile(os.path.join(card, 'switch', 'ppsspp-nx', 'games', 'Daxter (Europe).iso')) and
          os.path.isfile(os.path.join(card, 'switch', 'vita3k', 'install', 'Persona 4 Golden.vpk')),
          f"PPSSPP and Vita3K: each console's file from one release, the games in their folders ({asked}, {parts})")
    # the Vita's firmware: the player's files told apart by size and SHA-256 (not by their names, Sony's are alike), else downloaded
    fw = [(nm, what, b) for (nm, what, *_), b in zip(be.VITA_FIRMWARE, (b'pre' * 50, b'rel' * 60, b'font' * 20))]
    real_fw = be.VITA_FIRMWARE
    be.VITA_FIRMWARE = [(nm, what, len(b), hashlib.sha256(b).hexdigest(), 'http://sony/' + nm) for nm, what, b in fw]
    mine = os.path.join(tmp, 'pup')
    os.makedirs(mine, exist_ok=True)
    open(os.path.join(mine, 'PSP2UPDAT.PUP'), 'wb').write(fw[2][2])
    open(os.path.join(mine, 'other.PUP'), 'wb').write(b'nope')
    fw_lines, got_urls = [], []
    be.core.HOME = os.path.join(tmp, 'home-fw')
    be.urllib.request.urlopen = lambda req, timeout=0: (got_urls.append(req.full_url),
                                                       Resp(next(b for nm, _w, b in fw if req.full_url.endswith(nm))))[1]
    try:
        sent1 = be.vita_firmware(s, fw_lines.append, [os.path.join(mine, 'PSP2UPDAT.PUP'), os.path.join(mine, 'other.PUP')])
        sent2 = be.vita_firmware(s, fw_lines.append)
    finally:
        be.VITA_FIRMWARE, be.urllib.request.urlopen, be.core.HOME = real_fw, real_open, home0
    inst = os.path.join(card, 'switch', 'vita3k', 'install')
    check(sent1 == ['PSP2UPDAT_font.PUP'] and sorted(sent2) == sorted(nm for nm, *_ in fw) and len(got_urls) == 3 and
          all(open(os.path.join(inst, nm), 'rb').read() == b for nm, _w, b in fw) and any('other.PUP' in x for x in fw_lines),
          f"the Vita's firmware: the player's file recognised, the rest from Sony, under the names Vita3K installs ({sent1}, {sent2}, {got_urls})")
    # the emulators on a Switch 2's card: checked, the missing ones put there, RetroArch set not to ask for the internet (French menus)
    ra = os.path.join(tmp, 'ra-s2')
    for f in ('retroarch/cores/gambatte_libretro_libnx.nro', 'switch/retroarch/retroarch_switch.nro', 'retroarch/info/gambatte_libretro.info'):
        os.makedirs(os.path.dirname(os.path.join(ra, f)), exist_ok=True)
        open(os.path.join(ra, f), 'wb').write(b'NRO')
    real_ra = be.retroarch_s2
    be.retroarch_s2 = lambda log=print: ra
    os.makedirs(os.path.join(card, 'kaihen'), exist_ok=True)
    try:
        gb_lib = be.system_dir(s, 'gb')
        os.makedirs(gb_lib, exist_ok=True)
        open(os.path.join(gb_lib, 'Tetris.gb'), 'wb').write(b'G' * 32)
        for f in ('retroarch/cores/gambatte_libretro_libnx.nro', 'switch/retroarch/retroarch_switch.nro', 'retroarch/info/gambatte_libretro.info',
                  'retroarch/retroarch.cfg', 'retroarch/autoconfig/lisez-moi.txt'):
            if os.path.exists(os.path.join(card, f)):
                os.remove(os.path.join(card, f))
        lines.clear()
        rows = be.check_emulators(s, lines.append, only=['gb'])
        cfg = open(os.path.join(card, 'retroarch', 'retroarch.cfg'), encoding='utf-8').read()
        ok1 = (all(r[3] for r in rows) and not any(r[2] for r in rows) and
               os.path.isfile(os.path.join(card, 'retroarch', 'cores', 'gambatte_libretro_libnx.nro')) and
               os.path.isfile(os.path.join(card, 'switch', 'retroarch', 'retroarch_switch.nro')) and
               os.path.isfile(os.path.join(card, 'retroarch', 'info', 'gambatte_libretro.info')) and
               'menu_show_start_screen = "false"' in cfg and 'user_language = "2"' in cfg and
               os.path.isfile(os.path.join(card, 'retroarch', 'autoconfig', 'lisez-moi.txt')) and
               'melonds_threaded_renderer = "enabled"' in open(os.path.join(card, 'retroarch', 'config', 'melonDS', 'melonDS.opt')).read())
        open(os.path.join(card, 'retroarch', 'config', 'melonDS', 'melonDS.opt'), 'w').write('melonds_threaded_renderer = "disabled"\n')
        open(os.path.join(card, 'retroarch', 'retroarch.cfg'), 'w').write('video_driver = "vulkan"\nmenu_show_start_screen = "true"\nuser_language = "0"\n')
        rows = be.check_emulators(s, lines.append, only=['gb'])
        cfg = open(os.path.join(card, 'retroarch', 'retroarch.cfg'), encoding='utf-8').read()
        ok2 = (all(r[2] for r in rows) and cfg == 'video_driver = "vulkan"\nmenu_show_start_screen = "false"\nuser_language = "0"\n' and
               open(os.path.join(card, 'retroarch', 'config', 'melonDS', 'melonDS.opt')).read() == 'melonds_threaded_renderer = "disabled"\n')
    finally:
        be.retroarch_s2 = real_ra
        shutil.rmtree(os.path.join(card, 'kaihen'))
    check(ok1, f"Switch 2: a console's missing emulator put on the card, RetroArch offline and in French ({rows}, {lines[-4:]})")
    check(ok2, "RetroArch's own settings kept: only its start screen said seen")
    check(be.CARD_SYSTEM == '/retroarch/cores/system', "BIOS where RetroArch looks on a Switch (beside its cores)")
    # discs read for their console: a GameCube .iso given to the PlayStation 2 goes to the GameCube; one already misfiled is moved
    discs = os.path.join(tmp, 'discs')
    os.makedirs(discs)
    gcd = bytearray(0x440)
    gcd[0x1C:0x20] = be.GC_MAGIC
    open(os.path.join(discs, 'Zelda Master Quest.iso'), 'wb').write(gcd)
    n, bad = be.add_roms(s, 'ps2', [os.path.join(discs, 'Zelda Master Quest.iso')])
    check(n == 1 and [r['title'] for r in be.roms(s, 'gc')].count('Zelda Master Quest') == 1 and
          'Zelda Master Quest' not in [r['title'] for r in be.roms(s, 'ps2')], 'a GameCube disc given to the PlayStation 2: to the GameCube')
    wiid = bytearray(0x440)
    wiid[0x18:0x1C] = be.WII_MAGIC
    open(os.path.join(be.system_dir(s, 'ps2'), 'Mario Kart Wii.iso'), 'wb').write(wiid)
    os.makedirs(os.path.join(be.system_dir(s, 'ps2'), 'covers'), exist_ok=True)
    open(os.path.join(be.system_dir(s, 'ps2'), 'covers', 'Mario Kart Wii.png'), 'wb').write(b'PNG')
    open(os.path.join(be.system_dir(s, 'ps2'), 'Stopped copy.iso.part'), 'wb').close()
    moved = be.sort_library(s)
    check(moved >= 1 and os.path.isfile(os.path.join(be.system_dir(s, 'wii'), 'Mario Kart Wii.iso')) and
          os.path.isfile(os.path.join(be.system_dir(s, 'wii'), 'covers', 'Mario Kart Wii.png')) and
          not os.path.exists(os.path.join(be.system_dir(s, 'ps2'), 'Stopped copy.iso.part')), 'a misfiled Wii disc moved with its cover, a stopped copy gone')
    # no room on the card: said before anything goes
    class Small:
        def free(self):
            return 10
    try:
        be.room_for(Small(), be.system_dir(s, 'wii'))
        said = False
    except be.NoRoom as e:
        said = 'pas assez de place' in str(e)
    check(said, 'a card without room for the send: said first')
    # a scraper's covers (Skraper): its media/box2dfront/<ROM> <MD5>.png and gamelist.xml's pictures taken as small JPEG covers, a chosen
    # cover kept, its folders not sent to the card
    s['a_library'], lib0 = os.path.join(tmp, 'lib-skraper'), s['a_library']
    sn = be.system_dir(s, 'snes')
    os.makedirs(os.path.join(sn, 'media', 'box2dfront'))
    os.makedirs(os.path.join(sn, 'media', 'screenshot'))
    os.makedirs(os.path.join(sn, 'media', 'manual'))
    os.makedirs(os.path.join(sn, 'media', 'images'))
    for n in ('Secret of Mana (F).smc', 'Tin Star (F).smc', 'Pinocchio.smc', 'Mine.sfc'):
        open(os.path.join(sn, n), 'wb').write(b'x' * 1024)
    from PIL import Image as PILImage
    PILImage.new('RGB', (1000, 1400), (200, 30, 30)).save(os.path.join(sn, 'media', 'box2dfront', 'Secret of Mana (F) 8526DA4BA940EFAC170CBDEEC8CB140F.png'))
    PILImage.new('RGB', (640, 480), (30, 200, 30)).save(os.path.join(sn, 'media', 'screenshot', 'Secret of Mana (F) 8526DA4BA940EFAC170CBDEEC8CB140F.png'))
    PILImage.new('RGBA', (800, 1100), (30, 30, 200, 255)).save(os.path.join(sn, 'media', 'images', 'tin.png'))
    PILImage.new('RGB', (900, 1200), (90, 90, 90)).save(os.path.join(sn, 'media', 'box2dfront', 'Mine 00000000000000000000000000000000.png'))
    open(os.path.join(sn, 'media', 'manual', 'Pinocchio.pdf'), 'wb').write(b'%PDF')
    open(os.path.join(sn, 'gamelist.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0"?>\n<gameList><game><path>./Tin Star (F).smc</path><name>Tin Star</name><image>./media/images/tin.png</image>'
        '<manual>./media/manual/x.pdf</manual></game></gameList>\n')
    be.set_cover_file(s, 'snes', 'Mine.sfc', os.path.join(sn, 'media', 'box2dfront', 'Mine 00000000000000000000000000000000.png'))
    got = be.scraper_covers(s, 'snes', lines.append)
    covers = {r['file']: r['cover'] for r in be.roms(s, 'snes')}
    with PILImage.open(covers['Secret of Mana (F).smc']) as im:
        mana = (im.format, im.size, im.getpixel((10, 10)))
    again = be.scraper_covers(s, 'snes', lines.append)
    sent = [rel for _p, rel, _n in be.core.folder_files(sn, be.scraper_skip)]
    check(got == 2 and again == 0 and mana[0] == 'JPEG' and max(mana[1]) == be.COVER_SIZE and mana[2][0] > 150
          and covers['Tin Star (F).smc'].endswith('.jpg') and covers['Pinocchio.smc'] == '' and covers['Mine.sfc'].endswith('.png')
          and not any(r.startswith('media/') or r == 'gamelist.xml' for r in sent) and 'Pinocchio.smc' in sent
          and any(r.startswith('covers/') for r in sent),
          f"Skraper's boxes as small covers (the box before the screenshot, gamelist.xml's too), a chosen cover kept, its files not sent ({got}, {again}, {mana}, {covers}, {sent})")
    s['a_library'] = lib0
    # the rest of what Skraper gives (app/extras.py): spines, backs, cartridges, logos, screenshots and gamelist.xml's info made the
    # menu's files beside the ROMs, sent with the covers; the manual's PDF made pages (notices/<ROM>/), sent by « Envoyer les manuels »
    # alone, not with the ROMs
    s['a_library'], lib0 = os.path.join(tmp, 'lib-extras'), s['a_library']
    ex = be.system_dir(s, 'snes')
    for d in ('box2dside', 'box2dback', 'support', 'wheel', 'screenshot', 'screenshottitle', 'manual'):
        os.makedirs(os.path.join(ex, 'media', d))
    for n in ('F-Zero (USA).sfc', 'Pilotwings.sfc'):
        open(os.path.join(ex, n), 'wb').write(b'x' * 1024)
    md5 = ' 0123456789ABCDEF0123456789ABCDEF'
    PILImage.new('RGB', (60, 900), (240, 240, 240)).save(os.path.join(ex, 'media', 'box2dside', f'F-Zero (USA){md5}.png'))
    PILImage.new('RGB', (900, 660), (30, 30, 200)).save(os.path.join(ex, 'media', 'box2dback', 'F-Zero (USA).png'))
    PILImage.new('RGBA', (800, 600), (0, 0, 0, 0)).save(os.path.join(ex, 'media', 'support', 'F-Zero (USA).png'))
    PILImage.new('RGBA', (1200, 300), (255, 200, 0, 128)).save(os.path.join(ex, 'media', 'wheel', 'F-Zero (USA).png'))
    PILImage.new('RGB', (512, 448), (10, 120, 10)).save(os.path.join(ex, 'media', 'screenshot', 'Pilotwings.png'))
    PILImage.new('RGB', (600, 800), (255, 255, 255)).save(os.path.join(ex, 'media', 'manual', 'F-Zero (USA).pdf'), save_all=True,
                                                           append_images=[PILImage.new('RGB', (600, 800), (250, 250, 250))])
    open(os.path.join(ex, 'gamelist.xml'), 'w', encoding='utf-8').write(
        '<?xml version="1.0"?>\n<gameList><game><path>./F-Zero (USA).sfc</path><name>F-Zero</name><desc>Course futuriste.\n\nQuatre '
        'ligues.</desc><rating>0.8</rating><releasedate>19901121T000000</releasedate><developer>Nintendo EAD</developer>'
        '<publisher>Nintendo</publisher><genre>Course</genre><players>1</players></game></gameList>\n')
    have = be.scraper_extras(s, 'snes', lines.append)
    again = be.scraper_extras(s, 'snes', lines.append)
    info = open(os.path.join(ex, 'info', 'F-Zero (USA).txt'), encoding='utf-8').read()
    with PILImage.open(os.path.join(ex, 'logos', 'F-Zero (USA).png')) as im:
        logo = (im.format, im.mode, im.size)
    with PILImage.open(os.path.join(ex, 'spines', 'F-Zero (USA).jpg')) as im:
        spine = im.size
    check(have == {'spines': 1, 'backs': 1, 'supports': 1, 'logos': 1, 'shots': 1, 'info': 1, 'manuals': 1} and again == have
          and logo == ('PNG', 'RGBA', (400, 100)) and spine[1] == 640
          and info == 'name=F-Zero\nyear=1990\ngenre=Course\nplayers=1\ndeveloper=Nintendo EAD\npublisher=Nintendo\nrating=80\n'
                      'desc\nCourse futuriste.\n\nQuatre ligues.\n'
          and os.path.isfile(os.path.join(ex, 'shots', 'Pilotwings.jpg')),
          f"Skraper's spines, backs, cartridges, logos, screenshots and info made the menu's files ({have}, {again}, {logo}, {spine}, {info!r})")
    on = os.path.join(s['m_dest'], 'retro-switch', 'roms', 'snes')
    be.send_covers(s, 'snes', be.LogJob(lines.append))
    got_covers = sorted(os.listdir(on))
    be.send_roms(s, 'snes', be.LogJob(lines.append))
    no_notices = not os.path.exists(os.path.join(on, 'notices'))
    files, _total = be.send_manuals(s, 'snes', be.LogJob(lines.append))
    pages = sorted(os.listdir(os.path.join(on, 'notices', 'F-Zero (USA)')))
    with PILImage.open(os.path.join(ex, 'notices', 'F-Zero (USA)', '001.jpg')) as im:
        page = im.size
    check({'backs', 'info', 'logos', 'shots', 'spines', 'supports'} <= set(got_covers) and 'F-Zero (USA).sfc' not in got_covers
          and no_notices and pages == ['001.jpg', '002.jpg', 'done'] and files == 3 and page == (1080, 1440)
          and open(os.path.join(ex, 'notices', 'F-Zero (USA)', 'done')).read().endswith(' 2'),
          f"sent with the covers (not the ROMs), the manual's pages by « Envoyer les manuels » alone ({got_covers}, {no_notices}, {pages}, {page})")
    s['a_library'] = lib0
    # a Switch game's mods (switch_mods.py): its title id (its name, its NSP's ticket, or typed), a mod's romfs/ found in its layouts and
    # kept as BreRun keeps it, sent to the game's folder of the right BreRun and turned on in its selection, the player's packs kept
    import switch_mods as swm
    import struct as st
    swm_home0 = swm.home
    swm.home = lambda: os.path.join(tmp, 'switch-mods')
    s['a_library'], lib0 = os.path.join(tmp, 'lib-swmods'), s['a_library']
    swd = be.system_dir(s, 'switch')
    os.makedirs(swd)
    open(os.path.join(swd, 'Super Mario Odyssey [0100000000010000][v0].nsp'), 'wb').write(b'x')
    names = b'0100A0D004FB00000000000000000005.tik\0' + b'0100A0D004FB0000000000000000000a.cert\0'
    open(os.path.join(swd, 'Mystery.nsp'), 'wb').write(b'PFS0' + st.pack('<III', 2, len(names), 0) + b'\0' * 48 + names)
    open(os.path.join(swd, 'Untitled.xci'), 'wb').write(b'x')
    open(os.path.join(swd, 'Zelda TOTK NS2 [0400B2D00B0A0000].nup'), 'wb').write(b'x')
    smo = 'Super Mario Odyssey [0100000000010000][v0].nsp'
    tids = (swm.game_tid(s, smo), swm.game_tid(s, 'Mystery.nsp'), swm.game_tid(s, 'Untitled.xci'))
    try:
        swm.set_tid(s, 'Untitled.xci', 'nope')
        bad = False
    except swm.ModError:
        bad = True
    swm.set_tid(s, 'Untitled.xci', '0100abcd12340000')
    check(tids == ('0100000000010000', '0100A0D004FB0000', None) and bad and swm.game_tid(s, 'Untitled.xci') == '0100ABCD12340000'
          and swm.card_dir(smo, tids[0]) == '/switch/nx2-brerun-sw1/contents/0100000000010000'
          and swm.card_dir('Zelda TOTK NS2 [0400B2D00B0A0000].nup', '0400B2D00B0A0000').startswith('/switch/nx2-brerun/contents/'),
          f"a Switch game's title id: its name's, its NSP ticket's, or typed; BreRun SW1 or SW2's folder for it ({tids})")
    mdir = os.path.join(tmp, 'mods-src')
    os.makedirs(mdir)
    with zipfile.ZipFile(os.path.join(mdir, 'Cappy Skin.zip'), 'w') as z:
        z.writestr('Cappy Skin/atmosphere/contents/0100000000010000/romfs/ObjectData/Cappy.szs', b'c' * 100)
        z.writestr('Cappy Skin/atmosphere/contents/0100000000010000/cheats/abcd.txt', b'cheat')
        z.writestr('Cappy Skin/about.txt', b'A skin')
    with zipfile.ZipFile(os.path.join(mdir, 'Colors.zip'), 'w') as z:
        z.writestr('Red/romfs/a.bin', b'r')
        z.writestr('Blue/romfs/a.bin', b'b')
    with zipfile.ZipFile(os.path.join(mdir, 'Other.zip'), 'w') as z:
        z.writestr('atmosphere/contents/01006F8002326000/romfs/x.bin', b'x')
    with zipfile.ZipFile(os.path.join(mdir, '60fps.zip'), 'w') as z:
        z.writestr('atmosphere/exefs_patches/SMO60/3CA12DFAAF9C82DA064D1698DF79CDA1.ips', b'PATCH' + b'\0' * 8 + b'EOF')
    said0 = len(lines)
    got_names = [swm.add(s, smo, os.path.join(mdir, n), lines.append) for n in ('Cappy Skin.zip', 'Colors.zip', '60fps.zip')]
    try:
        swm.add(s, smo, os.path.join(mdir, 'Other.zip'), lines.append)
        other = ''
    except swm.ModError as e:
        other = str(e)
    page = swm.game_mods(s, smo)
    store = os.path.join(swm.store('0100000000010000'), 'card')
    check(got_names == [['Cappy Skin'], ['Colors - Blue', 'Colors - Red'], ['60fps - SMO60']] and '01006F8002326000' in other
          and [(m['name'], m['kind'], m['on']) for m in page['mods']] == [('Cappy Skin', 'romfs', True), ('Colors - Blue', 'romfs', False),
                                                                          ('Colors - Red', 'romfs', False), ('60fps - SMO60', 'patch', True)]
          and os.path.isfile(os.path.join(store, 'mods', 'Cappy Skin', 'romfs', 'ObjectData', 'Cappy.szs'))
          and os.path.isfile(os.path.join(store, 'mods', 'Cappy Skin', 'about.txt'))
          and os.path.isfile(os.path.join(store, 'exefs_patches', '60fps - SMO60', '3CA12DFAAF9C82DA064D1698DF79CDA1.ips'))
          and os.path.isfile(os.path.join(store, 'downloads', 'ips', '60fps - SMO60', '3CA12DFAAF9C82DA064D1698DF79CDA1.ips'))
          and any('cheats' in x for x in lines[said0:]),
          f"a mod's romfs/ found in its layouts (variants each a pack, off), its patches, another game's refused ({got_names}, {other!r}, {page['mods']})")
    on_card = os.path.join(s['m_dest'], 'switch', 'nx2-brerun-sw1', 'contents', '0100000000010000')
    os.makedirs(os.path.join(on_card, 'profiles'))
    with open(os.path.join(on_card, 'profiles', 'selection.txt'), 'w') as f:
        f.write('/slot=2\nMy Own Pack\n')
    swm.set_on(s, smo, 'Colors - Blue', True)
    swm.move(s, smo, 'Cappy Skin', 5)
    swm.send(s, smo, be.LogJob(lines.append))
    sel1 = open(os.path.join(on_card, 'profiles', 'selection.txt')).read()
    there = os.path.isfile(os.path.join(on_card, 'mods', 'Cappy Skin', 'romfs', 'ObjectData', 'Cappy.szs'))
    swm.remove(s, smo, 'Cappy Skin')
    swm.send(s, smo, be.LogJob(lines.append))
    sel2 = open(os.path.join(on_card, 'profiles', 'selection.txt')).read()
    check(there and sel1 == '/slot=2\nMy Own Pack\nColors - Blue\nCappy Skin\n' and sel2 == '/slot=2\nMy Own Pack\nColors - Blue\n'
          and not os.path.exists(os.path.join(on_card, 'mods', 'Cappy Skin'))
          and os.path.isdir(os.path.join(on_card, 'mods', 'Colors - Red'))
          and 'Cappy Skin' not in open(os.path.join(on_card, swm.MARK)).read(),
          f"sent to BreRun SW1's folder for the game, on in its selection after the player's own (its slot kept), taken off ({sel1!r}, {sel2!r})")
    swm.home = swm_home0
    s['a_library'] = lib0
    # GameTDB (gametdb.py) for the Switch dumps: its database read (downloaded, or given), a dump found by its name (its French or
    # European code first), or by the code given; its box (a chosen cover kept, titledb's replaced), its wrap cut into back and spine,
    # its info in French
    import gametdb as gt
    import urllib.error as ue
    s['a_library'], lib0 = os.path.join(tmp, 'lib-swmods'), s['a_library']
    gt_folder0, fetch0, tdb0 = gt.folder, be.fetch, be.titledb_index
    gt.folder = lambda: os.path.join(tmp, 'gametdb')
    be.titledb_index = lambda log, which=0: {'ids': {'0100ABCD12340000': ['Zelda Breath of the Wild', '']}, 'names': {}}
    xml = ('<?xml version="1.0" encoding="utf-8"?>\n<datafile><SwitchTDB version="1" games="3"/>'
           '<game name="Super Mario Odyssey"><id>AAACE</id><type>Switch</type><region>USA</region><locale lang="EN"><title>Super Mario Odyssey</title>'
           '<synopsis>Mario travels.</synopsis></locale><developer>Nintendo EPD</developer><publisher>Nintendo</publisher>'
           '<date year="2017" month="10" day="27"/><genre>action,platformer</genre><input players="2"/></game>'
           '<game name="Super Mario Odyssey"><id>AAACP</id><type>Switch</type><region>EUR</region><locale lang="EN"><title>Super Mario Odyssey</title></locale>'
           '<locale lang="FR"><title>Super Mario Odyssey</title><synopsis>Mario voyage.</synopsis></locale><developer>Nintendo EPD</developer>'
           '<publisher>Nintendo</publisher><date year="2017"/><genre>action,platformer</genre><input players="2"/></game>'
           '<game name="The Legend of Zelda: Breath of the Wild"><id>AAAAP</id><locale lang="EN"><title>Zelda: Breath of the Wild</title>'
           '</locale><date year="2017"/><genre>adventure,open world</genre><input players="1"/></game></datafile>\n')
    art_dir = os.path.join(tmp, 'gametdb-art')
    os.makedirs(art_dir)
    PILImage.new('RGB', (520, 840), (200, 0, 0)).save(os.path.join(art_dir, 'coverHQ-EN-AAACP.jpg'))
    PILImage.new('RGB', (1100, 840), (0, 0, 200)).save(os.path.join(art_dir, 'coverfull-EN-AAACP.jpg'))  # (2 x 519 + 62)
    PILImage.new('RGB', (520, 840), (0, 200, 0)).save(os.path.join(art_dir, 'cover-FR-AAAAP.jpg'))
    asked = []

    def fake_fetch(url, dest, timeout=30):
        asked.append(url)
        if 'switchtdb.zip' in url:
            raise ue.HTTPError(url, 403, 'Forbidden', {}, None)
        if 'switch2tdb.zip' in url:
            raise ue.HTTPError(url, 404, 'Not Found', {}, None)
        m = re.match(r'https://art\.gametdb\.com/switch/(\w+)/(\w+)/(\w+)\.jpg', url)
        here = os.path.join(art_dir, f'{m.group(1)}-{m.group(2)}-{m.group(3)}.jpg') if m else ''
        if not os.path.isfile(here):
            raise ue.HTTPError(url, 404, 'Not Found', {}, None)
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        shutil.copy(here, dest)
        return dest
    be.fetch = fake_fetch
    refused = []
    first = gt.fetch_all(s, 'switch', refused.append)
    zpath = os.path.join(tmp, 'switchtdb.zip')
    with zipfile.ZipFile(zpath, 'w') as z:
        z.writestr('switchtdb.xml', xml)
    n_games = gt.import_db(zpath, lines.append)
    gt.set_code(s, 'Untitled.xci', 'aaaap')
    os.makedirs(os.path.join(swd, 'covers'), exist_ok=True)
    with open(os.path.join(swd, 'covers', 'sources.json'), 'w') as f:
        json.dump({'Mystery': 'manual'}, f)
    PILImage.new('RGB', (300, 300), (9, 9, 9)).save(os.path.join(swd, 'covers', 'Mystery.png'))
    got = gt.fetch_all(s, 'switch', lines.append)
    again = len(asked), gt.fetch_all(s, 'switch', lines.append), len(asked)
    covers = {r['file']: r['cover'] for r in be.roms(s, 'switch')}
    with PILImage.open(os.path.join(swd, 'backs', smo[:-4] + '.jpg')) as im:
        back = (im.size, im.getpixel((5, 5))[2] > 150)
    with PILImage.open(os.path.join(swd, 'spines', smo[:-4] + '.jpg')) as im:
        spine = im.size
    info = open(os.path.join(swd, 'info', smo[:-4] + '.txt'), encoding='utf-8').read()
    info2 = open(os.path.join(swd, 'info', 'Untitled.txt'), encoding='utf-8').read()
    srcs = json.load(open(os.path.join(swd, 'covers', 'sources.json')))
    check(first == (0, 0) and any('navigateur' in x for x in refused) and n_games == 3 and got == (2, 2)
          and srcs.get(smo[:-4]) == 'gametdb:AAACP' and srcs.get('Untitled') == 'gametdb:AAAAP' and srcs.get('Mystery') == 'manual'
          and covers['Mystery.nsp'].endswith('Mystery.png') and back == ((371, 600), True) and spine[0] < 60
          and info == 'name=Super Mario Odyssey\nyear=2017\ngenre=Action / Plates-formes\nplayers=2\ndeveloper=Nintendo EPD\n'
                      'publisher=Nintendo\ndesc\nMario voyage.\n'
          and 'genre=Aventure / Monde ouvert' in info2 and again[1] == (0, 2) and again[0] == again[2],
          f"GameTDB: its base given when refused, a dump by its name (the European code) or its code, its wrap cut, its info, a chosen cover "
          f"kept, nothing asked again ({first}, {n_games}, {got}, {srcs}, {back}, {spine}, {info!r}, {again})")
    gt.folder, be.fetch, be.titledb_index = gt_folder0, fetch0, tdb0
    s['a_library'] = lib0
    # what the card holds of a console's games, and only some games sent (with their covers), the scraper's files never
    s['a_library'], lib0 = os.path.join(tmp, 'lib-pick'), s['a_library']
    pk = be.system_dir(s, 'snes')
    os.makedirs(os.path.join(pk, 'covers'))
    os.makedirs(os.path.join(pk, 'media', 'box2dfront'))
    for n in ('A.smc', 'B.smc', 'C.smc'):
        open(os.path.join(pk, n), 'wb').write(n.encode() * 600)
    open(os.path.join(pk, 'covers', 'B.jpg'), 'wb').write(b'\xff\xd8' + b'x' * 600)
    open(os.path.join(pk, 'media', 'box2dfront', 'B 0123.png'), 'wb').write(b'x')
    on_card = os.path.join(s['m_dest'] + be.card_rom_dir('snes').replace('/', os.sep))
    shutil.rmtree(on_card, ignore_errors=True)
    os.makedirs(on_card)
    shutil.copy(os.path.join(pk, 'A.smc'), on_card)
    open(os.path.join(on_card, 'C.smc'), 'wb').write(b'short')
    before = be.card_games(s, 'snes')
    be.send_roms(s, 'snes', be.LogJob(lines.append), only=['B.smc'])
    after = be.card_games(s, 'snes')
    check(before == {'A.smc': 'ok', 'C.smc': 'other'} and after == {'A.smc': 'ok', 'B.smc': 'ok', 'C.smc': 'other'}
          and os.path.isfile(os.path.join(on_card, 'covers', 'B.jpg')) and not os.path.exists(os.path.join(on_card, 'media')),
          f"the card's games seen (one cut short told apart), one game sent alone with its cover ({before}, {after})")
    # the card and the library kept together: a game the card has and the library hasn't, seen and copied into it; a game deleted in
    # the app taken off the card with its pictures, or owed to the card while it's out of reach and taken off when it's reached
    open(os.path.join(on_card, 'D.sfc'), 'wb').write(b'd' * 700)
    open(os.path.join(on_card, 'covers', 'D.png'), 'wb').write(b'\x89PNG' + b'x' * 600)
    open(os.path.join(on_card, 'notes.txt'), 'w').write('not a game')
    _files, only = be.card_check(s, 'snes')
    be.copy_from_card(s, 'snes', 'D.sfc', be.LogJob(lines.append))
    copied = os.path.getsize(os.path.join(pk, 'D.sfc')) == 700 and os.path.isfile(os.path.join(pk, 'covers', 'D.png'))
    _files, only2 = be.card_check(s, 'snes')
    be.remove_rom(s, 'snes', 'B.smc')
    gone = be.remove_from_card(s, 'snes', 'B.smc', lines.append)
    open_link0 = be.open_link
    be.open_link = lambda s_: (_ for _ in ()).throw(OSError('no console'))
    be.remove_rom(s, 'snes', 'A.smc')
    owed = be.remove_from_card(s, 'snes', 'A.smc', lines.append)
    owed_list = list((s.get('a_card_removals') or {}).get('snes', []))
    be.open_link = open_link0
    _files, only3 = be.card_check(s, 'snes')
    check(only == [{'file': 'D.sfc', 'size': 700}] and copied and only2 == [] and gone and not os.path.exists(os.path.join(on_card, 'B.smc'))
          and not os.path.exists(os.path.join(on_card, 'covers', 'B.jpg')) and owed is False and owed_list == ['A.smc']
          and not os.path.exists(os.path.join(on_card, 'A.smc')) and not (s.get('a_card_removals') or {}).get('snes') and only3 == []
          and os.path.isfile(os.path.join(on_card, 'notes.txt')),
          f"a game only on the card seen and copied; one deleted taken off the card, or owed and taken off later ({only}, {only2}, {owed_list}, {only3})")
    s['a_library'] = lib0
    # M.U.G.E.N's packs (a folder with chars/ and stages/, a lone character, a .zip): its library's entries, sent beside Mugen-NX2,
    # one taken off; an emulator's own .nro put where the menu looks for it
    s['a_library'], lib0 = os.path.join(tmp, 'lib-mugen'), s['a_library']
    pk = os.path.join(tmp, 'mugen-pack', 'MyPack')
    os.makedirs(os.path.join(pk, 'chars', 'Ryu'))
    os.makedirs(os.path.join(pk, 'stages'))
    os.makedirs(os.path.join(pk, 'sound'))
    open(os.path.join(pk, 'chars', 'Ryu', 'Ryu.def'), 'w').write('[Info]')
    open(os.path.join(pk, 'stages', 'kfm.def'), 'w').write('x')
    open(os.path.join(pk, 'stages', 'kfm.sff'), 'w').write('xx')
    open(os.path.join(pk, 'sound', 'common.snd'), 'w').write('s')
    lone = os.path.join(tmp, 'mugen-pack', 'Ken')
    os.makedirs(lone)
    open(os.path.join(lone, 'Ken.def'), 'w').write('[Info]')
    with zipfile.ZipFile(os.path.join(tmp, 'mugen-pack', 'Guile.zip'), 'w') as z:
        z.writestr('Pack/chars/Guile/Guile.def', '[Info]')
    n = (be.add_mugen_pack(s, os.path.dirname(pk), lines.append), be.add_mugen_pack(s, lone, lines.append),
         be.add_mugen_pack(s, os.path.join(tmp, 'mugen-pack', 'Guile.zip'), lines.append))
    items = [r['file'] for r in be.roms(s, 'mugen')]
    cc0 = be.card_console
    be.card_console = lambda s_, link=None: 'switch2'
    be.send_roms(s, 'mugen', be.LogJob(lines.append))
    mug = os.path.join(s['m_dest'], 'switch', 'Mugen-NX2')
    sent = os.path.isfile(os.path.join(mug, 'chars', 'Ryu', 'Ryu.def')) and os.path.isfile(os.path.join(mug, 'sound', 'common.snd'))
    seen = be.card_games(s, 'mugen')
    be.remove_rom(s, 'mugen', 'stages/kfm.def')
    be.remove_from_card(s, 'mugen', 'stages/kfm.def', lines.append)
    open(os.path.join(tmp, 'fake.nro'), 'wb').write(b'\0' * 16 + b'NRO0' + b'\0' * 64)
    be.install_app_file(s, 'mgba', os.path.join(tmp, 'fake.nro'), lines.append)
    be.card_console = cc0
    check(n == (2, 1, 1) and items == ['chars/Guile', 'chars/Ken', 'chars/Ryu', 'stages/kfm.def'] and sent
          and seen == {f: 'ok' for f in items} and not os.path.exists(os.path.join(mug, 'stages', 'kfm.sff'))
          and [r['file'] for r in be.roms(s, 'mugen')] == items[:3]
          and os.path.isfile(os.path.join(s['m_dest'], 'switch', 'mgba', 'mgba.nro')),
          f"M.U.G.E.N's packs into the library, sent, one stage taken off; an emulator's own .nro put on the card ({n}, {items}, {seen})")
    s['a_library'] = lib0
    # a port's disc (Twilight Princess: GZ2E01) read in it: the right one kept (a plain image, an RVZ's copy of its header), another
    # GameCube game sent to the GameCube, a disc it can't read refused
    def gc_disc(path, gid, rvz=False, wii=False):
        head = bytearray(0x60 if rvz else 0x20)
        at = 0x58 if rvz else 0
        if rvz:
            head[:4] = b'RVZ\x01'
            head += bytes(0x40)
        head[at:at + 6] = gid
        if wii:
            head[at + 0x18:at + 0x1C] = be.WII_MAGIC
        else:
            head[at + 0x1C:at + 0x20] = be.GC_MAGIC
        open(path, 'wb').write(bytes(head) + bytes(64))
    tsrc = os.path.join(tmp, 'tp-src')
    os.makedirs(tsrc)
    gc_disc(os.path.join(tsrc, 'Twilight Princess.iso'), b'GZ2E01')
    gc_disc(os.path.join(tsrc, 'TP.rvz'), b'GZ2E01', rvz=True)
    gc_disc(os.path.join(tsrc, 'Wind Waker.iso'), b'GZLE01')
    gc_disc(os.path.join(tsrc, 'TP PAL.rvz'), b'GZ2P01', rvz=True)
    gc_disc(os.path.join(tsrc, 'Mario Galaxy.gcm'), b'RMGP01', wii=True)
    got = be.add_roms(s, 'tp', [os.path.join(tsrc, n) for n in ('Twilight Princess.iso', 'TP.rvz', 'Wind Waker.iso', 'TP PAL.rvz', 'Mario Galaxy.gcm')],
                      lines.append)
    tp_files = sorted(os.listdir(be.system_dir(s, 'tp')))
    check(tp_files == ['TP PAL.rvz', 'TP.rvz', 'Twilight Princess.iso'] and os.path.isfile(os.path.join(be.system_dir(s, 'gc'), 'Wind Waker.iso'))
          and got[0] == 4 and len(got[1]) == 1 and 'RMGP01' in got[1][0] and be.menu_ids('tp') == ['ports']
          and be.card_rom_dir('tp') == '/switch/dusklight',
          f"a port's disc read in it: the right one kept, another game to its console, the wrong one refused ({got}, {tp_files})")
    # the menu's music: tracks for every console or one (the Switch's to both its tabs), those the menu can't read refused, sent to the
    # card, one taken off the PC taken off the card at the next send
    import music as mu
    import wave
    mu_home0 = mu.home
    mu.home = lambda: os.path.join(tmp, 'music')
    msrc = os.path.join(tmp, 'music-src')
    os.makedirs(msrc)
    with wave.open(os.path.join(msrc, 'theme.wav'), 'wb') as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(44100), w.writeframes(b'\0' * 4000)
    with wave.open(os.path.join(msrc, 'deep.wav'), 'wb') as w:
        w.setnchannels(2), w.setsampwidth(3), w.setframerate(44100), w.writeframes(b'\0' * 6000)
    open(os.path.join(msrc, 'song.mp3'), 'wb').write(b'ID3' + b'\0' * 100)
    open(os.path.join(msrc, 'song.flac'), 'wb').write(b'fLaC')
    got = (mu.add('all', [os.path.join(msrc, n) for n in ('theme.wav', 'deep.wav', 'song.flac')], lines.append),
           mu.add('switch', [os.path.join(msrc, 'song.mp3')], lines.append))
    listed = ([t['name'] for t in mu.tracks('all')], [t['name'] for t in mu.tracks('switch')])
    mu.send(s, be.LogJob(lines.append))
    mcard = os.path.join(s['m_dest'], 'retro-switch', 'music')
    there = sorted(os.path.relpath(os.path.join(b_, f), mcard).replace(os.sep, '/') for b_, _d, fs in os.walk(mcard) for f in fs)
    mu.remove('switch', 'song.mp3')
    mu.send(s, be.LogJob(lines.append))
    there2 = sorted(os.path.relpath(os.path.join(b_, f), mcard).replace(os.sep, '/') for b_, _d, fs in os.walk(mcard) for f in fs)
    check(got[0][0] == 1 and len(got[0][1]) == 2 and got[1] == (1, []) and listed == (['theme.wav'], ['song.mp3'])
          and there == ['all/theme.wav', 'switch/song.mp3', 'switch2/song.mp3'] and there2 == ['all/theme.wav'],
          f"the menu's music: chosen, the unreadable refused, sent, one taken off ({got}, {listed}, {there}, {there2})")
    mu.home = mu_home0
    # a Switch 1 save onto the Switch 2: into a free BreRun slot (the one used left alone), or beside JKSV-NS2's backups
    import saves
    import zipfile as zf
    s['a_library'], lib0 = os.path.join(tmp, 'lib-saves'), s['a_library']
    sw = be.system_dir(s, 'switch')
    os.makedirs(sw)
    open(os.path.join(sw, 'Super Mario Odyssey [0100000000010800][v0].nsp'), 'wb').write(b'x')
    back = os.path.join(tmp, 'sw1', 'JKSV', 'Super Mario Odyssey', 'Joueur - 2025')
    os.makedirs(os.path.join(back, 'slot_00'))
    open(os.path.join(back, 'common.bin'), 'w').write('sw1')
    open(os.path.join(back, 'slot_00', 'f.bin'), 'w').write('game')
    zpath = os.path.join(tmp, 'sw1', 'Joueur - 2025.zip')
    with zf.ZipFile(zpath, 'w') as z:  # (JKSV's .zip: the folder inside)
        z.write(os.path.join(back, 'common.bin'), 'Joueur - 2025/common.bin')
        z.write(os.path.join(back, 'slot_00', 'f.bin'), 'Joueur - 2025/slot_00/f.bin')
    card = s['m_dest']
    slot1 = os.path.join(card, 'switch', 'nx2-brerun-sw1', 'contents', '0100000000010000', 'saves', 'direct', 'slot-1')
    os.makedirs(slot1)
    open(os.path.join(slot1, 'common.bin'), 'w').write('switch2')
    n1 = saves.to_brerun(s, 'Super Mario Odyssey [0100000000010800][v0].nsp', back, be.LogJob(lines.append))
    n2 = saves.to_brerun(s, 'Super Mario Odyssey [0100000000010800][v0].nsp', zpath, be.LogJob(lines.append))
    base = os.path.dirname(slot1)
    os.makedirs(os.path.join(card, 'JKSV', 'Super Mario Odyssey', 'Joueur - 2026'))
    games = saves.jksv_games(s)
    name = saves.to_jksv(s, 'Super Mario Odyssey', zpath, be.LogJob(lines.append))
    check(n1 == 2 and n2 == 3 and open(os.path.join(slot1, 'common.bin')).read() == 'switch2'
          and open(os.path.join(base, 'slot-3', 'slot_00', 'f.bin')).read() == 'game'
          and games == [{'folder': 'Super Mario Odyssey', 'backups': ['Joueur - 2026']}]
          and open(os.path.join(card, 'JKSV', 'Super Mario Odyssey', name, 'common.bin')).read() == 'sw1',
          f'a Switch 1 save into free BreRun slots (the update id read as the game\'s, a .zip opened) and beside JKSV-NS2\'s ({n1}, {n2}, {games}, {name})')
    s['a_library'] = lib0
    # the Ocarina of Time randomizer: OOTRR (its stand-in here) driven over its pipe, its options in French, seeds made, built, put on the
    # card one at a time, each kept on this PC
    import randomizer as rando
    s['a_ootrr'] = os.path.join(HERE, 'fake_ootrr.py')
    be.save(s)
    sch = rando.schema(s, lines.append, fresh=True)
    labels = {x['id']: x['label'] for x in sch['settings']}
    check(labels['starting_age'] == 'Âge de départ' and sch['groups'][0]['label'] == 'Monde' and sch['presets'][1]['name'] == 'Facile'
          and sch['english'] == ['All shuffled', 'Brand new option', 'Secret'], f"the randomizer\'s options in French, a text OOTRR gained later kept in English ({sch['english']})")
    vals = rando.preset_values(sch, 'default')
    rows = {r['id']: r for g in rando.view(sch, vals) for r in g['settings']}
    adult = next(ch for ch in rows['starting_age']['choices'] if ch['id'] == 'adult')
    vals2 = rando.set_value(sch, vals, 'door_of_time', 'open')
    adult2 = next(ch for g in rando.view(sch, vals2) for r in g['settings'] if r['id'] == 'starting_age' for ch in r['choices'] if ch['id'] == 'adult')
    check(not adult['ok'] and 'Porte du Temps' in adult['why'] and adult2['ok'] and 'secret' not in [c['id'] for c in rows['starting_age']['choices']],
          'a choice another option rules out: greyed with why, free once it is changed; a hidden choice not shown')
    vals3 = rando.set_value(sch, vals, 'triforce_hunt', True)
    vals3 = rando.set_value(sch, vals3, 'triforce_goal', 80)
    goal_held = vals3['triforce_goal'] == 30  # (not over the 30 pieces in the pool)
    vals3 = rando.set_value(sch, vals3, 'triforce_count', 20)
    rows3 = {r['id'] for g in rando.view(sch, vals3) for r in g['settings']}
    check('triforce_count' not in rows and 'triforce_goal' in rows3 and goal_held and vals3['triforce_goal'] == 20 and 'location_names' not in rows3
          and 'location_names' in {r['id'] for g in rando.view(sch, vals3, niche=True) for r in g['settings']} and 'old_one' not in rows3,
          f'options shown when they apply, a number held under another, the advanced ones on demand, the retired ones never ({sorted(rows3)}, {vals3})')
    vals4 = rando.set_value(sch, vals, 'enemy_health', 612.4)
    vals4 = rando.set_value(sch, vals4, 'disabled_locations', 'A\n\n B \nC\nD')
    vals4 = rando.set_value(sch, vals4, 'starting_items', rando.toggle_choice(vals4, 'starting_items', 'bow'))
    check(vals4['enemy_health'] == 500 and vals4['disabled_locations'] == ['A', 'B', 'C'] and vals4['starting_items'] == ['bow'],
          'a number kept in its range, a list from its lines, a box ticked')
    rows5 = {r['id']: r for g in rando.view(sch, vals) for r in g['settings']}
    low = next(ch for ch in rows5['shuffle_scrubs']['choices'] if ch['id'] == 'low')
    allsh = rando.preset_values(sch, 'all_shuffled')
    rings = rando.set_value(sch, rando.set_value(sch, vals, 'key_rings', 'random'), 'shuffle_smallkeys', 'vanilla')
    rings_row = next(r for g in rando.view(sch, rings) for r in g['settings'] if r['id'] == 'key_rings')
    check(not low['ok'] and 'Désactivé' in low['why'] and allsh['shuffle_scrubs'] == 'off' and allsh['door_of_time'] == 'open'
          and 'Petites clés' in rings_row['warn'], "what this OOTRR can't do yet greyed with why, a preset without it, key rings that "
          "do nothing while small keys stay in place said so")
    try:
        rando.generate(s, dict(vals, shuffle_hideoutkeys='keysanity'), 'x', True, False, '', lines.append)
        said = ''
    except rando.OotrrError as e:
        said = str(e)
    hide = next(ch for g in rando.view(sch, vals) for r in g['settings'] if r['id'] == 'shuffle_hideoutkeys' for ch in r['choices']
                if ch['id'] == 'keysanity')
    check("« Clés du Repaire des voleurs » sur « N'importe où »" in said and not hide['ok'] and rando.history() == [],
          f'a seed OOTRR refuses: why in French, the value greyed from then on ({said})')
    pid = rando.save_preset('  Ma   course ', dict(vals2, starting_age='adult'))
    mine = rando.my_presets()
    got_back = rando.preset_values(sch, pid)
    rando.delete_preset(pid)
    check(pid == 'perso:Ma course' and [p['name'] for p in mine] == ['Ma course'] and got_back['starting_age'] == 'adult'
          and rando.my_presets() == [], 'a preset of my own: saved, put back, deleted')
    code = rando.encode(s, vals4, lines.append)
    check(rando.decode(s, code, lines.append) == vals4, 'the settings string, and back')
    try:
        rando.server(s).token = 'wrong' * 4
        rando.encode(s, vals4)
        refused = False
    except rando.OotrrError as e:
        refused = 'token' in str(e)
    rando.stop_server()
    check(refused, 'OOTRR refuses a request without its token, and says so')
    s['a_library'], lib0 = os.path.join(tmp, 'lib-oot'), s['a_library']  # (a library of its own)
    lib_sw = be.system_dir(s, 'switch')
    os.makedirs(lib_sw, exist_ok=True)
    try:
        rando.find_game(s)
        none = False
    except RuntimeError as e:
        none = 'bibliothèque Switch' in str(e)
    for n in ('The Legend of Zelda Ocarina of Time [0400486024dec000][v131072].nup.001', 'The Legend of Zelda Ocarina of Time [0400486024dec000][v131072].nup.002'):
        with open(os.path.join(lib_sw, n), 'wb') as f:
            f.write(n[-3:].encode())
    game, upd = rando.find_game(s)
    joined = open(game, 'rb').read() == b'001002' and game.endswith('.nup') and upd is None
    for n in os.listdir(lib_sw):
        os.remove(os.path.join(lib_sw, n))
    with open(os.path.join(lib_sw, 'Ocarina [0400486024DEC000].nsp'), 'wb') as f:
        f.write(b'x')
    try:
        rando.find_game(s)
        nsp = False
    except RuntimeError as e:
        nsp = '.nup' in str(e)
    os.remove(os.path.join(lib_sw, 'Ocarina [0400486024DEC000].nsp'))
    nup = os.path.join(lib_sw, 'The Legend of Zelda Ocarina of Time [0400486024dec000][v131072].nup')
    with open(nup, 'wb') as f:
        f.write(b'NUP')
    check(none and joined and nsp and rando.find_game(s) == (nup, None), 'the game found in the Switch library by its title id, its 7-Zip parts joined, an .nsp refused with why')
    card = s['m_dest']
    os.makedirs(os.path.join(card, 'kaihen'), exist_ok=True)
    job = be.LogJob(lines.append)
    first = rando.generate(s, vals, 'Premiere', True, False, 'default', lines.append)
    sol = open(os.path.join(rando.entry_dir(first), 'solution.txt'), encoding='utf-8').read()
    check('Étape 1' in sol and "Mido's top left chest : Boomerang" in sol and os.path.isfile(os.path.join(rando.entry_dir(first), 'seed.ootrr')),
          'a seed made: its file and its solution, in French words, kept on this PC')
    on_card = os.path.join(card, 'switch', 'nx2-brerun', 'contents', rando.TITLE)
    os.makedirs(os.path.join(on_card, 'profiles'), exist_ok=True)
    with open(os.path.join(on_card, 'profiles', 'selection.txt'), 'w') as f:
        f.write('/slot=2\nHD Textures\n')  # (the player's own pack and slot binding: kept)
    slot2 = os.path.join(on_card, 'saves', 'direct', 'slot-2')

    def play(text):  # (the game saving in BreRun's slot 2, the one selection.txt binds)
        os.makedirs(os.path.join(slot2, 'slot_00'), exist_ok=True)
        open(os.path.join(slot2, 'slot_00', 'caption.sav'), 'w').write(text)
        open(os.path.join(slot2, 'option.sav'), 'w').write('opt')

    def on_slot():
        p = os.path.join(slot2, 'slot_00', 'caption.sav')
        return open(p).read() if os.path.isfile(p) else None
    play('vanilla')
    rando.install(s, first, job)
    sv1 = on_slot() is None and open(os.path.join(rando.saves_home(None), 'slot_00', 'caption.sav')).read() == 'vanilla'
    play('first-progress')
    sel_on = open(os.path.join(on_card, 'profiles', 'selection.txt')).read()
    ok1 = (open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'seed.txt')).read() == 'Premiere' and
           open(os.path.join(on_card, 'retro-switch-rando.txt')).read().split()[0] == first and rando.current() == first)
    time.sleep(1.1)  # (a second seed, a second later: its own folder)
    second = rando.generate(s, vals2, 'Deuxieme', True, False, 'default', lines.append)
    with open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'left-over.txt'), 'w') as f:
        f.write('old')
    rando.install(s, second, job)
    sv2 = on_slot() is None and open(os.path.join(rando.saves_home(first), 'slot_00', 'caption.sav')).read() == 'first-progress'
    play('second-progress')
    ok2 = (open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'seed.txt')).read() == 'Deuxieme' and not os.path.exists(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'left-over.txt'))
           and [h['id'] for h in rando.history()] == [second, first] and rando.history()[0]['current'])
    try:
        rando.forget(second)
        kept = False
    except RuntimeError:
        kept = True
    shutil.rmtree(rando.card_folder(first))  # (an old seed whose mod was let go: built again from its file)
    rando.install(s, first, job)
    sv3 = (on_slot() == 'first-progress' and open(os.path.join(rando.saves_home(second), 'slot_00', 'caption.sav')).read() == 'second-progress'
           and {h['id']: h['saves'] for h in rando.history()} == {first: 2, second: 2})
    ok3 = open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'seed.txt')).read() == 'Premiere' and rando.current() == first and rando.built(first)
    # a mod an older Retro Switch left in the seed's build folder (OOTRR 0.9.1 puts it under the title id): found and sent, its .zip
    # let go; and one that came only as a .zip
    shutil.rmtree(rando.card_folder(second))
    lost = os.path.join(rando.entry_dir(second), 'build', rando.TITLE, rando.MOD_NAME, 'romfs')
    os.makedirs(lost)
    open(os.path.join(lost, 'seed.txt'), 'w').write('Deuxieme')
    open(os.path.join(rando.entry_dir(second), 'build', rando.TITLE, 'OOTRR.zip'), 'wb').write(b'PK')
    adopted = rando.built(second) and not os.path.exists(os.path.join(rando.entry_dir(second), 'build'))
    rando.install(s, second, job)
    ok4 = open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'seed.txt')).read() == 'Deuxieme'
    shutil.rmtree(rando.card_folder(second))
    zdir = os.path.join(rando.entry_dir(second), 'build', rando.TITLE)
    os.makedirs(zdir)
    with zipfile.ZipFile(os.path.join(zdir, 'OOTRR.zip'), 'w') as z:
        z.writestr('OOTRR/romfs/seed.txt', 'Zippee')
        z.writestr('OOTRR/mod.toml', 'x')
    zipped = rando.built(second) and open(os.path.join(rando.card_folder(second) + rando.CARD_ROMFS, 'seed.txt')).read() == 'Zippee'
    check(adopted and ok4 and zipped, "a mod OOTRR 0.9.1 left under the title id (or only in its .zip): taken up and sent, not built again")
    rando.install(s, first, job)
    # Link's colors: the parts in French, the look sent to OOTRR's build (a part it doesn't know left out), kept with the seed; the same
    # seed made again with other colors, its old files gone from the card
    sch_c = rando.schema(s, lines.append, fresh=True)
    parts_fr = {p['id']: (p['label'], p['group']) for p in sch_c['color_parts']}
    st_c = rando.load_state(sch_c)
    st_c['cosmetics'] = rando.cosmetics_of({'cosmetics': {'colors': 'custom', 'parts': {'kokiri': '#ff0000', 'hair': 'random', 'nope': 'x'}}})
    link_tex = os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'Model', 'Link.bntx')
    rando.recolor(s, first, st_c['cosmetics'], job)
    painted = json.load(open(link_tex))
    hist = {h['id']: h for h in rando.history()}
    rando.recolor(s, first, {'colors': 'off'}, job)
    check(parts_fr['kokiri'] == ('Tunique', 'Tunique Kokiri') and parts_fr['brand_new'][0] == 'Brand new part' and
          painted == {'colors': 'custom', 'parts': {'hair': 'random', 'kokiri': '#ff0000'}, 'title': True} and
          hist[first]['look'] == 'couleurs choisies (2)' and not os.path.exists(link_tex) and
          open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'seed.txt')).read() == 'Premiere' and
          rando.info(first)['cosmetics']['colors'] == 'off',
          f"Link's colors: in French, sent to OOTRR's build, the seed made again with others and its old files gone ({painted}, {hist[first].get('look')})")
    # NX2 BreRun's logs for the game, copied from the card
    with open(os.path.join(on_card, 'log.txt'), 'w') as f:
        f.write('start\nDirect: RomFS pack OOTRR applied (1200 files)\nend\n')
    log_lines = []
    got_logs = rando.brerun_logs(s, be.LogJob(log_lines.append))
    hints = rando.brerun_hints('[mods] using unmodified RomFS: Could not read the base RomFS tables.\n')
    check(len(hints) == 1 and '187 000' in hints[0] and 'LayeredFS' in hints[0], f"BreRun's refusal of the game's RomFS explained in French ({hints})")
    check(open(os.path.join(got_logs, 'log.txt')).read().startswith('start') and any('pack OOTRR applied' in x for x in log_lines),
          f"NX2 BreRun's log for the game copied to the PC, what it says of the mods shown ({got_logs})")
    os.remove(os.path.join(on_card, 'log.txt'))
    # a seed Retro Switch 0.1 put in the game's loose romfs/ (beside our mark): moved into the pack, the loose folder gone
    lost_card = rando.card_folder(first) + rando.CARD_ROMFS.replace('/', os.sep)
    old_layout = rando.card_folder(first) + rando.OLD_ROMFS.replace('/', os.sep)
    os.makedirs(os.path.dirname(old_layout), exist_ok=True)
    os.replace(lost_card, old_layout)
    shutil.rmtree(os.path.join(on_card, 'mods'))
    shutil.copytree(old_layout, os.path.join(on_card, 'romfs'))
    rando.install(s, first, job)
    migrated = (not os.path.exists(os.path.join(on_card, 'romfs')) and
                open(os.path.join(on_card, 'mods', 'OOTRR', 'romfs', 'seed.txt')).read() == 'Premiere')
    rando.forget(second)
    play('first-again')
    rando.uninstall(s, job)
    check(sv1 and sv2 and sv3 and on_slot() == 'vanilla' and
          open(os.path.join(rando.saves_home(first), 'slot_00', 'caption.sav')).read() == 'first-again' and
          open(os.path.join(rando.saves_home(first) + '.prev', 'slot_00', 'caption.sav')).read() == 'first-progress',
          f"each seed's saves: kept on this PC when it leaves the card, back when it does, an empty slot for a new one, the game's own back "
          f"once the randomizer is off ({sv1}, {sv2}, {sv3}, {on_slot()})")
    sel_off = open(os.path.join(on_card, 'profiles', 'selection.txt')).read()
    check(sel_on == '/slot=2\nHD Textures\nOOTRR\n' and sel_off == '/slot=2\nHD Textures\n' and migrated and
          not os.path.exists(os.path.join(on_card, 'mods', 'OOTRR')),
          f"the seed as BreRun's mod pack OOTRR, turned on in its selection (the player's packs and slot kept), off once taken away; "
          f"one in the old loose romfs/ moved into the pack ({sel_on!r}, {sel_off!r}, {migrated})")
    check(ok1 and ok2 and kept and ok3 and [h['id'] for h in rando.history()] == [first] and not os.path.exists(os.path.join(on_card, 'mods', 'OOTRR', 'romfs'))
          and rando.current() is None, f'a seed on the card in the old one\'s place, the old one kept here and put back, the card cleared on demand ({ok1}, {ok2}, {kept}, {ok3}, {[h["id"] for h in rando.history()]})')
    rando.stop_server()
    shutil.rmtree(os.path.join(card, 'kaihen'))
    s['a_library'] = lib0
    # OOTRR's release for this PC: downloaded once, checked by its SHA256SUMS.txt, a spoiled download refused
    import tarfile
    pack = os.path.join(tmp, 'ootrr.tar.gz')
    exe_src = os.path.join(tmp, 'ootrr-bin')
    with open(exe_src, 'w') as f:
        f.write('#!/bin/sh\n')
    with tarfile.open(pack, 'w:gz') as z:
        z.add(exe_src, arcname='OOTRR-9.9.9-linux-x86_64/ootrr')
    blob = open(pack, 'rb').read()
    name = rando.asset_name('v9.9.9')
    sums = f'{hashlib.sha256(blob).hexdigest()}  {name}\n'.encode()
    rel = {'tag_name': 'v9.9.9', 'assets': [{'name': name, 'browser_download_url': 'a'}, {'name': 'SHA256SUMS.txt', 'browser_download_url': 's'}]}
    real_open, real_fetch, home0 = be.urllib.request.urlopen, be.fetch, be.core.HOME
    be.urllib.request.urlopen = lambda req, timeout=0: Resp(json.dumps(rel).encode())
    be.fetch = lambda url, dest, timeout=0: open(dest, 'wb').write(blob if url == 'a' else sums)
    be.core.HOME = os.path.join(tmp, 'home-ootrr')
    try:
        s2 = dict(s, a_ootrr='')
        exe = rando.ootrr_exe(s2, lines.append) if os.name != 'nt' else ''
        got = os.name == 'nt' or (exe.endswith(os.path.join('v9.9.9', 'OOTRR-9.9.9-linux-x86_64', 'ootrr')) and os.access(exe, os.X_OK))
        rel['tag_name'] = 'v9.9.10'
        rel['assets'][0]['name'] = rando.asset_name('v9.9.10')
        try:
            rando.ootrr_exe(s2, lines.append)
            spoiled = False
        except RuntimeError as e:
            spoiled = 'SHA-256' in str(e)
    finally:
        be.urllib.request.urlopen, be.fetch, be.core.HOME = real_open, real_fetch, home0
    check(got and spoiled, 'OOTRR downloaded from its release and checked, a download that fails its SHA256SUMS.txt refused')
    # its nightly build (a_ootrr_nightly): the release « nightly-build », the version read from its files' names, a folder of its own
    nv = '1.0.0-nightly.20261223.85'
    with tarfile.open(pack, 'w:gz') as z:
        z.add(exe_src, arcname=f'OOTRR-{nv}-linux-x86_64/ootrr')
    blob = open(pack, 'rb').read()
    sums = f'{hashlib.sha256(blob).hexdigest()}  {rando.asset_name(nv)}\n'.encode()
    nrel = {'tag_name': 'nightly-build', 'assets': [{'name': rando.asset_name(nv), 'browser_download_url': 'a'},
                                                     {'name': f'OOTRR-{nv}-windows-x64-portable.zip', 'browser_download_url': 'w'},
                                                     {'name': 'SHA256SUMS.txt', 'browser_download_url': 's'}]}
    asked = []
    be.urllib.request.urlopen = lambda req, timeout=0: (asked.append(req.full_url), Resp(json.dumps(nrel).encode()))[1]
    be.fetch = lambda url, dest, timeout=0: open(dest, 'wb').write(blob if url == 'a' else sums)
    be.core.HOME = os.path.join(tmp, 'home-ootrr')
    try:
        exe = rando.ootrr_exe(dict(s, a_ootrr='', a_ootrr_nightly=True), lines.append) if os.name != 'nt' else ''
        got = os.name == 'nt' or (asked and asked[0].endswith('/releases/tags/nightly-build') and os.path.join(nv, f'OOTRR-{nv}-linux-x86_64', 'ootrr') in exe)
    finally:
        be.urllib.request.urlopen, be.fetch, be.core.HOME = real_open, real_fetch, home0
    check(got, "OOTRR's nightly build: its release « nightly-build », its version from its files, a folder of its own")
    # the ports (ports.py): a release laid out as the card whatever its shape, sent, listed for the menu (ports.txt); the player's
    # files checked, made ready (a ROM's byte order, Balatro.exe's .zip, an APK's libraries) and sent where each program looks
    import hashlib as _h
    import ports
    pcard = s['m_dest']
    os.makedirs(os.path.join(pcard, 'kaihen'), exist_ok=True)
    pdir = os.path.join(tmp, 'portrel')
    os.makedirs(pdir, exist_ok=True)

    def zipped(name, files):
        path = os.path.join(pdir, name)
        with zipfile.ZipFile(path, 'w') as z:
            for k, v in files.items():
                z.writestr(k, v)
        return path

    def card_text(rel):
        p = os.path.join(pcard, rel)
        return open(p, encoding='latin-1').read() if os.path.isfile(p) else None
    lay = [ports.lay_out(ports.PORT['pd'], zipped('a.zip', {'switch/perfectdark.nro': 'NRO', 'switch/pd/data/README.txt': 'x'}), os.path.join(tmp, 'lay1')),
           ports.lay_out(ports.PORT['brotato'], zipped('b.zip', {'brotato-switch2/brotato/brotato.nro': 'NRO', 'brotato-switch2/brotato/override.cfg': 'c',
                                                                'brotato-switch2/README.md': 'r'}), os.path.join(tmp, 'lay2')),
           ports.lay_out(ports.PORT['s3air'], zipped('c.zip', {'sonic3air.nro': 'NRO', 'data/gamedata.bin': 'g'}), os.path.join(tmp, 'lay3')),
           ports.lay_out(ports.PORT['uzdoom'], zipped('d.zip', {'UZDoom-NX2-1.0/switch/uzdoom-nx2/uzdoom-nx2.nro': 'NRO',
                                                               'UZDoom-NX2-1.0/switch/uzdoom-nx2/iwads/freedoom1.wad': 'W'}), os.path.join(tmp, 'lay4'))]
    try:
        ports.lay_out(ports.PORT['pd'], zipped('e.zip', {'../evil.nro': 'x'}), os.path.join(tmp, 'lay5'))
        evil = False
    except RuntimeError:
        evil = True
    check(lay[0] == ('/switch/perfectdark.nro', ['switch/pd/data/README.txt', 'switch/perfectdark.nro']) and
          lay[1] == ('/switch/brotato/brotato.nro', ['switch/brotato/brotato.nro', 'switch/brotato/override.cfg']) and
          lay[2] == ('/switch/sonic3air_switch/sonic3air.nro', ['switch/sonic3air_switch/data/gamedata.bin', 'switch/sonic3air_switch/sonic3air.nro']) and
          lay[3][0] == '/switch/uzdoom-nx2/uzdoom-nx2.nro' and evil,
          f"a port's release laid out as the card: a .zip with switch/, inside a folder, around its .nro's folder, at its top; a path out refused ({lay})")
    zvc = zipped('vicecity-switch2-1.0.0.zip', {'switch/vicecity.nro': 'NRO', 'switch/gtavc/data/main.scm': 'PORT', 'switch/gtavc/TEXT/american.gxt': 'PORT'})
    real_rel, real_dl = ports.latest_release, ports.download
    ports.latest_release = lambda repo: [{'tag_name': 'v1.0.0', 'assets': [
        {'name': 'notes.txt', 'browser_download_url': 'x'},
        {'name': 'vicecity-switch2-1.0.0.zip', 'browser_download_url': zvc, 'digest': 'sha256:' + _h.sha256(open(zvc, 'rb').read()).hexdigest()}]}]
    ports.download = lambda url, dest: (os.makedirs(os.path.dirname(dest), exist_ok=True), shutil.copyfile(url, dest))
    pjob = be.LogJob(lines.append)
    try:
        ports.install(s, 'vc', pjob)
    finally:
        ports.latest_release, ports.download = real_rel, real_dl
    steam = os.path.join(tmp, 'GTA Vice City')
    for n in ports.VC_FOLDERS:
        os.makedirs(os.path.join(steam, n.lower() if n == 'TEXT' else n))
    open(os.path.join(steam, 'data', 'main.scm'), 'w').write('GAME')
    open(os.path.join(steam, 'data', 'other.dat'), 'w').write('GAME')
    open(os.path.join(steam, 'models', 'gta3.img'), 'w').write('GAME')
    open(os.path.join(steam, 'gta-vc.exe'), 'w').write('EXE')
    v0 = [x for x in ports.view() if x['id'] == 'vc'][0]
    ports.add_game(s, 'vc', steam, pjob)
    v1 = [x for x in ports.view() if x['id'] == 'vc'][0]
    listed = card_text('retro-switch/launcher/ports.txt') or ''
    check(card_text('switch/vicecity.nro') == 'NRO' and listed.startswith('vc|GTA Vice City|reVC|/switch/vicecity.nro|/switch/gtavc/models|') and
          card_text('switch/gtavc/data/main.scm') == 'PORT' and card_text('switch/gtavc/data/other.dat') == 'GAME' and
          card_text('switch/gtavc/models/gta3.img') == 'GAME' and card_text('switch/gtavc/TEXT/american.gxt') == 'PORT' and
          card_text('switch/gtavc/gta-vc.exe') is None and v0['installed'] == 'v1.0.0' and not v0['ready'] and v1['ready'],
          f"a port installed from its release and listed for the menu; the game's folders sent beside it, the port's own files kept ({listed!r}, {v0}, {v1})")
    z64 = bytearray(64)
    z64[0:4] = b'\x80\x37\x12\x40'
    z64[0x3B:0x3F] = b'NPDE'
    v64 = bytearray(64)
    v64[0::2], v64[1::2] = z64[1::2], z64[0::2]
    rom = os.path.join(tmp, 'Perfect Dark (USA).v64')
    open(rom, 'wb').write(bytes(v64))
    ports.add_game(s, 'pd', rom, pjob)
    pal = bytearray(z64)
    pal[0x3E] = ord('P')
    open(rom, 'wb').write(bytes(pal))
    try:
        ports.add_game(s, 'pd', rom, pjob)
        refused = False
    except RuntimeError as e:
        refused = 'américaine' in str(e)
    check(open(os.path.join(pcard, 'switch', 'pd', 'data', 'pd.ntsc-final.z64'), 'rb').read() == bytes(z64) and refused,
          "Perfect Dark's ROM put in the .z64 order under the name the port wants; a European one refused")
    exe = os.path.join(tmp, 'Balatro.exe')
    with open(exe, 'wb') as f:
        f.write(b'MZ' + b'\0' * 100)
    with zipfile.ZipFile(exe, 'a') as z:
        z.writestr('main.lua', 'print(1)')
        z.writestr('resources/x.png', 'P')
    ports.add_game(s, 'balatro', exe, pjob)
    apk = zipped('gd.apk', {'lib/arm64-v8a/libcocos2dcpp.so': 'C', 'lib/arm64-v8a/libfmod.so': 'F', 'lib/armeabi-v7a/libfmod.so': '32',
                            'assets/a.png': 'A', 'classes.dex': 'D'})
    ports.add_game(s, 'gdash', apk, pjob)
    roms_dir = os.path.join(tmp, 'many')
    os.makedirs(os.path.join(roms_dir, 'sub'))
    wbfs = bytearray(0x400)
    wbfs[0:4] = b'WBFS'
    wbfs[0x200:0x206] = b'RMCP01'
    open(os.path.join(roms_dir, 'Mario Kart Wii.wbfs'), 'wb').write(bytes(wbfs))
    open(os.path.join(roms_dir, 'other.iso'), 'w').write('x')
    ports.add_game(s, 'kaikart', os.path.join(roms_dir, 'Mario Kart Wii.wbfs'), pjob)
    gog = os.path.join(tmp, 'Diablo')
    os.makedirs(gog)
    open(os.path.join(gog, 'DIABDAT.MPQ'), 'w').write('M')
    open(os.path.join(gog, 'readme.txt'), 'w').write('r')
    ports.add_game(s, 'diablo', gog, pjob)
    check(card_text('switch/balatro/game/main.lua') == 'print(1)' and card_text('switch/balatro/game/resources/x.png') == 'P' and
          card_text('switch/gdash/libcocos2dcpp.so') == 'C' and card_text('switch/gdash/libfmod.so') == 'F' and card_text('switch/gdash/assets/a.png') == 'A'
          and card_text('switch/gdash/classes.dex') is None and os.path.isfile(os.path.join(pcard, 'wiicompiled', 'Mario Kart Wii.wbfs')) and
          not os.path.exists(os.path.join(pcard, 'wiicompiled', 'other.iso')) and card_text('switch/devilutionx/DIABDAT.MPQ') == 'M' and
          card_text('switch/devilutionx/readme.txt') is None and not os.path.exists(steam + '.sent.json') and not os.path.exists(gog + '.sent.json'),
          "the game's files for Balatro (out of Balatro.exe), Geometry Dash (out of its APK), KaiKart (the .wbfs alone, RMCP01 read in it) and Diablo "
          "(its .mpq alone): each where its program looks, nothing written beside the player's folders")
    # FF XIII-2 (built here): the disc's folder checked by game_files.py (Title ID, Media ID), its xex kept for the build; then the build
    # (a stand-in build.sh in a copy of port/ff13-2-switch2) and its SD folder onto the card, its line in ports.txt
    import struct as _st
    def xex(media):
        h = bytearray(0x200)
        h[:4] = b'XEX2'
        _st.pack_into('>I', h, 0x14, 1)
        _st.pack_into('>II', h, 0x18, 0x00040006, 0x100)
        _st.pack_into('>IIII', h, 0x100, media, (6 << 8) | 11, 0, 0x53510806)
        return bytes(h)
    disc = os.path.join(tmp, 'FINAL_FANTASY_XIII_2')
    os.makedirs(os.path.join(disc, 'alba_data'))
    open(os.path.join(disc, 'alba_data', 'a.bin'), 'w').write('A')
    for n in ('default', 'z0070', 'z0130', 'z0160', 'z0161'):
        open(os.path.join(disc, n + '.xex'), 'wb').write(xex(0x02E81F15))
        open(os.path.join(disc, n + '.xexp'), 'wb').write(xex(0x02E81F15))
    fake_port = os.path.join(tmp, 'ff132-port')
    os.makedirs(fake_port)
    shutil.copyfile(os.path.join(ports.FF132_DIR, 'game_files.py'), os.path.join(fake_port, 'game_files.py'))
    open(os.path.join(fake_port, 'ff13-2-switch2.patch'), 'w').write('patch')
    open(os.path.join(fake_port, 'build.sh'), 'w').write(
        'set -e\nfor a in "$@"; do case $a in GAME=*) g=${a#GAME=};; esac; done\ntest -f "$g/default.xexp"\n'
        'o=$HOME/ff13-2-switch2/out/sd/switch/fnxf_xiii-2; mkdir -p "$o"; echo NRO > "$o/fnxf_xiii-2.nro"; echo building\n')
    real_dir, real_home = ports.FF132_DIR, os.environ.get('HOME')
    ports.FF132_DIR, os.environ['HOME'] = fake_port, os.path.join(tmp, 'wsl-home')
    try:
        ports.add_game(s, 'ff132', disc, pjob)
        bad = os.path.join(tmp, 'FF-other')
        shutil.copytree(disc, bad)
        open(os.path.join(bad, 'default.xex'), 'wb').write(xex(0x12345678))
        try:
            ports.add_game(s, 'ff132', bad, pjob)
            refused = False
        except RuntimeError:
            refused = True
        ports.add_game(s, 'ff132', disc, pjob)
        ports.install(s, 'ff132', pjob) if os.name != 'nt' else None
    finally:
        ports.FF132_DIR = real_dir
        if real_home is None:
            os.environ.pop('HOME', None)
        else:
            os.environ['HOME'] = real_home
    check(refused and card_text('switch/fnxf_xiii-2/assets/default.xex') is not None and card_text('switch/fnxf_xiii-2/assets/alba_data/a.bin') == 'A'
          and (os.name == 'nt' or (card_text('switch/fnxf_xiii-2/fnxf_xiii-2.nro') == 'NRO\n' and 'ff132|' in (card_text('retro-switch/launcher/ports.txt') or '')
                                   and ports.record('ff132').get('tag', '').startswith('build-'))),
          "FF XIII-2: the disc's folder checked (another Media ID refused) and sent to assets/, built by build.sh, its NRO and its line on the card")
    # FF XIII (Gungnir): three discs in one folder, disc 1 first (by the disc number in its xex), the others without what it has;
    # a port's picture: made small and sent where the menu looks for it
    def xex13(media, disc):
        h = bytearray(0x200)
        h[:4] = b'XEX2'
        _st.pack_into('>I', h, 0x14, 1)
        _st.pack_into('>II', h, 0x18, 0x00040006, 0x100)
        _st.pack_into('>IIII', h, 0x100, media, 0, 0, 0x535107E4)
        h[0x100 + 18] = disc
        return bytes(h)
    discs = os.path.join(tmp, 'FF13')
    for name, media, n in (('Disc 2', 0x602A3E5B, 2), ('Disc 1', 0x602A3E5A, 1), ('Disc 3', 0x602A3E5C, 3)):
        d = os.path.join(discs, name, 'white_data')
        os.makedirs(d)
        open(os.path.join(discs, name, 'default.xex'), 'wb').write(xex13(media, n))
        open(os.path.join(d, 'common.bin'), 'w').write(f'disc{n}')
        open(os.path.join(d, f'only{n}.bin'), 'w').write(f'{n}')
    ports.add_game(s, 'ff13', discs, pjob)
    pic = os.path.join(tmp, 'cover-ff13.png')
    open(pic, 'wb').write(open(os.path.join(HERE, 'icon.png'), 'rb').read() if os.path.isfile(os.path.join(HERE, 'icon.png'))
                          else b'\x89PNG\r\n\x1a\n')
    ports.set_image(s, 'ff13', pic, pjob)
    check(card_text('switch/fnxf_xiii/assets/white_data/common.bin') == 'disc1' and card_text('switch/fnxf_xiii/assets/white_data/only2.bin') == '2'
          and card_text('switch/fnxf_xiii/assets/white_data/only3.bin') == '3'
          and os.path.isfile(os.path.join(pcard, 'retro-switch', 'launcher', 'ports', 'ff13.jpg'))
          and ports.view()[[v['id'] for v in ports.view()].index('ff13')]['image'],
          "FF XIII: three discs, disc 1's files first, discs 2 and 3 without the ones it has; its picture sent to the menu's ports/")
    # the same three discs as Xbox 360 disc images (.iso, XDVDFS at an XGD2 offset for one): each read in place (Title ID, disc), its
    # files taken out on the PC, then as above; an image of another game refused
    def xiso(path, tree, base=0):
        data = {}  # sector -> bytes
        nxt = [0x10000 // 2048 + 1]

        def put(b):
            sec = nxt[0]
            data[sec] = b
            nxt[0] += max(1, -(-len(b) // 2048))
            return sec

        def dirent(d):
            items = sorted(d.items())
            recs = []
            for name, v in items:
                if isinstance(v, dict):
                    body = dirent(v)
                    recs.append((name, put(body), len(body), 0x10))
                else:
                    recs.append((name, put(v), len(v), 0x80))
            out, offs = bytearray(), []
            for name, sec, size, attr in recs:
                offs.append(len(out))
                e = _st.pack('<HHIIBB', 0, 0, sec, size, attr, len(name)) + name.encode()
                out += e + b'\xff' * (-len(e) % 4)
            for i in range(len(recs) - 1):  # (a list down the right branch)
                _st.pack_into('<H', out, offs[i] + 2, offs[i + 1] // 4)
            return bytes(out)
        root = dirent(tree)
        rsec = put(root)
        with open(path, 'wb') as f:
            f.seek(base + 0x10000)
            f.write(b'MICROSOFT*XBOX*MEDIA' + _st.pack('<II', rsec, len(root)))
            for sec, b in data.items():
                f.seek(base + sec * 2048)
                f.write(b)
            f.seek(base + nxt[0] * 2048)
            f.write(b'\0' * 2048)
    isodir = os.path.join(tmp, 'FF13-iso')
    os.makedirs(isodir)
    for n, media in ((1, 0x602A3E5A), (2, 0x602A3E5B), (3, 0x602A3E5C)):
        xiso(os.path.join(isodir, f'Final Fantasy XIII (Disc {n}).iso'),
             {'default.xex': xex13(media, n), 'white_data': {'common.bin': f'iso{n}'.encode(), f'only{n}.bin': f'i{n}'.encode()}},
             base=0xFD90000 if n == 2 else 0)
    shutil.rmtree(os.path.join(pcard, 'switch', 'fnxf_xiii'), ignore_errors=True)
    for f in os.listdir(ports.home('ff13')):
        if f.endswith('.sent.json'):
            os.remove(os.path.join(ports.home('ff13'), f))
    ports.add_game(s, 'ff13', isodir, pjob)
    other = os.path.join(tmp, 'other-iso')
    os.makedirs(other)
    xiso(os.path.join(other, 'Fable II.iso'), {'default.xex': xex(0x02E81F15)})
    try:
        ports.add_game(s, 'ff13', other, pjob)
        refused = False
    except RuntimeError:
        refused = True
    check(refused and card_text('switch/fnxf_xiii/assets/white_data/common.bin') == 'iso1' and card_text('switch/fnxf_xiii/assets/white_data/only2.bin') == 'i2'
          and card_text('switch/fnxf_xiii/assets/white_data/only3.bin') == 'i3' and card_text('switch/fnxf_xiii/assets/default.xex') is not None,
          "FF XIII from its three .iso: each read in place (Title ID, disc), its files taken out on the PC and sent as from folders; "
          "another game's image refused")
    # Zelda 3 HD-2D: the ROM prepared on the PC by the game's own tools, taken from its installed package (a stand-in prepare.py
    # here), zelda3_assets.dat from the USA ROM onto the card; another game's ROM refused
    zh = ports.home('zelda3hd')
    os.makedirs(os.path.join(zh, 'downloads'), exist_ok=True)
    zpkg = os.path.join(zh, 'downloads', 'zelda3-hd2d-switch2.zip')
    with zipfile.ZipFile(zpkg, 'w') as z:
        z.writestr('switch/zelda3-hd2d/zelda3-hd2d.nro', b'NRO')
        z.writestr('switch/zelda3-hd2d/prepare/hd2d/prepare.py',
                   'import os, sys\nfolder = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))\n'
                   'open(os.path.join(folder, "zelda3_assets.dat"), "wb").write(open(sys.argv[1], "rb").read()[:16])\nprint("done")\n')
    zr = ports.record('zelda3hd')
    zr['asset'] = 'zelda3-hd2d-test-1/zelda3-hd2d-switch2.zip'
    ports._save_record('zelda3hd', zr)
    zrom = os.path.join(tmp, 'Zelda3 (USA).sfc')
    zdata = bytearray(1 << 20)
    zdata[0x7FC0:0x7FD5] = b'THE LEGEND OF ZELDA  '
    open(zrom, 'wb').write(b'\0' * 0x200 + bytes(zdata))  # (with the 512-byte header of a .smc)
    import hashlib as _hl
    usa0, ports.ZELDA3_USA = ports.ZELDA3_USA, _hl.sha1(bytes(zdata)).hexdigest()
    try:
        ports.add_game(s, 'zelda3hd', zrom, pjob)
        other_rom = os.path.join(tmp, 'Mario.sfc')
        open(other_rom, 'wb').write(b'\0' * (1 << 20))
        try:
            ports.add_game(s, 'zelda3hd', other_rom, pjob)
            zrefused = False
        except RuntimeError:
            zrefused = True
    finally:
        ports.ZELDA3_USA = usa0
    check(zrefused and card_text('switch/zelda3-hd2d/zelda3_assets.dat') == '\0' * 16,
          "Zelda 3 HD-2D: the ROM prepared on the PC by the tools of its installed package, zelda3_assets.dat sent; another ROM refused")
    # Triforge: its package laid out for the card without what stays on the PC (the converter, the PC tools); the ROM (the
    # French one as well) made into zelda3_assets.dat by the converter of the installed package (a stand-in here), sent
    # beside the .nro; another game's ROM refused before anything runs
    th = ports.home('triforge')
    os.makedirs(os.path.join(th, 'downloads'), exist_ok=True)
    tpkg = os.path.join(th, 'downloads', 'triforge-full-switch2.zip')
    with zipfile.ZipFile(tpkg, 'w') as z:
        z.writestr('switch/Triforge/Triforge.nro', b'NRO')
        z.writestr('switch/Triforge/VERSION.txt', b'V')
        z.writestr('prepare/Triforge.RomData.exe', b'EXE')
        z.writestr('LICENSE-Triforge.txt', b'MIT')
    tnro, tfiles = ports.lay_out(ports.PORT['triforge'], tpkg, os.path.join(tmp, 'tf-card'))
    tr = ports.record('triforge')
    tr['asset'] = 'triforge-full-test-1/triforge-full-switch2.zip'
    ports._save_record('triforge', tr)
    ttools = os.path.join(th, 'tools', 'triforge-full-test-1')
    os.makedirs(ttools, exist_ok=True)
    texe = os.path.join(ttools, 'Triforge.RomData.exe')
    open(texe, 'w').write('#!%s\nimport os, sys\nos.makedirs(sys.argv[2], exist_ok=True)\n'
                          'open(os.path.join(sys.argv[2], "zelda3_assets.dat"), "wb").write(open(sys.argv[1], "rb").read()[-8:])\n'
                          'open(os.path.join(sys.argv[2], "other.log"), "w").write("x")\nprint("France")\n' % sys.executable)
    os.chmod(texe, 0o755)
    trom = os.path.join(tmp, 'Zelda3 (France).sfc')
    tdata = bytearray(1 << 20)
    tdata[0x7FC0:0x7FD5] = b'THE LEGEND OF ZELDA  '
    tdata[-8:] = b'FRANCE!!'
    open(trom, 'wb').write(bytes(tdata))
    name0, ports.os.name = ports.os.name, 'nt'
    try:
        ports.add_game(s, 'triforge', trom, pjob)
        try:
            ports.add_game(s, 'triforge', other_rom, pjob)
            trefused = False
        except RuntimeError:
            trefused = True
    finally:
        ports.os.name = name0
    check(tnro == '/switch/Triforge/Triforge.nro' and tfiles == ['switch/Triforge/Triforge.nro', 'switch/Triforge/VERSION.txt']
          and trefused and card_text('switch/Triforge/zelda3_assets.dat') == 'FRANCE!!' and card_text('switch/Triforge/other.log') is None,
          "Triforge: the package on the card without its PC files; the French ROM made into zelda3_assets.dat by the package's "
          "converter, sent beside the .nro; another ROM refused")
    # Triforge's mods (triforge_mods.py): the catalogue read, the newest version downloaded and checked, sent to the profile's Mods
    # with the other versions of that mod taken off; one refused when its download isn't the catalogue's; one taken off the card
    import hashlib
    import triforge_mods
    tmods = os.path.join(pcard, 'switch', 'Triforge', 'Profile', 'Mods')
    os.makedirs(os.path.join(tmods, 'Randomizer'), exist_ok=True)
    open(os.path.join(tmods, 'Randomizer-2.9.0.tfmod'), 'wb').write(b'old')
    open(os.path.join(tmods, 'Randomizer', 'mod.dll'), 'wb').write(b'dll')
    open(os.path.join(tmods, 'RandomizerPlus-1.0.tfmod'), 'wb').write(b'other')
    good = b'PK-new-randomizer'
    cat = {'format': 1, 'mods': [
        {'id': 'Randomizer', 'name': 'Randomizer', 'author': 'Lejiww', 'description': 'Beta. Items shuffled.\n\nMore.', 'website': 'https://x',
         'versions': [{'version': '3.0.0', 'url': 'https://x/r3.tfmod', 'sha256': hashlib.sha256(good).hexdigest(), 'size': len(good)},
                      {'version': '2.9.0', 'url': 'https://x/r29.tfmod', 'sha256': '0', 'size': 3}]},
        {'id': 'LinkToTheFirst', 'name': 'Link to the First', 'author': 'c', 'description': 'You need your own NES ROM file (.nes).',
         'versions': [{'version': '0.27.2', 'url': 'https://x/l.tfmod', 'sha256': 'f' * 64, 'size': 5}]}]}
    with open(os.path.join(triforge_mods.home(), 'index.json'), 'w') as f:
        json.dump(cat, f)
    dl0 = ports.download

    def fake_dl(url, dest):
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        open(dest, 'wb').write(good if url.endswith('r3.tfmod') else b'bad')
    ports.download = fake_dl
    try:
        triforge_mods.install(s, 'Randomizer', pjob)
        try:
            triforge_mods.install(s, 'LinkToTheFirst', pjob)
            mrefused = False
        except RuntimeError:
            mrefused = True
    finally:
        ports.download = dl0
    mview = {m['id']: m for m in triforge_mods.view()}
    words_sent = os.path.isfile(os.path.join(pcard, 'switch', 'Triforge', 'ModLanguages', 'fr.po'))
    check(sorted(os.listdir(tmods)) == ['Randomizer', 'Randomizer-3.0.0.tfmod', 'RandomizerPlus-1.0.tfmod'] and mrefused
          and open(os.path.join(tmods, 'Randomizer-3.0.0.tfmod'), 'rb').read() == good
          and mview['Randomizer']['installed'] == '3.0.0' and mview['Randomizer']['about'] == 'Beta. Items shuffled.'
          and mview['LinkToTheFirst']['needs_rom'] and not mview['Randomizer']['needs_rom']
          and not os.path.exists(os.path.join(triforge_mods.home(), 'downloads', 'LinkToTheFirst-0.27.2.tfmod')) and words_sent,
          "Triforge's mods: the newest version checked and sent to the profile's Mods, the older one taken off, their French beside; "
          "a bad download refused")
    import rs_i18n
    tfr = triforge_mods._french()
    check(rs_i18n.lang() == 'fr' and mview['Randomizer']['name'] == 'Randomizer' and tfr.get('Cheats', {}).get('name') == 'Triches'
          and all(v.get('fr') and v.get('en') for v in tfr.values()),
          "Triforge's mods: their names and descriptions in French, the English kept while a description stays as translated")
    triforge_mods.remove(s, 'Randomizer', pjob)
    nes = os.path.join(tmp, 'zelda1.nes')
    open(nes, 'wb').write(b'NES\x1a' + b'\0' * 12)
    triforge_mods.send_rom(s, nes, pjob)
    try:
        triforge_mods.send_rom(s, trom, pjob)
        nrefused = False
    except RuntimeError:
        nrefused = True
    check(os.listdir(tmods) == ['RandomizerPlus-1.0.tfmod'] and 'Randomizer' not in triforge_mods._installed()
          and os.path.isfile(os.path.join(pcard, 'switch', 'Triforge', 'home', 'Downloads', 'zelda1.nes')) and nrefused,
          "Triforge's mods: one taken off the card (its package and its folder); a NES ROM sent where the game's file screen opens")
    shutil.rmtree(os.path.join(pcard, 'kaihen'), ignore_errors=True)
    # the homebrews not on the card, or with a newer release (updates.py): read on the card and on GitHub, known at once once installed
    import updates
    upd = updates.load()
    rels = {'Tenno6/dusklight-ounce': {'tag': 'v0.6', 'sizes': {'dusklight.nro': 200}}, 'Pyro1992/Dusklight-NX2': {'tag': 'v3', 'sizes': {'dusklight-nx2.nro': 999}},
            'MegaCadeDev/dolphin-nx2': {'tag': 'v2', 'sizes': {'dolphin.nro': 300}}, 'OverkillLabs3/vicecity-switch2': {'tag': 'v1.1.0', 'sizes': {'x.zip': 1}},
            'byizmysh/nx2-brerun': {'tag': 'v1.3', 'sizes': {'nx2-brerun-v1.3.nro': 5}}}
    updates.check_latest(upd, True, release=lambda repo: rels.get(repo))
    asked = len(upd['latest'])
    updates.check_latest(upd, False, release=lambda repo: 1 / 0)  # (asked again within 6 hours: not)
    os.makedirs(os.path.join(pcard, 'switch', 'dusklight'), exist_ok=True)
    open(os.path.join(pcard, 'switch', 'dusklight', 'dusklight.nro'), 'wb').write(b'x' * 100)
    if os.path.exists(os.path.join(pcard, 'switch', 'dolphin', 'dolphin.nro')):
        os.remove(os.path.join(pcard, 'switch', 'dolphin', 'dolphin.nro'))
    import console_link as _cl2
    updates.scan_card(upd, _cl2.CardLink(pcard), 'switch2')
    updates.save(upd)
    upd_ids = {p['id'] for p in updates.programs('switch2')}
    st = updates.states('switch2')
    st_dolphin, st_dusk, st_nx2, st_vc = st['dolphin']['state'], st['dusklight']['state'], st['dusklight-nx2']['state'], st['vc']['state']
    open(os.path.join(pcard, 'switch', 'dusklight', 'dusklight.nro'), 'wb').write(b'x' * 200)
    updates.installed('dusklight', '/switch/dusklight/dusklight.nro', 'v0.6', 200)
    updates.installed('brerun', '/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro', 'v1.2', 7)
    st2 = updates.states('switch2')
    check(asked >= 4 and {'dusklight', 'vc', 'gdash'} <= upd_ids and st_dolphin == 'missing' and st_dusk == 'update' and st_nx2 == '' and
          st_vc == 'update' and st2['dusklight']['state'] == 'ok' and st2['brerun']['state'] == 'update',
          f"the homebrews: one not on the card « missing », an older one « update » (by its size, or by the version put there), the other of a "
          f"pair left alone, one just installed up to date ({st_dolphin}, {st_dusk}, {st_nx2}, {st_vc}, {st2['dusklight']}, {st2['brerun']})")
    # the Switch 2 games' cheat codes (switch_cheats.py): read from the card, renamed, a value changed, lines, on/off, added, deleted, sent
    import switch_cheats as sc
    sc.home = lambda: os.path.join(tmp, 'switch-cheats')
    tid, build = '0400486024DEC000', 'E0F3CCFAF50065AE'
    cheat_dir = os.path.join(tmp, 'card', 'switch', 'nx2-brerun', 'contents', tid, 'cheats')
    os.makedirs(cheat_dir)
    with open(os.path.join(cheat_dir, build + '.txt'), 'w', encoding='utf-8') as f:
        f.write('{Master}\n580F0000 00001000\n\n[Retro Switch: alias+120 = 99]\n04200000 00000120 00000063\n\n[Big]\n08100000 00000200 00000001 00000002\n')
    with open(os.path.join(cheat_dir, 'toggles.txt'), 'w', encoding='utf-8') as f:
        f.write('[Retro Switch: alias+120 = 99]\ntrue\n\n[Big]\nfalse\n')
    n = sc.read_console(s)
    codes = sc.view(tid, build)
    check(n == 1 and sc.games() == [{'tid': tid, 'builds': [build]}] and [c['name'] for c in codes] == ['Master', 'Retro Switch: alias+120 = 99', 'Big']
          and codes[0]['master'] and codes[1]['on'] and not codes[2]['on'] and codes[1]['value'] == '99' and codes[2]['value'] == str(1 << 32 | 2),
          f'cheats: read from the console, the master code, which are on, the values kept ({[(c["name"], c["on"], c["value"]) for c in codes]})')
    sc.change(tid, build, 1, value='250')
    sc.change(tid, build, 1, name='Rubis infinis')
    sc.change(tid, build, 2, on=True)
    sc.change(tid, build, 2, lines='04100000 00000300 0000000A')
    errs = []
    for kw in ({'name': 'Big'}, {'value': '-1'}, {'lines': 'XYZ'}, {'name': '[a]'}):
        try:
            sc.change(tid, build, 1, **kw)
        except sc.CheatError as e:
            errs.append(str(e))
    sc.add(tid, build, 'Vie', '04100000 00000010 00000014')
    sc.remove(tid, build, 0)
    codes = sc.view(tid, build)
    check([(c['name'], c['value'], c['on']) for c in codes] == [('Rubis infinis', '250', True), ('Big', '10', True), ('Vie', '20', True)] and len(errs) == 4
          and sc.changed(tid), f'cheats: renamed, a value and lines changed, on, one added, one deleted; wrong ones refused ({codes}, {errs})')
    sent = sc.send(s, tid)
    on_card = open(os.path.join(cheat_dir, build + '.txt'), encoding='utf-8').read()
    toggles = open(os.path.join(cheat_dir, 'toggles.txt'), encoding='utf-8').read()
    check(sent == 2 and '[Rubis infinis]\n04200000 00000120 000000FA' in on_card and 'Master' not in on_card and '[Vie]\ntrue' in toggles
          and not sc.changed(tid), f'cheats: sent back to the card, as Atmosphère writes them ({on_card!r}, {toggles!r})')
    # Retro Switch's own update (self_update.py): this copy's version, GitHub's newest, « Plus tard », the zip checked and unpacked,
    # the updater waiting for the app to end, the new files put in, the app opened again
    import self_update as su
    su.work_dir = lambda: os.path.join(tmp, 'update')
    old_root = os.path.join(tmp, 'install')
    os.makedirs(os.path.join(old_root, 'app', 'data'))
    open(os.path.join(old_root, 'app', 'data', 'version.txt'), 'w').write('a' * 40 + ' 2026-12-27T10:00:00+01:00\n')
    open(os.path.join(old_root, 'app', 'backend.py'), 'w').write('old')
    open(os.path.join(old_root, 'mine.txt'), 'w').write('the player\'s')
    gh = {'sha': 'b' * 40, 'commit': {'committer': {'date': '2026-12-27T15:00:00Z'}, 'message': 'Menu : Direct\n\ndetails'}}
    st = su.check({}, fetch=lambda url: gh, root=old_root)
    skipped = su.check({'a_update_skip': 'b' * 40}, fetch=lambda url: gh, root=old_root)
    same = su.check({}, fetch=lambda url: dict(gh, sha='a' * 40), root=old_root)
    check(st['available'] and st['message'] == 'Menu : Direct' and st['current'] == 'a' * 40 and not skipped['available'] and not same['available'],
          f'self update: a newer version on GitHub offered, not after « Plus tard », not when it is this one ({st}, {skipped["available"]}, {same["available"]})')

    def zip_of(sha, dest):
        with zipfile.ZipFile(dest, 'w') as z:
            for n in su.NEEDED + ('app/data/version.txt',):
                z.writestr(f'retro-switch-{sha}/{n}', 'new' if n != 'app/data/version.txt' else sha + ' 2026-12-27T15:00:00Z\n')
    src = su.fetch_version('b' * 40, download=zip_of)
    bad = ''
    try:
        su.fetch_version('b' * 40, download=lambda sha, dest: zipfile.ZipFile(dest, 'w').writestr('evil/../x', 'x'))
    except RuntimeError as e:
        bad = str(e)
    src = su.fetch_version('b' * 40, download=zip_of)
    waiting = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(1.5)'])
    marker = os.path.join(tmp, 'opened-again')
    su.start_updater(src, again=[sys.executable, '-c', f'open({marker!r}, "w").write("yes")'], root=old_root, pid=waiting.pid)
    early = open(os.path.join(old_root, 'app', 'backend.py')).read()
    waiting.wait()
    for _ in range(100):
        if os.path.exists(marker):
            break
        time.sleep(0.1)
    check(early == 'old' and open(os.path.join(old_root, 'app', 'backend.py')).read() == 'new' and su.local(old_root)[0] == 'b' * 40
          and open(os.path.join(old_root, 'mine.txt')).read() == "the player's" and os.path.exists(marker) and 'pas celui' in bad,
          f'self update: the new files put in once the app ended, the player\'s left, the app opened again; a bad zip refused ({bad})')
    # releases: the last published first, whatever GitHub's order (brerun-triches-…-10 listed after -9), drafts left out
    order = [x['tag_name'] for x in be.newest_first([
        {'tag_name': 't-9', 'published_at': '2026-12-27T12:49:10Z'}, {'tag_name': 't-8', 'published_at': '2026-12-27T12:36:35Z'},
        {'tag_name': 't-11', 'published_at': '2026-12-27T14:00:00Z', 'draft': True}, {'tag_name': 't-10', 'published_at': '2026-12-27T13:06:50Z'}])]
    check(order == ['t-10', 't-9', 't-8'], f'releases: the last published first ({order})')
    # the list of tasks: one runs, the others wait their turn
    r = subprocess.run([sys.executable, os.path.join(HERE, 'test_queue.py')], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                       timeout=60, env=dict(os.environ, HOME=os.path.join(tmp, 'home-queue'), USERPROFILE=os.path.join(tmp, 'home-queue')))
    check(r.stdout.strip().endswith('PASS'), f'tasks wait their turn in a list ({r.stdout.strip()[-300:]})')
    # this repository's releases of one program: BreRun (triches) not taken for Zelda 3 HD-2D's, newer, in the same repository
    import updates
    rels = [{'tag_name': 'zelda3-hd2d-f568ee6-5', 'published_at': '2026-12-30T20:00:00Z', 'assets': [{'name': 'zelda3-hd2d-switch2.zip', 'size': 5}]},
            {'tag_name': 'brerun-triches-20261229-14', 'published_at': '2026-12-29T10:00:00Z', 'assets': [{'name': 'nx2-brerun-triches.nro', 'size': 7}]}]
    gget = be.gh.get
    be.gh.get = lambda path, *a, **k: rels if 'releases' in path and 'latest' not in path else (_ for _ in ()).throw(
        urllib.error.HTTPError(path, 404, 'no', {}, None))
    try:
        mine = next(p for p in updates.programs('switch2') if p['id'] == 'brerun-triches')
        got = updates._release(mine['repo'])
    finally:
        be.gh.get = gget
    check(got and got['tag'] == 'brerun-triches-20261229-14', f"BreRun (triches)'s release among this repository's others ({got})")
    # the games the menu moved onto the console's USB drive (its usb.txt): those of a console, their names in its folder
    class _UL:
        def get(self, remote, local):
            assert remote == be.CARD_USB_LIST
            open(local, 'w').write('/Games/Zelda.nup\tDisque 1\n/Games/sub/x.nup\tDisque 1\n' + be.card_rom_dir('gc') + '/Wind.iso\tDisque 2\n')
    check(be.usb_games(_UL(), 'switch2' if be.SYSTEM.get('switch2') else 'switch') == ['Zelda.nup'] and be.usb_games(_UL(), 'gc') == ['Wind.iso'],
          "the games on the console's USB drive read from its usb.txt, each console its own")
    # GitHub's API (gh.py): an answer kept and used again within its time; GitHub's limit (403) answered from what was kept, or
    # with when to try again; a 404 kept too; the token sent when there is one
    import gh
    home_gh, ttl0, uo = be.core.HOME, gh.TTL, gh.urllib.request.urlopen
    be.core.HOME, gh.TTL = os.path.join(tmp, 'gh-home'), 900
    calls, mode = [], {'v': 'ok'}

    class _GR(io.BytesIO):
        headers = {'ETag': 'W/"1"'}

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

    def _gopen(req, timeout=30):
        calls.append((req.full_url, req.get_header('Authorization')))
        if mode['v'] == 'limit':
            raise gh.urllib.error.HTTPError(req.full_url, 403, 'rate limit exceeded', {'X-RateLimit-Reset': str(int(time.time()) + 600)}, None)
        if 'missing' in req.full_url:
            raise gh.urllib.error.HTTPError(req.full_url, 404, 'Not Found', {}, None)
        return _GR(json.dumps({'tag_name': 'v1', 'assets': []}).encode())
    gh.urllib.request.urlopen = _gopen
    try:
        a = gh.get('repos/x/y/releases/latest')
        b = gh.get('https://api.github.com/repos/x/y/releases/latest')
        n1 = len(calls)
        gh.TTL = 0
        mode['v'] = 'limit'
        c = gh.get('repos/x/y/releases/latest')
        try:
            gh.get('repos/x/z/releases/latest')
            limited = ''
        except gh.RateLimited as e:
            limited = str(e)
        mode['v'] = 'ok'
        gh.TTL = 900
        for _ in range(2):
            try:
                gh.get('repos/x/missing/releases/latest')
            except gh.urllib.error.HTTPError as e:
                assert e.code == 404
        n404 = sum(1 for u, _a in calls if 'missing' in u)
        gh.configure({'a_github_token': ' tok123 '})
        gh.TTL = 0
        gh.get('repos/x/y/releases/latest')
        auth = calls[-1][1]
    finally:
        gh.configure({})
        be.core.HOME, gh.TTL, gh.urllib.request.urlopen = home_gh, ttl0, uo
    check(a == b == c == {'tag_name': 'v1', 'assets': []} and n1 == 1 and '60' in limited and n404 == 1 and auth == 'Bearer tok123',
          f"GitHub's answers kept on the PC: asked once, the limit answered from what was kept (or when to try again), a 404 kept, the token sent ({limited[:80]})")
    # the window, every page
    for page in ('home', 'games', 'retro', 'rando', 'console', 'setup', 'settings'):
        out = os.path.join(tmp, page + '.png')
        r = subprocess.run([sys.executable, os.path.join(HERE, 'retro_switch.py'), '--screenshot', page, out], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, timeout=120, env=dict(os.environ, QT_QPA_PLATFORM='offscreen'))
        errors = [l for l in r.stdout.splitlines() if 'qml' in l.lower() and ('error' in l.lower() or 'TypeError' in l or 'ReferenceError' in l)]
        check(os.path.isfile(out) and not errors, f'the {page} page drawn' + (f': {errors[:2]}' if errors else ''))
    shutil.rmtree(tmp, ignore_errors=True)
    print('PASS' if not failed else f'{len(failed)} FAILED')
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
