"""The Switch over Wi-Fi: games sent to its SD card and each game's log.txt brought back, through the FTP server it runs (ftpd, sys-ftpd).

A Switch build is the folder switch/<slug>/ (pipeline.build_for_switch): <slug>.nro, data/, system_archives/, cover.rgba, and save/ the game
makes there. send_games puts the built folders on the card in place of what is there, file by file: a file the Switch already has as it is
here is not sent again (the sizes and times of what was sent last are kept beside the game, in SENT), and what the card has in data/ or
system_archives/ that this build no longer has goes. save/ (saves, settings, cheats, the log) is never touched.

fetch_logs brings back switch/*/save/<title id>/log.txt, each named after its game (the title in its icon, data/exefs/icon.bin), and the
run before's log.txt.prev beside it (core.cpp keeps it)."""
import ftplib
import io
import json
import os
import posixpath
import re
import socket

ROOT = '/switch'
SENT = '.3dswitch_sent.json'  # in switch/<slug>/: what was sent, {path: [size, mtime_ns]}
LAUNCHER = 'retro-launcher'
CLEANED = ('data', 'system_archives')  # the folders whose files the build alone decides
BLOCK = 256 * 1024
DEFAULT_PORT = 5000  # ftpd's and sys-ftpd's


class Stopped(Exception):
    pass


class Refused(Exception):
    """the Switch refused one file (a connection other than FTP's): the others go on"""


def parse_address(text):
    """'192.168.1.20', '192.168.1.20:5000' or 'user:password@192.168.1.20:5000' -> (host, port, user, password); ValueError if it isn't"""
    text = (text or '').strip()
    user = password = ''
    if '@' in text:
        cred, text = text.rsplit('@', 1)
        user, _, password = cred.partition(':')
    host, port = text, DEFAULT_PORT
    m = re.fullmatch(r'(.+):(\d+)', text)
    if m:
        host, port = m.group(1), int(m.group(2))
    host = host.strip().strip('[]')
    if not host or ' ' in host or not 0 < port < 65536:
        raise ValueError('an address like 192.168.1.20 or 192.168.1.20:5000')
    return host, port, user, password


def smdh_title(data):
    """the game's name in its icon (an SMDH): the French one if it has one, else the English, else the first there is"""
    if len(data) < 0x2008 or data[:4] != b'SMDH':
        return ''
    titles = []
    for lang in range(16):
        base = 8 + lang * 0x200
        long_name = data[base + 0x80:base + 0x180].decode('utf-16-le', 'replace').split('\0')[0]
        short_name = data[base:base + 0x80].decode('utf-16-le', 'replace').split('\0')[0]
        titles.append(' '.join((short_name or long_name).split()))
    for lang in (2, 1):
        if titles[lang]:
            return titles[lang]
    return next((t for t in titles if t), '')


def file_name(title):
    """a title as a Windows file name"""
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', ' ', title)
    return ' '.join(name.split()).strip(' .')[:120]


