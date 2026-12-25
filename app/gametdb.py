"""GameTDB (www.gametdb.com) for the Switch and Switch 2 dumps: their boxes' scans (the front, and the whole wrap: back, spine and
front, which the menu's shelf and its game page use), and what its database says of each game (its title in French, summary, year,
genre, players, developer, publisher), as the menu's info files.

GameTDB files a game under a code of its own, five letters and digits (its case's: LA-H-AAAAA), not under the title id a dump has, and
it publishes no table between the two; so a dump is looked up by its name in GameTDB's database (its title, and titledb's name for its
title id, both compared as plain words; of a game's regions, the French or European first), or by the code the player gives it.
Its database comes as a .zip (switchtdb.zip, an XML file), kept a month on the PC; if GameTDB refuses the app's download, the player
downloads it with a browser and gives it to the app. Its art: art.gametdb.com/switch/<kind>/<region>/<code>.jpg (cover, coverHQ,
coverfull, coverfullHQ). Switch 2 games are looked for in a Switch 2 database too (switch2tdb.zip) once GameTDB has one."""
import io
import json
import os
import re
import time
import urllib.error
import zipfile
import xml.etree.ElementTree as ET

import backend as be
from rs_i18n import t as _L  # noqa: E402  (the messages in the language chosen)

core = be.core
SITES = {'switch': 'https://www.gametdb.com/switchtdb.zip?LANG=FR', 'switch2': 'https://www.gametdb.com/switch2tdb.zip?LANG=FR'}
ART = 'https://art.gametdb.com/{site}/{kind}/{region}/{code}.jpg'
REGIONS = ('FR', 'EN', 'US', 'AU', 'JA', 'DE', 'ES', 'IT', 'NL', 'PT', 'KO', 'ZH', 'RU')
REGION_FIRST = {'E': ('US', 'EN', 'FR'), 'J': ('JA',), 'K': ('KO',), 'C': ('ZH',), 'D': ('DE', 'EN'), 'F': ('FR', 'EN'),
                'P': ('FR', 'EN', 'DE'), 'B': ('FR', 'EN', 'DE'), 'A': ('FR', 'EN', 'US')}
CODE = re.compile(r'^[A-Z0-9]{4,6}$')
KEEP = 30 * 86400
GENRES = {'action': 'Action', 'adventure': 'Aventure', 'arcade': 'Arcade', 'platformer': 'Plates-formes', 'platform': 'Plates-formes',
          'puzzle': 'Réflexion', 'racing': 'Course', 'rhythm': 'Rythme', 'music': 'Musique', 'role-playing': 'RPG', 'rpg': 'RPG',
          'shooter': 'Tir', 'simulation': 'Simulation', 'sports': 'Sport', 'sport': 'Sport', 'strategy': 'Stratégie',
          'fighting': 'Combat', 'party': 'Party game', 'board game': 'Jeu de plateau', 'educational': 'Éducatif',
          'fitness': 'Fitness', 'horror': 'Horreur', 'survival horror': 'Survival horror', 'visual novel': 'Visual novel',
          'sandbox': 'Bac à sable', 'open world': 'Monde ouvert', 'stealth': 'Infiltration', 'metroidvania': 'Metroidvania',
          'roguelike': 'Roguelike', 'beat \'em up': "Beat'em all", 'shoot \'em up': "Shoot'em up", 'card game': 'Jeu de cartes',
          'golf': 'Golf', 'soccer': 'Football', 'football': 'Football', 'tennis': 'Tennis', 'pinball': 'Flipper', 'life simulation': 'Simulation de vie',
          'compilation': 'Compilation', 'trivia': 'Quiz', 'tactical': 'Tactique', 'turn-based': 'Tour par tour', 'real-time': 'Temps réel'}


class GameTDBError(Exception):
    pass


def folder():
    return os.path.join(be.covers_dir(), 'gametdb')


def _xml_of(data):
    """the XML in GameTDB's .zip (or the XML itself)"""
    if data[:2] == b'PK':
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            names = [n for n in z.namelist() if n.lower().endswith('.xml')]
            if not names:
                raise GameTDBError(_L("ce .zip n'a pas la base de GameTDB (pas de .xml dedans)"))
            return z.read(names[0])
    if data.lstrip()[:1] != b'<':
        raise GameTDBError(_L("ce n'est pas la base de GameTDB (ni .zip ni .xml)"))
    return data


