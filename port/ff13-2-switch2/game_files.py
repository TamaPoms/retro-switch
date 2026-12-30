#!/usr/bin/env python3
"""FF XIII-2's files for build.sh, from the player's own disc image and title update, checked.

    python3 -I game_files.py <out folder> <disc.iso, or its files' folder> [<title update: its package or its folder>]

Takes default.xex, z0070.xex, z0130.xex, z0160.xex and z0161.xex out of the disc image (XDVDFS, as Gungnir's xiso_extract.py reads
it), and the five .xexp from the title update if one is given: its package (tu0000000b_00000000, extracted into <out>/update by
stfs_extract.py, from FFXIII-2-NX) or a folder of its extracted files; then says what each file is: the
Title ID, Media ID and version written in its XEX2 header. fnxf_xiii-2 is made for Title ID 53510806, Media ID 02E81F15, and Title
Update 6 (version 0.0.6.11): another Media ID is another edition of the disc, which the recompiled code does not match.
Only reads the image; writes only under the out folder."""
import os
import re
import shutil
import hashlib
import struct
import subprocess
import sys

XEX = ('default', 'z0070', 'z0130', 'z0160', 'z0161')
TITLE_ID, MEDIA_ID, TU_VERSION = 0x53510806, 0x02E81F15, '0.0.6.11'
MAGIC = b'MICROSOFT*XBOX*MEDIA'
OFFSETS = [0, 0xFD90000, 0x2080000, 0x18300000]  # plain, XGD2, XGD3, XGD1
SECTOR = 2048


def find_base(f):
    for off in OFFSETS:
        f.seek(off + 0x10000)
        if f.read(20) == MAGIC:
            return off
    raise SystemExit('game_files: no Xbox 360 disc (XDVDFS) in this image')


def entries(f, base, sec, size):
    f.seek(base + sec * SECTOR)
    tree = f.read(size)
    out, stack, seen = [], [0], set()
    while stack:
        o = stack.pop()
        if o in seen or o * 4 + 14 > len(tree):
            continue
        seen.add(o)
        left, right, s, z, attr, nl = struct.unpack_from('<HHIIBB', tree, o * 4)
        if left == 0xFFFF:
            continue
        out.append((tree[o * 4 + 14:o * 4 + 14 + nl].decode('latin-1'), s, z, bool(attr & 0x10)))
        stack += [x for x in (left, right) if x]
    return out


def from_iso(iso, out):
    with open(iso, 'rb') as f:
        base = find_base(f)
        f.seek(base + 0x10000 + 20)
        rsec, rsize = struct.unpack('<II', f.read(8))
        root = {name.lower(): (s, z, d) for name, s, z, d in entries(f, base, rsec, rsize)}
        for name in XEX:
            got = root.get(name + '.xex')
            if not got or got[2]:
                raise SystemExit(f'game_files: no {name}.xex at the root of {iso}: is it FF XIII-2?')
            s, z, _ = got
            f.seek(base + s * SECTOR)
            tmp = os.path.join(out, name + '.xex.part')
            with open(tmp, 'wb') as o:
                left = z
                while left:
                    b = f.read(min(8 << 20, left))
                    if not b:
                        raise SystemExit(f'game_files: {iso} ends inside {name}.xex (a cut image?)')
                    o.write(b)
                    left -= len(b)
            os.replace(tmp, os.path.join(out, name + '.xex'))


def version(v):
    return f'{v >> 28}.{(v >> 24) & 15}.{(v >> 8) & 0xFFFF}.{v & 0xFF}'


def info(path):
    """(title id, media id, version) from the XEX2 header's execution info (optional header 0x00040006)"""
    with open(path, 'rb') as f:
        head = f.read(0x10000)
    if head[:4] != b'XEX2':
        return None
    count = struct.unpack_from('>I', head, 0x14)[0]
    for k in range(min(count, 64)):
        key, value = struct.unpack_from('>II', head, 0x18 + 8 * k)
        if key == 0x00040006 and value + 16 <= len(head):
            media, ver, _base, title = struct.unpack_from('>IIII', head, value)
            return title, media, version(ver)
    return None


