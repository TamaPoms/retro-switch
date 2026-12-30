#!/bin/bash
# Zelda 3 HD-2D for the Switch 2, in devkitPro's image with ounce-devkit (.github/workflows/zelda3-hd2d.yml):
# its source at the commit below, Retro Switch's changes (apply.py), the NRO; then the package the PC app installs from:
#   switch/zelda3-hd2d/zelda3-hd2d.nro, zelda3.ini   (for the card)
#   prepare/   the game's own tools that make zelda3_assets.dat from the player's ROM, on the PC (hd2d/prepare.py)
# No game data: the ROM, zelda3_assets.dat and anything made from them stay with the player (checked at the end).
set -euo pipefail
REPO=${ZELDA3_REPO:-https://github.com/promptnpray/zelda-a-link-to-the-past-3d-remaster}
REF=${ZELDA3_REF:-f568ee6e2657519d42d7e8d40b223e7bf1d5f34d}
HERE=$(cd "$(dirname "$0")" && pwd)
WORK=${WORK:-/tmp/zelda3-work}
OUT=${OUT:-$PWD/dist}
export DEVKITPRO=${DEVKITPRO:-/opt/devkitpro}
export PATH=$DEVKITPRO/devkitA64/bin:$DEVKITPRO/tools/bin:$PATH

rm -rf "$WORK" && mkdir -p "$WORK" "$OUT"
git init -q "$WORK/src" && cd "$WORK/src"
git remote add origin "$REPO"
git fetch -q --depth 1 origin "$REF" && git checkout -q FETCH_HEAD
python3 "$HERE/apply.py" .
short=$(git rev-parse --short HEAD)
make -f "$HERE/Makefile" -j"$(nproc)" APP_VERSION="$short" 2>&1 | tee "$OUT/build.log" | grep -E "error|warning: implicit|undefined reference" || true
test -f zelda3-hd2d.nro

pkg=$WORK/pkg
mkdir -p "$pkg/switch/zelda3-hd2d" "$pkg/prepare/hd2d" "$pkg/prepare/assets" "$pkg/prepare/other"
cp zelda3-hd2d.nro "$pkg/switch/zelda3-hd2d/"
sed -e 's/^Fullscreen = 0/Fullscreen = 1/' zelda3.ini > "$pkg/switch/zelda3-hd2d/zelda3.ini"
cp hd2d/prepare.py "$pkg/prepare/hd2d/"
cp assets/*.py assets/palette_usage.bin "$pkg/prepare/assets/"
cp other/3x5_font.png "$pkg/prepare/other/"
cp requirements.txt "$pkg/prepare/"
cp LICENSE.txt "$pkg/LICENSE-zelda3.txt"
printf 'Zelda 3 HD-2D %s (%s), for the Switch 2 by Retro Switch (port/zelda3-hd2d)\n' "$short" "$REPO" > "$pkg/VERSION.txt"
bad=$(find "$pkg" -type f \( -iname '*.sfc' -o -iname '*.smc' -o -name 'zelda3_assets*' -o -name 'zelda3_language*' -o -name '*.sav' -o -name '*.pcm' -o -name '*.brr' -o -name '*.spc' -o -name '*.yaml' \))
[ -z "$bad" ] || { echo "GAME DATA IN THE PACKAGE:"; echo "$bad"; exit 1; }
(cd "$pkg" && rm -f "$OUT/zelda3-hd2d-switch2.zip" && python3 -m zipfile -c "$OUT/zelda3-hd2d-switch2.zip" switch prepare LICENSE-zelda3.txt VERSION.txt)
echo "$short" > "$OUT/version"
ls -l "$OUT"