def parse(xml_bytes, site):
    """GameTDB's XML as {'games': {code: {...}}, 'names': {plain title: [codes]}}"""
    games, names, genres = {}, {}, {}
    for _ev, g in ET.iterparse(io.BytesIO(xml_bytes)):
        if g.tag in ('maingenre', 'subgenre') and g.get('name'):  # (its genres' names in French: <genres> at its top)
            fr = next((x.text for x in g.findall('loc') if (x.get('lang') or '').upper() == 'FR' and x.text), None)
            if fr:
                genres[g.get('name').lower()] = fr[:1].upper() + fr[1:]
            continue
        if g.tag != 'game':
            continue
        code = (g.findtext('id') or '').strip().upper()
        if not CODE.match(code):
            g.clear()
            continue
        titles, synopsis = {}, {}
        for loc in g.findall('locale'):
            lang = (loc.get('lang') or '').upper()
            t = (loc.findtext('title') or '').strip()
            if t:
                titles[lang] = t
            d = (loc.findtext('synopsis') or '').strip()
            if d:
                synopsis[lang] = d
        if not titles and g.get('name'):
            titles['EN'] = g.get('name').strip()
        date = g.find('date')
        year = (date.get('year') or '').strip() if date is not None else ''
        inp = g.find('input')
        rec = {'code': code, 'site': site, 'type': (g.findtext('type') or '').strip(), 'region': (g.findtext('region') or '').strip(),
               'titles': titles, 'synopsis': synopsis, 'year': year if re.fullmatch(r'\d{4}', year) else '',
               'developer': (g.findtext('developer') or '').strip(), 'publisher': (g.findtext('publisher') or '').strip(),
               'genre': (g.findtext('genre') or '').strip(), 'players': (inp.get('players') or '').strip() if inp is not None else ''}
        # (a game in several languages, each its own entry: « (French) Pokémon FireRed Version »: found by its name alone, the
        # French one first)
        rec['french'] = any(re.match(r'\((French|Français)\)', t) for t in titles.values())
        games[code] = rec
        for t in set(titles.values()):
            for x in {t, re.sub(r'^\([^)]*\)\s*', '', t)}:
                names.setdefault(be.plain_title(x), []).append(code)
        g.clear()
    return {'games': games, 'names': names, 'genres': genres}


def index(log=print, site='switch'):
    """GameTDB's database for a site, read (kept a month: downloaded, or given by the player); None if there's none yet"""
    os.makedirs(folder(), exist_ok=True)
    cache = os.path.join(folder(), f'{site}.json')
    given = os.path.join(folder(), f'{site}tdb.xml')
    if os.path.isfile(cache) and time.time() - os.path.getmtime(cache) < KEEP and \
            not (os.path.isfile(given) and os.path.getmtime(given) > os.path.getmtime(cache)):
        with open(cache, encoding='utf-8') as f:
            return json.load(f)
    data = None
    none = os.path.join(folder(), f'{site}.none')  # (a database GameTDB hasn't, the Switch 2's for now: asked again a day later)
    if site != 'switch' and not os.path.isfile(given) and os.path.isfile(none) and time.time() - os.path.getmtime(none) < 86400:
        return None
    if os.path.isfile(given) and time.time() - os.path.getmtime(given) < KEEP:
        with open(given, 'rb') as f:
            data = f.read()
    else:
        log(_L('Base de GameTDB ({0}, une fois par mois)…\n', 'Switch 2' if site == 'switch2' else 'Switch'))
        try:
            tmp = os.path.join(folder(), f'{site}tdb.download')
            be.fetch(SITES[site], tmp, timeout=300)
            with open(tmp, 'rb') as f:
                data = _xml_of(f.read())
            os.remove(tmp)
            with open(given, 'wb') as f:
                f.write(data)
        except urllib.error.HTTPError as e:
            if site != 'switch' and e.code == 404:  # (no Switch 2 database yet)
                open(none, 'w').close()
                return None
            if os.path.isfile(given):
                with open(given, 'rb') as f:
                    data = f.read()  # (an older one: better than none)
            elif site == 'switch':
                raise GameTDBError(_L("GameTDB a refusé le téléchargement de sa base (HTTP {0}) : télécharge switchtdb.zip avec ton navigateur (www.gametdb.com → Switch → Downloads) et donne-le à l'app (« Base GameTDB… »)", e.code))
            else:
                open(none, 'w').close()
                return None
        except (OSError, zipfile.BadZipFile, GameTDBError) as e:
            if site != 'switch':
                open(none, 'w').close()
                return None
            if not os.path.isfile(given):
                raise GameTDBError(_L("base de GameTDB pas téléchargée ({0}) : télécharge switchtdb.zip avec ton navigateur (www.gametdb.com → Switch → Downloads) et donne-le à l'app (« Base GameTDB… »)", e))
            with open(given, 'rb') as f:
                data = f.read()
    idx = parse(_xml_of(data), site)
    with open(cache, 'w', encoding='utf-8') as f:
        json.dump(idx, f, ensure_ascii=False)
    return idx


