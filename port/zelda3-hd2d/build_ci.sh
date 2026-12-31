#!/bin/bash
# Zelda 3 HD-2D for the Switch 2, in devkitPro's image with ounce-devkit (.github/workflows/zelda3-hd2d.yml):
# its source at the commit below, Retro Switch's changes (apply.py), the NRO; then the package the PC app installs from:
#   switch/zelda3-hd2d/zelda3-hd2d.nro, default/zelda3.ini   (for the card)
#   switch/zelda3-hd2d/prepare/   the game's own tools that make zelda3_assets.dat from the player's ROM, run on the PC (hd2d/prepare.py)
# No game data: the ROM, zelda3_assets.dat and anything made from them stay with the player (checked at the end).
set -euo pipefail
REPO=${ZELDA3_REPO:-https://github.com/promptnpray/zelda-a-link-to-the-past-3d-remaster}
REF=${ZELDA3_REF:-1f128999634427247bd2466d6f38e7319d81bf14}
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
dir=$pkg/switch/zelda3-hd2d
mkdir -p "$dir/default" "$dir/prepare/hd2d" "$dir/prepare/assets" "$dir/prepare/other"
cp zelda3-hd2d.nro "$dir/"
sed -e 's/^Fullscreen = 0/Fullscreen = 1/' zelda3.ini > "$dir/default/zelda3.ini"
cp hd2d/prepare.py "$dir/prepare/hd2d/"
cp assets/*.py assets/palette_usage.bin "$dir/prepare/assets/"
cp other/3x5_font.png "$dir/prepare/other/"
cp requirements.txt "$dir/prepare/"
cp LICENSE.txt "$dir/LICENSE-zelda3.txt"
printf 'Zelda 3 HD-2D %s (%s), for the Switch 2 by Retro Switch (port/zelda3-hd2d)\n' "$short" "$REPO" > "$dir/VERSION.txt"
bad=$(find "$pkg" -type f \( -iname '*.sfc' -o -iname '*.smc' -o -name 'zelda3_assets*' -o -name 'zelda3_language*' -o -name '*.sav' -o -name '*.pcm' -o -name '*.brr' -o -name '*.spc' -o -name '*.yaml' \))
[ -z "$bad" ] || { echo "GAME DATA IN THE PACKAGE:"; echo "$bad"; exit 1; }
(cd "$pkg" && rm -f "$OUT/zelda3-hd2d-switch2.zip" && python3 -m zipfile -c "$OUT/zelda3-hd2d-switch2.zip" switch)
echo "$short" > "$OUT/version"
ls -l "$OUT"
