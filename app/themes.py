"""Recalbox's themes (EmulationStation's) translated for the Retro Switch menu.

A Recalbox theme is a folder with a theme.xml and a folder for each console (snes/, megadrive/…), each with its own theme.xml: views
("system", "basic", "detailed"…) holding elements (<image name="logo">, <image name="background">…) and their properties (<path>…),
with <include>s of other files and variables ($system…). The menu has its own layout: what it takes of a theme is, for each console,
its picture (an image named console, else the controller or overlay one), its logo (the one named logo: shown in place of its name)
and its background (shown behind the games), made PNGs and JPEGs of the sizes the menu draws:

    <app's folder>/themes/<name>/theme.txt                 name=..., from=... (the Recalbox theme's folder)
                                /consoles/<menu id>.png    CONSOLE_H high at most
                                /logos/<menu id>.png       LOGO_W x LOGO_H at most
                                /backgrounds/<menu id>.jpg 1280x720, cropped to fill

sent as /retro-switch/themes/<name>/ on the card, where the menu's settings choose among them (« Thème du menu »); the menu's own
look, « Retro Switch », is no theme of these and stays."""
import os
import re
import shutil
import tempfile
import xml.etree.ElementTree as ET
import zipfile

import gui_core as core
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

CARD_THEMES = '/retro-switch/themes'
CONSOLE_H, LOGO_W, LOGO_H, BG_W, BG_H = 128, 360, 96, 1280, 720

# Recalbox's consoles' folders (its es_systems' <theme>) as the menu's consoles
RECALBOX_IDS = {
    '3ds': '3ds', 'gb': 'gb', 'gbc': 'gbc', 'gba': 'gba', 'nes': 'nes', 'fds': None, 'snes': 'snes', 'sfc': 'snes',
    'mastersystem': 'sms', 'gamegear': 'gg', 'megadrive': 'md', 'genesis': 'md', 'nds': 'nds', 'psx': 'psx', 'n64': 'n64',
    'dreamcast': 'dc', 'sega32x': '32x', 'pcengine': 'pce', 'tg16': 'pce', 'fbneo': 'arcade', 'fba': 'arcade', 'fba_libretro': 'arcade',
    'mame': 'arcade', 'arcade': 'arcade', 'atari2600': 'a2600', 'atari7800': 'a7800', 'lynx': 'lynx', 'gamecube': 'gc', 'gc': 'gc',
    'wii': 'wii', 'ps2': 'ps2', 'psp': 'psp', 'psvita': 'vita', 'vita': 'vita', 'switch': 'switch',
}
LANGUAGE, COUNTRY = 'fr', 'fr'


def themes_dir():
    return os.path.join(core.HOME, 'themes')


def slug(name):
    s = re.sub(r'[^A-Za-z0-9._-]+', '-', name).strip('-.')
    return s or 'theme'


# ---------------------------------------------------------------- reading a theme.xml, its includes in it
class Read:
    """what a console's theme.xml says, includes and all: {(view, element name): {property: (value, the folder it's relative to)}},
    later files and later lines over earlier ones, as EmulationStation reads them"""

    def __init__(self, root, system):
        self.root, self.system = root, system
        self.props = {}
        self.seen = set()

    def subst(self, text):
        for k, v in (('${system.theme}', self.system), ('${system.name}', self.system), ('$system', self.system),
                     ('${lang}', LANGUAGE), ('$language', LANGUAGE), ('$country', COUNTRY)):
            text = text.replace(k, v)
        return text.strip()

    def where(self, path, base):
        """a path in the theme as a file on the PC (None: elsewhere, another theme's, missing)"""
        path = self.subst(path)
        if not path or '$' in path:
            return None
        if path.startswith('~') or path.startswith('/'):
            m = re.search(r'/themes/[^/]+/(.*)$', path)  # (Recalbox's own folders: this theme's when it names itself)
            if not m:
                return None
            p = os.path.join(self.root, m.group(1))
        else:
            p = os.path.normpath(os.path.join(base, path))
        return p if os.path.exists(p) else None

    def file(self, path):
        path = os.path.normpath(path)
        if path in self.seen or not os.path.isfile(path):
            return
        self.seen.add(path)
        try:
            with open(path, 'rb') as f:
                data = f.read().decode('utf-8', 'replace')
            data = re.sub(r'<\?xml[^>]*\?>', '', data)
            data = re.sub(r'&(?!(amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)', '&amp;', data)  # (a stray & would stop the read)
            top = ET.fromstring(data)
        except ET.ParseError:
            return
        base = os.path.dirname(path)
        for el in top:
            if el.tag == 'include':
                inc = el.get('path') or (el.text or '')
                p = self.where(inc, base)
                if p and os.path.isfile(p):
                    self.file(p)
            elif el.tag == 'view':
                for view in (v.strip() for v in (el.get('name') or '').split(',')):
                    for item in el:
                        for name in (n.strip() for n in (item.get('name') or '').split(',')):
                            props = self.props.setdefault((view, item.tag, name), {})
                            for k, v in item.attrib.items():
                                if k not in ('name', 'extra'):
                                    props[k] = (v, base)
                            for child in item:
                                props[child.tag] = (child.text or '', base)

    def image(self, views, names):
        """the file of the first image named one of names in one of views"""
        for name in names:
            for view in views:
                p = self.props.get((view, 'image', name), {}).get('path')
                if p:
                    f = self.where(*p)
                    if f and os.path.isfile(f):
                        return f
        return None

    def images(self, views, word):
        """the files of the images whose name has word, in views"""
        out = []
        for (view, tag, name), props in self.props.items():
            if tag == 'image' and view in views and word in name.lower() and 'path' in props:
                f = self.where(*props['path'])
                if f and os.path.isfile(f):
                    out.append(f)
        return out


