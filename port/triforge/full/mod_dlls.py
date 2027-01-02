"""The DLLs of the mods of Triforge's catalogue (github.com/Lejiww/Triforge-mods), newest version of each, for the trimmer to keep.
The framework of the console's build is trimmed to what the game uses; a mod calling anything else would stop on a missing method.
Given to ILLink as roots (build.sh, as host.py makes it), what they use of the framework stays; they aren't put in the NRO, the
game loads them from its Mods folder, interpreted.
Usage: mod_dlls.py <out dir>: <out>/<mod id>/<name>.dll, and <out>/mods.txt (id version, one a line)."""
import hashlib
import io
import json
import os
import sys
import urllib.request
import zipfile

CATALOG = 'https://raw.githubusercontent.com/Lejiww/Triforge-mods/main/index.json'
UA = {'User-Agent': 'retro-switch-build'}


def get(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=120) as r:
                return r.read()
        except OSError as e:
            err = e
    raise err


def main(out):
    os.makedirs(out, exist_ok=True)
    mods = json.loads(get(CATALOG))['mods']
    done = []
    for m in mods:
        v = (m.get('versions') or [None])[0]
        if not v:
            continue
        try:
            data = get(v['url'])
        except OSError as e:
            print(f"mod_dlls: {m['id']} {v['version']} not downloaded ({e}): left out", file=sys.stderr)
            continue
        if v.get('sha256') and hashlib.sha256(data).hexdigest() != v['sha256']:
            print(f"mod_dlls: {m['id']} {v['version']}: not the catalogue's SHA-256, left out", file=sys.stderr)
            continue
        d = os.path.join(out, m['id'])
        os.makedirs(d, exist_ok=True)
        n = 0
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for info in z.infolist():
                name = os.path.basename(info.filename)
                if name.lower().endswith('.dll') and not info.is_dir():
                    with open(os.path.join(d, name), 'wb') as f:
                        f.write(z.read(info))
                    n += 1
        done.append(f"{m['id']} {v['version']} ({n} dll)")
    with open(os.path.join(out, 'mods.txt'), 'w') as f:
        f.write('\n'.join(done) + '\n')
    print(f'mod_dlls: {len(done)} mods', file=sys.stderr)


if __name__ == '__main__':
    main(sys.argv[1])
