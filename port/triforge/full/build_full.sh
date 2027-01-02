#!/bin/bash
# The real Triforge for the Switch 2: the game program of src/Triforge (Triforge.Switch2/), in PKForge for Switch 2's image on the
# runtime of ../build_runtime.sh, with MonoGame's content built on Windows (.github/workflows/triforge-full.yml, at $CONTENT):
#   Triforge at TRIFORGE_REF (../pins.sh), net10.0 (the console's .NET), unchanged otherwise
#   the host made MonoGame's by host.py; native_stubs.c for the SDL2 and OpenAL functions the game names that the libraries lack
# Out: $OUT/triforge-full-switch2.zip, for the card (switch/Triforge/Triforge.nro) and the PC (prepare/Triforge.RomData.exe).
# No game data: the ROM and zelda3_assets.* stay with the player (checked at the end).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
T=$(dirname "$HERE")
(HERE=$T; . "$T/pins.sh"; declare -p TRIFORGE_REPO TRIFORGE_REF PKFORGE_REPO PKFORGE_REF) > /tmp/full-pins.sh
. /tmp/full-pins.sh
WORK=${WORK:-/tmp/full-work}
OUT=${OUT:-$PWD/dist}
RUNTIME=${RUNTIME:?the folder where triforge-runtime.tar.zst was unpacked}
CONTENT=${CONTENT:?the folder of the content built by the MonoGame pipeline}
export PKF_DEPS=$RUNTIME/deps PKF_RUNTIME_DIR=$RUNTIME/deps/dotnet_runtime10 PKF_RUNTIME_TFM=net10.0
rm -rf "$WORK" && mkdir -p "$WORK" "$OUT"
cd "$WORK"

dkp-pacman -S --needed --noconfirm switch-sdl2 switch-openal-soft > /dev/null
lib=$DEVKITPRO/portlibs/switch/lib

fetch() {  # fetch <dir> <url> <commit>
    git init -q "$1"
    git -C "$1" fetch -q --depth 1 "$2" "$3" && git -C "$1" checkout -q FETCH_HEAD
}
fetch triforge "$TRIFORGE_REPO" "$TRIFORGE_REF"
fetch pkforge "$PKFORGE_REPO" "$PKFORGE_REF"
short=$(git -C triforge rev-parse --short HEAD)
version=$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' triforge/src/Directory.Build.props | head -1)

# The tree build.sh works in: the repository root (LICENSE, switch2/) with the game's src/ in it.
B=$WORK/triforge
sed -i 's:<TargetFramework>net9.0</TargetFramework>:<TargetFramework>net10.0</TargetFramework>:' "$B/src/Directory.Build.props"
# the code warmup (Host/CodeWarmup.cs) off: it readies every method for a JIT the console hasn't (AOT or interpreted there),
# on 4 threads, and a mod naming an assembly that isn't there stopped the game from it (Program.cs sets TRIFORGE_NO_WARMUP)
python3 "$HERE/ui_words.py" "$B/src"
warm="$B/src/Triforge/Host/CodeWarmup.cs"
grep -q 'if (OperatingSystem.IsAndroid())   // (its code is made ready when the app is built)' "$warm"
sed -i 's:if (OperatingSystem.IsAndroid())   // (its code is made ready when the app is built):if (OperatingSystem.IsAndroid() || Environment.GetEnvironmentVariable("TRIFORGE_NO_WARMUP") != null):' "$warm"
cp -r "$HERE/Triforge.Switch2" "$B/src/"
mkdir -p "$B/src/Triforge.Switch2/ContentBuilt"
cp -r "$CONTENT"/. "$B/src/Triforge.Switch2/ContentBuilt/"
find "$B/src/Triforge.Switch2/ContentBuilt" -type f | head -40
mkdir -p "$B/switch2"
cp -r pkforge/switch2/host pkforge/switch2/pkfhost pkforge/switch2/licenses "$B/switch2/"
cp "$B/LICENSE" "$B/switch2/licenses/Triforge-LICENSE.txt"
cp "$B/THIRD-PARTY-NOTICES.txt" "$B/switch2/licenses/Triforge-NOTICES.txt"
cp pkforge/LICENSE "$B/switch2/licenses/PKForge-Switch2-GPL-3.0.txt"

