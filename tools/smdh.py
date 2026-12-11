"""A 3DS game's SMDH (exefs/icon.bin): its 48x48 icon and its names, for the Homebrew Menu's icon and NACP (tools/switch/build_switch.py).
From retro-switch's tools/make_game_title.py, whose Wii U title making Retro Switch doesn't keep."""
import struct


def morton(x, y):
    r = 0
    for i in range(3):
        r |= ((x >> i) & 1) << (2 * i) | ((y >> i) & 1) << (2 * i + 1)
    return r


def icon_pixels(smdh_path):
    """the game's own 48x48 icon from its SMDH: RGB565 in 8x8 tiles, each tile in Morton order"""
    smdh = open(smdh_path, 'rb').read()
    icon = [[(0, 0, 0)] * 48 for _ in range(48)]
    for ty in range(6):
        for tx in range(6):
            for y in range(8):
                for x in range(8):
                    v = struct.unpack_from('<H', smdh, 0x24C0 + (ty * 6 + tx) * 128 + morton(x, y) * 2)[0]
                    icon[ty * 8 + y][tx * 8 + x] = (((v >> 11) & 31) * 255 // 31, ((v >> 5) & 63) * 255 // 63, (v & 31) * 255 // 31)
    return icon


def smdh_names(smdh_path):
    """the game's long name and its publisher from its SMDH: the English ones, or the Japanese where a game has no English"""
    smdh = open(smdh_path, 'rb').read()
    for lang in (1, 0):
        at = 8 + 0x200 * lang
        text = lambda o, n: smdh[at + o:at + o + n].decode('utf-16-le', 'replace').split('\0')[0]
        name = ' '.join(text(0x80, 0x100).split())
        if name:
            return name, text(0x180, 0x80).strip()
    return '', ''
