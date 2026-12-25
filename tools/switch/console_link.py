"""The console's SD card, reached four ways with the same calls: the card itself in this PC (a drive or folder), USB (the Retro Switch
launcher open on the console, a cable to the PC: MTP, core/switch_usb.py), FTP (the launcher's, ftpd, or the Homebrew Menu's own), or
Toronja Transfer (TCP 28302: the Toronja Transfer app on the console, or a game built here with
"transfer = 1" in switch.txt; port/switch/transfer_switch.cpp has the protocol). The fastest is the card in the PC, then Toronja
Transfer (one TCP stream, CRC-checked), then FTP.

    link = open_link('I:')                     a card or a folder laid out as one
    link = open_link('usb://')                 the launcher, over a USB cable (Windows: no driver, the system's MTP)
    link = open_link('ftp://192.168.1.20:5000')
    link = open_link('ttx://192.168.1.20')
    link.put(local_file, '/retro-switch/cache/x/shaders.bin', progress)   link.get(remote, local_file)   link.exists(remote)
    link.copy_tree(local_folder, '/')         every file under a folder, to the same places on the card
Paths on the card start with '/' (its root)."""
import ftplib
import os
import shutil
import socket
import struct
import zlib

TTX_PORT = 28302


class CardLink:
    """the card in this PC, or any folder laid out as one"""

    def __init__(self, root):
        self.root = os.path.abspath(root + os.sep if len(root) == 2 and root[1] == ':' else root)
        self.name = self.root

    def _p(self, remote):
        return os.path.join(self.root, remote.lstrip('/').replace('/', os.sep))

    def exists(self, remote):
        return os.path.exists(self._p(remote))

    def free(self):
        """the card's free bytes"""
        return shutil.disk_usage(self.root).free

    def listdir(self, remote):
        """{name: size, None for a folder} in a folder of the card ({} if it isn't there)"""
        d = self._p(remote)
        if not os.path.isdir(d):
            return {}
        out = {}
        for e in os.scandir(d):
            out[e.name] = None if e.is_dir() else e.stat().st_size
        return out

    def put(self, local, remote, progress=None):
        dst = self._p(remote)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        tmp = dst + '.part'
        size, done = os.path.getsize(local), 0
        with open(local, 'rb') as i, open(tmp, 'wb') as o:
            while True:
                b = i.read(4 << 20)
                if not b:
                    break
                o.write(b)
                done += len(b)
                if progress:
                    progress(done, size)
        os.replace(tmp, dst)  # (a card pulled out halfway keeps the file it had)

    def get(self, remote, local):
        shutil.copy2(self._p(remote), local)

    def rmtree(self, remote):
        """a folder of the card and all it holds gone (nothing if it isn't there)"""
        p = self._p(remote)
        if os.path.isdir(p):
            shutil.rmtree(p)
        elif os.path.exists(p):
            os.remove(p)

    def close(self):
        pass


class FtpLink:
    def __init__(self, host):
        h, _, port = host.partition(':')
        self.ftp = ftplib.FTP()
        self.ftp.connect(h, int(port or 5000), timeout=30)
        self.ftp.login()
        self.name = f'ftp://{host}'

    def exists(self, remote):
        d, n = os.path.split(remote)
        try:
            return n in [os.path.basename(x) for x in self.ftp.nlst(d or '/')]
        except ftplib.all_errors:
            return False

    def _mkdirs(self, d):
        path = ''
        for part in [p for p in d.split('/') if p]:
            path += '/' + part
            try:
                self.ftp.mkd(path)
            except ftplib.all_errors:
                pass

    def put(self, local, remote, progress=None):
        self._mkdirs(os.path.dirname(remote))
        size, done = os.path.getsize(local), [0]

        def cb(b):
            done[0] += len(b)
            if progress:
                progress(done[0], size)
        with open(local, 'rb') as f:
            self.ftp.storbinary('STOR ' + remote, f, 1 << 16, cb)

    def listdir(self, remote):
        """{name: size, None for a folder} in a folder of the card ({} if it isn't there): MLSD, else NLST and SIZE"""
        out = {}
        try:
            for name, facts in self.ftp.mlsd(remote):
                if name in ('.', '..'):
                    continue
                out[name] = None if facts.get('type') == 'dir' else int(facts.get('size', 0))
            return out
        except ftplib.all_errors:
            pass
        try:
            names = [os.path.basename(x) for x in self.ftp.nlst(remote)]
        except ftplib.all_errors:
            return {}
        for n in names:
            if n not in ('.', '..'):
                out[n] = self.size_of(remote.rstrip('/') + '/' + n)
        return out

    def size_of(self, remote):
        """a file's size on the card (FTP's SIZE), None if it isn't there"""
        try:
            self.ftp.voidcmd('TYPE I')
            return self.ftp.size(remote)
        except ftplib.all_errors:
            return None

    def get(self, remote, local):
        with open(local, 'wb') as f:
            self.ftp.retrbinary('RETR ' + remote, f.write)

    def rmtree(self, remote):
        """a folder of the card and all it holds gone (nothing if it isn't there)"""
        try:
            self.ftp.delete(remote)  # (a file)
            return
        except ftplib.all_errors:
            pass
        try:
            names = [n for n in self.ftp.nlst(remote) if os.path.basename(n) not in ('.', '..')]
        except ftplib.all_errors:
            return
        for n in names:
            self.rmtree(n if n.startswith('/') else remote.rstrip('/') + '/' + os.path.basename(n))
        try:
            self.ftp.rmd(remote)
        except ftplib.all_errors:
            pass

    def close(self):
        try:
            self.ftp.quit()
        except ftplib.all_errors:
            pass