h=$B/switch2/host
python3 "$HERE/host.py" "$h" Triforge
# MonoGame's library, as the game's build restored it (its names are what mg_syms.h looks up)
dotnet restore "$B/src/Triforge.Switch2/Triforge.csproj" > "$OUT/restore.log"
mg=$(find "$HOME/.nuget/packages/monogame.framework.desktopgl" -path '*lib/net8.0/MonoGame.Framework.dll' | sort | tail -1)
echo "MonoGame: $mg"
python3 "$HERE/mg_syms.py" "$mg" "$lib/libSDL2.a" "$lib/libopenal.a" aarch64-none-elf-nm > "$h/source/mg_syms.h"
python3 "$HERE/native_stubs.py" "$B/src" "$lib/libSDL2.a" "$lib/libopenal.a" aarch64-none-elf-nm > "$h/source/native_stubs.c"

# the catalogue's mods: what they use of the framework and of MonoGame kept by the trimming (mod_dlls.py); without them, still a game
if python3 "$HERE/mod_dlls.py" "$B/mod-dlls"; then export RS_MOD_DLLS="$B/mod-dlls"; cat "$B/mod-dlls/mods.txt"; else echo "the catalogue's mods left out"; fi
if ! (cd "$B" && PKF_APP_PROJECT=src/Triforge.Switch2/Triforge.csproj sh switch2/host/build.sh aot) > "$OUT/build.log" 2>&1; then
    tail -n 30 "$OUT/build.log"
    for f in "$h"/build/*.log; do echo "== $f"; grep -E -i "error|fail|undefined|exception" "$f" | head -n 40; tail -n 15 "$f"; done
    exit 1
fi
grep "mods kept in view" "$OUT/build.log" || true
tail -n 20 "$OUT/build.log"
test -s "$h/Triforge.nro"
du -sh "$h/build/romfs"; ls "$h/build/romfs" | head -40

# The converter, one Windows .exe that needs no .NET on the PC : the game's Triforge.RomData
# (a library the launcher uses) made a program by the 0.4's Program.cs (RomData/: the ROM, then the folder of the data).
cp "$HERE/RomData/Program.cs" "$B/src/Triforge.RomData/Program.cs"
sed -i 's:<TargetFramework>:<OutputType>Exe</OutputType><TargetFramework>:' "$B/src/Triforge.RomData/Triforge.RomData.csproj"
dotnet publish "$B/src/Triforge.RomData/Triforge.RomData.csproj" -c Release -r win-x64 --self-contained true \
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:DebugType=none -o "$WORK/romdata" > "$OUT/romdata.log" \
    || { grep -E "error" "$OUT/romdata.log" | head -20; exit 1; }

pkg=$WORK/pkg
dir=$pkg/switch/Triforge
mkdir -p "$dir" "$pkg/prepare"
cp "$h/Triforge.nro" "$dir/"
cp "$WORK/romdata/Triforge.RomData.exe" "$pkg/prepare/"
cp "$B/LICENSE" "$pkg/LICENSE-Triforge.txt"
cp pkforge/LICENSE "$pkg/LICENSE-host-GPL-3.0.txt"
printf 'Triforge %s (%s, %s), the game program, for the Switch 2 by Retro Switch (port/triforge/full), on PKForge for Switch 2 %s\n' \
    "$version" "$short" "$TRIFORGE_REPO" "${PKFORGE_REF:0:7}" > "$dir/VERSION.txt"
bad=$(find "$pkg" -type f \( -iname '*.sfc' -o -iname '*.smc' -o -name 'zelda3_assets*' -o -name 'sram.*' \))
[ -z "$bad" ] || { echo "GAME DATA IN THE PACKAGE:"; echo "$bad"; exit 1; }
(cd "$pkg" && rm -f "$OUT/triforge-full-switch2.zip" && python3 -m zipfile -c "$OUT/triforge-full-switch2.zip" switch prepare LICENSE-Triforge.txt LICENSE-host-GPL-3.0.txt)
echo "$version-$short" > "$OUT/version"
ls -l "$OUT"
