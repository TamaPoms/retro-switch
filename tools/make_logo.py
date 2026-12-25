#!/usr/bin/env python3
"""The Retro Switch logo (assets/logo/retro-switch-logo.png, the whole of it on a transparent ground) made into what uses it:

  port/launcher/icon.jpg     the menu's .nro icon for the Homebrew Menu: 256x256, the whole logo on white
  port/launcher/logo_png.h   the menu's own: the Joy-Con, then « RETRO SWITCH » beside them, 100 pixels high (a PNG in a C array)
  app/icon.png               the PC app's window icon: the Joy-Con, square
  app/ui/logo.png            the PC app's, beside its name: the Joy-Con

    python tools/make_logo.py"""
import io
import os

import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tight(img):
    a = np.array(img)[..., 3]
    ys, xs = np.where(a > 8)
    return img.crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))


def parts(logo):
    """the Joy-Con and the words: the logo cut where a row of it is clear, between them"""
    full = tight(logo)
    rows = (np.array(full)[..., 3] > 8).any(axis=1)
    gap = next(i for i in range(1, len(rows)) if not rows[i] and rows[i - 1])
    return full, tight(full.crop((0, 0, full.width, gap))), tight(full.crop((0, gap, full.width, full.height)))


def high(img, h):
    return img.resize((max(1, round(img.width * h / img.height)), h), Image.LANCZOS)


def main():
    full, pads, words = parts(Image.open(os.path.join(ROOT, 'assets', 'logo', 'retro-switch-logo.png')).convert('RGBA'))
    # the .nro's icon
    icon = Image.new('RGB', (256, 256), (255, 255, 255))
    f = high(full, 236)
    icon.paste(f, ((256 - f.width) // 2, 10), f)
    icon.save(os.path.join(ROOT, 'port', 'launcher', 'icon.jpg'), quality=92)
    # the menu's: Joy-Con and words side by side
    H, th = 100, 75
    p, w = high(pads, H), high(words, th)
    lock = Image.new('RGBA', (p.width + 12 + w.width, H), (0, 0, 0, 0))
    lock.alpha_composite(p, (0, 0))
    lock.alpha_composite(w, (p.width + 12, (H - th) // 2))
    # the narrow column's: the Joy-Con alone, in a square of 84
    sq84 = Image.new('RGBA', (84, 84), (0, 0, 0, 0))
    pj = high(pads, 84)
    sq84.alpha_composite(pj, ((84 - pj.width) // 2, 0))

    def png(img):
        b = io.BytesIO()
        img.save(b, 'PNG')
        return b.getvalue()
    data, square = png(lock), png(sq84)
    with open(os.path.join(ROOT, 'port', 'launcher', 'logo_png.h'), 'w', encoding='utf-8') as o:
        o.write('// The Retro Switch logo for the menu (tools/make_logo.py, from assets/logo/retro-switch-logo.png), PNGs: kLogoPng the\n'
                '// Joy-Con with « RETRO SWITCH » beside them, %dx%d; kLogoSquarePng the Joy-Con alone, 84x84 (the narrow column).\n'
                '#pragma once\n\n' % lock.size)
        for name, d in (('kLogoPng', data), ('kLogoSquarePng', square)):
            o.write(f'static const unsigned char {name}[] = {{\n')
            for i in range(0, len(d), 20):
                o.write('    ' + ', '.join(str(b) for b in d[i:i + 20]) + ',\n')
            o.write('};\n')
    # the PC app's
    sq = Image.new('RGBA', (256, 256), (0, 0, 0, 0))
    pp = high(pads, 240)
    sq.alpha_composite(pp, ((256 - pp.width) // 2, 8))
    sq.save(os.path.join(ROOT, 'app', 'icon.png'))
    high(pads, 96).save(os.path.join(ROOT, 'app', 'ui', 'logo.png'))
    print('menu logo', lock.size, len(data), 'bytes')


if __name__ == '__main__':
    main()
