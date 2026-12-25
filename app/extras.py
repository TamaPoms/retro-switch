"""What else Skraper (ScreenScraper) left beside a console's ROMs, made what the menu shows: each game's box spine and back (the shelf's
real cases, the game's page), its cartridge or disc (« Cartouches »), its logo (in place of its name), two screenshots, what
gamelist.xml says of it (summary, year, genre, players, who made it), and its manual (the PDF's pages as pictures, read on the console).

Skraper writes media/<kind>/<ROM>[ <MD5>].<ext> and a gamelist.xml that lists them; the app makes, beside the ROMs, the folders the
menu reads, named after the ROM as covers/ is: spines/ backs/ supports/ logos/ shots/ titles/ info/ (sent with the ROMs and with
the covers) and notices/<ROM>/001.jpg… (sent by « Envoyer les manuels »: a manual is some megabytes; not manuals/, a name Skraper
may give its own folder). A picture made before is made
again only when Skraper's changed."""
import os
import re
import xml.etree.ElementTree as ET
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

MD5_TAIL = re.compile(r'\s+[0-9A-Fa-f]{32}$')
PICTURE_EXTS = ('.png', '.jpg', '.jpeg', '.webp', '.gif', '.bmp')

# out folder: (Skraper's folder names for it, gamelist.xml's tags, kept as png (its transparency) or jpg, (width, height) at most)
KINDS = {
    'spines': (('box2dside', 'box-2d-side', 'boxside', 'box-side', 'spine', 'spines', 'side'), ('boxside', 'spine'), 'jpg', (160, 640)),
    'backs': (('box2dback', 'box-2d-back', 'boxback', 'box-back', 'back', 'backs', 'backcovers'), ('boxback', 'back'), 'jpg', (600, 600)),
    'supports': (('support', 'support2d', 'support-2d', 'supports', 'cartridge', 'cartridges', 'cart', 'carts', 'disc', 'discs',
                  'disk', 'media2d'), ('cartridge', 'support'), 'png', (420, 420)),
    'logos': (('wheel', 'wheels', 'wheelhd', 'wheel-hd', 'logo', 'logos', 'wheelcarbon', 'wheelsteel'), ('wheel', 'logo', 'marquee'),
              'png', (400, 150)),
    'shots': (('screenshot', 'screenshots', 'ss', 'snap', 'snaps', 'screenshotgame', 'images-ss'), ('screenshot', 'snap'), 'jpg',
              (640, 480)),
    'titles': (('screenshottitle', 'sstitle', 'titlescreen', 'titlescreens', 'titleshot', 'titleshots', 'title'), ('titleshot',),
               'jpg', (640, 480)),
}
MANUAL_DIRS = ('manual', 'manuals', 'manuel', 'manuels')
NOTICES = 'notices'  # (the manuals' pages, beside the ROMs and on the card)
MANUAL_H = 1440  # (a page's height in pixels: a whole page on the screen's 720, twice that zoomed)
INFO_TAGS = ('name', 'releasedate', 'genre', 'players', 'developer', 'publisher', 'rating', 'desc')
SENT_WITH_COVERS = tuple(KINDS) + ('info',)  # (the folders « Envoyer les jaquettes » sends with covers/)


def _key(name):
    """a file's game: its name without extension, Skraper's MD5 taken off, lower case"""
    return MD5_TAIL.sub('', os.path.splitext(name)[0]).lower()


def _gamelist(folder):
    root = None
    gl = os.path.join(folder, 'gamelist.xml')
    if os.path.isfile(gl):
        try:
            root = ET.parse(gl).getroot()
        except ET.ParseError:
            root = None
    out = {}
    for g in (root.iter('game') if root is not None else []):
        rom = (g.findtext('path') or '').strip()
        if rom:
            out[os.path.splitext(os.path.basename(rom.replace('\\', '/')))[0].lower()] = g
    return out