class Switch:
    """One connection to the Switch's FTP server. progress(done_bytes, total_bytes, what) is told as files go; stop (a threading.Event) set
    stops at the next block."""

    def __init__(self, address, progress=None, stop=None, timeout=20):
        self.host, self.port, user, password = parse_address(address)
        self.progress = progress or (lambda done, total, what: None)
        self.stop = stop
        self.ftp = ftplib.FTP(timeout=timeout)
        self.ftp.encoding = 'utf-8'
        try:
            welcome = self.ftp.connect(self.host, self.port)
            self.ftp.login(user or 'anonymous', password or 'anonymous')
            self.ftp.voidcmd('TYPE I')
        except BaseException:
            self.close()
            raise
        self.mlsd = True
        self.where = f'{self.host}:{self.port}'
        # the Retro Launcher's own server: the launcher that runs it can't be replaced while it runs, so a new one waits beside it
        # (<name>.next), put in place by the next game started from it (frontend_switch.cpp)
        self.is_launcher = '3DSwitch' in (welcome or '')

    def close(self):
        try:
            self.ftp.quit()
        except (OSError, EOFError, ftplib.Error):
            try:
                self.ftp.close()
            except OSError:
                pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def check(self):
        if self.stop is not None and self.stop.is_set():
            raise Stopped()

    # ---- what is there
    def entries(self, path):
        """{name: (is_dir, size)} in path; {} if it isn't there"""
        out = {}
        if self.mlsd:
            try:
                for name, facts in self.ftp.mlsd(path, facts=['type', 'size']):
                    kind = facts.get('type', '')
                    if name in ('.', '..') or kind in ('cdir', 'pdir'):
                        continue
                    out[name] = (kind == 'dir', int(facts.get('size', 0) or 0))
                return out
            except ftplib.error_perm as e:
                if not str(e).startswith(('500', '501', '502', '504')):
                    return {}  # (550: not there)
                self.mlsd = False  # a server without MLSD: LIST
        lines = []
        try:
            self.ftp.retrlines('LIST ' + path, lines.append)
        except ftplib.error_perm:
            return {}
        for line in lines:
            parts = line.split(None, 8)
            if len(parts) < 9 or parts[8] in ('.', '..'):
                continue
            try:
                size = int(parts[4])
            except ValueError:
                size = 0
            out[parts[8]] = (line[:1] == 'd', size)
        return out

    def walk(self, path, skip=()):
        """{relative path: size} of every file below path, past the folders named in skip (at its top)"""
        files = {}
        for name, (is_dir, size) in self.entries(path).items():
            if is_dir:
                if name in skip:
                    continue
                for rel, s in self.walk(posixpath.join(path, name)).items():
                    files[name + '/' + rel] = s
            else:
                files[name] = size
        return files

    def read(self, path, limit=1 << 26):
        """a file's bytes, or None if it isn't there"""
        buf = io.BytesIO()

        def take(block):
            buf.write(block)
            if buf.tell() > limit:
                raise ValueError('too big')
        try:
            self.ftp.retrbinary('RETR ' + path, take)
        except ftplib.error_perm:
            return None
        return buf.getvalue()

    # ---- putting things there
    def make_dirs(self, path):
        cur = ''
        for part in path.strip('/').split('/'):
            cur += '/' + part
            try:
                self.ftp.mkd(cur)
            except ftplib.error_perm:
                pass  # (there already)

    def delete(self, path):
        try:
            self.ftp.delete(path)
        except ftplib.error_perm:
            pass

    def put(self, local, remote, done, total, what):
        """local's bytes into remote: written as remote.part, then put in its place, so a send cut short leaves the old file whole"""
        part = remote + '.part'
        sent = [done]

        def told(block):
            sent[0] += len(block)
            self.progress(sent[0], total, what)
            self.check()
        with open(local, 'rb') as f:
            self.ftp.storbinary('STOR ' + part, f, BLOCK, callback=told)
        self.delete(remote)
        self.ftp.rename(part, remote)

    def write(self, remote, data):
        self.ftp.storbinary('STOR ' + remote, io.BytesIO(data), BLOCK)


def local_files(folder, skip=('save',)):
    """{relative path: (size, mtime_ns, full path)} of a built game's folder, without save/ and the leftovers of a send"""
    out = {}
    for d, dirs, files in os.walk(folder):
        rel_dir = os.path.relpath(d, folder).replace(os.sep, '/')
        if rel_dir == '.':
            dirs[:] = [x for x in dirs if x not in skip]
            rel_dir = ''
        for f in files:
            if f == SENT or f.endswith('.part'):
                continue
            p = os.path.join(d, f)
            st = os.stat(p)
            out[(rel_dir + '/' if rel_dir else '') + f] = (st.st_size, st.st_mtime_ns, p)
    return out


def built_games(switch_dir):
    """the game folders of a build folder's switch/: those with their .nro and their data"""
    games = []
    if os.path.isdir(switch_dir):
        for name in sorted(os.listdir(switch_dir)):
            folder = os.path.join(switch_dir, name)
            if name != LAUNCHER and os.path.isfile(os.path.join(folder, name + '.nro')) and \
                    os.path.isfile(os.path.join(folder, 'data', 'exheader.bin')):
                games.append(name)
    return games


