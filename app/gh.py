"""GitHub's API for the whole app: every answer kept on this PC (~/.retro-switch/github/), asked again only when older than its
time to live, and used as it is when GitHub refuses (its limit of 60 requests an hour without an account, or no connection).
With a token (the setting a_github_token, or GITHUB_TOKEN): 5000 requests an hour, and an answer that hasn't changed (ETag, 304)
doesn't count."""
import hashlib
import json
import os
import time
import urllib.error
import urllib.request

from rs_i18n import t as _L  # noqa: E402

API = 'https://api.github.com/'
TTL = 15 * 60
FRESH = 60  # (asked for by the player, « Vérifier… », or this repository's own releases: a minute old at most)
_settings = {}


class RateLimited(RuntimeError):
    pass


def configure(s):
    """the settings the token is read from (the app's, changed in place)"""
    global _settings
    _settings = s


def token():
    return (str(_settings.get('a_github_token') or '').strip() or os.environ.get('GITHUB_TOKEN', '').strip())


def _file(path):
    import gui_core  # (on the path once backend is imported: its HOME, the app's folder)
    return os.path.join(gui_core.HOME, 'github', hashlib.sha1(path.encode()).hexdigest() + '.json')


def _read(path):
    try:
        with open(_file(path), encoding='utf-8') as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _write(path, entry):
    p = _file(path)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p + '.part', 'w', encoding='utf-8') as f:
        json.dump(entry, f)
    os.replace(p + '.part', p)


def _not_found(path):
    return urllib.error.HTTPError(API + path, 404, 'Not Found', {}, None)


def _limit_message(e):
    reset = (getattr(e, 'headers', None) or {}).get('X-RateLimit-Reset')
    when = time.strftime('%H:%M', time.localtime(int(reset))) if reset and str(reset).isdigit() else '?'
    return _L("GitHub refuse pour l'instant ({0}) : sans compte, il permet 60 demandes par heure depuis ce PC. Réessaie après {1}, "
              "ou mets un jeton GitHub dans les Réglages (5000 demandes par heure)", f'{e.code} {e.reason}', when)


def get(path, ttl=None, timeout=30):
    """the JSON of api.github.com/<path>. A 404 raises urllib's HTTPError 404 (kept too: asked again after ttl);
    GitHub's limit reached with nothing kept: RateLimited, with when to try again"""
    path = path.removeprefix(API)
    ttl = TTL if ttl is None else ttl
    kept = _read(path)
    now = time.time()
    if kept and now - kept.get('time', 0) < ttl:
        if kept.get('status') == 404:
            raise _not_found(path)
        return kept['body']
    head = {'User-Agent': 'retro-switch', 'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28'}
    tok = token()
    if tok:
        head['Authorization'] = 'Bearer ' + tok
        if kept and kept.get('etag'):  # (a 304 doesn't count, with a token)
            head['If-None-Match'] = kept['etag']
    try:
        with urllib.request.urlopen(urllib.request.Request(API + path, headers=head), timeout=timeout) as r:
            body = json.load(r)
            _write(path, {'time': now, 'etag': (getattr(r, 'headers', None) or {}).get('ETag', '') or '', 'body': body})
            return body
    except urllib.error.HTTPError as e:
        if e.code == 304 and kept:
            kept['time'] = now
            _write(path, kept)
            return kept['body']
        if e.code == 404:
            _write(path, {'time': now, 'status': 404})
            raise
        if e.code in (403, 429) and kept:  # (the limit: what GitHub said last time)
            if kept.get('status') == 404:
                raise _not_found(path)
            return kept['body']
        if e.code in (403, 429):
            raise RateLimited(_limit_message(e)) from None
        if e.code == 401 and tok:
            raise RuntimeError(_L("GitHub refuse le jeton des Réglages ({0}) : il a expiré ou il est mal copié", f'{e.code} {e.reason}')) from None
        raise
    except (OSError, ValueError):
        if kept and kept.get('status') != 404:  # (no connection: what GitHub said last time)
            return kept['body']
        raise


def newest_first(rels):
    return sorted(rels, key=lambda r: r.get('published_at') or r.get('created_at') or '', reverse=True)


def latest_release(repo, ttl=None):
    """the repo's « latest » release; without one (only test versions), its newest one; None without any"""
    try:
        return get(f'repos/{repo}/releases/latest', ttl)
    except urllib.error.HTTPError as e:
        if e.code != 404:
            raise
    rels = newest_first([r for r in get(f'repos/{repo}/releases', ttl) if not r.get('draft')])
    return rels[0] if rels else None


def releases(repo, ttl=None):
    """every release of the repo, newest first"""
    return newest_first([r for r in get(f'repos/{repo}/releases', ttl) if not r.get('draft')])