def found(folder):
    """{kind: {game: Skraper's file}} for KINDS, 'manuals' (PDF, CBZ or pictures' folder) and 'info' (gamelist.xml's <game>)"""
    out = {k: {} for k in list(KINDS) + ['manuals', 'info']}
    by_dir = {}
    for k, (dirs, _tags, _fmt, _box) in KINDS.items():
        for d in dirs:
            by_dir[d] = k
    for d in MANUAL_DIRS:
        by_dir[d] = 'manuals'
    games = _gamelist(folder)
    for key, g in games.items():
        if any((g.findtext(t) or '').strip() for t in INFO_TAGS if t != 'name'):
            out['info'][key] = g
        for k, (_dirs, tags, _fmt, _box) in KINDS.items():
            for t in tags:
                v = (g.findtext(t) or '').strip()
                p = os.path.normpath(os.path.join(folder, v.replace('\\', '/'))) if v else ''
                if p and os.path.isfile(p) and p.lower().endswith(PICTURE_EXTS):
                    # (Recalbox's <marquee> is often the logo; another kind's folder for it: that kind's)
                    k2 = by_dir.get(os.path.basename(os.path.dirname(p)).lower().replace(' ', ''), k)
                    if k2 in KINDS:
                        out[k2].setdefault(key, p)
                    break
        v = (g.findtext('manual') or '').strip()
        p = os.path.normpath(os.path.join(folder, v.replace('\\', '/'))) if v else ''
        if p and os.path.isfile(p):
            out['manuals'].setdefault(key, p)
    media = [os.path.join(folder, d) for d in ('media', 'images', 'manuals', 'downloaded_media', 'downloaded_images')
             if os.path.isdir(os.path.join(folder, d))]
    for top in media:
        for base, dirs, files in os.walk(top):
            kind = by_dir.get(os.path.basename(base).lower().replace(' ', ''))
            if kind is None:
                continue
            for f in files:
                p = os.path.join(base, f)
                if kind == 'manuals' and f.lower().endswith(('.pdf', '.cbz')):
                    out['manuals'].setdefault(_key(f), p)
                elif kind != 'manuals' and f.lower().endswith(PICTURE_EXTS):
                    out[kind].setdefault(_key(f), p)
    return out


def _qimage(src):
    from PySide6.QtGui import QImage
    img = QImage(src)
    if img.isNull():
        raise ValueError('image illisible')
    return img


def save_picture(src, dest, fmt, box):
    """src fitted in box (never larger), as a JPEG on the menu's dark ground or a PNG that keeps its transparency"""
    try:
        from PIL import Image
        with Image.open(src) as im:
            im.load()
            im = im.convert('RGBA')
            im.thumbnail(box, Image.LANCZOS)
            if fmt == 'png':
                im.save(dest, 'PNG')
            else:
                ground = Image.new('RGB', im.size, (24, 25, 29))
                ground.paste(im, mask=im.split()[-1])
                ground.save(dest, 'JPEG', quality=86)
        return
    except ImportError:
        pass
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QColor, QImage, QPainter
    img = _qimage(src)
    if img.width() > box[0] or img.height() > box[1]:
        img = img.scaled(box[0], box[1], Qt.KeepAspectRatio, Qt.SmoothTransformation)
    if fmt == 'png':
        ok = img.convertToFormat(QImage.Format_ARGB32).save(dest, 'PNG')
    else:
        out = QImage(img.size(), QImage.Format_RGB32)
        out.fill(QColor(24, 25, 29))
        p = QPainter(out)
        p.drawImage(0, 0, img)
        p.end()
        ok = out.save(dest, 'JPG', 86)
    if not ok:
        raise ValueError(_L("image pas écrite"))


def _flat(text):
    return ' '.join((text or '').split())


def info_text(g):
    """gamelist.xml's <game> as the menu reads it: key=value lines, then « desc », the summary to the end"""
    lines = []
    name = _flat(g.findtext('name'))
    if name:
        lines.append(f'name={name}')
    year = re.match(r'\s*(\d{4})', g.findtext('releasedate') or '')
    if year and year.group(1) != '0000':
        lines.append(f'year={year.group(1)}')
    for t in ('genre', 'players', 'developer', 'publisher'):
        v = _flat(g.findtext(t))
        if v:
            lines.append(f'{t}={v}')
    try:
        r = float(g.findtext('rating') or '')
        if 0 < r <= 1:
            lines.append(f'rating={round(r * 100)}')
    except ValueError:
        pass
    desc = (g.findtext('desc') or '').strip().replace('\r\n', '\n')
    if desc:
        lines.append('desc')
        lines.append(re.sub(r'\n{3,}', '\n\n', desc))
    return '\n'.join(lines) + '\n'


def _fresh(dest, src):
    return os.path.isfile(dest) and os.path.getmtime(dest) >= os.path.getmtime(src)


