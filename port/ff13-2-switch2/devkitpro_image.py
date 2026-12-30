#!/usr/bin/env python3
"""devkitPro (devkitA64, libnx, the Switch tools and libraries) from devkitPro's own Docker image, without Docker: for a PC where
apt.devkitpro.org does not answer (it refuses some networks). The image devkitpro/devkita64 on Docker Hub is what devkitPro
publishes for builds like this one; its layers are read from the registry, each checked against its SHA-256, and only their
opt/devkitpro/ is written, into <root>/opt/devkitpro.

    python3 -I devkitpro_image.py [<root>, default /] [<image>, default devkitpro/devkita64:latest]"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request

UA = {'User-Agent': 'retro-switch-ff13-2-switch2'}
INDEX = ', '.join(['application/vnd.oci.image.index.v1+json', 'application/vnd.docker.distribution.manifest.list.v2+json',
                   'application/vnd.oci.image.manifest.v1+json', 'application/vnd.docker.distribution.manifest.v2+json'])


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def get(url, headers, follow=True):
    """the answer; a redirect (a blob's place on the registry's CDN) followed without the registry's token"""
    opener = urllib.request.build_opener(NoRedirect)
    try:
        return opener.open(urllib.request.Request(url, headers={**UA, **headers}), timeout=120)
    except urllib.error.HTTPError as e:
        if follow and e.code in (301, 302, 303, 307, 308) and e.headers.get('Location'):
            return urllib.request.urlopen(urllib.request.Request(e.headers['Location'], headers=UA), timeout=120)
        raise


def main():
    root = sys.argv[1] if len(sys.argv) > 1 else '/'
    image = sys.argv[2] if len(sys.argv) > 2 else 'devkitpro/devkita64:latest'
    repo, tag = image.rsplit(':', 1)
    with get(f'https://auth.docker.io/token?service=registry.docker.io&scope=repository:{repo}:pull', {}) as r:
        token = json.load(r)['token']
    auth = {'Authorization': 'Bearer ' + token}
    reg = f'https://registry-1.docker.io/v2/{repo}'
    with get(f'{reg}/manifests/{tag}', {**auth, 'Accept': INDEX}) as r:
        man = json.load(r)
    if 'manifests' in man:  # (an index: the linux/amd64 image)
        pick = next((m for m in man['manifests'] if m.get('platform', {}).get('os') == 'linux'
                     and m.get('platform', {}).get('architecture') == 'amd64'), None)
        if not pick:
            sys.exit(f'devkitpro_image: no linux/amd64 image in {image}')
        with get(f"{reg}/manifests/{pick['digest']}", {**auth, 'Accept': INDEX}) as r:
            man = json.load(r)
    layers = man.get('layers') or []
    if not layers:
        sys.exit(f'devkitpro_image: no layers in {image}')
    total = sum(l.get('size', 0) for l in layers)
    print(f'devkitpro_image: {image}, {len(layers)} layers, {total / 1e6:.0f} MB', flush=True)
    dest = os.path.realpath(root)
    written = 0
    with tempfile.TemporaryDirectory() as tmp:
        for k, layer in enumerate(layers, 1):
            digest = layer['digest']
            algo, want = digest.split(':', 1)
            path = os.path.join(tmp, 'layer')
            h = hashlib.new(algo)
            with get(f'{reg}/blobs/{digest}', auth) as r, open(path, 'wb') as f:
                for b in iter(lambda: r.read(1 << 20), b''):
                    h.update(b)
                    f.write(b)
            if h.hexdigest() != want:
                sys.exit(f'devkitpro_image: layer {k} does not have its SHA-256 ({digest})')
            kind = layer.get('mediaType', '')
            if 'zstd' in kind:  # (an OCI layer in zstd: made a plain tar first)
                subprocess.run(['zstd', '-d', '-q', '-f', path, '-o', path + '.tar'], check=True)
                os.replace(path + '.tar', path)
            with tarfile.open(path) as t:
                members = []
                for m in t:
                    name = m.name.lstrip('./')
                    base = os.path.basename(name)
                    if not name.startswith('opt/devkitpro/') and name != 'opt/devkitpro':
                        continue
                    if base.startswith('.wh.'):  # (a file the layer removes)
                        gone = os.path.join(dest, os.path.dirname(name), base[4:])
                        if base != '.wh..wh..opq' and os.path.lexists(gone):
                            shutil.rmtree(gone) if os.path.isdir(gone) and not os.path.islink(gone) else os.remove(gone)
                        continue
                    m.name = name
                    members.append(m)
                try:
                    t.extractall(dest, members=members, filter='tar')
                except TypeError:  # (a Python without extraction filters)
                    t.extractall(dest, members=members)
                written += len(members)
            os.remove(path)
            print(f'devkitpro_image: layer {k}/{len(layers)} ({layer.get("size", 0) / 1e6:.0f} MB) checked, {len(members)} files', flush=True)
    gcc = os.path.join(dest, 'opt/devkitpro/devkitA64/bin/aarch64-none-elf-gcc')
    if not os.access(gcc, os.X_OK):
        sys.exit(f'devkitpro_image: no devkitA64 in {image} ({written} files written)')
    print(f'devkitpro_image: devkitPro in {os.path.join(dest, "opt/devkitpro")}')


if __name__ == '__main__':
    main()