def theme_root(folder):
    """the theme's folder in what was given (the folder itself, or one inside it, a zip's): the one with the most consoles' folders
    that have their theme.xml (some themes have none at their root, only main.xml), else the nearest with a theme.xml"""
    best, near = None, None
    for base, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith('.')]
        depth = os.path.relpath(base, folder).count(os.sep)
        n = sum(1 for d in dirs if d.lower() in RECALBOX_IDS and os.path.isfile(os.path.join(base, d, 'theme.xml')))
        if n and (best is None or (n, -depth) > (best[0], -best[1])):
            best = (n, depth, base)
        if 'theme.xml' in files and (near is None or depth < near[0]):
            near = (depth, base)
    return best[2] if best else near[1] if near else None


def theme_name(root):
    try:
        top = ET.parse(os.path.join(root, 'theme.xml')).getroot()
        if top.get('name'):
            return top.get('name').strip()
    except (ET.ParseError, OSError):
        pass
    return os.path.basename(os.path.normpath(root))


# ---------------------------------------------------------------- pictures made the menu's
def load_image(path, w=None, h=None):
    """a QImage of a picture, an SVG drawn at the size asked (fitted in w x h, its shape kept)"""
    from PySide6.QtCore import QSize, Qt
    from PySide6.QtGui import QImage, QPainter
    if path.lower().endswith('.svg') or path.lower().endswith('.svgz'):
        from PySide6.QtSvg import QSvgRenderer
        r = QSvgRenderer(path)
        if not r.isValid():
            return None
        size = r.defaultSize()
        if size.width() <= 0 or size.height() <= 0:
            size = QSize(512, 512)
        if w and h:
            k = min(w / size.width(), h / size.height())
            size = QSize(max(1, round(size.width() * k)), max(1, round(size.height() * k)))
        img = QImage(size, QImage.Format_ARGB32_Premultiplied)
        img.fill(Qt.transparent)
        p = QPainter(img)
        r.render(p)
        p.end()
        return img
    img = QImage(path)
    if img.isNull():
        return None
    if w and h and (img.width() > w or img.height() > h):
        img = img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return img