class TtxLink:
    """Toronja Transfer: "TTX1", u8 op, u16 path length, path; a reply's first byte 0 for success (else u16 length and a message)"""

    def __init__(self, host):
        h, _, port = host.partition(':')
        self.addr = (h, int(port or TTX_PORT))
        self.s = socket.create_connection(self.addr, timeout=30)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.name = f'ttx://{host}'

    def _take(self, n):
        b = bytearray()
        while len(b) < n:
            c = self.s.recv(min(n - len(b), 1 << 20))
            if not c:
                raise ConnectionError('Toronja Transfer: the console closed the connection')
            b += c
        return bytes(b)

    def _status(self):
        if self._take(1)[0]:
            n = struct.unpack('<H', self._take(2))[0]
            raise OSError('Toronja Transfer: ' + self._take(n).decode(errors='replace'))

    def _ask(self, op, path, extra=b''):
        p = path.encode()
        self.s.sendall(b'TTX1' + struct.pack('<BH', op, len(p)) + p + extra)

    def exists(self, remote):
        try:
            self._ask(5, remote)  # HASH: an error when there's no such file
            self._status()
            self._take(12)
            return True
        except OSError:
            return False

    def put(self, local, remote, progress=None):
        d = os.path.dirname(remote)
        if d and d != '/':
            self._ask(6, d)
            try:
                self._status()
            except OSError:
                pass
        size, crc, done = os.path.getsize(local), 0, 0
        self._ask(2, remote, struct.pack('<Q', size))
        self._status()
        with open(local, 'rb') as f:
            while True:
                b = f.read(1 << 20)
                if not b:
                    break
                self.s.sendall(b)
                crc = zlib.crc32(b, crc)
                done += len(b)
                if progress:
                    progress(done, size)
        self._status()
        if struct.unpack('<I', self._take(4))[0] != crc:
            raise OSError(f'Toronja Transfer: {remote} arrived damaged (CRC differs)')

    def get(self, remote, local):
        self._ask(3, remote)
        self._status()
        size = struct.unpack('<Q', self._take(8))[0]
        crc = 0
        with open(local, 'wb') as f:
            left = size
            while left:
                b = self._take(min(left, 1 << 20))
                f.write(b)
                crc = zlib.crc32(b, crc)
                left -= len(b)
        if struct.unpack('<I', self._take(4))[0] != crc:
            raise OSError(f'Toronja Transfer: {remote} came back damaged (CRC differs)')

    def version(self):
        """the app's version from PING, as a tuple ((1, 2, 0)); (0,) if it doesn't say"""
        if not hasattr(self, '_version'):
            self._ask(0, '')
            self._status()
            self._take(16)
            n = struct.unpack('<H', self._take(2))[0]
            words = self._take(n).decode(errors='replace').split()
            nums = next((w for w in words if w[:1].isdigit()), '0')
            self._version = tuple(int(x) for x in nums.split('.') if x.isdigit()) or (0,)
        return self._version

    def has_ops(self):
        """RENAME, RMTREE, STAT, COPY, GETAT: Toronja Transfer 1.2.0 and later (an older one hangs up on them)"""
        return self.version() >= (1, 2)

    def _with_path(self, op, path, other):
        o = other.encode()
        self._ask(op, path, struct.pack('<H', len(o)) + o)
        self._status()

    def rename(self, src, dst):
        self._with_path(7, src, dst)

    def rmtree(self, path):
        self._ask(8, path)
        self._status()
        return struct.unpack('<I', self._take(4))[0]

    def stat(self, path):
        """(kind: 0 none, 1 file, 2 folder; size; mtime)"""
        self._ask(9, path)
        self._status()
        return struct.unpack('<BQQ', self._take(17))

    def copy(self, src, dst):
        self._with_path(10, src, dst)
        return struct.unpack('<Q', self._take(8))[0]

    def close(self):
        try:
            self.s.close()
        except OSError:
            pass