def game_title(folder):
    try:
        with open(os.path.join(folder, 'data', 'exefs', 'icon.bin'), 'rb') as f:
            return smdh_title(f.read()) or os.path.basename(folder)
    except OSError:
        return os.path.basename(folder)


def connect(address, progress=None, stop=None):
    """a connection to the Switch: address is the FTP server's, or a function making another kind (switch_usb.UsbSwitch) from
    progress and stop, with the same methods as Switch"""
    return address(progress, stop) if callable(address) else Switch(address, progress, stop)


def send_games(address, switch_dir, slugs=None, progress=None, stop=None, log=print):
    """switch_dir's games (all of them, or slugs) and the launcher onto the Switch, in place of what it has; returns [(slug, title,
    files sent, files kept, the Switch's refusal or None)]"""
    slugs = built_games(switch_dir) if slugs is None else slugs
    if not slugs and not os.path.isfile(os.path.join(switch_dir, LAUNCHER, LAUNCHER + '.nro')):  # (none: the launcher alone)
        return []
    plans = []
    with connect(address, progress, stop) as sw:
        log(f'connected to {sw.where}')
        folders = [(s, os.path.join(switch_dir, s), False) for s in slugs]
        if os.path.isfile(os.path.join(switch_dir, LAUNCHER, LAUNCHER + '.nro')):
            folders.append((LAUNCHER, os.path.join(switch_dir, LAUNCHER), True))
        for slug, folder, launcher in folders:
            remote = f'{ROOT}/{slug}'
            mine = local_files(folder)
            if launcher:
                mine = {(k + '.next' if sw.is_launcher else k): v for k, v in mine.items() if k == LAUNCHER + '.nro'}
            there = sw.walk(remote, skip=('save',))
            raw = sw.read(f'{remote}/{SENT}', 1 << 20) if SENT in there else None
            try:
                sent = json.loads(raw) if raw else {}
            except ValueError:
                sent = {}
            # a file is sent again unless the Switch has it at this size and it was sent from this very file (size and time)
            todo = [rel for rel, (size, mtime, _) in sorted(mine.items())
                    if there.get(rel) != size or sent.get(rel) != [size, mtime]]
            if launcher and sw.is_launcher:  # (sent already and put in place: the same as sent)
                todo = [rel for rel in todo if not (there.get(rel[:-5]) == mine[rel][0] and sent.get(rel) == [mine[rel][0], mine[rel][1]])]
            stale = [rel for rel in there if rel not in mine and rel != SENT and
                     (rel.split('/')[0] in CLEANED or rel.endswith('.part'))]
            plans.append((slug, folder, launcher, remote, mine, todo, stale))
        total = sum(sum(p[4][r][0] for r in p[5]) for p in plans)
        done, results = 0, []
        for slug, folder, launcher, remote, mine, todo, stale in plans:
            title = 'the launcher' if launcher else game_title(folder)
            log(f'{title}: {len(todo)} files to send, {len(mine) - len(todo)} already there' + (f', {len(stale)} to remove' if stale else ''))
            sent_n = 0
            try:
                sw.make_dirs(remote)
                made = {remote}
                # the .nro last: a game cut short isn't started half-sent from the menu
                for rel in sorted(todo, key=lambda r: r.endswith(('.nro', '.nro.next'))):
                    d = posixpath.dirname(f'{remote}/{rel}')
                    if d not in made:
                        sw.make_dirs(d)
                        made.add(d)
                    sw.check()
                    sw.put(mine[rel][2], f'{remote}/{rel}', done, total, f'{title}: {rel}')
                    done += mine[rel][0]
                    sent_n += 1
                    sw.progress(done, total, f'{title}: {rel}')
                for rel in stale:
                    sw.delete(f'{remote}/{rel}')
                sw.write(f'{remote}/{SENT}', json.dumps({rel: [v[0], v[1]] for rel, v in mine.items()}).encode())
                results.append((slug, title, len(todo), len(mine) - len(todo), None))
            except (ftplib.error_perm, Refused) as e:  # (the Switch refused one file: the others go on)
                log(f'{title}: {e}')
                done += sum(mine[r][0] for r in todo[sent_n:])
                results.append((slug, title, sent_n, len(mine) - len(todo), str(e)))
        sw.progress(total, total, 'done')
    return results


