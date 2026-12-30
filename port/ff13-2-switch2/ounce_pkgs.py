#!/usr/bin/env python3
"""ounce-devkit's packages (libounce, ouncevk, libkaihen) from its pacman repository, without pacman: for a devkitPro taken from
its Docker image (devkitpro_image.py), which has no dkp-pacman to run ounce-devkit's install.sh. The repository's list
(https://pkg.ouncebrew.org/ounce.db) gives each package's file and SHA-256; each is checked, then its files written under <root>
(they are all in opt/devkitpro/). Needs tar with zstd (apt install zstd).

    python3 -I ounce_pkgs.py [<root>, default /]"""
import hashlib
import io
import os
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

REPO = 'https://pkg.ouncebrew.org'
WANT = ('libounce', 'ouncevk', 'libkaihen')
UA = {'User-Agent': 'retro-switch-ff13-2-switch2'}


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
        return r.read()


def packages():
    """{name: {FILENAME, SHA256SUM, ...}} from the repository's database"""
    out = {}
    with tarfile.open(fileobj=io.BytesIO(fetch(f'{REPO}/ounce.db'))) as t:
        for m in t:
            if not m.name.endswith('/desc'):
                continue
            fields, key = {}, None
            for line in t.extractfile(m).read().decode('utf-8').splitlines():
                if line.startswith('%') and line.endswith('%'):
                    key = line.strip('%')
                elif line and key:
                    fields.setdefault(key, line)
            if fields.get('NAME'):
                out[fields['NAME']] = fields
    return out


def main():
    root = os.path.realpath(sys.argv[1] if len(sys.argv) > 1 else '/')
    os.makedirs(root, exist_ok=True)
    have = packages()
    with tempfile.TemporaryDirectory() as tmp:
        for name in WANT:
            p = have.get(name)
            if not p or not p.get('FILENAME') or not p.get('SHA256SUM'):
                sys.exit(f'ounce_pkgs: no {name} in {REPO}/ounce.db')
            fn = p['FILENAME']
            if '/' in fn or fn.startswith('.'):
                sys.exit(f'ounce_pkgs: odd file name in the database: {fn!r}')
            data = fetch(f'{REPO}/{fn}')
            if hashlib.sha256(data).hexdigest() != p['SHA256SUM']:
                sys.exit(f'ounce_pkgs: {fn} does not have its SHA-256')
            path = os.path.join(tmp, fn)
            with open(path, 'wb') as f:
                f.write(data)
            names = subprocess.run(['tar', '--zstd', '-tf', path], capture_output=True, text=True, check=True).stdout.split('\n')
            names = [n for n in names if n and not n.startswith('.')]
            bad = [n for n in names if n.startswith('/') or '..' in n.split('/') or not (n.startswith('opt/devkitpro') or n == 'opt/')]
            if bad:
                sys.exit(f'ounce_pkgs: {fn} has files outside opt/devkitpro: {bad[:5]}')
            subprocess.run(['tar', '--zstd', '-xf', path, '-C', root, '--no-same-owner', '--exclude=.PKGINFO', '--exclude=.MTREE',
                            '--exclude=.BUILDINFO', '--exclude=.INSTALL'], check=True)
            print(f"ounce_pkgs: {name} {p.get('VERSION', '')} checked and installed ({len(names)} entries)")


if __name__ == '__main__':
    main()
