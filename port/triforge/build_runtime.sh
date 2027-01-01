#!/bin/bash
# The .NET 10 (Mono) that Triforge runs on, on the Switch 2: PKForge for Switch 2's build of it (silver115, GPL-3.0,
# switch2/runtime/), run in that project's own Docker image (.github/workflows/triforge.yml builds it):
#   dotnet/runtime v10.0.15 + PKForge's net10/ series (exelix11/mono-nx's libnx port, then the Switch 2 commits)
#   + host/runtime-jumptable.diff: in full AOT a switch's jump table is data, not code (the fix of the player's TamaDotNet 0.6.1)
#   ICU from exelix11/mono-nx
# Out: $OUT/triforge-runtime.tar.zst, only what build_ci.sh links and runs (the static libraries, the framework,
# ILLink, mono-aot-cross, ICU), laid out as PKForge's Makefile expects under PKF_DEPS and PKF_RUNTIME_DIR.
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/pins.sh"
WORK=${WORK:-/tmp/triforge-runtime}
OUT=${OUT:-$PWD/dist}
mkdir -p "$WORK" "$OUT"
cd "$WORK"

fetch() {  # fetch <dir> <url> <commit or tag>
    rm -rf "$1" && git init -q "$1"
    git -C "$1" fetch -q --depth 1 "$2" "$3" && git -C "$1" checkout -q FETCH_HEAD
}
fetch pkforge "$PKFORGE_REPO" "$PKFORGE_REF"
fetch deps/mono-nx "$MONONX_REPO" "$MONONX_REF"
fetch deps/dotnet_runtime10 "$RUNTIME_REPO" "$RUNTIME_REF"

rt=$WORK/deps/dotnet_runtime10
git -C "$rt" -c user.name="Retro Switch" -c user.email="noreply@anthropic.com" am -q --keep-cr "$WORK"/pkforge/switch2/runtime/patches/net10/*.patch
git -C "$rt" apply "$HERE/host/runtime-jumptable.diff"
grep -q 'td_data_table = TRUE' "$rt/src/mono/mono/mini/mini-runtime.c"

PKF_DEPS=$WORK/deps PKF_RUNTIME_DIR=$rt PKF_RUNTIME_TFM=net10.0 sh pkforge/switch2/runtime/build-mono.sh

command -v zstd > /dev/null || { apt-get update -qq && apt-get install -y -qq zstd > /dev/null; }
a=deps/dotnet_runtime10/artifacts
tar -C "$WORK" -cf - \
    $a/bin/mono/libnx.arm64.Release \
    $a/bin/runtime/net10.0-libnx-Release-arm64 \
    $a/bin/native/net10.0-libnx-Release-arm64 \
    $a/obj/mono/libnx.arm64.Release/out/lib \
    $a/obj/mono/libnx.arm64.Release/mono/mini/libmono-component-debugger-static.a \
    $a/bin/Mono.Linker/Release/net10.0 \
    $a/bin/mono/linux.x64.Release/cross \
    deps/mono-nx/icu/libnx \
    | zstd -q -T0 -10 -o "$OUT/triforge-runtime.tar.zst"
echo "$RUNTIME_KEY" > "$OUT/runtime-key"
ls -lh "$OUT"