def native(path):
    """a Windows path (C:\\temp\\x) for a Python that only knows /-paths: MSYS2's or Git Bash's (/c/temp/x), Cygwin's
    (/cygdrive/c/temp/x), WSL's (/mnt/c/temp/x). Any other path: unchanged"""
    m = re.match(r'^([A-Za-z]):[\\/](.*)$', path)
    if os.name == 'nt' or not m:
        return path
    drive, rest = m.group(1).lower(), m.group(2).replace('\\', '/')
    for root in (f'/{drive}', f'/cygdrive/{drive}', f'/mnt/{drive}'):
        if os.path.isdir(root):
            return f'{root}/{rest}'
    return path


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    sys.argv[1:] = [native(a) for a in sys.argv[1:]]
    out = os.path.realpath(sys.argv[1])
    os.makedirs(out, exist_ok=True)
    if os.path.isdir(sys.argv[2]):  # the disc's files, already out of the image (default.xex, alba_data/ ...)
        have = {n.lower(): n for n in os.listdir(sys.argv[2])}
        for name in XEX:
            if name + '.xex' not in have:
                raise SystemExit(f'game_files: no {name}.xex in {sys.argv[2]}: is it FF XIII-2\'s disc folder?')
            shutil.copyfile(os.path.join(sys.argv[2], have[name + '.xex']), os.path.join(out, name + '.xex'))
    else:
        from_iso(sys.argv[2], out)
    if len(sys.argv) > 3:
        tu = sys.argv[3]
        if os.path.isfile(tu):  # the title update's package itself (tu0000000b_00000000, STFS): its files into <out>/update
            dst = os.path.join(out, 'update')
            here = os.path.dirname(os.path.abspath(__file__))
            subprocess.run([sys.executable, '-I', os.path.join(here, 'stfs_extract.py'), tu, dst], check=True)
            tu = next((d for d, _, fs in os.walk(dst) if any(f.lower() == 'default.xexp' for f in fs)), dst)
        have = {n.lower(): n for n in os.listdir(tu)}
        for name in XEX:
            if name + '.xexp' not in have:
                raise SystemExit(f'game_files: no {name}.xexp in {tu} (the title update\'s files, extracted)')
            shutil.copyfile(os.path.join(tu, have[name + '.xexp']), os.path.join(out, name + '.xexp'))
    bad = []
    for name in XEX:
        for ext in ('.xex', '.xexp'):
            p = os.path.join(out, name + ext)
            if not os.path.exists(p):
                continue
            i = info(p)
            if not i:
                if ext == '.xex':
                    bad.append(f'{name}{ext}: not an XEX2 file with its execution info')
                else:
                    print(f'{name + ext:13} (no execution info in this patch: not checked)')
                continue
            title, media, ver = i
            print(f'{name + ext:13} Title ID {title:08X}  Media ID {media:08X}  version {ver}')
            if title != TITLE_ID or media != MEDIA_ID:
                bad.append(f'{name}{ext}: Title ID {title:08X} / Media ID {media:08X}, the port wants {TITLE_ID:08X} / {MEDIA_ID:08X}')
            elif ext == '.xexp' and ver != TU_VERSION:
                bad.append(f'{name}{ext}: version {ver}, the port wants Title Update 6 ({TU_VERSION})')
    for name, ref in (('default.xex', '645745df61ea4466157dda317e0191424ccd47db46ee10f54c79db340dcdfe3b'),
                      ('default.xexp', '8d48ccf8aabff2da2a1da3e4e4315fcb765007ac0c4d293880874f7464224029')):
        p = os.path.join(out, name)
        if os.path.exists(p):
            sha = hashlib.sha256(open(p, 'rb').read()).hexdigest()
            print(f'{name:13} SHA-256 {sha}' + ('  (= FFXIII-2-NX\'s Europe + TU6)' if sha == ref else ''))
    if bad:
        sys.exit('game_files: not the files the port is made for:\n  ' + '\n  '.join(bad))
    print('game_files: OK, the files the port is made for')


if __name__ == '__main__':
    main()