def fetch_logs(address, dest, progress=None, stop=None, log=print):
    """every game's log (save/<title id>/log.txt) into dest, as '<title> - log.txt', and the run before's (log.txt.prev) as
    '<title> - log (previous).txt'; returns [(title, path)]"""
    os.makedirs(dest, exist_ok=True)
    got, used = [], set()
    with connect(address, progress, stop) as sw:
        log(f'connected to {sw.where}')
        folders = [n for n, (is_dir, _) in sw.entries(ROOT).items() if is_dir and n != LAUNCHER]
        for i, slug in enumerate(sorted(folders)):
            sw.check()
            sw.progress(i, len(folders), slug)
            # the game writes it in its save folder, save/<title id>/log.txt (save/log.txt: by older builds)
            save = f'{ROOT}/{slug}/save'
            places = [f'{save}/{n}/log.txt' for n, (is_dir, _) in sorted(sw.entries(save).items()) if is_dir] + [f'{save}/log.txt']
            found = next(((p, d) for p, d in ((p, sw.read(p)) for p in places) if d is not None), None)
            if found is None:
                continue
            where, data = found
            icon = sw.read(f'{ROOT}/{slug}/data/exefs/icon.bin', 1 << 16)
            title = (smdh_title(icon) if icon else '') or slug
            name = file_name(title) or slug
            if name.lower() in used:
                name = f'{name} ({slug})'
            used.add(name.lower())
            path = os.path.join(dest, f'{name} - log.txt')
            with open(path, 'wb') as f:
                f.write(data)
            got.append((title, path))
            log(f'{title}: {len(data)} bytes')
            # the run before (a start that went wrong is often followed by another before its log is fetched)
            prev = sw.read(where + '.prev')
            if prev is not None:
                with open(os.path.join(dest, f'{name} - log (previous).txt'), 'wb') as f:
                    f.write(prev)
        sw.progress(len(folders), len(folders), 'done')
    return got


def describe_error(e):
    """what went wrong, for the window"""
    if isinstance(e, Stopped):
        return 'Stopped.'
    if isinstance(e, ValueError):
        return f'The address isn\'t right: use {e}.' if 'address' in str(e) else str(e)
    if isinstance(e, (socket.timeout, TimeoutError)):
        return ('The Switch stopped answering. Is the Retro Launcher still open, with "FTP" and its address at the bottom (not asleep, '
                'on the same Wi-Fi as this PC)? Sending again goes on from where it stopped.')
    if isinstance(e, ConnectionRefusedError):
        return 'The Switch refused the connection: its FTP server isn\'t running, or listens on another port (ftpd shows it on screen).'
    if isinstance(e, ftplib.error_perm) and str(e).startswith('530'):
        return 'The Switch\'s FTP server wants a user name and password: give the address as user:password@192.168.1.20:5000.'
    if isinstance(e, (OSError, EOFError, ftplib.Error)):
        return f'The connection to the Switch failed: {e}'
    return str(e)


if __name__ == '__main__':  # python switch_ftp.py send|logs <address> <folder>
    import sys
    if len(sys.argv) != 4 or sys.argv[1] not in ('send', 'logs'):
        sys.exit(__doc__)
    if sys.argv[1] == 'send':
        for slug, title, sent, kept, error in send_games(sys.argv[2], os.path.join(sys.argv[3], 'switch')):
            print(f'{title}: {sent} sent, {kept} already there' + (f'; refused: {error}' if error else ''))
    else:
        for title, path in fetch_logs(sys.argv[2], sys.argv[3]):
            print(f'{title}: {path}')
