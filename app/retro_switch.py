#!/usr/bin/env python3
"""Retro Switch: the PC app. Your 3DS games recompiled for the Switch (and the Switch 2), your older consoles' ROMs with their emulators,
everything sent to the console by USB, Wi-Fi or the SD card. The window is ui/Main.qml; the work is backend.py.

    python app/retro_switch.py                                the window (retro-switch.bat starts it)
    python app/retro_switch.py --screenshot <page> <out.png>  open at a page with the saved settings, save the window as a PNG, quit
                                                              (pages: home games retro rando console setup settings)
Needs PySide6 (pip install PySide6)."""
import base64
import os
import sys
import threading
import time
import traceback
import webbrowser

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow  # noqa: F401  (so the root object is one: grabWindow)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backend as be  # noqa: E402
import randomizer as rando  # noqa: E402
import ports  # noqa: E402
import updates  # noqa: E402
import saves  # noqa: E402
import switch_mods  # noqa: E402
import switch_cheats  # noqa: E402
import self_update  # noqa: E402
import gametdb  # noqa: E402
import rs_i18n  # noqa: E402
import music  # noqa: E402
import triforge_mods  # noqa: E402
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)
core = be.core


def path_of(url):
    """a file dialog's URL as a path"""
    u = QUrl(url)
    return u.toLocalFile() if u.isLocalFile() else str(url)