class UsbLink:
    """the Retro Switch launcher's card over USB (MTP): core/switch_usb.py's UsbSwitch, by paths"""

    def __init__(self, backend=None):
        import sys
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))), 'core'))
        import switch_usb
        self.sw = switch_usb.UsbSwitch(backend=backend)
        self.name = self.sw.where

    def free(self):
        """the card's free bytes, when Windows' portable devices tell it (None otherwise)"""
        return self.sw.free()

    def exists(self, remote):
        d, n = os.path.split(remote.rstrip('/'))
        return n in self.sw.entries(d or '/')

    def listdir(self, remote):
        """{name: size, None for a folder} in a folder of the card ({} if it isn't there)"""
        try:
            return {n: (None if is_dir else size) for n, (is_dir, size) in self.sw.entries(remote.rstrip('/') or '/').items()}
        except (OSError, KeyError):
            return {}

    def size_of(self, remote):
        """a file's size on the card, None if it isn't there"""
        d, n = os.path.split(remote.rstrip('/'))
        try:
            e = self.sw.entries(d or '/').get(n)
        except (OSError, KeyError):
            return None
        return e[1] if e and not e[0] else None

    def put(self, local, remote, progress=None):
        size = os.path.getsize(local)
        self.sw.progress = (lambda done, total, what: progress(done, size)) if progress else (lambda *a: None)
        self.sw.put(local, remote, 0, size, os.path.basename(local))

    def rmtree(self, remote):
        """a folder of the card and all it holds gone (MTP deletes a folder with what it holds; a console that won't: file by file,
        then the folders from the deepest)"""
        try:
            self.sw.delete(remote)
            return
        except Exception:
            pass
        root = remote.rstrip('/')
        files = self.sw.walk(root)
        for rel in files:
            self.sw.delete(root + '/' + rel)
        dirs = {root + '/' + rel.rsplit('/', 1)[0] for rel in files if '/' in rel}
        dirs |= {d.rsplit('/', i)[0] for d in list(dirs) for i in range(1, d[len(root):].count('/'))}
        for d in sorted(dirs, key=lambda d: -d.count('/')) + [root]:
            self.sw.delete(d)

    def get(self, remote, local):
        data = self.sw.read(remote, 1 << 31)
        if data is None:
            raise FileNotFoundError(remote)
        with open(local, 'wb') as f:
            f.write(data)

    def close(self):
        self.sw.close()


def open_link(where):
    """'usb://', 'ftp://host[:port]', 'ttx://host[:port]', or a drive/folder"""
    if where.startswith('usb://'):
        return UsbLink()
    if where.startswith('ftp://'):
        return FtpLink(where[6:].rstrip('/'))
    if where.startswith('ttx://'):
        return TtxLink(where[6:].rstrip('/'))
    return CardLink(where)


def copy_tree(link, folder, remote_root='/', progress=None, skip_same=True, sent=None, skip=None):
    """every file under `folder` to the same place under remote_root. skip_same: on a card, a file of the same size and no older
    stays (the game's romfs is gigabytes). sent: {file: [size, mtime]} of what was sent before through a link that can't give a file's
    date (USB): a file unchanged since, of the same size on the card, stays too (a send cut short goes on where it stopped); it's
    updated as files go. progress(file, done, size)"""
    # (the folders named assets last: RetroArch's thousands of menu icons, its cores and frontend before them, so a send cut short among
    # the icons leaves the emulators there)
    every = [os.path.join(base, f) for base, _dirs, files in os.walk(folder) for f in sorted(files)]
    every.sort(key=lambda p: '/assets/' in '/' + os.path.relpath(p, folder).replace(os.sep, '/'))
    if skip:  # (skip(rel): a file left out, another console's NRO)
        every = [p for p in every if not skip(os.path.relpath(p, folder).replace(os.sep, '/'))]
    for local in every:
        if True:
            rel = os.path.relpath(local, folder).replace(os.sep, '/')
            remote = remote_root.rstrip('/') + '/' + rel
            st = os.stat(local)
            mark = [st.st_size, int(st.st_mtime)]
            if skip_same and isinstance(link, CardLink):
                dst = link._p(remote)
                if os.path.exists(dst) and os.path.getsize(dst) == os.path.getsize(local) and os.path.getmtime(dst) >= os.path.getmtime(local):
                    continue
            elif skip_same and sent is not None and hasattr(link, 'size_of') and sent.get(rel) == mark:
                if link.size_of(remote) == st.st_size:
                    continue
            if sent is not None:
                sent.pop(rel, None)
            try:
                link.put(local, remote, (lambda d, s, rel=rel: progress(rel, d, s)) if progress else None)
            except Exception as e:
                # (the console refused this one file, its name or its writing, the link still there: the others go on, and the file is
                # told at the end; a link that went raises on the next file)
                if type(e).__name__ != 'Refused' or 'cut short' in str(e):
                    raise
                if not hasattr(link, 'refused'):
                    link.refused = []
                link.refused.append((rel, str(e)))
                continue
            if sent is not None:
                sent[rel] = mark