def import_db(path, log=print):
    """the database the player downloaded (switchtdb.zip, or its .xml): kept as if the app had downloaded it. Returns its games' count"""
    with open(path, 'rb') as f:
        data = _xml_of(f.read())
    root = data[:4096].decode('utf-8', 'replace')
    site = 'switch2' if 'switch2' in os.path.basename(path).lower() or 'Switch 2' in root[:2000] else 'switch'
    idx = parse(data, site)
    if not idx['games']:
        raise GameTDBError(_L("cette base de GameTDB n'a aucun jeu"))
    os.makedirs(folder(), exist_ok=True)
    with open(os.path.join(folder(), f'{site}tdb.xml'), 'wb') as f:
        f.write(data)
    with open(os.path.join(folder(), f'{site}.json'), 'w', encoding='utf-8') as f:
        json.dump(idx, f, ensure_ascii=False)
    log(_L('Base de GameTDB ({0}) : {1} jeux\n', site, len(idx['games'])))
    return len(idx['games'])


REGION_RANK = ('FRA', 'EUR', 'ALL', 'USA', 'AUS', 'DEU', 'ESP', 'JPN', 'KOR', 'TWN', 'CHN', 'RUS')


def _rank(rec):
    """of a game's entries, the box's scan (Switch) before the eShop's picture, then France, Europe, everywhere, the USA..."""
    regions = (rec.get('region') or '').split(',')
    best = min((REGION_RANK.index(r) for r in regions if r in REGION_RANK), default=len(REGION_RANK))
    return (rec.get('type') != 'Switch', not rec.get('french'), best)


# a dump's name, as scene groups and tools write them: the words that aren't its game's
JUNK = re.compile(r'(?i)\b(v\d+(\.\d+)*|super ?(xci|nsp|nsz)\S*|nsp|nsz|xci|nup|nx|clc|mbc|nufan|eur?|usa?|jp|jpn|incl|dlcs?|'
                  r'update|sxs|[a-z0-9-]+\.com)\b')


def dump_names(name):
    """a dump's name as its game's (as it is, its tags taken off; then the scene's words too), and those without « Switch 2 Edition »
    (GameTDB files the game it's an edition of)"""
    n = os.path.splitext(name)[0].replace('\ua789', ':')
    n = re.sub(r'[\[(][^\])]*[\])]', ' ', n)
    n = re.sub(r'[._]+', ' ', n)
    n = re.sub(r'\bv\d+(\s+\d+)*\b', ' ', n, flags=re.I)
    tidy = lambda x: re.sub(r'(\s+-)+\s*$', '', re.sub(r'\s+', ' ', x)).strip(' -&+')  # noqa: E731
    out = [tidy(n), tidy(JUNK.sub(' ', n))]
    for x in list(out):
        if re.search(r'(?i)switch 2 edition', x):
            out.append(tidy(re.sub(r'(?i)\s*-?\s*(nintendo )?switch 2 edition', '', x)))
    return list(dict.fromkeys(x for x in out if x))


