#!/usr/bin/env python3
"""Retro Switch: the PC app. Your 3DS games recompiled for the Switch (and the Switch 2), your older consoles' ROMs with their emulators,
everything sent to the console by USB, Wi-Fi or the SD card. The window is ui/Main.qml; the work is backend.py.

    python app/retro_switch.py                                the window (retro-switch.bat starts it)
    python app/retro_switch.py --screenshot <page> <out.png>  open at a page with the saved settings, save the window as a PNG, quit
                                                              (pages: home games retro console setup settings)
Needs PySide6 (pip install PySide6)."""
import base64
import os
import sys
import threading
import traceback
import webbrowser

from PySide6.QtCore import Property, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickWindow  # noqa: F401  (so the root object is one: grabWindow)

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import backend as be  # noqa: E402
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
    _line = Signal(str)
    _prog = Signal('QVariantMap')
    _done = Signal(bool, str)
    _refresh = Signal()

    def __init__(self):
        super().__init__()
        self.s = be.settings()
        self._games, self._reqs, self._dump = [], [], {}
        self._busy, self._progress, self._label, self._log = False, -1.0, '', ''
        self._link_info = ''
        self.job = None
        self._line.connect(self._on_line)
        self._prog.connect(self._on_prog)
        self._done.connect(self._on_done)
        self._refresh.connect(self.refresh)
        self.refresh()

    # ---------------------------------------------------------------- what the pages show
    @Slot()
    def refresh(self):
        try:
            self._games = be.games(self.s)
        except Exception:
            self._games = []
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

    @Property('QVariantList', constant=True)
    def systems(self):
        return [{'id': s['id'], 'name': s['name'], 'color': s['color'], 'exts': ' '.join(e for e in s['exts']), 'core': s['cores'][0]}
                for s in be.SYSTEMS]

    @Slot(str, result='QVariantList')
    def roms(self, sid):
        return [dict(r, cover=QUrl.fromLocalFile(r['cover']).toString() if r['cover'] else '', sizeText=core.size_text(r['size']))
                for r in be.roms(self.s, sid)]

    @Slot(result=int)
    def romCount(self):
        return sum(len(be.roms(self.s, s['id'])) for s in be.SYSTEMS)

    @Property('QVariantMap', notify=changed)
    def dump(self):
        return self._dump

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

    def _start(self, label):
        if self._busy:
            self.toast.emit('Une tâche est déjà en cours.')
            return False
        self._busy, self._progress, self._label = True, -1.0, label
        self.jobChanged.emit()
        self._on_line(f'\n== {label}\n')
        return True

    def _steps(self, label, steps):
        if not self._start(label):
            return
        self.job = be.Job(self.s, self._line.emit, self._prog.emit, self._done.emit)
        self.job.start(steps)

    def _bg(self, label, fn):
        """fn(log) in a thread, as a job of its own"""
        if not self._start(label):
            return

        def go():
            try:
                msg = fn(self._line.emit)
                self._done.emit(True, msg or 'Terminé')
            except Exception as e:
                self._line.emit(traceback.format_exc())
                self._done.emit(False, f'{label} : {e}')
        threading.Thread(target=go, daemon=True).start()

    @Slot()
    def stop(self):
        if self.job:
            self.job.stop()

    # ---------------------------------------------------------------- 3DS games
    @Slot(str)
    def chooseDump(self, url):
        p = path_of(url)
        try:
            self._dump = be.dump_info(self.s, p)
            self._dump['iconUrl'] = 'data:image/png;base64,' + self._dump['icon'] if self._dump.get('icon') else ''
        except Exception as e:
            self._dump = {'path': p, 'error': str(e)}
        self.changed.emit()

    @Slot()
    def forgetDump(self):
        self._dump = {}
        self.changed.emit()

    @Slot(str, str)
    def buildDump(self, path, key):
        try:
            steps = be.build_steps(self.s, path, key or None)
        except Exception as e:
            self.toast.emit(str(e))
            return
        self._dump = {}
        self._steps(f'Compilation de {key or os.path.basename(path)}', steps)

    @Slot(str)
    def buildGame(self, key):
        self._steps(f'Compilation de {key}', be.build_steps(self.s, os.path.join(self.s['m_games'], key)))

    @Slot(str)
    def sendGame(self, key):
        def step(job):
            for t in be.targets(self.s):
                be.send_game_now(self.s, key, t, job)
        self._steps(f'Envoi de {key}', [step])

    @Slot(str)
    def missingCode(self, key):
        self._steps(f'Code manquant de {key}', be.missing_steps(self.s, key))

    @Slot(str)
    def gameLog(self, key):
        self._bg('Log du jeu', lambda log: log(be.game_log(self.s, key) + '\n') or 'Log récupéré (en bas)')

    @Slot(str)
    def openGameFolder(self, key):
        core.open_folder(os.path.join(self.s['m_games'], key))

    # ---------------------------------------------------------------- the older consoles
    @Slot(str, 'QVariantList')
    def addRoms(self, sid, urls):
        added, refused = be.add_roms(self.s, sid, [path_of(u) for u in urls])
        self.toast.emit(f'{added} ROM ajoutée(s)' + (f' ; refusées (extension) : {", ".join(refused[:4])}' if refused else ''))
        self.changed.emit()

    @Slot(str, str)
    def removeRom(self, sid, file):
        be.remove_rom(self.s, sid, file)
        self.changed.emit()

    @Slot(str)
    def fetchCovers(self, sid):
        def go(log):
            got, missing = be.fetch_covers(self.s, sid, log)
            self._refresh.emit()
            return f'Jaquettes : {got} trouvées, {missing} introuvables'
        self._bg(f'Jaquettes {be.SYSTEM[sid]["name"]}', go)

    @Slot(str)
    def installCore(self, sid):
        self._bg(f'Émulateur {be.SYSTEM[sid]["name"]}', lambda log: be.install_core(self.s, sid, log) or 'Émulateur installé sur la console')

    @Slot(str)
    def sendRoms(self, sid):
        def step(job):
            job.on_progress({'phase': 'send', 'fraction': 0.0, 'label': 'Envoi des ROM'})
            n, total = be.send_roms(self.s, sid, lambda rel, sent, tot: job.on_progress(
                {'phase': 'send', 'fraction': sent / max(1, tot), 'label': f'Envoi : {rel}'}), lambda: job.stopped)
            job.on_line(f'{n} fichiers ({core.size_text(total)}) envoyés dans {be.CARD_ROMS}/{sid}/\n')
        self._steps(f'Envoi des ROM {be.SYSTEM[sid]["name"]}', [step])

    @Slot(str)
    def openRomFolder(self, sid):
        d = be.system_dir(self.s, sid)
        os.makedirs(d, exist_ok=True)
        core.open_folder(d)

    # ---------------------------------------------------------------- the console
    @Slot()
    def testLink(self):
        def go(log):
            self._link_info = be.test_link(self.s)
            self._refresh.emit()
            log(self._link_info + '\n')
            return 'Console trouvée'
        self._bg('Test de la connexion', go)

    @Slot()
    def installLauncher(self):
        self._bg('Menu Retro Switch', lambda log: be.install_launcher(self.s, log) or 'Menu installé sur la console')

    # ---------------------------------------------------------------- what's needed
    @Slot()
    def checkRequirements(self):
        reqs = []
        for name, used, ok, detail, fixes in core.check_items(self.s):
            reqs.append({'name': core.requirement_label(name), 'used': used, 'ok': bool(ok), 'detail': str(detail),
                         'optional': core.is_optional(name), 'fixes': [{'label': l, 'action': list(a)} for l, a in fixes]})
        self._reqs = reqs
        self.changed.emit()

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
            core.open_dkp_console(self.s, core.ounce_command())
        elif kind == 'pip':
            self._bg(f'pip {action[1]}', lambda log: log(__import__('subprocess').run(
                [sys.executable, '-m', 'pip', 'install', action[1]], capture_output=True, text=True).stdout) or f'{action[1]} installé')
        elif kind == 'hbloader':
            self._bg('nx-hbloader', lambda log: (self.set('hbloader', core.get_hbloader(log)), 'nx-hbloader téléchargé')[1])
        elif kind == 'hacbrewpack':
            core.get_hacbrewpack(self._line.emit)
        elif kind == 'keys_ftp':
            self._bg('prod.keys', lambda log: core.get_keys(self.s, log) and 'prod.keys récupérées')
        self.checkRequirements()

    @Slot(str, str)
    def requirementPick(self, key, url):
        p = path_of(url)
        if key == 'sysarc':
            self._bg('Fichiers système 3DS', lambda log: core.import_archives(p, log) and 'Fichiers système importés')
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

        def grab():
            try:
                win.grabWindow().save(shot[1])
            finally:
                app.quit()
        QTimer.singleShot(1500, grab)
    code = app.exec()
    del engine  # (before the bridge it reads from)
    sys.exit(code)


if __name__ == '__main__':
    main()
