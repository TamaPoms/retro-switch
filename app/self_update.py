"""Retro Switch's own updates on the PC: the newest version of the app (the repository's main branch on GitHub) asked for at start,
a window that offers it, and, said yes to, the new files put in place of the old ones with the app closed, then the app opened again.

The version this copy is: app/data/version.txt, "<commit> <date>" (written by git archive and by GitHub's zip downloads, through
.gitattributes' export-subst; a clone's own commit when it's a clone). A clone is never written over: git pull is its update.
The new version is fetched as GitHub's zip of that commit into ~/.retro-switch/update/, checked (one folder, the app's own files in
it), unpacked there; then updater.py (written there, so the copy doesn't write over what runs it) waits for the app's process to end,
copies the new files over the old ones (the player's files beside them are left: they aren't in the zip), and opens the app again with
the same Python. What it did is in ~/.retro-switch/update/update.log."""
import json
import os
import re
import shutil
import subprocess
import sys
import urllib.request
import zipfile

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
REPO = 'TamaPoms/retro-switch'
BRANCH = 'main'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAMP = os.path.join(ROOT, 'app', 'data', 'version.txt')
SHA = re.compile(r'^[0-9a-f]{40}$')
NEEDED = ('app/retro_switch.py', 'app/backend.py', 'app/ui/Main.qml', 'retro-switch.bat')


def work_dir():
    return os.path.join(core.HOME, 'update')


def _head():
    return {'User-Agent': f'retro-switch/{be.VERSION}', 'Accept': 'application/vnd.github+json'}


def is_clone(root=ROOT):
    return os.path.exists(os.path.join(root, '.git'))


def local(root=ROOT):
    """(commit, date) of this copy, or (None, None) when it doesn't say (a copy made before version.txt)"""
    if is_clone(root):
        try:
            out = subprocess.run(['git', '-C', root, 'log', '-1', '--format=%H %cI'], capture_output=True, text=True, timeout=10).stdout.split()
            if len(out) == 2 and SHA.match(out[0]):
                return out[0], out[1]
        except Exception:
            pass
        return None, None
    try:
        words = open(os.path.join(root, 'app', 'data', 'version.txt'), encoding='utf-8').read().split()
    except OSError:
        return None, None
    return (words[0], words[1]) if len(words) >= 2 and SHA.match(words[0]) else (None, None)


def latest(fetch=None):
    """the main branch's newest commit on GitHub: {sha, date, message}"""
    url = f'https://api.github.com/repos/{REPO}/commits/{BRANCH}'
    if fetch:
        c = fetch(url)
    else:
        with urllib.request.urlopen(urllib.request.Request(url, headers=_head()), timeout=20) as r:
            c = json.load(r)
    return {'sha': c['sha'], 'date': c['commit']['committer']['date'],
            'message': (c['commit']['message'] or '').strip().split('\n')[0][:200]}


def _when(iso):
    """an ISO date (GitHub's in UTC, Z; git's with its offset) as seconds"""
    from datetime import datetime
    try:
        return datetime.fromisoformat(iso.replace('Z', '+00:00')).timestamp()
    except (ValueError, AttributeError):
        return 0


def check(s, fetch=None, root=ROOT):
    """what the window says: {available, sha, date, message, current, clone}; available False when this copy is the newest, a clone,
    or the player said « Plus tard » to this very version"""
    sha, date = local(root)
    new = latest(fetch)
    clone = is_clone(root)
    newer = new['sha'] != sha and (not date or _when(new['date']) > _when(date))
    available = newer and not clone and s.get('a_update_skip') != new['sha']
    return dict(new, available=available, newer=newer, current=sha or '', current_date=date or '', clone=clone)


