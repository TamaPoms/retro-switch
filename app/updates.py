"""The homebrews the app installs (backend.APPS, ports.PORTS): which aren't on the card, and which have a newer release on GitHub, so
the window can show them in a colour that stands out.

What's known is kept in ~/.retro-switch/updates.json:
- latest: each repo's newest release (its tag, its files' sizes), asked of GitHub at most every 6 hours (60 asks an hour without an
  account: some 30 repos fit);
- card: each program's .nro on the card, its size (None: not there), read through the connection when the player asks (« Vérifier »),
  or at the window's start when the card is a folder or the SD card in this PC (a cable or Wi-Fi: only when asked);
- installed: what the app put there itself, and its version.

A program is « missing » when the card was read and its .nro isn't there (one of a pair sharing a place, Dusklight and Dusklight NX2:
either does); « update » when what's there isn't the newest release: its size isn't that of the release's .nro, or, when that can't
tell (a .zip release, NX2 BreRun changed here before it goes), the version the app put there isn't the newest."""
import json
import os
import posixpath
import re
import threading
import time
import urllib.error
import urllib.request

import backend as be
import ports

core = be.core
TTL = 6 * 3600
_lock = threading.Lock()
# (two programs in one place: one or the other)
SAME_PLACE = {'dusklight': 'dusklight-nx2', 'dusklight-nx2': 'dusklight'}


def path():
    return os.path.join(core.HOME, 'updates.json')


def load():
    try:
        with open(path(), encoding='utf-8') as f:
            d = json.load(f)
    except (OSError, ValueError):
        d = {}
    for k in ('latest', 'card', 'installed'):
        d.setdefault(k, {})
    return d


def save(d):
    with _lock:
        os.makedirs(os.path.dirname(path()), exist_ok=True)
        tmp = path() + '.part'
        with open(tmp, 'w', encoding='utf-8') as f:
            json.dump(d, f, ensure_ascii=False, indent=1)
        os.replace(tmp, path())


def programs(target='switch2'):
    """[{id, name, repo, nro (its place on the card), assets (its release's file patterns), size_tells}] for the card's console"""
    out = []
    for aid, a in be.APPS.items():
        repo = a['repos'].get(target)
        if not repo:
            continue
        out.append({'id': aid, 'name': a['name'], 'repo': repo + ('#' + a['tag_prefix'] if a.get('tag_prefix') else ''), 'nro': be.app_card(aid, target), 'assets': [be.app_asset(aid, target)],
                    'size_tells': aid != 'brerun'})  # (BreRun's is changed before it goes: its size isn't the release's)
    if target == 'switch2':
        for p in ports.PORTS:
            if p.get('build'):  # (built on this PC: no release to follow)
                continue
            out.append({'id': p['id'], 'name': p['program'], 'repo': p['repo'] + ('#' + p['tag_prefix'] if p.get('tag_prefix') else ''), 'nro': ports.record(p['id']).get('nro') or p['nro'],
                        'assets': p['assets'], 'size_tells': any(x.endswith(r'\.nro') for x in p['assets'][:1])})
    return out


def _release(repo, ttl=None):
    if '#' in repo:  # (this repository's own releases of one program: those whose tag starts so)
        repo, prefix = repo.split('#', 1)
        ttl = min(be.gh.TTL, be.gh.FRESH) if ttl is None else ttl  # (one request for all of them, and they come often)
        rels = [r for r in be.newest_first(be.gh.get(f'repos/{repo}/releases?per_page=100', ttl, timeout=20)) if r.get('tag_name', '').startswith(prefix)]
        if not rels:
            return None
        rel = rels[0]
        return {'tag': rel.get('tag_name', ''), 'published': rel.get('published_at') or '',
                'sizes': {a.get('name', ''): a.get('size', 0) for a in rel.get('assets', [])}}
    try:
        rel = be.gh.get(f'repos/{repo}/releases/latest', ttl, timeout=20)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
        rels = be.newest_first(be.gh.get(f'repos/{repo}/releases', ttl, timeout=20))
        if not rels:
            return None
        rel = rels[0]
    return {'tag': rel.get('tag_name', ''), 'sizes': {a.get('name', ''): a.get('size', 0) for a in rel.get('assets', [])}}