def pick(indexes, names, chosen=None):
    """the game's code: the one chosen, else the one whose title is one of these names (plain words), else the nearest one (most of
    its letters in the same order, 0.86 at least, among the titles that share a word with it). Returns (code, its site's index) or
    (None, None)"""
    import difflib
    if chosen:
        for idx in indexes:
            if chosen in idx['games']:
                return chosen, idx
        return None, None
    plains = [p for p in dict.fromkeys(be.plain_title(x) for n in names if n for x in dump_names(n)) if p]

    def best_of(idx, codes):
        return min(codes, key=lambda c: _rank(idx['games'][c]))
    for idx in indexes:
        for p in plains:
            codes = idx['names'].get(p)
            if codes:
                return best_of(idx, codes), idx
    best = None
    for idx in indexes:
        words = idx.setdefault('_words', {})
        if not words:
            for title in idx['names']:
                for w in set(title.split()):
                    words.setdefault(w, []).append(title)
        for p in plains:
            if len(p) < 5:
                continue
            seen = set()
            for w in set(p.split()):
                if len(w) < 3 or len(words.get(w, ())) > 3000:
                    continue
                for title in words.get(w, ()):
                    if title in seen:
                        continue
                    seen.add(title)
                    tw, pw = len(title.split()), len(p.split())
                    if tw >= 3 and p.startswith(title + ' ') and tw >= 0.6 * pw:  # (its name, then a subtitle GameTDB hasn't)
                        r = 0.86 + 0.1 * tw / pw
                    else:
                        r = difflib.SequenceMatcher(None, p, title).ratio()
                    if r >= 0.86 and (best is None or r > best[0]):
                        best = (r, best_of(idx, idx['names'][title]), idx)
    return (best[1], best[2]) if best else (None, None)


def _misses():
    p = os.path.join(folder(), 'misses.json')
    try:
        with open(p, encoding='utf-8') as f:
            return p, {k: v for k, v in json.load(f).items() if time.time() - v < KEEP}
    except (OSError, ValueError):
        return p, {}


def art(site, code, kinds, dest, regions=None):
    """the first of these kinds of picture GameTDB has for the code, in the regions' order, into dest. Returns its region or None (a
    picture GameTDB hasn't: not asked for again for a month)"""
    path, misses = _misses()
    key = f'{site}/{code}/{kinds[-1]}'
    if key in misses:
        return None
    region = _art(site, code, kinds, dest, regions)
    if not region:
        misses[key] = time.time()
        os.makedirs(folder(), exist_ok=True)
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(misses, f)
    return region


def _art(site, code, kinds, dest, regions=None):
    order = list(dict.fromkeys(list(regions or ()) + list(REGION_FIRST.get(code[-1], ())) + list(REGIONS)))
    for region in order:
        for kind in kinds:
            try:
                be.fetch(ART.format(site=site, kind=kind, region=region, code=code), dest, timeout=30)
            except urllib.error.HTTPError as e:
                if e.code in (403, 404):
                    continue
                raise
            if be.is_picture(dest):
                return region
            os.remove(dest)
    return None


def split_full(src, back, spine):
    """a whole case's wrap (back, spine, front side by side: a Switch case is 105 x 170 mm, its spine 11) cut into its back and its
    spine, as the menu reads them (a JPEG each)"""
    from PIL import Image
    with Image.open(src) as im:
        im = im.convert('RGB')
        w, h = im.size
        front = round(h * 105 / 170)
        sp = w - 2 * front
        if not (0.025 * w <= sp <= 0.09 * w):  # (a wrap of other proportions: its spine by the case's)
            sp = round(w * 11 / 221)
            front = (w - sp) // 2
        b = im.crop((0, 0, w - front - sp, h))
        s = im.crop((w - front - sp, 0, w - front, h))
        b.thumbnail((600, 600), Image.LANCZOS)
        s.thumbnail((160, 640), Image.LANCZOS)
        for part, dest in ((b, back), (s, spine)):
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            part.save(dest + '.part', 'JPEG', quality=86)
            os.replace(dest + '.part', dest)


def info_text(rec, fr=None, name_fr=None):
    """a game's info as the menu reads it (as app/extras.py writes Skraper's); fr: the database's genres in French"""
    t = rec['titles']
    lines = [f"name={t.get('FR') or name_fr or t.get('EN') or next(iter(t.values()), '')}"]  # (else the eShop's French name, titledb's)
    if rec.get('year'):
        lines.append(f"year={rec['year']}")
    genres = []
    for g in re.split(r'[,/;]', rec.get('genre') or ''):
        g = (fr or {}).get(g.strip().lower()) or GENRES.get(g.strip().lower(), g.strip().capitalize())
        if g and g not in genres:
            genres.append(g)
    if genres:
        lines.append('genre=' + ' / '.join(genres[:3]))
    for k in ('players', 'developer', 'publisher'):
        if rec.get(k):
            lines.append(f'{k}={" ".join(rec[k].split())}')
    desc = rec['synopsis'].get('FR') or rec['synopsis'].get('EN') or ''
    if desc:
        lines += ['desc', re.sub(r'\n{3,}', '\n\n', desc.replace('\r\n', '\n').strip())]
    return '\n'.join(lines) + '\n'