def trimmed(img):
    """a picture without its clear edges (a logo drawn in a big empty page)"""
    from PySide6.QtGui import QImage
    img = img.convertToFormat(QImage.Format_ARGB32)
    w, h = img.width(), img.height()
    data = img.constBits().tobytes()
    stride = img.bytesPerLine()
    xs, ys = [], []
    for y in range(0, h, max(1, h // 200)):
        row = data[y * stride:y * stride + w * 4]
        for x in range(0, w, max(1, w // 200)):
            if row[x * 4 + 3] > 16:
                xs.append(x)
                ys.append(y)
    if not xs:
        return None
    step_x, step_y = max(1, w // 200), max(1, h // 200)
    x0, x1 = max(0, min(xs) - step_x), min(w, max(xs) + step_x + 1)
    y0, y1 = max(0, min(ys) - step_y), min(h, max(ys) + step_y + 1)
    return img.copy(x0, y0, x1 - x0, y1 - y0)


def save_fitted(src, dest, w, h):
    """src (SVG, PNG, JPEG…) as a PNG fitted in w x h, its clear edges off. False when it can't be read"""
    from PySide6.QtCore import Qt
    img = load_image(src, w * 2, h * 2)  # (drawn larger, then trimmed and fitted: a logo in an empty page keeps its size)
    if img is None:
        return False
    img = trimmed(img)
    if img is None:
        return False
    if img.width() > w or img.height() > h:
        img = img.scaled(w, h, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    return img.save(dest, 'PNG')


def save_background(src, dest):
    """src as a JPEG of BG_W x BG_H, cropped to fill it"""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QImage
    img = load_image(src, BG_W * 2, BG_H * 2) if src.lower().endswith('.svg') else load_image(src)
    if img is None:
        return False
    img = img.scaled(BG_W, BG_H, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
    img = img.copy((img.width() - BG_W) // 2, (img.height() - BG_H) // 2, BG_W, BG_H).convertToFormat(QImage.Format_RGB32)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    return img.save(dest, 'JPG', 85)


# ---------------------------------------------------------------- a theme imported, listed, taken away
def translate(root, out, log=print):
    """the theme at root made the menu's in out. Returns {console: [what it has]}"""
    got = {}
    for d in sorted(os.listdir(root)):
        mid = RECALBOX_IDS.get(d.lower())
        if not mid or not os.path.isfile(os.path.join(root, d, 'theme.xml')) or mid in got:
            continue
        r = Read(root, d)
        r.file(os.path.join(root, d, 'theme.xml'))
        views = ('system', 'basic', 'detailed', 'gamelist')
        has = []
        logo = r.image(views, ('logo', 'system_logo', 'systemlogo'))
        if logo and save_fitted(logo, os.path.join(out, 'logos', mid + '.png'), LOGO_W, LOGO_H):
            has.append('logo')
        console = r.image(views, ('console', 'consolelogo', 'console_image', 'system_console')) or \
            next(iter(r.images(views, 'console') + r.images(views, 'controller') + r.images(views, 'overlay')), None)
        if console and save_fitted(console, os.path.join(out, 'consoles', mid + '.png'), CONSOLE_H * 2, CONSOLE_H):
            has.append('image')
        bg = r.image(views, ('background', 'bg', 'background_system', 'fond')) or next(iter(r.images(('system',), 'background')), None)
        if bg and save_background(bg, os.path.join(out, 'backgrounds', mid + '.jpg')):
            has.append('fond')
        if has:
            got[mid] = has
    return got


def import_theme(src, log=print):
    """a Recalbox theme (its folder, or a .zip of it) translated into themes_dir(); one of the same name replaced. Returns
    (its folder there, its name, {console: [what it has]})"""
    tmp = None
    try:
        if os.path.isfile(src) and src.lower().endswith('.zip'):
            tmp = tempfile.mkdtemp(prefix='rs-theme-')
            with zipfile.ZipFile(src) as z:
                for m in z.infolist():  # (no file outside the folder: a name with .. or a root left out)
                    n = m.filename.replace('\\', '/')
                    if n.startswith('/') or '..' in n.split('/'):
                        continue
                    z.extract(m, tmp)
            folder = tmp
        else:
            folder = src
        root = theme_root(folder)
        if not root:
            raise ValueError(_L("pas de theme.xml : ce n'est pas un thème Recalbox (EmulationStation)"))
        name = theme_name(root)
        if tmp and root == tmp:
            name = os.path.splitext(os.path.basename(src))[0]
        out = os.path.join(themes_dir(), slug(name))
        work = out + '.new'
        shutil.rmtree(work, ignore_errors=True)
        os.makedirs(work)
        got = translate(root, work, log)
        if not got:
            shutil.rmtree(work, ignore_errors=True)
            raise ValueError(_L("« {0} » : aucune console du menu n'y a d'image lisible (ce thème prend peut-être les siennes dans un autre, recalbox-next, ou dans les dossiers de Recalbox)", name))
        with open(os.path.join(work, 'theme.txt'), 'w', encoding='utf-8') as f:
            f.write(f'name={name}\nfrom={os.path.basename(os.path.normpath(root))}\n')
        shutil.rmtree(out, ignore_errors=True)
        os.replace(work, out)
        log(_L('Thème « {0} » traduit : {1} consoles ({2})\n', name, len(got), ', '.join(sorted(got))))
        return out, name, got
    finally:
        if tmp:
            shutil.rmtree(tmp, ignore_errors=True)


def themes():
    """the themes translated, [{'id', 'name', 'consoles', 'logos', 'backgrounds'}] by name"""
    out = []
    d = themes_dir()
    if not os.path.isdir(d):
        return out
    for n in sorted(os.listdir(d)):
        p = os.path.join(d, n)
        if n.endswith('.new') or not os.path.isfile(os.path.join(p, 'theme.txt')):
            continue
        name = n
        with open(os.path.join(p, 'theme.txt'), encoding='utf-8') as f:
            for line in f:
                if line.startswith('name='):
                    name = line[5:].strip()

        def count(sub):
            q = os.path.join(p, sub)
            return len(os.listdir(q)) if os.path.isdir(q) else 0
        out.append({'id': n, 'name': name, 'consoles': count('consoles'), 'logos': count('logos'), 'backgrounds': count('backgrounds')})
    return sorted(out, key=lambda t: t['name'].lower())


def remove_theme(tid):
    shutil.rmtree(os.path.join(themes_dir(), tid), ignore_errors=True)


# ---------------------------------------------------------------- onto the card
def send_themes(link, log=print):
    """the themes translated onto the card (CARD_THEMES/<id>/), a file there of the same size left. Returns how many files went"""
    sent = 0
    for t in themes():
        local = os.path.join(themes_dir(), t['id'])
        for base, _dirs, files in os.walk(local):
            rel = os.path.relpath(base, local).replace(os.sep, '/')
            remote = f"{CARD_THEMES}/{t['id']}" + ('' if rel == '.' else '/' + rel)
            there = link.listdir(remote) or {}
            for n in files:
                p = os.path.join(base, n)
                if there.get(n) == os.path.getsize(p):
                    continue
                link.put(p, f'{remote}/{n}')
                sent += 1
    if sent:
        log(_L('Thèmes du menu : {0} fichier(s) envoyé(s)\n', sent))
    return sent


def remove_from_card(link, tid):
    link.rmtree(f'{CARD_THEMES}/{tid}')
