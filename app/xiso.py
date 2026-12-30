"""Xbox 360 disc images (XDVDFS, as Redump's or a rebuilt ISO): which game a disc is (its default.xex's Title ID, Media ID and disc
number, read in the image without taking anything out) and its files taken out into a folder.

The layout, as Gungnir's switch2/tools/xiso_extract.py reads it: the volume descriptor « MICROSOFT*XBOX*MEDIA » 0x10000 bytes after
the partition, which starts at one of a few offsets (plain, XGD1, XGD2, XGD3); a directory is a binary tree of entries (left and
right offsets in 4-byte units, the sector and size of what it names, its attributes, its name)."""
import os
import struct

MAGIC = b'MICROSOFT*XBOX*MEDIA'
OFFSETS = (0, 0xFD90000, 0x2080000, 0x18300000)  # plain, XGD2, XGD3, XGD1
SECTOR = 2048


class NotXbox(ValueError):
    pass


def _base(f):
    for off in OFFSETS:
        f.seek(off + 0x10000)
        if f.read(20) == MAGIC:
            return off
    raise NotXbox('not an Xbox 360 disc image (no XDVDFS)')


def _entries(f, base, sec, size):
    """[(name, sector, size, is_dir)] of one directory"""
    f.seek(base + sec * SECTOR)
    tree = f.read(size)
    out, stack, seen = [], [0], set()
    while stack:
        o = stack.pop()
        if o in seen or o * 4 + 14 > len(tree):
            continue
        seen.add(o)
        left, right, s, z, attr, nl = struct.unpack_from('<HHIIBB', tree, o * 4)
        if left == 0xFFFF:  # (padding)
            continue
        name = tree[o * 4 + 14:o * 4 + 14 + nl].decode('latin-1')
        if name and name not in ('.', '..') and '/' not in name and '\\' not in name:
            out.append((name, s, z, bool(attr & 0x10)))
        stack += [x for x in (left, right) if x]
    return out


def files(iso):
    """[(relative path with /, sector, size)] of every file in the image, and the base offset"""
    with open(iso, 'rb') as f:
        base = _base(f)
        f.seek(base + 0x10000 + 20)
        rsec, rsize = struct.unpack('<II', f.read(8))
        out, todo = [], [('', rsec, rsize)]
        while todo:
            prefix, sec, size = todo.pop()
            for name, s, z, is_dir in _entries(f, base, sec, size):
                rel = prefix + name
                if is_dir:
                    if z:
                        todo.append((rel + '/', s, z))
                else:
                    out.append((rel, s, z))
    return out, base


def xex_info(head):
    """(Title ID, Media ID, disc number, disc count) from the first bytes of a .xex (its execution info), or None"""
    if head[:4] != b'XEX2' or len(head) < 0x18:
        return None
    for k in range(min(struct.unpack_from('>I', head, 0x14)[0], 64)):
        if 0x18 + 8 * k + 8 > len(head):
            break
        key, value = struct.unpack_from('>II', head, 0x18 + 8 * k)
        if key == 0x00040006 and value + 24 <= len(head):
            media, _v, _b, title = struct.unpack_from('>IIII', head, value)
            return title, media, head[value + 18], head[value + 19]
    return None


def disc_info(iso):
    """(Title ID, Media ID, disc number, disc count) of the image's default.xex, read in place"""
    got, base = files(iso)
    x = next(((s, z) for rel, s, z in got if rel.lower() == 'default.xex'), None)
    if not x:
        raise NotXbox('no default.xex at the root of the image')
    with open(iso, 'rb') as f:
        f.seek(base + x[0] * SECTOR)
        info = xex_info(f.read(min(x[1], 0x10000)))
    if not info:
        raise NotXbox('its default.xex has no execution info')
    return info


def extract(iso, out, progress=None, skip=None):
    """every file of the image into out (made); skip(rel): a file left out; progress(done bytes, total bytes)"""
    got, base = files(iso)
    real = os.path.realpath(out)
    got = [g for g in got if not (skip and skip(g[0]))]
    total, done = sum(z for _r, _s, z in got), 0
    with open(iso, 'rb') as f:
        for rel, s, z in got:
            dest = os.path.realpath(os.path.join(real, *rel.split('/')))
            if not dest.startswith(real + os.sep):
                raise NotXbox(f'a name that leaves the folder: {rel!r}')
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.isfile(dest) and os.path.getsize(dest) == z:  # (taken out already: a run that stopped halfway)
                done += z
                continue
            f.seek(base + s * SECTOR)
            with open(dest + '.part', 'wb') as o:
                left = z
                while left:
                    b = f.read(min(8 << 20, left))
                    if not b:
                        raise NotXbox(f'the image ends inside {rel} (a cut image?)')
                    o.write(b)
                    left -= len(b)
                    done += len(b)
                    if progress:
                        progress(done, total)
            os.replace(dest + '.part', dest)
    return total


GAMES = {0x535107E4: ('Final Fantasy XIII', {1: 0x602A3E5A}), 0x53510806: ('Final Fantasy XIII-2', {1: 0x02E81F15})}

if __name__ == '__main__':  # py xiso.py image.iso [...]: which game each image is, and whether the ports take it
    import sys
    for iso in sys.argv[1:]:
        try:
            t, m, n, c = disc_info(iso)
        except (NotXbox, OSError) as e:
            print(f'{iso}: not readable as an Xbox 360 disc image ({e})')
            continue
        name, media = GAMES.get(t, ('?', {}))
        good = media.get(n or 1)
        print(f'{iso}: Title ID {t:08X} ({name}), Media ID {m:08X}, disc {n or 1} of {c or 1}'
              + ('' if good is None else ' : OK' if good == m else f' : another edition (the port wants Media ID {good:08X})'))
