#!/usr/bin/env python3
"""The launcher's MTP server (port/launcher/mtp_server.cpp) on a PC: built with tools/launcher/mtp_usb_pc.cpp (a socket in place of USB),
it serves a temporary folder; this plays the PC, as Windows' MTP driver does it: the device's info, a session, the storage, folders made,
files sent (SendObjectInfo and Windows' SendObjectPropList, small, of a whole number of packets, of several blocks), listed, read back
whole and in part, renamed, moved and deleted. Every step is checked against the folder.

    python3 tools/switch/test_mtp.py
"""
import os
import socket
import struct
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SRC = [os.path.join(ROOT, 'port/launcher/mtp_server.cpp'), os.path.join(ROOT, 'tools/launcher/mtp_usb_pc.cpp')]
STORAGE = 0x00010001
fails = []


def check(what, ok):
    print(('ok  : ' if ok else 'FAIL: ') + what)
    if not ok:
        fails.append(what)


def mtp_str(s):
    if not s:
        return b'\0'
    w = s.encode('utf-16-le') + b'\0\0'
    return bytes([len(w) // 2]) + w


def read_str(b, at):
    n = b[at]
    at += 1
    s = b[at:at + n * 2].decode('utf-16-le').rstrip('\0')
    return s, at + n * 2


class PC:
    def __init__(self, path):
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        for _ in range(100):
            try:
                self.s.connect(path)
                break
            except OSError:
                time.sleep(0.05)
        self.tid = 0

    def send_transfer(self, data):
        self.s.sendall(struct.pack('<I', len(data)) + data)

    def recv_n(self, n):
        out = b''
        while len(out) < n:
            k = self.s.recv(n - len(out))
            if not k:
                raise EOFError
            out += k
        return out

    def recv_transfer(self):
        out = b''
        while True:
            h, = struct.unpack('<I', self.recv_n(4))
            out += self.recv_n(h & 0x7fffffff)
            if h & 0x80000000:
                return out

    def command(self, op, *params, data=None, data_len=None, chunks=None, split=False):
        """an operation: its data sent if any (data_len: the header's length, chunks: the transfer cut so); returns
        (response code, response params, data received or None)"""
        self.tid += 1
        self.send_transfer(struct.pack('<IHHI', 12 + 4 * len(params), 1, op, self.tid) + b''.join(struct.pack('<I', p) for p in params))
        if data is not None:
            n = (12 + len(data)) if data_len is None else data_len
            head = struct.pack('<IHHI', n, 2, op, self.tid)
            if split:  # as Windows does it: the header alone, then the bytes
                self.send_transfer(head)
                if data:
                    self.send_transfer(data)
            else:
                self.send_transfer(head + data)
        got = None
        while True:
            c = self.recv_transfer()
            length, kind, code, tid = struct.unpack('<IHHI', c[:12])
            if kind == 2:
                got = c[12:]
                if length != 0xffffffff:
                    assert length == len(c), (length, len(c))
                continue
            assert kind == 3 and tid == self.tid, (kind, tid, self.tid)
            return code, [struct.unpack('<I', c[i:i + 4])[0] for i in range(12, len(c), 4)], got


def object_info(name, size, folder=False):
    return (struct.pack('<IHHI', STORAGE, 0x3001 if folder else 0x3000, 0, min(size, 0xffffffff)) +
            struct.pack('<HIIIIII', 0, 0, 0, 0, 0, 0, 0) + struct.pack('<IHII', 0, 1 if folder else 0, 0, 0) +
            mtp_str(name) + mtp_str('20261209T120000') + mtp_str('20261209T120000') + mtp_str(''))


def prop_list_name(name):
    return struct.pack('<I', 1) + struct.pack('<IHH', 0, 0xDC07, 0xFFFF) + mtp_str(name)


def u32s(b):
    n, = struct.unpack('<I', b[:4])
    return list(struct.unpack(f'<{n}I', b[4:4 + 4 * n]))


def main():
    tmp = tempfile.mkdtemp(prefix='mtp_test_')
    exe = os.path.join(tmp, 'mtp_test')
    cxx = os.environ.get('CXX', 'g++')
    r = subprocess.run([cxx, '-std=gnu++20', '-O1', '-g', '-DMTP_TEST_MAIN', '-I' + os.path.join(ROOT, 'port/launcher')] + SRC +
                       ['-lpthread', '-o', exe], capture_output=True, text=True)
    if r.returncode:
        print(r.stderr[-4000:])
        sys.exit('the test server did not build')
    card = os.path.join(tmp, 'sd')
    os.makedirs(card)
    open(os.path.join(card, 'old.txt'), 'wb').write(b'already there')
    sock = os.path.join(tmp, 'mtp.sock')
    srv = subprocess.Popen([exe, card], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ, MTP_SOCKET=sock))
    try:
        pc = PC(sock)
        code, _, d = pc.command(0x1001)
        _, _, _, _ = struct.unpack('<HIH', d[:8]) + (0,)
        ext, at = read_str(d, 8)
        check('GetDeviceInfo without a session, with Microsoft\'s extensions', code == 0x2001 and ext.startswith('microsoft.com'))
        code, _, _ = pc.command(0x1007, 0xffffffff, 0, 0xffffffff)
        check('nothing else before a session', code == 0x2003)
        check('OpenSession', pc.command(0x1002, 1)[0] == 0x2001)
        code, _, d = pc.command(0x1004)
        check('GetStorageIDs: the card', code == 0x2001 and u32s(d) == [STORAGE])
        code, _, d = pc.command(0x1005, STORAGE)
        desc, _ = read_str(d, 2 + 2 + 2 + 8 + 8 + 4)
        check('GetStorageInfo: "Carte SD" and its size', code == 0x2001 and desc == 'Carte SD' and struct.unpack('<Q', d[6:14])[0] > 0)
        code, _, d = pc.command(0x1015, 0xD402)
        check('the device\'s name', code == 0x2001 and read_str(d, 0)[0] == 'Retro Launcher')

        # a folder by SendObjectInfo, another inside by SendObjectPropList (Windows' way)
        code, p, _ = pc.command(0x100C, STORAGE, 0xffffffff, data=object_info('switch', 0, True))
        sw = p[2] if len(p) > 2 else 0
        check('SendObjectInfo of a folder makes it', code == 0x2001 and os.path.isdir(os.path.join(card, 'switch')))
        code, p, _ = pc.command(0x9808, STORAGE, sw, 0x3001, 0, 0, data=prop_list_name('nsmb2'))
        game = p[2] if len(p) > 2 else 0
        check('SendObjectPropList of a folder makes it', code == 0x2001 and os.path.isdir(os.path.join(card, 'switch', 'nsmb2')))

        def send(parent, name, blob, props=False, split=False):
            if props:
                code, p, _ = pc.command(0x9808, STORAGE, parent, 0x3000, len(blob) >> 32, len(blob) & 0xffffffff, data=prop_list_name(name))
            else:
                code, p, _ = pc.command(0x100C, STORAGE, parent, data=object_info(name, len(blob)))
            if code != 0x2001:
                return code, 0
            code, _, _ = pc.command(0x100D, data=blob, split=split)
            return code, p[2]

        files = {}
        for name, size, props in (('small.bin', 100, False), ('packets.bin', 512 - 12, False), ('block.bin', (1 << 20) - 12, True),
                                  ('nsmb2.nro', 3 * (1 << 20) + 12345, True), ('empty.txt', 0, False)):
            blob = os.urandom(size)
            code, h = send(game, name, blob, props)
            # the same again, the header sent alone first (Windows' way), several times over: the session stays in step
            for i in range(3):
                c2, h2 = send(game, f'split{i}_{name}', blob, props, split=True)
                ok_split = c2 == 0x2001 and open(os.path.join(card, 'switch', 'nsmb2', f'split{i}_{name}'), 'rb').read() == blob
                check(f'{name} sent with its header alone first (time {i + 1})', ok_split)
                if c2 == 0x2001:
                    pc.command(0x100B, h2, 0)
            on_disk = open(os.path.join(card, 'switch', 'nsmb2', name), 'rb').read() if code == 0x2001 else None
            check(f'{name} ({size} bytes, {"SendObjectPropList" if props else "SendObjectInfo"}) written as sent', on_disk == blob)
            files[name] = (h, blob)
        # 4 GB and more: the header's length 0xffffffff, the size the SendObjectPropList gave
        big = os.urandom(2 * (1 << 20) + 777)
        code, p, _ = pc.command(0x9808, STORAGE, sw, 0x3000, 0, len(big), data=prop_list_name('big.romfs'))
        code2, _, _ = pc.command(0x100D, data=big, data_len=0xffffffff, split=True) if code == 0x2001 else (code, 0, 0)
        check('a file whose length the header does not give', code2 == 0x2001 and
              open(os.path.join(card, 'switch', 'big.romfs'), 'rb').read() == big)
        code, _, d = pc.command(0x1007, STORAGE, 0, game)
        check('GetObjectHandles of the folder: the five files', code == 0x2001 and sorted(u32s(d)) == sorted(h for h, _ in files.values()))
        code, _, d = pc.command(0x1007, STORAGE, 0, 0xffffffff)
        root = u32s(d)
        check('GetObjectHandles of the card: the folder and old.txt', code == 0x2001 and len(root) == 2 and sw in root)
        old = [h for h in root if h != sw][0]
        code, _, d = pc.command(0x1008, old)
        name, _ = read_str(d, 52)
        check('GetObjectInfo: name, size, parent', code == 0x2001 and name == 'old.txt' and struct.unpack('<I', d[8:12])[0] == 13 and
              struct.unpack('<I', d[40:44])[0] == 0)
        code, _, d = pc.command(0x1009, files['nsmb2.nro'][0])
        check('GetObject of several blocks', code == 0x2001 and d == files['nsmb2.nro'][1])
        code, _, d = pc.command(0x1009, files['block.bin'][0])
        check('GetObject of exactly a block', code == 0x2001 and d == files['block.bin'][1])
        code, p, d = pc.command(0x101B, files['nsmb2.nro'][0], 1000, 5000)
        check('GetPartialObject', code == 0x2001 and d == files['nsmb2.nro'][1][1000:6000] and p == [5000])
        # Windows' listing: all the properties of a folder's objects at once
        code, _, d = pc.command(0x9805, game, 0, 0xffffffff, 0, 1)
        n, = struct.unpack('<I', d[:4])
        at, names, sizes = 4, set(), {}
        for _ in range(n):
            h, prop, typ = struct.unpack('<IHH', d[at:at + 8])
            at += 8
            if typ == 0xffff:
                v, at = read_str(d, at)
                if prop == 0xDC07:
                    names.add(v)
            else:
                k = {4: 2, 6: 4, 8: 8, 10: 16}[typ]
                if prop == 0xDC04:
                    sizes[h] = struct.unpack('<Q', d[at:at + 8])[0]
                at += k
        check('GetObjectPropList, depth 1: every name and size', code == 0x2001 and names == set(files) and at == len(d) and
              all(sizes[h] == len(b) for h, b in files.values()))
        code, _, d = pc.command(0x9803, files['small.bin'][0], 0xDC0B)
        check('GetObjectPropValue: the parent', code == 0x2001 and struct.unpack('<I', d)[0] == game)
        code, _, d = pc.command(0x9802, 0xDC07, 0x3000)
        check('GetObjectPropDesc: the name, which can be changed', code == 0x2001 and d[4] == 1)

        # renamed, moved, deleted
        code, _, _ = pc.command(0x9804, files['small.bin'][0], 0xDC07, data=mtp_str('renamed.bin'))
        check('SetObjectPropValue renames', code == 0x2001 and os.path.isfile(os.path.join(card, 'switch', 'nsmb2', 'renamed.bin')))
        code, _, _ = pc.command(0x1019, files['empty.txt'][0], STORAGE, sw)
        check('MoveObject', code == 0x2001 and os.path.isfile(os.path.join(card, 'switch', 'empty.txt')))
        code, _, d = pc.command(0x1009, files['small.bin'][0])
        check('a renamed file keeps its handle', code == 0x2001 and d == files['small.bin'][1])
        code, _, _ = pc.command(0x100B, game)
        check('DeleteObject of a folder and what is in it', code == 0x2001 and not os.path.exists(os.path.join(card, 'switch', 'nsmb2')))
        code, _, _ = pc.command(0x1008, files['nsmb2.nro'][0])
        check('what was in it is gone', code == 0x2009)
        # a big folder (a randomizer's mod): answered at once, through the card's bin, which empties behind and isn't shown
        big = os.path.join(card, 'switch', 'mod', 'romfs')
        for i in range(400):
            os.makedirs(os.path.join(big, f'd{i % 20}'), exist_ok=True)
            open(os.path.join(big, f'd{i % 20}', f'f{i}.bin'), 'wb').write(b'x' * 100)
        code, _, d = pc.command(0x1007, STORAGE, 0, sw)
        mod = next(h for h in struct.unpack(f'<{len(d) // 4 - 1}I', d[4:]) if pc.command(0x9803, h, 0xDC07)[2] == mtp_str('mod'))
        t0 = time.time()
        code, _, _ = pc.command(0x100B, mod)
        check('DeleteObject of a big folder: answered, the folder gone', code == 0x2001 and not os.path.exists(os.path.join(card, 'switch', 'mod')))
        bin_ = os.path.join(card, 'retro-switch', '.usb-bin')
        for _ in range(100):
            if not os.path.isdir(bin_) or not os.listdir(bin_):
                break
            time.sleep(0.05)
        check('the bin empties behind', os.path.isdir(bin_) and not os.listdir(bin_))
        code, _, d = pc.command(0x1007, STORAGE, 0, 0xffffffff)
        rs = next(h for h in struct.unpack(f'<{len(d) // 4 - 1}I', d[4:]) if pc.command(0x9803, h, 0xDC07)[2] == mtp_str('retro-switch'))
        code, _, d = pc.command(0x1007, STORAGE, 0, rs)
        check('the bin is not shown', code == 0x2001 and d[:4] == b'\0\0\0\0')
        check('an unknown operation', pc.command(0x9999)[0] == 0x2005)
        code, _, _ = pc.command(0x100C, STORAGE, 0xffffffff, data=object_info('../escape', 3))
        check('a name with a path refused', code == 0x201D)
        srv.stdin.write('\n')
        srv.stdin.flush()
        line = srv.stdout.readline().split('|')[0].split()
        check('the launcher\'s status: connected, changes counted', line[:2] == ['1', '1'] and int(line[2]) >= 8)
        check('CloseSession', pc.command(0x1003)[0] == 0x2001)
        pc.s.close()
    finally:
        srv.stdin.close()
        srv.wait(timeout=10)
    print('PASS' if not fails else f'{len(fails)} FAILED')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