def fetch_version(sha, log=lambda m: None, download=None):
    """the version's files unpacked in ~/.retro-switch/update/<sha>/: returns the folder its files are in"""
    if not SHA.match(sha):
        raise RuntimeError(_L("« {0} » n'est pas une version", sha))
    d = work_dir()
    os.makedirs(d, exist_ok=True)
    for n in os.listdir(d):  # (an older try's)
        if n != 'update.log':
            p = os.path.join(d, n)
            shutil.rmtree(p, ignore_errors=True) if os.path.isdir(p) else os.remove(p)
    z = os.path.join(d, sha + '.zip')
    log(_L('Téléchargement de Retro Switch ({0})…\n', sha[:7]))
    if download:
        download(sha, z)
    else:
        be.fetch(f'https://codeload.github.com/{REPO}/zip/{sha}', z, timeout=120)
    out = os.path.join(d, sha)
    with zipfile.ZipFile(z) as zf:
        names = zf.namelist()
        tops = {n.split('/', 1)[0] for n in names if n}
        if len(tops) != 1:
            raise RuntimeError(_L("le zip de cette version n'est pas celui de Retro Switch"))
        top = tops.pop()
        for n in names:  # (nothing that would land outside the folder)
            if n.startswith('/') or '..' in n.replace('\\', '/').split('/'):
                raise RuntimeError(_L("le zip de cette version n'est pas celui de Retro Switch"))
        if any(f'{top}/{need}' not in names for need in NEEDED):
            raise RuntimeError(_L("le zip de cette version n'est pas celui de Retro Switch"))
        zf.extractall(out)
    os.remove(z)
    return os.path.join(out, top)


UPDATER = r'''"""Retro Switch's updater (self_update.py wrote it here): the app's process ended, the new files over the old, the app again."""
import os, shutil, subprocess, sys, time

pid, src, dst, log_path = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
again = sys.argv[5:]


def say(m):
    with open(log_path, 'a', encoding='utf-8') as f:
        f.write(time.strftime('%Y-%m-%d %H:%M:%S ') + m + '\n')


def alive(p):
    if os.name == 'nt':
        import ctypes
        h = ctypes.windll.kernel32.OpenProcess(0x00100000, False, p)  # (SYNCHRONIZE)
        if not h:
            return False
        try:
            return ctypes.windll.kernel32.WaitForSingleObject(h, 0) == 0x102  # (WAIT_TIMEOUT: still running)
        finally:
            ctypes.windll.kernel32.CloseHandle(h)
    try:
        os.kill(p, 0)
        return True
    except OSError:
        return False


for _ in range(600):  # (the app closing: a minute at most)
    if not alive(pid):
        break
    time.sleep(0.1)
time.sleep(0.5)
copied = 0
try:
    for here, dirs, files in os.walk(src):
        rel = os.path.relpath(here, src)
        target = dst if rel == '.' else os.path.join(dst, rel)
        os.makedirs(target, exist_ok=True)
        for n in files:
            for attempt in range(20):  # (a file Windows still holds a moment)
                try:
                    shutil.copy2(os.path.join(here, n), os.path.join(target, n))
                    break
                except PermissionError:
                    time.sleep(0.25)
            else:
                raise PermissionError(os.path.join(target, n))
            copied += 1
    say(f'{copied} files put in {dst}')
except Exception as e:
    say(f'the update stopped after {copied} files: {e!r}')
kw = {'cwd': dst, 'close_fds': True}
if os.name == 'nt':
    kw['creationflags'] = 0x00000008 | 0x00000200  # (DETACHED_PROCESS, CREATE_NEW_PROCESS_GROUP)
else:
    kw['start_new_session'] = True
if again:
    subprocess.Popen(again, **kw)
    say('the app opened again: ' + ' '.join(again))
'''


def start_updater(src, again=None, root=ROOT, pid=None, run=subprocess.Popen):
    """updater.py started on its own, to put src's files in root once this process has ended and open the app again"""
    d = work_dir()
    os.makedirs(d, exist_ok=True)
    script = os.path.join(d, 'updater.py')
    with open(script, 'w', encoding='utf-8') as f:
        f.write(UPDATER)
    if again is None:
        again = [sys.executable, os.path.join(root, 'app', 'retro_switch.py')]
    kw = {'cwd': d, 'close_fds': True}
    if os.name == 'nt':
        kw['creationflags'] = 0x00000008 | 0x00000200
    else:
        kw['start_new_session'] = True
    return run([sys.executable, script, str(pid or os.getpid()), src, root, os.path.join(d, 'update.log')] + list(again), **kw)