def make(folder, games, log=print, stop=lambda: False):
    """the menu's pictures and info files for these games (their ROMs' names) from what Skraper left in the folder. Returns {kind: how
    many games have one}"""
    got = found(folder)
    have = {}
    made = 0
    for base in games:
        if stop():
            break
        key = base.lower()
        for kind, (_dirs, _tags, fmt, box) in KINDS.items():
            src = got[kind].get(key)
            if not src:
                continue
            dest = os.path.join(folder, kind, base + '.' + fmt)
            if not _fresh(dest, src):
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                try:
                    save_picture(src, dest + '.part', fmt, box)
                    os.replace(dest + '.part', dest)
                    made += 1
                except Exception as e:
                    log(f'{os.path.basename(src)} illisible : {e}\n')
                    continue
            have[kind] = have.get(kind, 0) + 1
        g = got['info'].get(key)
        if g is not None:
            dest = os.path.join(folder, 'info', base + '.txt')
            text = info_text(g)
            old = open(dest, encoding='utf-8').read() if os.path.isfile(dest) else None
            if old != text:
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with open(dest, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(text)
                made += 1
            have['info'] = have.get('info', 0) + 1
        if got['manuals'].get(key):
            have['manuals'] = have.get('manuals', 0) + 1
    names = {'spines': ('tranche', 'tranches'), 'backs': ('dos', 'dos'), 'supports': ('support', 'supports'),
             'logos': ('logo', 'logos'), 'shots': ('capture', 'captures'), 'titles': (_L('écran titre'), _L('écrans titres')),
             'info': ('fiche', 'fiches'), 'manuals': ('manuel', 'manuels')}
    if have:
        log(_L('De Skraper : ') + ', '.join(f'{n} {names[k][n > 1]}' for k, n in have.items()) +
            (f' ({made} fichier{"s" if made > 1 else ""} fait{"s" if made > 1 else ""})' if made else _L(' (rien de nouveau)')) + '\n')
    return have


# ---- manuals: a PDF's pages (Qt's own reader, QtPdf), a CBZ's pictures, as JPEG pages MANUAL_H high
def pages_of(src, dest_dir, log=print, stop=lambda: False):
    """src's pages into dest_dir/001.jpg…; made again only if src changed (dest_dir/done: src's mtime). Returns the pages' count"""
    done = os.path.join(dest_dir, 'done')
    stamp = str(int(os.path.getmtime(src)))
    if os.path.isfile(done) and open(done).read().split(' ')[0] == stamp:
        return int(open(done).read().split(' ')[1])
    os.makedirs(dest_dir, exist_ok=True)
    for n in os.listdir(dest_dir):
        os.remove(os.path.join(dest_dir, n))
    count = 0
    if src.lower().endswith('.cbz'):
        import zipfile
        import tempfile
        with zipfile.ZipFile(src) as z, tempfile.TemporaryDirectory() as tmp:
            names = sorted(n for n in z.namelist() if n.lower().endswith(PICTURE_EXTS) and not n.endswith('/'))
            for n in names:
                if stop():
                    break
                p = os.path.join(tmp, 'page' + os.path.splitext(n)[1])
                with open(p, 'wb') as f:
                    f.write(z.read(n))
                count += 1
                save_picture(p, os.path.join(dest_dir, f'{count:03d}.jpg'), 'jpg', (MANUAL_H * 2, MANUAL_H))
    else:
        from PySide6.QtCore import QSize
        from PySide6.QtGui import QColor, QImage, QPainter
        from PySide6.QtPdf import QPdfDocument
        doc = QPdfDocument()
        if doc.load(src) != QPdfDocument.Error.None_:
            raise ValueError('PDF illisible')
        try:
            for i in range(doc.pageCount()):
                if stop():
                    break
                pt = doc.pagePointSize(i)
                h = MANUAL_H
                w = max(1, round(pt.width() * h / max(1.0, pt.height())))
                if w > 2 * MANUAL_H:  # (a page made of two, wide: its width bounded)
                    w, h = 2 * MANUAL_H, max(1, round(pt.height() * 2 * MANUAL_H / max(1.0, pt.width())))
                img = doc.render(i, QSize(w, h))
                out = QImage(img.size(), QImage.Format_RGB32)
                out.fill(QColor(255, 255, 255))
                p = QPainter(out)
                p.drawImage(0, 0, img)
                p.end()
                count += 1
                if not out.save(os.path.join(dest_dir, f'{count:03d}.jpg'), 'JPG', 80):
                    raise ValueError(_L('page pas écrite'))
        finally:
            doc.close()
    if not stop():
        with open(done, 'w') as f:
            f.write(f'{stamp} {count}')
    return count


def make_manuals(folder, games, log=print, stop=lambda: False):
    """every game's manual Skraper left made pages (notices/<ROM>/). Returns (manuals, pages)"""
    got = found(folder)['manuals']
    n = pages = 0
    for base in games:
        if stop():
            break
        src = got.get(base.lower())
        if not src:
            continue
        try:
            k = pages_of(src, os.path.join(folder, NOTICES, base), log, stop)
        except Exception as e:
            log(_L('Manuel de {0} pas lu : {1}\n', base, e))
            continue
        n += 1
        pages += k
    return n, pages