class Bridge(QObject):
    changed = Signal()          # settings, games, ROMs, requirements: what the pages list
    jobChanged = Signal()       # busy, progress, its label
    logChanged = Signal()
    toast = Signal(str)         # a short message at the bottom
    randoChanged = Signal()     # the randomizer's page: its options, its seeds
    jksvChanged = Signal()      # the games' folders JKSV-NS2 has on the card
    switchModsChanged = Signal()  # a Switch game's mods (switch_mods.py)
    cheatsChanged = Signal()      # the Switch 2 games' cheat codes (switch_cheats.py)
    selfUpdateChanged = Signal()  # a newer Retro Switch on GitHub (self_update.py)
    musicChanged = Signal()       # the menu's music (music.py)
    tfModsChanged = Signal()      # Triforge's mods: its catalogue, those on the card (triforge_mods.py)
    collectionsChanged = Signal()  # the menu's collections, read from the card
    _line = Signal(str)
    _prog = Signal('QVariantMap')
    _done = Signal(bool, str)
    _refresh = Signal()
    _quit = Signal()  # (from a job's thread: the app closed, on Qt's)

    langChanged = Signal()

    def __init__(self):
        super().__init__()
        self.s = be.settings()
        be.gh.configure(self.s)  # (its GitHub token, when there is one)
        rs_i18n.set_lang(self.s.get('a_lang') or rs_i18n.system_lang())  # (the window and the messages: French or English)
        self._games, self._reqs = [], []
        self._pending = {}  # dumps added, not yet extracted: key -> the game's entry (games)
        self._sel = []      # the games ticked, for several at once
        self._busy, self._progress, self._label, self._log = False, -1.0, '', ''
        self._link_info = ''
        self.job = None
        self._rando = {'schema': None, 'loading': False, 'error': ''}
        self._card = {}  # (each console: what its card was seen to hold, checkCard)
        self._jksv = {'games': [], 'error': '', 'read': False}
        self._rando_view = {}
        self._queue = []  # the tasks asked for while another runs: [(label, start)], each started when the one before ends
        self._line.connect(self._on_line)
        self._prog.connect(self._on_prog)
        self._done.connect(self._on_done)
        try:
            moved = be.sort_library(self.s)
            if moved:
                self._log += (_L('{0} jeu(x) rangé(s) dans leur console (disques GameCube, Wii, PlayStation reconnus à leur contenu)\n', moved))
        except OSError:
            pass
        self._refresh.connect(self.refresh)
        self._quit.connect(lambda: QTimer.singleShot(800, QGuiApplication.quit))  # (the update's last line read first)
        self.refresh()
        if not os.environ.get('RETRO_SWITCH_NO_SEARCH'):
            threading.Thread(target=self._find_system_files, daemon=True).start()
            # (GitHub's newest releases, at most every 6 hours; the card read only when it's in this PC: a cable or Wi-Fi waits for
            # « Vérifier »)
            threading.Thread(target=self._check_updates, daemon=True).start()
        if self.s.get('a_self_update', True) and not os.environ.get('RETRO_SWITCH_SHOT_POPUP'):
            threading.Thread(target=self._check_self, daemon=True).start()

    def _check_updates(self):
        try:
            updates.check(self.s, card=self.s.get('a_link') in ('sd', 'folder'))
        except Exception:
            pass
        self._refresh.emit()

    # ---- Retro Switch's own updates (self_update.py): asked for at start, a window offers the newer version
    def _check_self(self, said=False):
        try:
            self._self_update = self_update.check(self.s)
        except Exception as e:
            self._self_update = {'available': False, 'error': str(e)}
        self.selfUpdateChanged.emit()
        if said:
            u = self._self_update
            self.toast.emit(u.get('error') and _L('Mise à jour de Retro Switch : {0}', u['error']) or
                            (u.get('clone') and _L('Ce dossier est un clone git : « git pull » le met à jour')) or
                            (not u.get('newer') and _L('Retro Switch est à jour')) or '')

    @Property('QVariantMap', notify=selfUpdateChanged)
    def selfUpdate(self):
        return getattr(self, '_self_update', {})

    @Slot()
    def checkSelfUpdate(self):
        self.s.pop('a_update_skip', None)
        be.save(self.s)
        threading.Thread(target=self._check_self, args=(True,), daemon=True).start()

    @Slot()
    def skipSelfUpdate(self):
        u = getattr(self, '_self_update', {})
        if u.get('sha'):
            self.s['a_update_skip'] = u['sha']
            be.save(self.s)
        self._self_update = dict(u, available=False)
        self.selfUpdateChanged.emit()

    @Slot()
    def applySelfUpdate(self):
        u = getattr(self, '_self_update', {})
        if not u.get('sha') or u.get('clone'):
            return
        self._self_update = dict(u, available=False)
        self.selfUpdateChanged.emit()

        def go(log):
            src = self_update.fetch_version(u['sha'], log)
            log(_L('Retro Switch se ferme, se met à jour et se rouvre…\n'))
            self_update.start_updater(src)
            self._quit.emit()
            return _L('Mise à jour prête : Retro Switch se rouvre dans un instant')
        self._bg(_L('Mettre à jour Retro Switch'), go)

    # ---- the homebrews not on the card, or with a newer release (updates.py): shown in a colour of their own
    @Property('QVariantMap', notify=changed)
    def progState(self):
        return getattr(self, '_prog_state', {})

    @Slot()
    def checkPrograms(self):
        def go(log):
            st = updates.check(self.s, log, card=True, force=True)
            miss = sorted(k for k, v in st.items() if v['state'] == 'missing')
            upd = sorted(k for k, v in st.items() if v['state'] == 'update')
            log(_L('Pas sur la console : {0}\n', ', '.join(miss) or '—') + _L('Mise à jour disponible : {0}\n', ', '.join(
                f"{k} ({st[k]['have'] or '?'} → {st[k]['latest']})" for k in upd) or '—'))
            return _L('Homebrews vérifiés : {0} à installer, {1} à mettre à jour', len(miss), len(upd))
        self._bg(_L('Vérifier les homebrews'), go)

    def _find_system_files(self):
        """(a thread, at start) the 3DS's system files from where this PC has them, if none are imported yet (as 3Dii U's builder did)"""
        if be.system_files():
            return
        found = []
        try:
            be.find_system_files(found.append)
        except Exception:
            return
        if be.system_files():
            self.toast.emit(_L('Fichiers système 3DS (Mii, police) trouvés sur ce PC : ils partiront avec les jeux au prochain envoi'))
            self._refresh.emit()

    # ---------------------------------------------------------------- what the pages show
    @Slot()
    def refresh(self):
        try:
            self._prog_state = updates.states()
        except Exception:
            self._prog_state = {}
        try:
            games = be.games(self.s)
        except Exception:
            games = []
        have = {g['key'] for g in games}
        for k in [k for k in self._pending if k in have]:  # (extracted now: the folder's entry takes its place)
            del self._pending[k]
        self._games = list(self._pending.values()) + games
        self._sel = [k for k in self._sel if k in have or k in self._pending]
        self.changed.emit()
        self._rando_update()

    # ---------------------------------------------------------------- the window's language (rs_i18n.py: French, English)
    @Property(str, notify=langChanged)
    def lang(self):
        return rs_i18n.lang()

    @Slot(str, str, result=str)
    def tr(self, text, _lang=''):
        """a text of the window in the language chosen (_lang: app.lang, so that a binding is made again when it changes)"""
        return rs_i18n.tr(text)

    @Slot(str)
    def setLang(self, lang):
        rs_i18n.set_lang(lang)
        self.s['a_lang'] = rs_i18n.lang()
        be.save(self.s)
        self.langChanged.emit()
        self.changed.emit()

    @Property('QVariantMap', notify=changed)
    def settings(self):
        return {k: v for k, v in self.s.items() if isinstance(v, (str, int, float, bool))}

    @Slot(str, 'QVariant')
    def set(self, key, value):
        if isinstance(value, QUrl) or (isinstance(value, str) and value.startswith('file:')):
            value = path_of(value)
        self.s[key] = value
        be.save(self.s)
        if key in ('m_games', 'work'):
            self.refresh()
        else:
            self.changed.emit()

    @Property('QVariantList', notify=changed)
    def games(self):
        return self._games

    @Property('QVariantList', notify=langChanged)
    def systems(self):
        return [{'id': s['id'], 'name': rs_i18n.tr(s['name']), 'color': s['color'], 'exts': ' '.join(e for e in s['exts'] + s.get('parts', [])),
                 'core': s['cores'][0], 'bios': ' '.join(s.get('bios', [])), 'heavy': bool(s.get('heavy')), 'app': s.get('app', ''),
                 'appName': be.APPS[s['app']]['name'] if s.get('app') else '', 'firmware': bool(s.get('firmware')),
                 'alts': [{'id': a, 'name': be.APPS[a]['name']} for a in be.ALT_APPS.get(s['id'], [])], 'packs': bool(s.get('packs')),
                 'port': bool(s.get('port')), 'discName': rs_i18n.tr(s.get('disc_name', '')),
                 'card': be.card_rom_dir(s['id']) + '/'} for s in be.SYSTEMS]

    @Slot(str, result='QVariantList')
    def roms(self, sid):
        on = (self._card.get(sid) or {}).get('files') or {}

        def mods(file):  # (a Switch game's mods: shown on its box)
            if sid != 'switch':
                return 0
            tid = switch_mods.game_tid(self.s, file)
            return len(switch_mods.read_list(tid)) if tid else 0
        out = [dict(r, cover=QUrl.fromLocalFile(r['cover']).toString() if r['cover'] else '', sizeText=core.size_text(r['size']),
                    onCard=on.get(r['file'], ''), mods=mods(r['file'])) for r in be.roms(self.s, sid)]
        # (the games the card has and the library hasn't, as « Voir ce qui est sur la console » found them: listed too)
        mine = {r['file'] for r in out}
        for g in (self._card.get(sid) or {}).get('only') or []:
            if g['file'] not in mine:
                title = os.path.splitext(be.SPLIT.match(g['file']).group(1) if be.SPLIT.match(g['file']) else g['file'])[0]
                out.append({'file': g['file'], 'title': title.replace('_', ' '), 'size': g['size'], 'cover': '',
                            'sizeText': core.size_text(g['size']), 'onCard': 'only', 'mods': 0})
        out.sort(key=lambda r: r['title'].lower())
        return out

    @Slot(str, result='QVariantMap')
    def cardInfo(self, sid):
        """what the console's card was seen to hold of these games: {checked, when, ok, other, error}"""
        c = self._card.get(sid)
        if not c:
            return {'checked': False, 'when': '', 'ok': 0, 'other': 0, 'error': '', 'only': 0}
        files = c.get('files') or {}
        return {'checked': c.get('files') is not None, 'when': c.get('when', ''), 'error': c.get('error', ''), 'only': len(c.get('only') or []),
                'ok': sum(1 for v in files.values() if v in ('ok', 'usb')), 'other': sum(1 for v in files.values() if v == 'other'),
                'usb': sum(1 for v in files.values() if v == 'usb')}

    @Slot(str)
    def checkCard(self, sid):
        """which of the console's games are on the card already (by USB, FTP or the card in this PC)"""
        def go(log):
            try:
                files, only = be.card_check(self.s, sid)
            except Exception as e:
                self._card[sid] = {'files': None, 'when': time.strftime('%H:%M'), 'error': str(e)}
                self._refresh.emit()
                raise
            self._card[sid] = {'files': files, 'only': only, 'when': time.strftime('%H:%M'), 'error': ''}
            self._refresh.emit()
            ok = sum(1 for v in files.values() if v == 'ok')
            usb = sum(1 for v in files.values() if v == 'usb')
            other = len(files) - ok - usb
            return _L('{0} : {1} jeu(x) sur la console', be.SYSTEM[sid]['name'], ok) + (_L(', {0} sur son disque USB', usb) if usb else '') + \
                (_L(', {0} incomplet(s) ou différent(s)', other) if other else '') + \
                (_L(', {0} sur la console seulement (montrés dans la liste)', len(only)) if only else '')
        self._bg(_L('Jeux {0} sur la console', be.SYSTEM[sid]['name']), go)

    @Slot(result=int)
    def romCount(self):
        return sum(len(be.roms(self.s, s['id'])) for s in be.SYSTEMS)

    @Property('QVariantList', notify=changed)
    def selection(self):
        return self._sel

    @Property('QVariantList', notify=changed)
    def requirements(self):
        return self._reqs

    @Property(str, notify=changed)
    def linkInfo(self):
        return self._link_info

    @Property(str, constant=True)
    def version(self):
        return be.VERSION

    # ---------------------------------------------------------------- the job under way
    @Property(bool, notify=jobChanged)
    def busy(self):
        return self._busy

    @Property(float, notify=jobChanged)
    def progress(self):
        return self._progress

    @Property(str, notify=jobChanged)
    def progressLabel(self):
        return self._label

    @Property(str, notify=logChanged)
    def log(self):
        return self._log

    @Slot()
    def clearLog(self):
        self._log = ''
        self.logChanged.emit()

    def _on_line(self, line):
        self._log = (self._log + line)[-200000:]
        self.logChanged.emit()

    def _on_prog(self, p):
        f = p.get('fraction')
        self._progress = -1.0 if f is None else float(f)
        self._label = p.get('label') or self._label
        self.jobChanged.emit()

    def _on_done(self, ok, msg):
        self._busy = False
        self._progress = 1.0 if ok else 0.0
        self._label = msg
        self.job = None
        self.jobChanged.emit()
        self.toast.emit(msg)
        self.refresh()
        if self._queue:  # (the next task of the list, whether this one went well or not)
            label, start = self._queue.pop(0)
            self._on_line(_L("\n(file d'attente : {0}, {1} après)\n", label, len(self._queue)))
            start()

    # ---- the list of tasks: one runs, the others wait their turn
    @Property('QVariantList', notify=jobChanged)
    def queue(self):
        return [label for label, _start in self._queue]

    @Slot(int)
    def removeQueued(self, i):
        if 0 <= i < len(self._queue):
            label, _ = self._queue.pop(i)
            self.toast.emit(_L('Retiré de la file : {0}', label))
            self.jobChanged.emit()

    @Slot()
    def clearQueue(self):
        self._queue.clear()
        self.jobChanged.emit()

    def _wait_turn(self, label, start):
        """a task asked for while one runs: put at the list's end (True), else False and it starts now"""
        if not self._busy:
            return False
        self._queue.append((label, start))
        self.toast.emit(_L('Ajouté à la file ({0}) : {1}', len(self._queue), label))
        self._on_line(_L("(en file d'attente : {0})\n", label))
        self.jobChanged.emit()
        return True

    def _quick(self, label, fn):
        """a small task that doesn't wait for the list (a cover chosen by hand): beside the one running, in a thread"""
        def go():
            try:
                self.toast.emit(fn(self._line.emit) or f'{label} : fait')
            except Exception as e:
                self._line.emit(traceback.format_exc())
                self.toast.emit(f'{label} : {e}')
        threading.Thread(target=go, daemon=True).start()

    def _start(self, label):
        if self._busy:
            self.toast.emit(_L('Une tâche est déjà en cours.'))
            return False
        self._busy, self._progress, self._label = True, -1.0, label
        self.jobChanged.emit()
        self._on_line(f'\n== {label}\n')
        return True

    def _steps(self, label, steps):
        if self._wait_turn(label, lambda: self._steps(label, steps)) or not self._start(label):
            return
        self.job = be.Job(self.s, self._line.emit, self._prog.emit, self._done.emit)
        self.job.start(steps)

    def _bg(self, label, fn):
        """fn(log) in a thread, as a job of its own (in the list when another runs)"""
        if self._wait_turn(label, lambda: self._bg(label, fn)) or not self._start(label):
            return

        def go():
            try:
                msg = fn(self._line.emit)
                self._done.emit(True, msg or _L('Terminé'))
            except Exception as e:
                self._line.emit(traceback.format_exc())
                self._done.emit(False, f'{label} : {e}')
        threading.Thread(target=go, daemon=True).start()

    @Slot()
    def stop(self):
        if self.job:
            self.job.stop()

    # ---------------------------------------------------------------- 3DS games
    def _source(self, key):
        return self._pending[key]['source'] if key in self._pending else os.path.join(self.s['m_games'], key)

    @Slot('QVariantList', result=str)
    def addDumps(self, urls):
        """dumps chosen (one or several): each a game to build, listed until it's extracted; returns the last one's key"""
        last, added, errors = '', 0, []
        taken = {g['key'] for g in self._games}
        for u in urls:
            p = path_of(u)
            if any(g.get('source') == p for g in self._pending.values()):
                continue
            try:
                info = be.dump_info(self.s, p)
            except Exception as e:
                errors.append(f'{os.path.basename(p)} ({e})')
                continue
            tid = (info.get('title_id') or '').upper()
            same = next((g for g in self._games if not g.get('pending') and (g['key'] == info.get('short') or (tid and (g.get('title_id') or '').upper() == tid))
                         and os.path.isfile(os.path.join(self.s['m_games'], g['key'], 'code.bin'))), None)
            if same:  # (a game here already: it learns its dump, for its mods)
                be.remember_dump(os.path.join(self.s['m_games'], same['key']), p)
                last, added = same['key'], added + 1
                continue
            key = base = info.get('short') or 'game'
            n = 2
            while key in taken and not os.path.isfile(os.path.join(self.s['m_games'], key, 'code.bin')):
                key, n = f'{base}{n}', n + 1
            taken.add(key)
            self._pending[key] = {'key': key, 'name': info.get('name') or os.path.basename(p), 'publisher': info.get('publisher', ''),
                                  'title_id': info.get('title_id', ''), 'icon': info.get('icon') or '', 'source': p, 'pending': True,
                                  'error': info.get('error', ''), 'encrypted': bool(info.get('encrypted')), 'mods': len(be.game_mods(self.s, key)),
                                  'built': {'switch': False, 'switch2': False}}
            last = key
            added += 1
        self.refresh()
        self.toast.emit(_L('{0} jeu(x) ajouté(s)', added) + (f' ; illisibles : {", ".join(errors[:3])}' if errors else ''))
        return last

    @Slot(str)
    def forgetPending(self, key):
        self._pending.pop(key, None)
        self.refresh()

    @Slot(str)
    def toggleSelect(self, key):
        self._sel = [k for k in self._sel if k != key] if key in self._sel else self._sel + [key]
        self.changed.emit()

    @Slot(bool)
    def selectAll(self, on):
        self._sel = [g['key'] for g in self._games] if on else []
        self.changed.emit()

    @Slot(str)
    def buildGame(self, key):
        self._steps(_L('Compilation de {0}', key), be.build_steps(self.s, self._source(key), key))

    @Slot()
    def buildSelected(self):
        keys = list(self._sel)
        if not keys:
            return
        self._steps(_L('Compilation de {0} jeux', len(keys)), be.many_steps(self.s, keys, lambda k: be.build_steps(self.s, self._source(k), k)))

    @Slot(str)
    def sendGame(self, key):
        self._steps(_L('Envoi de {0}', key), be.send_steps(self.s, key))

    @Slot()
    def sendSelected(self):
        keys = [k for k in self._sel if k not in self._pending]
        if not keys:
            return
        self._steps(_L('Envoi de {0} jeux', len(keys)), be.many_steps(self.s, keys, lambda k: be.send_steps(self.s, k)))

    # ---- mods
    @Slot(str, result='QVariantList')
    def modsOf(self, key):
        g = next((g for g in self._games if g['key'] == key), None)
        tid = (g or {}).get('title_id', '')
        return [be.mod_info(p, tid) for p in be.game_mods(self.s, key)]

    @Slot(str, 'QVariantList')
    def addMods(self, key, urls):
        mods = be.game_mods(self.s, key)
        for u in urls:
            p = path_of(u)
            if p and p not in mods:
                mods.append(p)
        be.set_game_mods(self.s, key, mods)
        self._count_mods()
        self.toast.emit(_L('Mods pris en compte à la prochaine compilation'))

    @Slot(str)
    def importEmuMod(self, key):
        g = next((g for g in self._games if g['key'] == key), None)
        tid = (g or {}).get('title_id', '')

        def go(log):
            be.import_emulator_mod(self.s, key, tid, log)
            self._refresh.emit()
            return _L('Mod importé : recompile le jeu pour l\'avoir')
        self._bg(_L('Mod depuis l\'émulateur'), go)

    @Slot(str, str)
    def removeMod(self, key, path):
        be.set_game_mods(self.s, key, [m for m in be.game_mods(self.s, key) if m != path])
        self._count_mods()

    def _count_mods(self):
        for g in self._games:
            g['mods'] = len(be.game_mods(self.s, g['key']))
        self._games = list(self._games)
        self.changed.emit()

    @Slot(str)
    def missingCode(self, key):
        self._steps(_L('Code manquant de {0}', key), be.missing_steps(self.s, key))

    @Slot(str)
    def gameLog(self, key):
        self._bg(_L('Log du jeu'), lambda log: log(be.game_log(self.s, key) + '\n') or _L('Log récupéré (en bas)'))

    @Slot(str)
    def openGameFolder(self, key):
        core.open_folder(os.path.join(self.s['m_games'], key))

    @Slot(str)
    def openCardFolder(self, key):
        f = be.card_folder(self.s, key)
        if not f:
            self.toast.emit(_L("{0} n'est pas encore compilé", key))
            return
        nro = os.path.join(f, 'switch', 'retro-switch')
        core.open_folder(nro if os.path.isdir(nro) else f)

    # ---------------------------------------------------------------- the older consoles
    @Slot(str, 'QVariantList')
    def addRoms(self, sid, urls):
        """(a thread: a PlayStation game is hundreds of megabytes) each file said in the log, the refused ones with why"""
        paths = [path_of(u) for u in urls]

        def go(log):
            total = sum(os.path.getsize(p) for p in paths if os.path.isfile(p))
            log(_L('{0} fichier(s) à ajouter à {1} ({2})…\n', len(paths), be.SYSTEM[sid]["name"], core.size_text(total)))
            added, refused = be.add_roms(self.s, sid, paths, log,
                                         progress=lambda label, f: self._prog.emit({'fraction': f, 'label': f'Ajout {label} · {int(f * 100)} %'}))
            for r in refused:
                log(_L('refusé : {0}\n', r))
            self._refresh.emit()
            return _L('{0} jeu(x) ajouté(s)', added) + (_L(', {0} refusé(s) : voir le journal', len(refused)) if refused else '')
        self._bg(_L('Ajout de ROM {0}', be.SYSTEM[sid]["name"]), go)

    @Slot(str, str)
    def removeRom(self, sid, file):
        """a game taken out of the library, and off the console's card (now if it's in reach, else the next time it is)"""
        be.remove_rom(self.s, sid, file)
        c = self._card.get(sid) or {}
        (c.get('files') or {}).pop(file, None)
        c['only'] = [g for g in c.get('only') or [] if g['file'] != file]
        self.changed.emit()
        self._bg(_L('Retrait de {0} de la console', file), lambda log: be.remove_from_card(self.s, sid, file, log) and _L('{0} retiré de la console', file)
                 or _L("{0} sera retiré de la console la prochaine fois qu'elle sera joignable", file))

    @Slot(str, str)
    def copyFromCard(self, sid, file):
        """a game the card has and the library hasn't, copied into the library"""
        def step(job):
            be.copy_from_card(self.s, sid, file, job)
            c = self._card.get(sid) or {}
            c['only'] = [g for g in c.get('only') or [] if g['file'] != file]
            (c.setdefault('files', {}) or {})[file] = 'ok'
            self._refresh.emit()
        self._steps(_L('Copie de {0} sur le PC', file), [step])

    @Slot(str)
    def fetchCovers(self, sid):
        def go(log):
            got, missing = be.fetch_covers(self.s, sid, log)
            self._refresh.emit()
            return _L('Jaquettes : {0} trouvées, {1} introuvables', got, missing)
        self._bg(f'Jaquettes {be.SYSTEM[sid]["name"]}', go)

    @Slot()
    def scraperCovers(self):
        """every console's covers taken from what Skraper left in the library (media/, gamelist.xml)"""
        def go(log):
            total = 0
            for sysd in be.SYSTEMS:
                if os.path.isdir(be.system_dir(self.s, sysd['id'])):
                    say = lambda m, name=sysd['name']: log(f'{name} : {m}')  # noqa: E731
                    if be.scraped_pictures(be.system_dir(self.s, sysd['id'])):
                        total += be.scraper_covers(self.s, sysd['id'], say)
                    be.scraper_extras(self.s, sysd['id'], say)  # (spines, backs, cartridges, logos, screenshots, info)
            self._refresh.emit()
            return _L('Jaquettes de Skraper : {0} nouvelles', total) if total else _L("Pas de nouvelle jaquette de Skraper depuis la dernière fois")
        self._bg(_L('Jaquettes de Skraper'), go)

    @Slot(str, str, result='QVariantList')
    def coverSearch(self, sid, query):
        try:
            return be.cover_search(sid, query)
        except Exception as e:
            self.toast.emit(f"Recherche impossible (libretro) : {e}")
            return []

    @Slot(str, str, str, str)
    def pickCover(self, sid, file, repo, name):
        def go(log):
            be.pick_cover(self.s, sid, file, repo, name)
            self._refresh.emit()
            return f'Jaquette choisie : {name}'
        self._quick('Jaquette', go)

    @Slot(str, str, 'QVariant')
    def coverFromFile(self, sid, file, url):
        try:
            be.set_cover_file(self.s, sid, file, path_of(url))
            self.changed.emit()
        except (OSError, ValueError) as e:
            self.toast.emit(f'Jaquette : {e}')

    @Slot(str, result=str)
    def consolePicture(self, sid):
        """the picture of a console in the menu's column (the player's, else RetroArch's icon, from the PC's RetroArch: no download
        here), as a file URL; "" none yet"""
        try:
            p = be.console_picture(be.menu_ids(sid)[0], fetch=False)
        except Exception:
            p = None
        return QUrl.fromLocalFile(p).toString() if p else ''

    @Slot(str, result=str)
    def background(self, sid):
        """a console's (or a tab's) background in the menu, as a file URL; "" none"""
        p = be.background_of(sid if sid in ('switch', 'switch2') or sid.startswith('collection_') else be.menu_ids(sid)[0])
        return QUrl.fromLocalFile(p).toString() if p else ''

    @Slot(str, str)
    def setBackground(self, sid, url):
        """a picture of the player's as a console's background in the menu ("": Retro Switch's again); sent with its games"""
        try:
            be.set_background(sid, path_of(url) if url else None)
            self.changed.emit()
            self.collectionsChanged.emit()
            self.toast.emit(_L("Fond d'écran changé : il part sur la carte avec les jeux (ou « Installer le menu », ou « Envoyer les images »)") if url
                            else _L("Fond d'écran : celui de Retro Switch"))
        except (OSError, ValueError) as e:
            self.toast.emit(_L("Fond d'écran : {0}", e))

    @Slot(str, str)
    def setConsolePicture(self, sid, url):
        """a picture of the player's as a console's, in the menu's column ("": RetroArch's icon again); sent with its games"""
        try:
            be.set_console_picture(sid, path_of(url) if url else None)
            self.changed.emit()
            self.toast.emit(_L("Image de la console changée : elle part sur la carte avec ses jeux (ou « installer le menu »)") if url
                            else _L("Image de la console : celle de RetroArch"))
        except (OSError, ValueError) as e:
            self.toast.emit(_L('Image de la console : {0}', e))

    @Slot(str, str, str)
    def coverFromUrl(self, sid, file, url):
        """a picture from a link as a ROM's cover: downloaded, made small, renamed after the ROM and put in place, in a thread"""
        def go(log):
            be.set_cover_url(self.s, sid, file, url, log)
            self._refresh.emit()
            return _L('Jaquette téléchargée et mise en place')
        self._quick('Jaquette', go)

    @Slot(str, str, result=str)
    def coverFromClipboard(self, sid, file):
        """the picture copied in the browser ("Copier l'image") as a ROM's cover: read from the clipboard here (Qt's, on this
        thread), written as a PNG on the PC, made small and named after the ROM. Returns 'ok', 'url:<the link copied>' or 'no' (what went wrong said)"""
        from PySide6.QtGui import QGuiApplication
        board = QGuiApplication.clipboard()
        img = board.image()
        if img.isNull():
            text = (board.text() or '').strip()
            if text.lower().startswith(('http://', 'https://', 'www.')):
                return 'url:' + text
            self.toast.emit(_L("Le presse-papiers n'a pas d'image : dans le navigateur, clic droit sur l'image → « Copier l'image »."))
            return 'no'
        import hashlib
        folder = os.path.join(be.covers_dir(), 'picked', 'clipboard')
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, hashlib.sha1(f'{sid}/{file}'.encode('utf-8')).hexdigest()[:16] + '.png')
        if not img.save(path, 'PNG'):
            self.toast.emit(_L("L'image copiée n'a pas pu être enregistrée."))
            return 'no'
        try:
            be.set_cover_picture(self.s, sid, file, path, 'manual:clipboard')
        except (OSError, ValueError) as e:
            self.toast.emit(f'Jaquette : {e}')
            return 'no'
        self.changed.emit()
        self.toast.emit(_L('Jaquette collée et mise en place'))
        return 'ok'

    @Slot()
    def checkEmulators(self):
        def go(log):
            rows = be.check_emulators(self.s, log)
            missing = [r for r in rows if not r[3]]
            if not rows:
                return _L('Aucune console avec des jeux dans la bibliothèque')
            return (_L('Émulateurs : {0} sur {1} sur la carte', len(rows) - len(missing), len(rows)) +
                    (_L(', {0} manquants (détail dans le journal)', len(missing)) if missing else _L(', tout est là')))
        self._bg(_L('Vérification des émulateurs'), go)

    @Slot(str)
    def installCore(self, sid):
        self._bg(_L('Émulateur {0}', be.SYSTEM[sid]["name"]), lambda log: be.install_core(self.s, sid, log) or _L('Émulateur installé sur la console'))

    @Slot(str)
    def installApp(self, appid):
        """an emulator of its own (melonDS NX2, mGBA NX2, SW2SNES…) onto the card, its latest release"""
        self._bg(be.APPS[appid]['name'], lambda log: be.install_app(self.s, appid, log) or _L('{0} installé sur la console', be.APPS[appid]['name']))

    # ---- the ports besides Twilight Princess (ports.py): each its program, then the player's own files for it
    @Property('QVariantList', notify=changed)
    def ports(self):
        return ports.view()

    @Slot(str)
    def installPort(self, pid):
        p = ports.PORT[pid]
        self._steps(_L('Portage : {0}', p['program']), [lambda job: ports.install(self.s, pid, job)])

    @Slot(str, 'QVariant')
    def setPortImage(self, pid, url):
        """the player's picture for a port in the menu's Portages tab: made small, kept, sent to the card"""
        path = path_of(url)
        p = ports.PORT[pid]
        self._steps(_L('Portage : {0}, son image', p['game']), [lambda job: ports.set_image(self.s, pid, path, job)])

    @Slot(str, str)
    def setPortImageUrl(self, pid, url):
        """the picture at a link as a port's (downloaded here)"""
        p = ports.PORT[pid]
        self._steps(_L('Portage : {0}, son image', p['game']), [lambda job: ports.set_image_url(self.s, pid, url.strip(), job)])

    @Slot(str, result=str)
    def portImageFromClipboard(self, pid):
        """the picture copied (« Copier l'image » in the browser) as a port's: 'ok', 'url:<the link copied>' or 'no' (said)"""
        from PySide6.QtGui import QGuiApplication
        board = QGuiApplication.clipboard()
        img = board.image()
        if img.isNull():
            text = (board.text() or '').strip()
            if text.lower().startswith(('http://', 'https://', 'www.')):
                return 'url:' + text
            self.toast.emit(_L("Le presse-papiers n'a pas d'image : dans le navigateur, clic droit sur l'image → « Copier l'image »."))
            return 'no'
        folder = os.path.join(ports.home(pid))
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, 'clipboard.png')
        if not img.save(path, 'PNG'):
            self.toast.emit(_L("L'image copiée n'a pas pu être enregistrée."))
            return 'no'
        p = ports.PORT[pid]
        self._steps(_L('Portage : {0}, son image', p['game']), [lambda job: ports.set_image(self.s, pid, path, job)])
        return 'ok'

    @Slot(str, 'QVariant')
    def addPortGame(self, pid, url):
        path = path_of(url)
        p = ports.PORT[pid]
        self._steps(_L('Portage : {0}, ton jeu', p['game']), [lambda job: ports.add_game(self.s, pid, path, job)])

    # ---- Triforge's mods (triforge_mods.py): its catalogue, put on the card where the game installs them
    @Property('QVariantMap', notify=tfModsChanged)
    def tfMods(self):
        return getattr(self, '_tfmods', None) or {'list': [], 'loading': False, 'error': ''}

    @Slot(bool)
    def loadTfMods(self, fresh):
        st = dict(self.tfMods)
        if st['loading']:
            return
        st.update(loading=True, error='')
        self._tfmods = st
        self.tfModsChanged.emit()

        def go():
            st = dict(self._tfmods)
            try:
                st['list'] = triforge_mods.view(fresh)
            except Exception as e:
                st['error'] = str(e)
            st['loading'] = False
            self._tfmods = st
            self.tfModsChanged.emit()
        threading.Thread(target=go, daemon=True).start()

    def _tfmods_again(self):
        st = dict(self.tfMods)
        try:
            st['list'] = triforge_mods.view()
        except Exception:
            pass
        self._tfmods = st
        self.tfModsChanged.emit()

    @Slot(str)
    def installTfMod(self, mid):
        self._steps(_L('Triforge : mod {0}', mid), [lambda job: (triforge_mods.install(self.s, mid, job), self._tfmods_again())])

    @Slot('QVariant')
    def sendTfRom(self, url):
        path = path_of(url)
        self._steps(_L('Triforge : ROM NES'), [lambda job: triforge_mods.send_rom(self.s, path, job)])

    @Slot(str)
    def removeTfMod(self, mid):
        self._steps(_L('Triforge : mod {0} retiré', mid), [lambda job: (triforge_mods.remove(self.s, mid, job), self._tfmods_again())])

    @Slot(str, 'QVariant')
    def installAppFile(self, appid, url):
        """an emulator's .nro the player has, onto the card where the menu looks for it"""
        path = path_of(url)
        self._bg(be.APPS[appid]['name'], lambda log: be.install_app_file(self.s, appid, path, log) and _L('{0} sur la console', be.APPS[appid]['name']))

    @Slot('QVariant')
    def addMugenPack(self, url):
        """a M.U.G.E.N pack (folder or .zip) into the library"""
        path = path_of(url)

        def go(log):
            n = be.add_mugen_pack(self.s, path, log)
            self._refresh.emit()
            return _L('{0} ajouté(s) à M.U.G.E.N', n)
        self._bg('Pack M.U.G.E.N', go)

    @Slot(str, 'QVariantList')
    def installBios(self, sid, urls):
        paths = [path_of(u) for u in urls]
        self._bg('BIOS', lambda log: be.install_bios(self.s, sid, paths, log) and _L('BIOS installé sur la console'))

    @Slot('QVariantList')
    def vitaFirmware(self, urls):
        """the PS Vita's firmware onto the card: the PUP files given, or (none) Sony's, downloaded on the PC"""
        paths = [path_of(u) for u in urls]
        self._bg('Firmware Vita', lambda log: be.vita_firmware(self.s, log, paths or None) and _L('Firmware de la Vita sur la console'))

    @Slot(str)
    def sendRoms(self, sid):
        def step(job):
            be.send_roms(self.s, sid, job)
            self._card_sent(sid, [r['file'] for r in be.roms(self.s, sid)])
        self._steps(_L('Envoi des ROM {0}', be.SYSTEM[sid]["name"]), [step])

    @Slot(str)
    def sendCovers(self, sid):
        """only the console's covers, the ROMs left as they are on the card"""
        self._steps(_L('Envoi des jaquettes {0}', be.SYSTEM[sid]["name"]), [lambda job: be.send_covers(self.s, sid, job)])

    @Slot()
    def sendAllPictures(self):
        """for every console with games: what Skraper left (covers, backs, spines, cartridges, logos, screenshots, info; GameTDB's for
        the Switch), sent to the console, then the manuals; a console that fails told, the others go on"""
        import extras

        def one(sysd):
            def step(job):
                sid = sysd['id']
                try:
                    if sysd.get('covers') == 'titledb':
                        import gametdb
                        gametdb.fetch_all(self.s, sid, job.on_line, lambda: job.stopped)
                    n, _total = be.send_covers(self.s, sid, job)
                    d = be.system_dir(self.s, sid)
                    if extras.found(d)['manuals']:
                        be.send_manuals(self.s, sid, job)
                    job.on_line(f"{sysd['name']} : fait\n")
                except be.core.Cancelled:
                    raise
                except Exception as e:
                    job.on_line(f"⚠ {sysd['name']} : {e}\n")
                finally:
                    self._refresh.emit()
            return step
        consoles = [x for x in be.SYSTEMS if be.roms(self.s, x['id'])]
        if not consoles:
            self.toast.emit(_L("Pas encore de jeu dans la bibliothèque"))
            return
        def tunes(job):  # (and the menu's music)
            try:
                music.send(self.s, job)
            except be.core.Cancelled:
                raise
            except Exception as e:
                job.on_line(_L('⚠ Musique du menu : {0}\n', e))
        self._steps(_L('Images et manuels de {0} console(s) vers la console', len(consoles)), [one(x) for x in consoles] + [tunes])

    @Slot(str)
    def sendManuals(self, sid):
        """the console's manuals (Skraper's PDF, made pages the menu shows) onto the card"""
        self._steps(_L('Envoi des manuels {0}', be.SYSTEM[sid]["name"]), [lambda job: be.send_manuals(self.s, sid, job)])

    @Slot(str, 'QVariantList')
    def sendSomeRoms(self, sid, files):
        """only the games chosen (with their parts and covers)"""
        files = [str(f) for f in files]
        if not files:
            return

        def step(job):
            be.send_roms(self.s, sid, job, only=files)
            self._card_sent(sid, files)
        self._steps(_L('Envoi de {0} jeu(x) {1}', len(files), be.SYSTEM[sid]["name"]), [step])

    def _card_sent(self, sid, files):
        """games just sent: on the card from now on, as far as the page knows"""
        c = self._card.setdefault(sid, {'files': {}, 'when': time.strftime('%H:%M'), 'error': ''})
        if c.get('files') is None:
            c['files'], c['error'] = {}, ''
        for f in files:
            c['files'][f] = 'ok'
        self._refresh.emit()

    @Slot(str)
    def openRomFolder(self, sid):
        d = be.system_dir(self.s, sid)
        os.makedirs(d, exist_ok=True)
        core.open_folder(d)

    # ---------------------------------------------------------------- the menu's background music (music.py)
    @Property('QVariantList', notify=langChanged)
    def musicTargets(self):
        ports = [x['id'] for x in be.SYSTEMS if x.get('port')]  # (the ports: one tab in the menu, so one choice here)
        return ([{'id': music.ALL, 'name': _L('Toutes les consoles')}] + [{'id': x['id'], 'name': x['name']} for x in be.SYSTEMS if not x.get('port')]
                + ([{'id': ports[0], 'name': _L('Portages')}] if ports else []))

    @Slot(str, result='QVariantList')
    def musicTracks(self, target):
        return music.tracks(target)

    @Slot(str, 'QVariantList')
    def addMusic(self, target, urls):
        paths = [path_of(u) for u in urls]

        def go(log):
            added, refused = music.add(target, paths, log)
            self.musicChanged.emit()
            return _L('{0} musique(s) ajoutée(s)', added) + (_L(', {0} refusée(s) : voir le journal', len(refused)) if refused else '')
        self._bg(_L('Musique du menu'), go)

    @Slot(str, str)
    def removeMusic(self, target, name):
        music.remove(target, name)
        self.musicChanged.emit()

    # ---------------------------------------------------------------- the menu's collections (made on the console): a picture each
    @Property('QVariantList', notify=collectionsChanged)
    def collections(self):
        return [dict(c, picture=QUrl.fromLocalFile(p).toString() if (p := be.console_picture(c['id'], fetch=False)) else '',
                     background=QUrl.fromLocalFile(b).toString() if (b := be.background_of(c['id'])) else '')
                for c in be.known_collections()]

    @Slot()
    def readCollections(self):
        def go(log):
            cols = be.read_collections(self.s, log)
            self.collectionsChanged.emit()
            return _L('{0} collection(s) lue(s) sur la console', len(cols))
        self._bg(_L('Collections du menu'), go)

    @Slot(str, str)
    def setCollectionPicture(self, cid, url):
        try:
            be.set_console_picture(cid, path_of(url) if url else None)
            self.collectionsChanged.emit()
            self.toast.emit(_L("Image de la collection : « Envoyer les images » la met sur la console") if url else _L("Image de la collection retirée"))
        except (OSError, ValueError) as e:
            self.toast.emit(_L('Image de la collection : {0}', e))

    @Slot()
    def sendCollectionPictures(self):
        def go(log):
            n = be.send_collection_pictures(self.s, log)
            return _L('{0} image(s) de collection envoyée(s)', n)
        self._bg(_L('Images des collections vers la console'), go)

    @Slot()
    def sendMusic(self):
        self._steps(_L('Musique du menu vers la console'), [lambda job: music.send(self.s, job)])

    # ---------------------------------------------------------------- GameTDB for the Switch dumps (gametdb.py)
    @Slot('QVariant')
    def importGameTdb(self, url):
        src = path_of(url)
        self._bg(_L('Base de GameTDB'), lambda log: _L('Base de GameTDB : {0} jeux', gametdb.import_db(src, log)) )

    @Slot(str, result=str)
    def gameTdbCode(self, file):
        return (self.s.get('a_gametdb_codes') or {}).get(file, '')

    @Slot(str, str, result=str)
    def setGameTdbCode(self, file, code):
        """the game's GameTDB code (its page's address: www.gametdb.com/Switch/<code>), then its box and info fetched again"""
        try:
            gametdb.set_code(self.s, file, code)
        except Exception as e:
            return str(e)
        path, sources = be._sources('switch', self.s)
        base = os.path.splitext(file)[0]
        if str(sources.get(base, '')).startswith('gametdb'):
            sources[base] = 'titledb'  # (fetched again under its new code)
            import json as _json
            with open(path, 'w', encoding='utf-8') as f:
                _json.dump(sources, f, indent=1, ensure_ascii=False)
        self._bg('Jaquette GameTDB', lambda log: gametdb.fetch_all(self.s, 'switch', log) and 'GameTDB : fait')
        return ''

    # ---------------------------------------------------------------- a Switch game's mods (switch_mods.py), for NX2 BreRun
    @Slot(str, result='QVariantMap')
    def switchMods(self, file):
        return switch_mods.game_mods(self.s, file)

    @Slot(str, str, result=str)
    def setSwitchTid(self, file, tid):
        try:
            switch_mods.set_tid(self.s, file, tid)
        except Exception as e:
            return str(e)
        self.switchModsChanged.emit()
        return ''

    def _mods_send(self, file, label, first=None, again=False):
        """a change made (first, on the PC), then the game's mods onto the card"""
        def add_step(job):
            if first:
                try:
                    first(job.on_line)
                finally:
                    self.switchModsChanged.emit()

        def send_step(job):
            try:
                switch_mods.send(self.s, file, job, again)
            finally:
                self.switchModsChanged.emit()
        self._steps(label, ([add_step] if first else []) + [send_step])

    @Slot(str, 'QVariant')
    def addSwitchMod(self, file, url):
        src = path_of(url)
        self._mods_send(file, _L('Mod pour {0}', os.path.splitext(file)[0]), lambda log: switch_mods.add(self.s, file, src, log))

    @Slot(str, str, bool)
    def setSwitchModOn(self, file, name, on):
        switch_mods.set_on(self.s, file, name, on)
        self.switchModsChanged.emit()
        self._mods_send(file, _L('Mods de {0}', os.path.splitext(file)[0]))

    @Slot(str, str, int)
    def moveSwitchMod(self, file, name, delta):
        switch_mods.move(self.s, file, name, delta)
        self.switchModsChanged.emit()
        self._mods_send(file, _L('Mods de {0}', os.path.splitext(file)[0]))

    @Slot(str, str)
    def removeSwitchMod(self, file, name):
        switch_mods.remove(self.s, file, name)
        self.switchModsChanged.emit()
        self._mods_send(file, _L('Mods de {0}', os.path.splitext(file)[0]))

    @Slot(str)
    def sendSwitchMods(self, file):
        self._mods_send(file, _L('Mods de {0}', os.path.splitext(file)[0]), again=True)

    @Slot(str)
    def openSwitchMods(self, file):
        tid = switch_mods.game_tid(self.s, file)
        if tid:
            d = os.path.join(switch_mods.store(tid), 'card')
            os.makedirs(d, exist_ok=True)
            core.open_folder(d)

    # ---------------------------------------------------------------- the Switch 2 games' cheat codes (switch_cheats.py), NX2 BreRun (triches)
    @Slot(result='QVariantList')
    def cheatGames(self):
        """the games read from the console, named as the library names them when it has their dump"""
        names = {}
        for g in saves.switch_games(self.s):
            if g.get('tid'):
                names.setdefault(g['tid'].upper(), g['title'])
        return [dict(g, title=names.get(g['tid'], ''), changed=switch_cheats.changed(g['tid'])) for g in switch_cheats.games()]

    @Slot(str, str, result='QVariantList')
    def cheatCodes(self, tid, build):
        try:
            return switch_cheats.view(tid, build)
        except Exception as e:
            self.toast.emit(str(e))
            return []

    @Slot()
    def readCheats(self):
        def go(log):
            try:
                n = switch_cheats.read_console(self.s, log)
            finally:
                self.cheatsChanged.emit()
            return _L('Codes de triche : {0} jeu(x) Switch 2 lu(s) sur la console', n) if n else \
                _L("Pas encore de codes sur la console (ils sont faits dans NX2 BreRun (triches), en jeu : + et − ensemble → Triches)")
        self._bg(_L('Lire les codes de triche'), go)

    def _cheat(self, fn):
        try:
            fn()
        except switch_cheats.CheatError as e:
            return str(e)
        finally:
            self.cheatsChanged.emit()
        return ''

    @Slot(str, str, int, str, result=str)
    def renameCheat(self, tid, build, index, name):
        return self._cheat(lambda: switch_cheats.change(tid, build, index, name=name))

    @Slot(str, str, int, str, result=str)
    def setCheatValue(self, tid, build, index, value):
        return self._cheat(lambda: switch_cheats.change(tid, build, index, value=value))

    @Slot(str, str, int, str, result=str)
    def setCheatLines(self, tid, build, index, lines):
        return self._cheat(lambda: switch_cheats.change(tid, build, index, lines=lines))

    @Slot(str, str, int, bool)
    def setCheatOn(self, tid, build, index, on):
        err = self._cheat(lambda: switch_cheats.change(tid, build, index, on=on))
        if err:
            self.toast.emit(err)

    @Slot(str, str, int)
    def removeCheat(self, tid, build, index):
        self._cheat(lambda: switch_cheats.remove(tid, build, index))

    @Slot(str, str, str, str, result=str)
    def addCheat(self, tid, build, name, lines):
        return self._cheat(lambda: switch_cheats.add(tid, build, name, lines))

    @Slot(str)
    def sendCheats(self, tid):
        def go(log):
            class J:  # (the lines said as a job's are)
                on_line = staticmethod(log)
            try:
                n = switch_cheats.send(self.s, tid, J)
            finally:
                self.cheatsChanged.emit()
            return _L('Codes de triche de {0} mis sur la console ({1} fichier(s)) : ils sont pris au prochain lancement du jeu', tid, n)
        self._bg(_L('Codes de triche sur la console'), go)

    # ---------------------------------------------------------------- a Switch 1 save onto the Switch 2 (saves.py)
    @Slot(result='QVariantList')
    def saveDumps(self):
        """the library's Switch dumps, with the title id their name gives"""
        return [dict(g, tid=g['tid'] or '') for g in saves.switch_games(self.s)]

    @Property('QVariantMap', notify=jksvChanged)
    def jksv(self):
        return self._jksv

    @Slot()
    def readJksv(self):
        """the games' folders JKSV-NS2 made on the card"""
        def go(log):
            try:
                games = saves.jksv_games(self.s)
                self._jksv = {'games': games, 'error': '', 'read': True}
            except Exception as e:
                self._jksv = {'games': [], 'error': str(e), 'read': True}
                self.jksvChanged.emit()
                raise
            self.jksvChanged.emit()
            return _L('JKSV-NS2 : {0} jeu(x) sur la console', len(games)) if games else \
                _L("JKSV-NS2 n'a encore aucun dossier de jeu sur la console : fais-y d'abord une sauvegarde du jeu")
        self._bg(_L('Jeux de JKSV-NS2 sur la console'), go)

    @Slot()
    def installJksv(self):
        self._bg(_L('Installation de JKSV-NS2'), lambda log: be.install_app(self.s, 'jksv', log) or _L('JKSV-NS2 installé'))

    @Slot(str, 'QVariant')
    def sendSaveBrerun(self, dump, url):
        src = path_of(url)
        self._steps('Sauvegarde Switch 1 → BreRun', [lambda job: saves.to_brerun(self.s, dump, src, job)])

    @Slot(str, 'QVariant')
    def sendSaveJksv(self, folder, url):
        src = path_of(url)
        self._steps('Sauvegarde Switch 1 → JKSV-NS2', [lambda job: saves.to_jksv(self.s, folder, src, job)])

    # ---------------------------------------------------------------- the Ocarina of Time randomizer
    @Property('QVariantMap', notify=randoChanged)
    def rando(self):
        """the page: OOTRR's options in French as they apply now, the seeds made, the game found (worked out when they change)"""
        return self._rando_view

    def _rando_update(self):
        self._rando_view = self._rando_compute()
        self.randoChanged.emit()

    def _rando_compute(self):
        r = self._rando
        out = {'ready': r['schema'] is not None, 'loading': r['loading'], 'error': r['error'], 'groups': [], 'presets': [],
               'nightly': bool(self.s.get('a_ootrr_nightly')),
               'version': os.path.basename(os.path.dirname((r['schema'] or {}).get('_exe') or '')) if r['schema'] else ''}
        try:
            game, update = rando.find_game(self.s)
            out['game'], out['gameError'] = game, ''
            out['update'] = update or ''
        except Exception as e:
            out['game'], out['gameError'], out['update'] = '', str(e), ''
        out['history'] = rando.history()
        out['current'] = rando.current() or ''
        sch = r['schema']
        st = rando.load_state(sch)
        out.update({'preset': st['preset'], 'seed': st['seed'], 'spoiler': st['spoiler'], 'race': st['race'], 'niche': st['niche'],
                    'cosmetics': st['cosmetics'], 'colorParts': (sch or {}).get('color_parts') or []})
        if sch is not None:
            out['english'] = len(sch.get('english') or [])
            out['presets'] = [{'id': p['id'], 'name': p.get('name', p['id']), 'mine': False,
                               'tip': p.get('tip', '') + ('' if p.get('supported', True) else
                                                          _L(" (Quelques réglages remis par défaut : cette version d'OOTRR ne les fait pas encore.)"))}
                              for p in sorted(sch.get('presets', []), key=lambda p: p.get('order', 100))]
            out['presets'] += [{'id': p['id'], 'name': p['name'], 'tip': p['tip'], 'mine': True} for p in rando.my_presets()]
            out['groups'] = rando.view(sch, st['values'], st['niche'])
        return out

    @Slot(bool)
    def randoLoad(self, fresh=False):
        """OOTRR's options (downloaded with OOTRR the first time; fresh: asked again, after an OOTRR update)"""
        if self._rando['loading'] or (self._rando['schema'] is not None and not fresh):
            return
        self._rando['loading'], self._rando['error'] = True, ''
        self._rando_update()

        def go():
            try:
                self._rando['schema'] = rando.schema(self.s, self._line.emit, fresh)
            except Exception as e:
                self._line.emit(traceback.format_exc())
                self._rando['error'] = str(e)
            self._rando['loading'] = False
            self._refresh.emit()
        threading.Thread(target=go, daemon=True).start()

    @Slot(bool)
    def randoNightly(self, on):
        """OOTRR's nightly build (on) or its release: the other program, its options asked again"""
        if self._rando['loading'] or bool(self.s.get('a_ootrr_nightly')) == on:
            return
        self.set('a_ootrr_nightly', on)
        rando.stop_server()
        self._rando['schema'] = None
        self.randoLoad(True)

    def _rando_state(self):
        return rando.load_state(self._rando['schema'])

    def _rando_save(self, st):
        rando.save_state(st)
        self._rando_update()

    @Slot(str, 'QVariant')
    def randoSet(self, sid, value):
        """one option changed (a number, a choice's id, a list as text...)"""
        st = self._rando_state()
        try:
            st['values'] = rando.set_value(self._rando['schema'], st['values'], sid, value)
        except (KeyError, ValueError) as e:
            self.toast.emit(_L('Option refusée : {0}', e))
            return
        self._rando_save(st)

    @Slot(str, str)
    def randoTick(self, sid, cid):
        """a box of a list of choices ticked or unticked (the starting items...)"""
        st = self._rando_state()
        self.randoSet(sid, rando.toggle_choice(st['values'], sid, cid))

    @Slot(str)
    def randoPreset(self, pid):
        st = self._rando_state()
        st['preset'], st['values'] = pid, rando.preset_values(self._rando['schema'], pid)
        self._rando_save(st)

    @Slot(str)
    def randoSavePreset(self, name):
        """the options as a preset of the user's"""
        st = self._rando_state()
        try:
            st['preset'] = rando.save_preset(name, st['values'])
        except ValueError as e:
            self.toast.emit(_L('Préréglage : {0}', e))
            return
        self._rando_save(st)
        self.toast.emit(_L('Préréglage « {0} » enregistré', st['preset'][6:]))

    @Slot(str)
    def randoDeletePreset(self, pid):
        rando.delete_preset(pid)
        st = self._rando_state()
        if st['preset'] == pid:
            st['preset'] = ''
        self._rando_save(st)

    @Slot(str, 'QVariant')
    def randoOption(self, key, value):
        """the seed's text, the solution, a race seed, the advanced options shown"""
        if key not in ('seed', 'spoiler', 'race', 'niche'):
            return
        st = self._rando_state()
        st[key] = value if key == 'seed' else bool(value)
        self._rando_save(st)

    @Slot(result=str)
    def randoString(self):
        """the options as OOTRR's settings string (to share or keep)"""
        try:
            return rando.encode(self.s, self._rando_state()['values'], self._line.emit)
        except Exception as e:
            self.toast.emit(_L('Code des réglages : {0}', e))
            return ''

    @Slot(str)
    def randoImport(self, text):
        """the options of a settings string"""
        try:
            vals = rando.decode(self.s, text, self._line.emit)
        except Exception as e:
            self.toast.emit(_L('Code des réglages refusé : {0}', e))
            return
        st = self._rando_state()
        st['values'], st['preset'] = dict(rando.defaults(self._rando['schema']), **vals), ''
        self._rando_save(st)
        self.toast.emit(_L('Réglages importés'))

    @Slot('QVariant')
    def randoPickGame(self, url):
        self.s['a_oot_game'] = path_of(url) if url else ''
        be.save(self.s)
        self._rando_update()

    @Slot(bool)
    def randoMake(self, send):
        """a new seed: made, its mod built from the game, then (send) put on the console in the old one's place"""
        st = self._rando_state()
        _vals, bad = rando.cleaned(self._rando['schema'], st['values'])
        if bad:
            names = {x['id']: x.get('label', x['id']) for x in self._rando['schema'].get('settings', [])}
            self.toast.emit(_L("Pas encore possible avec cette version d'OOTRR : ") + ', '.join(f'« {names.get(b, b)} »' for b in bad) +
                            _L(' (marqué ⚠ dans la page)'))
            return

        def step(job):
            eid = rando.generate(self.s, st['values'], st['seed'], st['spoiler'], st['race'], st['preset'], job.on_line, job)
            self._refresh.emit()
            rando.build(self.s, eid, job, st['cosmetics'])
            self._refresh.emit()
            if send:
                rando.install(self.s, eid, job)
        self._steps('Randomizer Ocarina of Time : nouvelle seed' + (_L(' pour la console') if send else ''), [step])

    @Slot(str)
    def randoColors(self, mode):
        """Link's colors: off (the game's), random, shared (one hue), custom (the parts picked)"""
        st = self._rando_state()
        st['cosmetics'] = dict(st['cosmetics'], colors=mode)
        st['cosmetics'] = rando.cosmetics_of(st)
        self._rando_save(st)

    @Slot(str, str)
    def randoPartColor(self, part, value):
        """a part's color: #rrggbb, original, random, or '' (back to the mode's)"""
        st = self._rando_state()
        parts = dict(st['cosmetics']['parts'])
        if value:
            parts[part] = value
        else:
            parts.pop(part, None)
        st['cosmetics'] = rando.cosmetics_of({'cosmetics': dict(st['cosmetics'], parts=parts)})
        self._rando_save(st)

    @Slot()
    def randoClearColors(self):
        st = self._rando_state()
        st['cosmetics'] = rando.cosmetics_of({'cosmetics': dict(st['cosmetics'], parts={})})
        self._rando_save(st)

    @Slot(bool)
    def randoTitleLogo(self, on):
        st = self._rando_state()
        st['cosmetics'] = dict(st['cosmetics'], title_logo=bool(on))
        self._rando_save(st)

    @Slot(str)
    def randoRecolor(self, eid):
        """the seed's mod made again with the look chosen now, and put on the console"""
        cos = self._rando_state()['cosmetics']

        def step(job):
            rando.recolor(self.s, eid, cos, job)
            self._refresh.emit()
        self._steps(_L('Randomizer Ocarina of Time : nouvelles couleurs pour la seed'), [step])

    @Slot()
    def randoBrerunLogs(self):
        """NX2 BreRun's logs for the game, copied from the console and shown"""
        def go(log):
            out = rando.brerun_logs(self.s, be.LogJob(log))
            core.open_folder(out)
            return _L('Journaux de NX2 BreRun copiés')
        self._bg(_L('Journaux de NX2 BreRun'), go)

    @Slot(str)
    def randoInstall(self, eid):
        self._steps(_L('Randomizer Ocarina of Time : seed remise sur la console'), [lambda job: rando.install(self.s, eid, job)])

    @Slot()
    def randoUninstall(self):
        self._steps(_L('Randomizer Ocarina of Time : retrait de la console'), [lambda job: rando.uninstall(self.s, job)])

    @Slot(str)
    def randoForget(self, eid):
        try:
            rando.forget(eid)
        except Exception as e:
            self.toast.emit(str(e))
        self._rando_update()

    @Slot(str)
    def randoOpen(self, eid):
        """a seed's folder: its solution, its .ootrr, its report"""
        core.open_folder(rando.entry_dir(eid))

    # ---------------------------------------------------------------- the console
    @Slot()
    def testLink(self):
        def go(log):
            self._link_info = be.test_link(self.s)
            self._refresh.emit()
            log(self._link_info + '\n')
            return _L('Console trouvée')
        self._bg(_L('Test de la connexion'), go)

    @Slot()
    def installLauncher(self):
        self._bg('Menu Retro Switch', lambda log: be.install_launcher(self.s, log) or _L('Menu installé sur la console'))

    # ---------------------------------------------------------------- the menu's themes (Recalbox's, translated: themes.py)
    @Property('QVariantList', notify=changed)
    def menuThemes(self):
        import themes
        return themes.themes()

    @Slot(str)
    def importTheme(self, url):
        """a Recalbox theme (its folder or a .zip) translated for the menu, in a thread; sent with « Envoyer les thèmes » or the menu"""
        import themes
        src = path_of(url)

        def go(log):
            _out, name, got = themes.import_theme(src, log)
            self._refresh.emit()
            return _L('Thème « {0} » traduit ({1} consoles) : « Envoyer les thèmes » le met sur la carte', name, len(got))
        self._bg(_L('Thème Recalbox'), go)

    @Slot(str)
    def removeTheme(self, tid):
        """a theme taken away: from the PC, and from the card when it's reachable"""
        import themes
        themes.remove_theme(tid)
        self.changed.emit()

        def go(log):
            link = be.open_link(self.s)
            try:
                themes.remove_from_card(link, tid)
            finally:
                link.close()
            return _L('Thème retiré de la carte')
        self._bg(_L('Thème retiré'), go)

    @Slot()
    def sendThemes(self):
        import themes

        def go(log):
            link = be.open_link(self.s)
            try:
                n = themes.send_themes(link, log)
            finally:
                link.close()
            return _L('Thèmes du menu sur la carte ({0} fichier(s) envoyé(s)) : à choisir dans Réglages → « Thème du menu »', n)
        self._bg(_L('Thèmes du menu'), go)

    # ---------------------------------------------------------------- what's needed
    @Slot()
    def checkRequirements(self):
        reqs = []
        for name, used, ok, detail, fixes in core.check_items(self.s):
            reqs.append({'name': core.requirement_label(name), 'used': used, 'ok': bool(ok), 'detail': str(detail),
                         'optional': core.is_optional(name), 'fixes': [{'label': l, 'action': list(a)} for l, a in fixes]})
        self._reqs = reqs
        self.changed.emit()

    @Property(bool, notify=changed)
    def ounceMissing(self):
        """the Switch 2's devkit not on this PC (the build page offers to install it when the Switch 2 is chosen)"""
        return bool(core.ounce_missing(self.s))

    @Slot()
    def installOunce(self):
        """ounce-devkit installed by devkitPro's pacman, in a console of its own (its key fetched here first)"""
        def go(log):
            if not os.path.isfile(core.dkp_path(self.s, 'msys2', 'usr', 'bin', 'bash.exe' if os.name == 'nt' else 'bash')) and os.name == 'nt':
                raise RuntimeError(_L("devkitPro n'est pas installé : installe-le d'abord (Prérequis → devkitPro)"))
            line = core.open_dkp_console(self.s, core.ounce_command())
            log(line or '')
            return _L("Installation du kit Switch 2 lancée : suis-la dans la console qui s'est ouverte, puis « Vérifier à nouveau »")
        self._bg('Kit Switch 2', go)

    @Slot('QVariantList')
    def requirementAction(self, action):
        kind = action[0] if action else ''
        if kind == 'url':
            webbrowser.open(action[1])
        elif kind == 'devkitpro':
            self._bg('devkitPro', lambda log: core.get_devkitpro(log))
        elif kind == 'pacman':
            core.open_dkp_console(self.s, core.pacman_command())
        elif kind == 'ounce':
            self.installOunce()
        elif kind == 'pip':
            self._bg(f'pip {action[1]}', lambda log: log(__import__('subprocess').run(
                [be.core.PYTHON, '-m', 'pip', 'install', action[1]], capture_output=True, text=True).stdout) or _L('{0} installé', action[1]))
        elif kind == 'hbloader':
            self._bg('nx-hbloader', lambda log: (self.set('hbloader', core.get_hbloader(log)), _L('nx-hbloader téléchargé'))[1])
        elif kind == 'hacbrewpack':
            core.get_hacbrewpack(self._line.emit)
        elif kind == 'keys_ftp':
            self._bg('prod.keys', lambda log: core.get_keys(self.s, log) and _L('prod.keys récupérées'))
        self.checkRequirements()

    @Slot(str, str)
    def requirementPick(self, key, url):
        p = path_of(url)
        if key == 'sysarc':
            self._bg(_L('Fichiers système 3DS'), lambda log: core.import_archives(be.system_files_folder(p), log) and
                     _L('Fichiers système importés : envoie à nouveau les jeux qui en ont besoin'))
        else:
            self.set(key, p)
        self.checkRequirements()

    @Slot(str)
    def openUrl(self, url):
        webbrowser.open(url)

    @Slot(str)
    def openFolder(self, path):
        if path:
            os.makedirs(path, exist_ok=True)
            core.open_folder(path)