def check_latest(d, force=False, log=lambda m: None, release=_release):
    """each repo's newest release, asked again when older than TTL (or forced: then GitHub's answers kept on the PC count only
    when a minute old at most)"""
    now = time.time()
    for repo in sorted({p['repo'] for t in ('switch2', 'switch') for p in programs(t)}):
        got = d['latest'].get(repo)
        if got and not force and now - got.get('time', 0) < TTL:
            continue
        try:
            rel = release(repo, min(be.gh.TTL, be.gh.FRESH)) if force and release is _release else release(repo)
        except Exception as e:  # (no network, GitHub's limit reached: what was known stays)
            log(f'{repo} : {e}\n')
            if isinstance(e, be.gh.RateLimited) or 'rate limit' in str(e).lower() or '403' in str(e):
                break
            continue
        if rel:
            rel['time'] = now
            d['latest'][repo] = rel
    return d


def scan_card(d, link, target):
    """each program's .nro on the card: its size, None when it isn't there (a folder listed once for all its programs)"""
    by_dir = {}
    for p in programs(target):
        by_dir.setdefault(posixpath.dirname(p['nro']) or '/', []).append(p['nro'])
    for folder, nros in by_dir.items():
        try:
            there = link.listdir(folder)
        except Exception:
            continue
        for nro in nros:
            size = there.get(posixpath.basename(nro))
            d['card'][nro] = size if isinstance(size, int) else None
    d['card_time'] = time.time()
    d['card_target'] = target
    return d


def installed(pid, nro, tag, size=None, repo=None, rel=None):
    """what the app just put on the card: known at once, without reading the card again. With the release it came from (repo as
    programs() names it): that one is known as the newest at least, so a list read before it came out offers no older one as an
    update (Triforge -4 installed, then « update to -1 », 2027-01-02)"""
    d = load()
    if repo and rel:
        known = d['latest'].get(repo) or {}
        if (rel.get('published_at') or '') >= (known.get('published') or ''):
            d['latest'][repo] = {'tag': rel.get('tag_name', ''), 'published': rel.get('published_at') or '',
                                 'sizes': {a.get('name', ''): a.get('size', 0) for a in rel.get('assets', [])}, 'time': time.time()}
    d['installed'][pid] = tag
    if size is not None or nro not in d['card']:
        d['card'][nro] = size if size is not None else d['card'].get(nro) or 1
    save(d)


def _asset_size(p, rel):
    for pat in p['assets']:
        for name, size in rel.get('sizes', {}).items():
            if re.fullmatch(pat, name, re.I):
                return name, size
    return None, None


def _this_one(pid, card, by_id, d):
    """of a pair sharing a place, whether the .nro there is this one's: its release's size, else the other's, else the one the app put
    there, else the first of the pair"""
    other = SAME_PLACE[pid]

    def size_of(i):
        return _asset_size(by_id[i], d['latest'].get(by_id[i]['repo']) or {})[1]
    if card not in ('unknown', 1, None):
        if card == size_of(pid):
            return True
        if card == size_of(other):
            return False
    if (pid in d['installed']) != (other in d['installed']):
        return pid in d['installed']
    return pid == 'dusklight'


def states(target=None):
    """{id: {'state': 'missing' | 'update' | 'ok' | '', 'have': version or '', 'latest': version or ''}}"""
    d = load()
    target = target or d.get('card_target') or 'switch2'
    out = {}
    progs = programs(target)
    by_id = {p['id']: p for p in progs}
    on_card = {p['id']: d['card'].get(p['nro'], 'unknown') for p in progs}
    for p in progs:
        rel = d['latest'].get(p['repo']) or {}
        have = d['installed'].get(p['id'], '') or (ports.record(p['id']).get('tag', '') if p['id'] in ports.PORT else '')
        card = on_card[p['id']]
        state = ''
        if card is None:
            other = SAME_PLACE.get(p['id'])
            state = 'ok' if other and on_card.get(other) not in (None, 'unknown') else 'missing'
        elif SAME_PLACE.get(p['id']) and not _this_one(p['id'], card, by_id, d):
            state = ''  # (the other one of the pair is there: nothing to say of this one)
        elif rel.get('tag'):
            name, size = _asset_size(p, rel)
            if card != 'unknown' and p['size_tells'] and size and card != 1:
                state = 'ok' if card == size else 'update'
            elif have:
                state = 'ok' if have == rel['tag'] else 'update'
            elif card != 'unknown':
                state = 'ok'
        out[p['id']] = {'state': state, 'have': have, 'latest': rel.get('tag', '')}
    return out


def check(s, log=lambda m: None, card=True, force=False):
    """GitHub asked (at most every TTL unless forced), the card read when `card`; returns states()"""
    d = check_latest(load(), force, log)
    if card:
        link = be.open_link(s)
        try:
            target = be.card_console(s, link)
            scan_card(d, link, target)
        finally:
            link.close()
    save(d)
    return states()
