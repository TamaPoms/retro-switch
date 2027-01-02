#!/bin/bash
# The MonoGame test for the Switch 2 (MgTest/), in PKForge for Switch 2's image on the runtime of ../build_runtime.sh
# (.github/workflows/triforge-full.yml): the host made MonoGame's by host.py, SDL2, OpenGL and OpenAL linked in.
# Out: $OUT/mgtest.zip (switch/MgTest/MgTest.nro).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(dirname "$HERE")
(HERE=$T; . "$T/pins.sh"; declare -p PKFORGE_REPO PKFORGE_REF) > /tmp/mgtest-pins.sh
. /tmp/mgtest-pins.sh
WORK=${WORK:-/tmp/mgtest-work}
OUT=${OUT:-$PWD/dist}
RUNTIME=${RUNTIME:?the folder where triforge-runtime.tar.zst was unpacked}
export PKF_DEPS=$RUNTIME/deps PKF_RUNTIME_DIR=$RUNTIME/deps/dotnet_runtime10 PKF_RUNTIME_TFM=net10.0
rm -rf "$WORK" && mkdir -p "$WORK" "$OUT"
cd "$WORK"

dkp-pacman -S --needed --noconfirm switch-sdl2 switch-openal-soft > /dev/null
lib=$DEVKITPRO/portlibs/switch/lib
ls -l "$lib/libSDL2.a" "$lib/libopenal.a"

git init -q pkforge
git -C pkforge fetch -q --depth 1 "$PKFORGE_REPO" "$PKFORGE_REF" && git -C pkforge checkout -q FETCH_HEAD

B=$WORK/b
mkdir -p "$B/switch2" "$B/lib"
cp -r "$HERE/MgTest" "$B/"
cp pkforge/LICENSE "$B/"
cp -r pkforge/switch2/host pkforge/switch2/pkfhost pkforge/switch2/licenses "$B/switch2/"
curl -fsSL --retry 4 -o mg.nupkg https://www.nuget.org/api/v2/package/monogame.framework.desktopgl/3.8.6.1
echo "c255521cbd47b87c786208b4a6c9d857d40d7fdff5967ff3279c7737a1a638db  mg.nupkg" | sha256sum -c -
python3 -c "import zipfile; open('$B/lib/MonoGame.Framework.dll','wb').write(zipfile.ZipFile('mg.nupkg').read('lib/net8.0/MonoGame.Framework.dll'))"

h=$B/switch2/host
python3 "$HERE/host.py" "$h" MgTest
python3 "$HERE/mg_syms.py" "$B/lib/MonoGame.Framework.dll" "$lib/libSDL2.a" "$lib/libopenal.a" aarch64-none-elf-nm > "$h/source/mg_syms.h"

if ! (cd "$B" && PKF_APP_PROJECT=MgTest/MgTest.csproj sh switch2/host/build.sh aot) > "$OUT/build.log" 2>&1; then
    tail -n 30 "$OUT/build.log"
    for f in "$h"/build/*.log; do echo "== $f"; grep -E -i "error|fail|undefined|exception" "$f" | head -n 40; tail -n 15 "$f"; done
    exit 1
fi
tail -n 20 "$OUT/build.log"
test -s "$h/MgTest.nro"
mkdir -p "$WORK/pkg/switch/MgTest"
cp "$h/MgTest.nro" "$WORK/pkg/switch/MgTest/"
(cd "$WORK/pkg" && rm -f "$OUT/mgtest.zip" && python3 -m zipfile -c "$OUT/mgtest.zip" switch)
ls -l "$OUT"