def fetch_all(s, sid, log=print, stop=lambda: False):
    """for each Switch dump: GameTDB's box (a cover chosen by hand, or Skraper's, kept; titledb's eShop picture replaced), its back and
    spine (from its whole wrap) and its info. Returns (covers got, games not found)"""
    import switch_mods
    try:
        indexes = [i for i in (index(log, 'switch'), index(log, 'switch2')) if i]
    except Exception as e:  # (no database: the eShop's pictures, titledb's, are still there)
        log(f'⚠ {e}\n')
        return 0, 0
    d = be.system_dir(s, sid)
    path, sources = be._sources(sid, s)
    os.makedirs(os.path.join(d, 'covers'), exist_ok=True)
    tdbs = []  # (titledb's names for the title ids: French, then English, GameTDB having the English one of most games)
    for which in (0, 1):
        try:
            tdbs.append(be.titledb_index(lambda m: None, which)['ids'])
        except Exception:
            pass
    chosen = s.get('a_gametdb_codes') or {}
    got = missing = 0
    for r in be.roms(s, sid):
        if stop():
            break
        base = os.path.splitext(r['file'])[0]
        tid = switch_mods.game_tid(s, r['file'])
        names = [r['file']] + [(t.get(tid) or [''])[0] for t in tdbs if tid]
        code, idx = pick(indexes, names, chosen.get(r['file']))
        if not code:
            missing += 1
            log(_L('{0} : pas trouvé dans GameTDB (donne-lui son code GameTDB : clic sur sa jaquette)\n', r['title']))
            continue
        rec, site = idx['games'][code], idx['games'][code]['site']
        was = str(sources.get(base, 'manual' if r['cover'] else ''))
        region = None
        if not r['cover'] or was.startswith(('titledb', 'gametdb')) and was != f'gametdb:{code}':
            tmp = os.path.join(d, 'covers', base + '.gametdb.jpg')
            region = art(site, code, ('coverHQ', 'cover'), tmp)
            if region:
                for e in ('.png', '.jpg'):
                    if os.path.isfile(os.path.join(d, 'covers', base + e)):
                        os.remove(os.path.join(d, 'covers', base + e))
                be.small_cover(tmp, os.path.join(d, 'covers', base + '.jpg'))
                os.remove(tmp)
                sources[base] = f'gametdb:{code}'
                got += 1
        back, spine = os.path.join(d, 'backs', base + '.jpg'), os.path.join(d, 'spines', base + '.jpg')
        if not (os.path.isfile(back) and os.path.isfile(spine)) or was != f'gametdb:{code}' and region:
            tmp = os.path.join(d, 'backs', base + '.full.jpg')
            os.makedirs(os.path.dirname(tmp), exist_ok=True)
            try:
                if art(site, code, ('coverfullHQ', 'coverfull'), tmp, [region] if region else None):
                    split_full(tmp, back, spine)
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
        text = info_text(rec, idx.get('genres'), (tdbs[0].get(tid) or [None])[0] if tid and tdbs else None)
        dest = os.path.join(d, 'info', base + '.txt')
        if not os.path.isfile(dest) or open(dest, encoding='utf-8').read() != text:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            with open(dest, 'w', encoding='utf-8', newline='\n') as f:
                f.write(text)
    with open(path, 'w', encoding='utf-8') as f:
        json.dump(sources, f, indent=1, ensure_ascii=False)
    log(f'GameTDB : {got} jaquette(s)' + (_L(', {0} jeu(x) pas trouvé(s)', missing) if missing else '') + '\n')
    return got, missing


def set_code(s, file, code):
    code = (code or '').strip().upper()
    if code and not CODE.match(code):
        raise GameTDBError(_L("« {0} » n'est pas un code GameTDB : cinq lettres et chiffres, comme AAACA (sur www.gametdb.com, dans l'adresse de la page du jeu)", code))
    d = dict(s.get('a_gametdb_codes') or {})
    if code:
        d[file] = code
    else:
        d.pop(file, None)
    s['a_gametdb_codes'] = d
    be.save(s)
