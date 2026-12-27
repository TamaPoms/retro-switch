#!/usr/bin/env bash
# NX2 BreRun (byizmysh/nx2-brerun, GPL-2.0), its Switch 2 build (no Switch 1 support: that part's sources aren't public), with
# Retro Switch's cheats added (port/brerun/apply.py). Run by .github/workflows/brerun.yml in devkitPro's devkitA64 image with
# ouncebrew's ounce-devkit; writes the .nro to $OUT (default: dist/).
#
#   BRERUN_REF   the BreRun tag built (v1.2)
#   PLAIN=1      BreRun as it is, without the cheats (to check the build itself)
set -euo pipefail
here=$(cd -- "$(dirname -- "$0")" && pwd)
work=${WORK:-$PWD/work}
out=${OUT:-$PWD/dist}
ref=${BRERUN_REF:-v1.2}
mkdir -p "$work" "$out"
cd "$work"

fetch() {  # repo ref folder
    [[ -d $3 ]] || git clone -q --depth 1 --branch "$2" "https://github.com/$1" "$3"
}
fetch byizmysh/nx2-brerun "$ref" brerun
fetch Olmectron/nx2-relink v0.1.12 nx2-relink
fetch facebook/zstd v1.5.7 zstd
fetch nothings/stb master stb

toolchain="$DEVKITPRO/devkitA64/bin/aarch64-none-elf"
if [[ ! -f zstd/lib/libzstd.a ]]; then
    make -s -C zstd/lib libzstd.a CC="$toolchain-gcc" AR="$toolchain-ar" \
        CFLAGS="-O2 -march=armv8-a+crc+crypto -mtune=cortex-a57 -mtp=soft -fPIE" \
        ZSTD_LIB_COMPRESSION=0 ZSTD_NO_ASM=1 ZSTD_LEGACY_SUPPORT=0
fi

if [[ ${PLAIN:-0} != 1 ]]; then
    python3 "$here/apply.py" "$work/brerun"
fi

export NX2_RELINK_SOURCE="$work/nx2-relink"
export IZ2S_ZSTD_INCLUDE="$work/zstd/lib" IZ2S_ZSTD_LIB="$work/zstd/lib/libzstd.a"
export IZ2S_STB_INCLUDE="$work/stb" IZ2S_PYTHON=python3
export IZ2S_UI_FONT=${IZ2S_UI_FONT:-/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf}
export IZ2S_REGULAR_FONT=${IZ2S_REGULAR_FONT:-/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf}
export IZ2S_CJK_FONT=${IZ2S_CJK_FONT:-/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc}
cd brerun
# (Debian 12's Python 3.11.2 has no tarfile filters: BreRun's pinned libarchive archive is checked by its SHA-256 before it's opened)
python3 -c 'import tarfile; tarfile.data_filter' 2>/dev/null || sed -i "s/,filter='data'//" tools/build_mod_archive.py
./build.sh --release "$out"
ls -la "$out"
