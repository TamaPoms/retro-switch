#!/bin/bash
# Triforge (Lejiww's C# A Link to the Past) for the Switch 2, in PKForge for Switch 2's Docker image (.github/workflows/triforge.yml),
# with the runtime build_runtime.sh made (unpacked at $RUNTIME, the folder that holds deps/):
#   the game: Triforge at TRIFORGE_REF (pins.sh), its engine with adapt/engine.patch (files read from the host, no
#     archive importer, NuGet's libraries from lib/), the console's program adapt/App (the player's Triforge Switch 2 0.4)
#   the host: PKForge's switch2/ (GPL-3.0) with host/tamadotnet.diff + adapter.h (the player's TamaDotNet), then the 0.4's
#     headers and patch.py (menus, video and rules settings, mods, the HD shader) and Skia left out (Triforge draws without it)
#   the four mods (adapt/Modules) and the ROM converter for Windows (Triforge.RomData, one .exe the PC app runs)
# Out: $OUT/triforge-switch2.zip, for the PC app:
#   switch/Triforge/Triforge.nro, switch/Triforge/mods/*.dll   (for the card)
#   prepare/Triforge.RomData.exe                               (the player's ROM into zelda3_assets.dat, on the PC)
#   pc/Butin.html, pc/Sauvegarde.html                          (the 0.4's offline tools, on the PC)
# No game data: the ROM and zelda3_assets.* stay with the player (checked at the end).
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/pins.sh"
WORK=${WORK:-/tmp/triforge-work}
OUT=${OUT:-$PWD/dist}
RUNTIME=${RUNTIME:?the folder where triforge-runtime.tar.zst was unpacked}
export PKF_DEPS=$RUNTIME/deps PKF_RUNTIME_DIR=$RUNTIME/deps/dotnet_runtime10 PKF_RUNTIME_TFM=net10.0
A=$HERE/adapt
rm -rf "$WORK" && mkdir -p "$WORK" "$OUT"
cd "$WORK"

fetch() {  # fetch <dir> <url> <commit>
    git init -q "$1"
    git -C "$1" fetch -q --depth 1 "$2" "$3" && git -C "$1" checkout -q FETCH_HEAD
}
fetch triforge "$TRIFORGE_REPO" "$TRIFORGE_REF"
fetch pkforge "$PKFORGE_REPO" "$PKFORGE_REF"
short=$(git -C triforge rev-parse --short HEAD)
version=$(sed -n 's:.*<Version>\(.*\)</Version>.*:\1:p' triforge/src/Directory.Build.props | head -1)

# The tree build.sh works in (as the 0.4's compiler.sh lays it out): the projects at the root, switch2/ beside them.
B=$WORK/b
mkdir -p "$B/switch2"
for p in Triforge.Api Triforge.Engine Triforge.Presentation Triforge.Game Triforge.RomData; do cp -r "triforge/src/$p" "$B/"; done
(cd "$B" && patch -p1 -s < "$A/engine.patch")
cp -r "$A/App" "$A/Modules" "$A/Directory.Build.props" "$B/"
cp pkforge/LICENSE "$B/"
cp -r pkforge/switch2/host pkforge/switch2/pkfhost pkforge/switch2/licenses "$B/switch2/"
cp triforge/LICENSE "$B/switch2/licenses/Triforge-LICENSE.txt"
cp triforge/THIRD-PARTY-NOTICES.txt "$B/switch2/licenses/Triforge-NOTICES.txt"

h=$B/switch2/host
(cd "$B" && git apply --whitespace=nowarn "$HERE/host/tamadotnet.diff")
cp "$HERE/host/adapter.h" "$h/source/"
(cd "$A" && python3 shader.py "$h/source/glsl.h")
cp "$A"/dashboard.h "$A"/options.h "$A"/mods.h "$A"/hd.h "$A"/pause.h "$A"/rules.h "$h/source/"
python3 "$A/patch.py" "$h"
# Skia is PKForge's drawing; Triforge's host draws its menus itself, so the archive is not linked (nor built).
sed -i '/libSkiaSharp\.a/d' "$h/Makefile"
grep -q 'TARGET		:=	Triforge' "$h/Makefile"
# The icon the 0.4 left out (it had PKForge's): none, as there; hbmenu shows its default.

# NuGet's libraries, the versions and SHA-256 the 0.4 checks (dependances.py), from nuget.org.
mkdir -p "$B/packages"
while read -r id ver; do
    curl -fsSL --retry 4 -o "$B/packages/$id.nupkg" "https://www.nuget.org/api/v2/package/$id/$ver"
done <<'EOF'
concentus 2.2.2
concentus.oggfile 1.0.7
nlayer 1.16.0
nvorbis 0.10.5
litenetlib 2.1.5
monogame.framework.desktopgl 3.8.6.1
EOF
(cd "$B" && python3 "$A/dependances.py" lib)

# The .nro, in full AOT with the interpreter beside it (the mods' DLLs are loaded at run time).
(cd "$B" && PKF_APP_PROJECT=App/Triforge.csproj sh switch2/host/build.sh aot) 2>&1 | tee "$OUT/build.log" | tail -n 40
test -s "$h/Triforge.nro"

# The mods, against the engine's Triforge.Api (the 0.4's modules.sh).
(cd "$B" && dotnet build Triforge.Api -m:1 -c Release > "$OUT/mods.log" && for m in Sprint Rayon Nage Reserve; do
    dotnet build "Modules/$m/$m.csproj" -m:1 -c Release >> "$OUT/mods.log"
done)

# The converter, one Windows .exe that needs no .NET on the PC.
dotnet publish "$B/Triforge.RomData/Triforge.RomData.csproj" -c Release -r win-x64 --self-contained true \
    -p:PublishSingleFile=true -p:IncludeNativeLibrariesForSelfExtract=true -p:DebugType=none -o "$WORK/romdata" > "$OUT/romdata.log"

pkg=$WORK/pkg
dir=$pkg/switch/Triforge
mkdir -p "$dir/mods" "$pkg/prepare" "$pkg/pc"
cp "$h/Triforge.nro" "$dir/"
for m in Sprint Rayon Nage Reserve; do cp "$B/Modules/$m/bin/Release/net10.0/$m.dll" "$dir/mods/"; done
cp "$WORK/romdata/Triforge.RomData.exe" "$pkg/prepare/"
cp "$A/Butin.html" "$A/Sauvegarde.html" "$pkg/pc/"
cp triforge/LICENSE "$pkg/LICENSE-Triforge.txt"
cp pkforge/LICENSE "$pkg/LICENSE-host-GPL-3.0.txt"
printf 'Triforge %s (%s, %s) for the Switch 2 by Retro Switch (port/triforge), on PKForge for Switch 2 %s\n' \
    "$version" "$short" "$TRIFORGE_REPO" "${PKFORGE_REF:0:7}" > "$dir/VERSION.txt"
bad=$(find "$pkg" -type f \( -iname '*.sfc' -o -iname '*.smc' -o -name 'zelda3_assets*' -o -name 'sram.*' -o -name '*.zspr' -o -name 'link.*' \))
[ -z "$bad" ] || { echo "GAME DATA IN THE PACKAGE:"; echo "$bad"; exit 1; }
(cd "$pkg" && rm -f "$OUT/triforge-switch2.zip" && python3 -m zipfile -c "$OUT/triforge-switch2.zip" switch prepare pc LICENSE-Triforge.txt LICENSE-host-GPL-3.0.txt)
echo "$version-$short" > "$OUT/version"
ls -l "$OUT"
