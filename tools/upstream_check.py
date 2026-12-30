#!/usr/bin/env python3
"""Every upstream project Retro Switch takes from GitHub, its newest release and whether the app still finds its file there.

    GITHUB_TOKEN=... python3 tools/upstream_check.py [--days N] [--out report.md]

The app takes the newest release of each (backend.APPS, ports.PORTS, OOTRR, RetroArch for the Switch 2) when it installs: this says
which ones changed in the last N days (default 14), and which newest release no longer has a file the app's pattern names (the app
would refuse it, or keep the one already on the PC). Then the versions this repository pins itself (port/brerun/build_ci.sh,
port/ff13-2-switch2/build.sh) against the newest upstream. Only reads GitHub (its API, with the token: GitHub Actions)."""
import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, 'app'))
import backend as be  # noqa: E402
import ports  # noqa: E402
import randomizer  # noqa: E402

HEAD = {'User-Agent': 'retro-switch-upstream-check', 'Accept': 'application/vnd.github+json'}
if os.environ.get('GITHUB_TOKEN'):
    HEAD['Authorization'] = 'Bearer ' + os.environ['GITHUB_TOKEN']


def api(path):
    with urllib.request.urlopen(urllib.request.Request('https://api.github.com/' + path, headers=HEAD), timeout=30) as r:
        return json.load(r)


def releases(repo):
    """(newest « latest » release or None, every release newest first); an error: its text. repo@tag: that release alone"""
    if '@' in repo:
        repo, tag = repo.split('@', 1)
        try:
            return api(f'repos/{repo}/releases/tags/{tag}'), [], ''
        except urllib.error.HTTPError as e:
            return None, [], f'HTTP {e.code}'
    try:
        rels = be.newest_first([r for r in api(f'repos/{repo}/releases?per_page=30') if not r.get('draft')])
    except urllib.error.HTTPError as e:
        return None, [], f'HTTP {e.code}'
    try:
        latest = api(f'repos/{repo}/releases/latest')
    except urllib.error.HTTPError:
        latest = None
    return latest, rels, ''


def when(rel):
    s = rel.get('published_at') or rel.get('created_at') or ''
    return dt.datetime.fromisoformat(s.replace('Z', '+00:00')) if s else None


rows, problems, files = [], [], {}
now = dt.datetime.now(dt.timezone.utc)


def check(kind, name, repo, patterns, days, first_of=None):
    latest, rels, err = releases(repo)
    if err:
        rows.append((kind, name, repo, '—', '—', f'⚠ {err}'))
        problems.append(f'{name} ({repo}): {err}')
        return
    rel = latest or (rels[0] if rels else None)
    if not rel:
        rows.append((kind, name, repo, '—', '—', 'aucune version publiée'))
        return
    names = [a.get('name', '') for a in rel.get('assets', [])]
    files[repo] = (rel.get('tag_name', ''), names)
    if first_of:
        found = first_of(rel, names)
    else:
        found = next((n for p in patterns for n in names if re.fullmatch(p, n, re.I)), '')
    d = when(rel)
    new = d and (now - d).days < days
    state = ('🆕 ' if new else '') + (f'fichier : {found}' if found else '⚠ aucun fichier attendu')
    if not found:
        problems.append(f'{name} ({repo}) {rel.get("tag_name")}: no file matches {patterns} among {names[:12]}')
    rows.append((kind, name, repo, rel.get('tag_name', ''), d.date().isoformat() if d else '', state))


def git_head(url, ref='HEAD'):
    out = subprocess.run(['git', 'ls-remote', url, ref], capture_output=True, text=True, timeout=60).stdout.split()
    return out[0] if out else ''


def git_tags(url):
    out = subprocess.run(['git', 'ls-remote', '--tags', '--refs', url], capture_output=True, text=True, timeout=60).stdout
    return [l.split('refs/tags/')[1] for l in out.splitlines() if 'refs/tags/' in l]