def main():
    args = sys.argv[1:]
    shot = None
    if args[:1] == ['--screenshot'] and len(args) >= 3:
        shot = (args[1], args[2])
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        os.environ.setdefault('QT_QUICK_BACKEND', 'software')
    os.environ.setdefault('QT_QUICK_CONTROLS_STYLE', 'Basic')
    app = QGuiApplication(sys.argv[:1])
    app.setApplicationName('Retro Switch')
    app.setOrganizationName('Retro Switch')
    icon = os.path.join(HERE, 'icon.png')
    if os.path.isfile(icon):
        app.setWindowIcon(QIcon(icon))
    bridge = Bridge()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('app', bridge)
    engine.rootContext().setContextProperty('startPage', shot[0] if shot else 'home')
    engine.rootContext().setContextProperty('startGame', os.environ.get('RETRO_SWITCH_SELECT', ''))
    engine.rootContext().setContextProperty('startSys', os.environ.get('RETRO_SWITCH_CONSOLE', ''))
    engine.load(QUrl.fromLocalFile(os.path.join(HERE, 'ui', 'Main.qml')))
    if not engine.rootObjects():
        sys.exit('the window could not be loaded')
    if shot and shot[0] == 'setup':
        bridge.checkRequirements()
    if shot:
        win = engine.rootObjects()[0]
        if os.environ.get('RETRO_SWITCH_SHOT_HEIGHT'):  # (a long page seen whole)
            win.setHeight(int(os.environ['RETRO_SWITCH_SHOT_HEIGHT']))
        if os.environ.get('RETRO_SWITCH_SHOT_POPUP'):  # (a window of its own open: its objectName)
            from PySide6.QtCore import QMetaObject
            pop = win.findChild(QObject, os.environ['RETRO_SWITCH_SHOT_POPUP'])
            if pop:
                QMetaObject.invokeMethod(pop, 'openIt')

        def grab():
            try:
                win.grabWindow().save(shot[1])
            finally:
                app.quit()
        QTimer.singleShot(1500, grab)
    code = app.exec()
    rando.stop_server()
    del engine  # (before the bridge it reads from)
    sys.exit(code)


if __name__ == '__main__':
    main()