def vkey(t):
    return [int(x) if x.isdigit() else x for x in re.split(r'[.\-_]', t.lstrip('v'))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--days', type=int, default=14)
    ap.add_argument('--out', default='')
    a = ap.parse_args()

    for app, info in be.APPS.items():
        if app == 'brerun-triches':
            continue
        for target, repo in info['repos'].items():
            pat = info['asset'][target] if isinstance(info['asset'], dict) else info['asset']
            check('app', f"{info['name']} ({be.console_name(target)})", repo, [pat], a.days)
    for p in ports.PORTS:
        if p.get('build') or p.get('tag_prefix'):  # (built here, or by this repository)
            continue
        check('port', f"{p['program']} — {p['game']}", p['repo'], p['assets'], a.days)
    check('outil', 'OOTRR (randomizer)', randomizer.REPO, [], a.days,
          first_of=lambda rel, names: next((n for n in names if n == randomizer.asset_name(rel.get('tag_name', ''))
                                            or n == f"OOTRR-{rel.get('tag_name', '').lstrip('v')}-windows-x64-portable.zip"), ''))
    check('outil', 'OOTRR nightly (randomizer)', randomizer.REPO + '@nightly-build', [r'OOTRR-.*-windows-x64-portable\.zip'], a.days)
    check('outil', 'RetroArch Switch 2', 'NerdsMcGee/retroarch-s2', [r'.*\.zip'], a.days)

    # the versions this repository pins
    pins = []
    ci = open(os.path.join(ROOT, 'port/brerun/build_ci.sh')).read()
    m = re.search(r'BRERUN_REF:-([\w.]+)', ci)
    tags = sorted((t for t in git_tags('https://github.com/byizmysh/nx2-brerun') if re.fullmatch(r'v[\d.]+', t)), key=vkey)
    pins.append(('NX2 BreRun (build triches)', m.group(1) if m else '?', tags[-1] if tags else '?'))
    for repo, name, _dir in re.findall(r'^fetch (\S+) (v[\w.]+) (\S+)', ci, re.M):
        t = sorted((x for x in git_tags(f'https://github.com/{repo}') if re.fullmatch(r'v?[\d.]+', x)), key=vkey)
        pins.append((f'{repo} (build triches, la version que BreRun demande)', name, (t[-1] if t else '?') + ' (=)'))
    b = open(os.path.join(ROOT, 'port/ff13-2-switch2/build.sh')).read()

    def pin(var):
        m = re.search(rf'^{var}=(\S+)', b, re.M)
        return m.group(1) if m else '?'
    pins.append(('recomp-nx/fnxf_xiii-2 (FF XIII-2)', pin('FNXF2_COMMIT'), git_head('https://github.com/recomp-nx/fnxf_xiii-2')[:7]))
    gt = sorted(git_tags('https://github.com/RAM-1EL/gungnir'), key=vkey)
    pins.append(('RAM-1EL/gungnir (FF XIII-2)', pin('GUNGNIR_COMMIT'),
                 (gt[-1] + ' · ' if gt else '') + git_head('https://github.com/RAM-1EL/gungnir')[:7]))
    pins.append(('RAM-1EL/murasama (FF XIII-2)', pin('MURASAMA_COMMIT')[:7], git_head('https://github.com/RAM-1EL/murasama')[:7]))
    dt_ = sorted((t for t in git_tags('https://github.com/ouncebrew/drako3d') if re.fullmatch(r'v?[\d.]+', t)), key=vkey)
    pins.append(('ouncebrew/drako3d (FF XIII-2)', pin('DRAKO3D_TAG'), dt_[-1] if dt_ else '?'))
    pins.append(('ouncebrew/uam2 (FF XIII-2)', pin('UAM2_COMMIT')[:7], git_head('https://github.com/ouncebrew/uam2')[:7]))

    # the ports still to come (Lightning Returns, announced by recomp-nx on 2026-12-17): the repositories of the people who make them
    watch = []
    for owner in ('recomp-nx', 'RAM-1EL', 'wesleyxdz'):
        try:
            for r in api(f'users/{owner}/repos?per_page=100&sort=created'):
                text = f"{r.get('name', '')} {r.get('description') or ''}"
                if re.search(r'(?i)lightning|lrff|xiii-?3|fnxf_lr|\blr\b', text):
                    watch.append(f"{r['full_name']} : {r.get('description') or ''} (créé le {r.get('created_at', '')[:10]})")
        except Exception as e:  # noqa: BLE001
            watch.append(f'{owner} : pas lu ({e})')
    out = [f'# Versions en amont ({now.date().isoformat()})', '',
           f'🆕 : version publiée ces {a.days} derniers jours. ⚠ : l\'app ne trouverait pas son fichier.', '',
           '| | programme | dépôt | dernière version | date | état |', '|---|---|---|---|---|---|']
    out += [f'| {k} | {n} | {r} | {t} | {d} | {s} |' for k, n, r, t, d, s in rows]
    out += ['', '## Versions fixées dans ce dépôt', '', '| quoi | ici | en amont |', '|---|---|---|']
    out += [f'| {n} | {h} | {u}{"" if h[:7] in u or u.startswith(h) or u.endswith("(=)") else " ⬆"} |' for n, h, u in pins]
    out += ['', '## Lightning Returns (pas encore publié pour Switch)', '']
    out += [f'- {w}' for w in watch] or ['- rien encore chez recomp-nx, RAM-1EL et wesleyxdz']
    if problems:
        out += ['', '## À regarder', ''] + [f'- {p}' for p in problems]
    out += ['', '## Fichiers des dernières versions', '']
    out += [f'- {r} {t} : ' + ', '.join(n) for r, (t, n) in files.items()]
    text = '\n'.join(out) + '\n'
    print(text)
    if a.out:
        open(a.out, 'w', encoding='utf-8').write(text)
    if os.environ.get('GITHUB_STEP_SUMMARY'):
        open(os.environ['GITHUB_STEP_SUMMARY'], 'a', encoding='utf-8').write(text)


if __name__ == '__main__':
    main()
