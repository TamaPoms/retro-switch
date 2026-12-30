#!/usr/bin/env bash
# Final Fantasy XIII-2 (Xbox 360) for the Nintendo Switch 2 (kaiHEN), built on your PC under WSL (Ubuntu 24.04) from YOUR OWN game files.
#
# fnxf_xiii-2 (recomp-nx, GPL-3.0) is the static recompilation of the game for the Switch 1. Gungnir (RAM-1EL, GPL-3.0) put
# its twin, fnxf_xiii (FF XIII), on the Switch 2: the same base, with a Switch 2 layer (kaiHEN's memory, six cores, drako3d and
# uam2rt for the GPU, libounce). ff13-2-switch2.patch is that layer applied to fnxf_xiii-2 (commit 447c959), by Retro Switch.
#
#   bash build.sh all GAME=/mnt/e/ff13-2        everything, in order (each stage skips what is already done)
#   bash build.sh setup                          the tools (apt, devkitPro + ounce-devkit, Rust): asks for your password (sudo)
#   bash build.sh deps                           drakotools, drako3d 0.5.1 and uam2rt (patched as Gungnir does), glslang for the console
#   bash build.sh source                         fnxf_xiii-2 at 447c959, with the patch
#   bash build.sh check ISO=<disc.iso> TU=<folder>  only checks your files (Title ID, Media ID, version): see game_files.py
#   bash build.sh codegen GAME=<folder>          the game's code generated from your xex/xexp files (about 20-40 minutes)
#                 (or ISO=<disc.iso> TU=<the title update's package, tu0000000b_00000000, or its files>: taken out, checked)
#   bash build.sh build                          the Switch 2 build (an hour or more the first time)
#   bash build.sh pack                           out/sd/switch/fnxf_xiii-2/: what goes on the SD card (fnxf_xiii-2.nro ...)
#
# GAME: the folder with default.xex, z0070.xex, z0130.xex, z0160.xex, z0161.xex from YOUR disc and the five .xexp of the game's
# Title Update 6 (default.xexp, z0070.xexp ...). Title ID 53510806, Media ID 02E81F15, version 0.0.6.11. Windows' E:\ff13-2 is
# /mnt/e/ff13-2 here. Nothing of the game ever leaves your PC: the code made from it is only in your NRO.
#
# WORK (default ~/ff13-2-switch2) holds everything this script makes. JOBS: compile jobs (default: every core).
set -euo pipefail

here=$(cd -- "$(dirname -- "$0")" && pwd)
for a in "$@"; do case $a in *=*) export "${a?}";; esac; done
WORK=${WORK:-$HOME/ff13-2-switch2}
JOBS=${JOBS:-$(nproc)}
DEVKITPRO=${DEVKITPRO:-/opt/devkitpro}
export DEVKITPRO DEVKITA64=$DEVKITPRO/devkitA64
FNXF2_COMMIT=447c959                       # recomp-nx/fnxf_xiii-2, 2026-12-19 (« Kernel copy done by GPU + optimizations »)
GUNGNIR_COMMIT=cae9cae                     # RAM-1EL/gungnir 0.1.2: its two patches to ouncebrew's libraries
MURASAMA_COMMIT=22b6c3852adb539ae8ba9eb2ebd8eeffddeed0b9  # RAM-1EL/murasama: its shaderkit builds glslang for the console
DRAKO3D_TAG=0.5.1
UAM2_COMMIT=52555241e19093ba013bf54f9392ac90f6be7849
RUST_VERSION=1.98.1
SRC=$WORK/fnxf_xiii-2                       # (the patch's switch2/drako links point to ../drako-prefix, beside it)
PREFIX=$WORK/drako-prefix/dk/opt/devkitpro  # drako3d and uam2rt, installed here rather than into devkitPro
GLSLANG=$WORK/murasama/out/shaderkit-switch2/prefix
mkdir -p "$WORK"
export DEBIAN_FRONTEND=noninteractive
export PATH="$WORK/venv/bin:$HOME/.cargo/bin:$DEVKITPRO/tools/bin:$PATH"

say() { printf '\n\033[1m== %s\033[0m\n' "$*"; }
die() { printf '\033[31mbuild.sh: %s\033[0m\n' "$*" >&2; exit 1; }
clone() {  # url folder commit-or-tag ("-": the repository's default branch, as cloned)
    if [[ ! -d $2/.git ]]; then git clone -q "$1" "$2"; fi
    [[ $3 == - ]] && return
    git -C "$2" fetch -q --tags origin 2>/dev/null || true
    git -C "$2" -c advice.detachedHead=false checkout -q "$3"
}
sudo_() { if [[ $(id -u) == 0 ]]; then "$@"; else sudo "$@"; fi; }

setup() {
    say "apt: compilers and tools"
    sudo_ apt-get update -qq
    sudo_ apt-get install -y -qq build-essential git curl wget ca-certificates cmake ninja-build pkg-config python3 python3-venv \
        python3-pip flex bison zstd zlib1g-dev libzstd-dev libdrm-dev libexpat1-dev zip unzip lsb-release software-properties-common gnupg
    if ! command -v clang-20 >/dev/null; then
        say "clang 20 (apt.llvm.org)"
        wget -qO /tmp/llvm.sh https://apt.llvm.org/llvm.sh
        sudo_ bash /tmp/llvm.sh 20
    fi
    sudo_ apt-get install -y -qq libclang-20-dev 2>/dev/null || true
    say "Python: meson and mako (in $WORK/venv)"
    [[ -x $WORK/venv/bin/python ]] || python3 -m venv "$WORK/venv"
    "$WORK/venv/bin/pip" install -q --upgrade 'meson>=1.7' mako packaging pyyaml
    if [[ ! -x $DEVKITA64/bin/aarch64-none-elf-gcc ]]; then
        say "devkitPro (devkitA64, libnx, the Switch tools)"
        if ! command -v dkp-pacman >/dev/null; then
            if wget -qO /tmp/install-devkitpro-pacman https://apt.devkitpro.org/install-devkitpro-pacman; then
                chmod +x /tmp/install-devkitpro-pacman
                # (its apt-get install asks « Do you want to continue? [Y/n] »: answered here, an app's build has no keyboard)
                printf 'y\ny\ny\ny\n' | sudo_ /tmp/install-devkitpro-pacman
            fi
        fi
        if command -v dkp-pacman >/dev/null && sudo_ dkp-pacman -Sy --needed --noconfirm switch-dev switch-zlib switch-zstd; then
            :
        else
            # (apt.devkitpro.org refuses some networks: devkitPro from its own Docker image, devkitpro/devkita64, read here
            # without Docker, each layer checked)
            echo "devkitPro's own servers did not answer: devkitPro from its Docker image (devkitpro/devkita64, about 1 GB)"
            sudo_ python3 -I "$here/devkitpro_image.py" /
        fi
    fi
    if [[ ! -f $DEVKITPRO/libounce/switch.specs ]]; then
        say "ounce-devkit (libounce, for kaiHEN)"
        if command -v dkp-pacman >/dev/null; then
            clone https://github.com/ouncebrew/ounce-devkit.git "$WORK/ounce-devkit" -
            (cd "$WORK/ounce-devkit" && sh install.sh) || sudo_ python3 -I "$here/ounce_pkgs.py" /
        else  # (devkitPro from its image has no pacman: ounce-devkit's packages from pkg.ouncebrew.org, each checked)
            sudo_ python3 -I "$here/ounce_pkgs.py" /
        fi
    fi
    if ! command -v rustup >/dev/null; then
        say "Rust (rustup)"
        curl -sSf https://sh.rustup.rs | sh -s -- -y --default-toolchain none --profile minimal
    fi
    rustup toolchain install "$RUST_VERSION" --profile minimal --component rust-src
    command -v bindgen >/dev/null || cargo install -q bindgen-cli
    command -v cbindgen >/dev/null || cargo install -q cbindgen
    say "tools ready"
}

deps() {
    [[ -f $DEVKITPRO/libounce/switch.specs ]] || die "no libounce in $DEVKITPRO: run « bash build.sh setup » first"
    clone https://github.com/RAM-1EL/gungnir.git "$WORK/gungnir" "$GUNGNIR_COMMIT"
    if [[ ! -x $WORK/drakotools/build/source/drakodef && ! -x $WORK/drakotools/build/drakodef ]]; then
        say "drakotools (drakodef, drakomme: drako3d's build needs them)"
        clone https://github.com/ouncebrew/drakotools.git "$WORK/drakotools" -
        (cd "$WORK/drakotools" && meson setup build --wipe >/dev/null 2>&1 || meson setup build >/dev/null && ninja -C build)
    fi
    local tools; tools=$(dirname "$(find "$WORK/drakotools/build" -name drakodef -type f -perm -u+x | head -1)")
    [[ -x $tools/drakodef ]] || die "drakotools did not build"
    export PATH="$tools:$PATH"
    if [[ ! -f $PREFIX/libounce/lib/libdrako3d.a ]]; then
        say "drako3d $DRAKO3D_TAG, with Gungnir's queue fix (drako3d-queue-memory.patch)"
        clone https://github.com/ouncebrew/drako3d.git "$WORK/drako3d" "$DRAKO3D_TAG"
        git -C "$WORK/drako3d" reset -q --hard "$DRAKO3D_TAG"
        git -C "$WORK/drako3d" apply "$WORK/gungnir/switch2/drako/drako3d-queue-memory.patch"
        make -C "$WORK/drako3d" -j"$JOBS"
        make -C "$WORK/drako3d" install DESTDIR="$WORK/drako-prefix/dk"
    fi
    if [[ ! -f $PREFIX/portlibs/switch2/lib/libuam2rt.a ]]; then
        say "uam2rt (the console's shader compiler), with Gungnir's raw-handles patch"
        clone https://github.com/ouncebrew/uam2.git "$WORK/uam2" "$UAM2_COMMIT"
        git -C "$WORK/uam2" reset -q --hard "$UAM2_COMMIT"
        git -C "$WORK/uam2" apply "$WORK/gungnir/switch2/drako/uam2-raw-handles.patch"
        (cd "$WORK/uam2" && export RUSTUP_TOOLCHAIN=$RUST_VERSION && ./cross/rust/build-std-sysroot.sh &&
         rm -rf build-switch2 && meson setup build-switch2 --cross-file cross/switch2.cross -Druntime=true &&
         ninja -C build-switch2 && DESTDIR="$WORK/drako-prefix/dk" meson install -C build-switch2 --no-rebuild)
    fi
    if [[ ! -f $GLSLANG/lib/libglslang.a ]]; then
        say "glslang for the console (Murasama's switch2/shaderkit/build.sh switch2)"
        clone https://github.com/RAM-1EL/murasama.git "$WORK/murasama" "$MURASAMA_COMMIT"
        (cd "$WORK/murasama" && JOBS=$JOBS switch2/shaderkit/build.sh switch2)
    fi
    for f in libounce/lib/libdrako3d.a portlibs/switch2/lib/libuam2rt.a libounce/include/drako3d.h portlibs/switch2/include/uam2rt.h; do
        [[ -f $PREFIX/$f ]] || die "missing after the build: $PREFIX/$f"
    done
    [[ -f $GLSLANG/lib/libSPIRV-Tools-opt.a ]] || die "missing after the build: $GLSLANG/lib/libSPIRV-Tools-opt.a"
    say "drako3d, uam2rt and glslang ready"
}

source_() {
    if [[ ! -f $SRC/.retro-switch-patched ]]; then
        say "fnxf_xiii-2 $FNXF2_COMMIT, with the Switch 2 layer (ff13-2-switch2.patch)"
        clone https://github.com/recomp-nx/fnxf_xiii-2.git "$SRC" "$FNXF2_COMMIT"
        git -C "$SRC" reset -q --hard "$FNXF2_COMMIT"
        git -C "$SRC" submodule update -q --init --recursive 2>/dev/null || true
        git -C "$SRC" apply "$here/ff13-2-switch2.patch"
        sha256sum "$here/ff13-2-switch2.patch" > "$SRC/.retro-switch-patched"
    elif ! sha256sum -c --status "$SRC/.retro-switch-patched" 2>/dev/null; then
        say "the patch changed: fnxf_xiii-2 again from $FNXF2_COMMIT (app/assets and app/generated kept)"
        git -C "$SRC" checkout -q -- . && git -C "$SRC" clean -q -fd -e app/assets -e app/generated -e out
        git -C "$SRC" apply "$here/ff13-2-switch2.patch"
        sha256sum "$here/ff13-2-switch2.patch" > "$SRC/.retro-switch-patched"
    fi
    say "sources ready: $SRC"
}

check_() {
    [[ -n ${ISO:-} ]] || die "check: give ISO=<your disc image> (and TU=<the title update's folder>)"
    [[ -e $ISO ]] || die "ISO=$ISO is neither a disc image nor its folder (Windows' D:\\Games\\x.iso is /mnt/d/Games/x.iso)"
    say "your files: out of $ISO${TU:+ and $TU}, checked"
    python3 -I "$here/game_files.py" "$WORK/game" "$ISO" ${TU:+"$TU"}
    GAME=$WORK/game
}

codegen() {
    [[ -f $SRC/.retro-switch-patched ]] || source_
    if [[ -n ${ISO:-} ]]; then check_; fi
    local need=(default.xex z0070.xex z0130.xex z0160.xex z0161.xex default.xexp z0070.xexp z0130.xexp z0160.xexp z0161.xexp)
    if [[ -n ${GAME:-} ]]; then
        [[ -d $GAME ]] || die "GAME=$GAME is not a folder (Windows' E:\\ff13-2 is /mnt/e/ff13-2)"
        for f in "${need[@]}"; do
            [[ -f $GAME/$f ]] || die "$f is not in $GAME (the five .xex of the disc and the five .xexp of Title Update 6)"
            cmp -s "$GAME/$f" "$SRC/app/assets/$f" || cp "$GAME/$f" "$SRC/app/assets/$f"
        done
    fi
    for f in "${need[@]}"; do [[ -f $SRC/app/assets/$f ]] || die "no $f: give GAME=<the folder with your xex and xexp files>"; done
    # (made again only when your files or what makes the code change: the code generator, its templates, the game's lists)
    local key
    key=$( (cd "$SRC" && sha256sum "${need[@]/#/app/assets/}" && git ls-files -s sdk/src/rexglue sdk/resources/templates app/*.toml \
            build_switch.py && git diff HEAD -- sdk/src/rexglue sdk/resources/templates app/*.toml build_switch.py) | sha256sum | cut -c1-16)
    if [[ ! -f $SRC/app/generated/.retro-switch-codegen && -f $SRC/app/generated/default/sources.cmake ]]; then
        echo "$key" > "$SRC/app/generated/.retro-switch-codegen"  # (made by a build.sh of before this check: kept)
    fi
    if [[ -f $SRC/app/generated/.retro-switch-codegen && $(cat "$SRC/app/generated/.retro-switch-codegen") == "$key" ]]; then
        say "the game's code: already made from these files"
        return
    fi
    say "the game's code, from your files (rexglue: about 20-40 minutes the first time)"
    (cd "$SRC" && env -u CFLAGS -u CXXFLAGS -u LDFLAGS -u CPPFLAGS CC=clang-20 CXX=clang++-20 \
        python3 build_switch.py --codegen-only --batched -j "$JOBS")
    echo "$key" > "$SRC/app/generated/.retro-switch-codegen"
}

build() {
    [[ -d $SRC/app/generated ]] || die "no generated code yet: « bash build.sh codegen GAME=<folder> » first"
    say "the Switch 2 build (devkitA64, libounce, drako3d)"
    (cd "$SRC" && env -u CFLAGS -u CXXFLAGS -u LDFLAGS -u CPPFLAGS \
        cmake -S app -B out/nx2 -G Ninja -DCMAKE_BUILD_TYPE=Release \
            -DCMAKE_TOOLCHAIN_FILE="$SRC/switch2/cmake/switch2-devkitA64.cmake" -DREXSDK_DIR="$SRC/sdk" \
            -DREX_OUTPUT_DIR="$SRC/out/nx2/sdk-lib" -DFF13_DRAKO3D_ROOT="$PREFIX" -DFF13_DRAKO_GLSLANG="$GLSLANG" &&
     env -u CFLAGS -u CXXFLAGS -u LDFLAGS -u CPPFLAGS ninja -C out/nx2 -j "$JOBS")
    [[ -f $SRC/out/nx2/fnxf_xiii_2.elf ]] || die "no out/nx2/fnxf_xiii_2.elf after the build"
}

pack() {
    local elf=$SRC/out/nx2/fnxf_xiii_2.elf build=$SRC/out/nx2
    [[ -f $elf ]] || die "no $elf: « bash build.sh build » first"
    local sd=$WORK/out/sd app=$WORK/out/sd/switch/fnxf_xiii-2
    rm -rf "$sd" && mkdir -p "$app/shaders" "$app/lang" "$app/assets"
    # (the build packs the NRO itself, after switch2/check-elf.sh on the ELF: Gungnir's nand-guard, nothing that writes to the
    # console's storage. Its name: the one the game falls back to for its own folder, REX_SWITCH_FALLBACK_EXE)
    [[ -f $build/fnxf_xiii_2.nro ]] || die "no $build/fnxf_xiii_2.nro: the build did not pack it"
    "$SRC/switch2/check-elf.sh" "$elf"
    cp "$build/fnxf_xiii_2.nro" "$app/fnxf_xiii-2.nro"
    cp "$SRC"/shaders/*_release.txt "$app/shaders/"
    cp "$SRC"/lang/*.zip "$app/lang/" 2>/dev/null || true
    [[ -f $SRC/app/assets/fnxf_xiii_2_hashes.txt ]] && cp "$SRC/app/assets/fnxf_xiii_2_hashes.txt" "$app/assets/"
    cat > "$app/assets/METTEZ-LE-JEU-ICI.txt" <<'EOF'
Copiez ici le contenu de VOTRE disque de Final Fantasy XIII-2 (Xbox 360, Title ID 53510806), puis les fichiers de sa mise à jour 6
(les .xexp, filelist_patch_*.x360.bin, white_patch_*.x360.bin) : default.xex, alba_data/, z0070.xex ... comme le README de
fnxf_xiii-2 le montre. Copy here YOUR OWN disc's files, then Title Update 6's.
EOF
    say "done: $sd"
    echo "Copiez le dossier switch de $sd à la racine de la carte SD (il s'ajoute à /switch/fnxf_xiii-2/ s'il existe déjà)."
    echo "Windows : \\\\wsl\$\\$(. /etc/os-release && echo "${NAME%% *}")${sd}"
}

stage=${1:-all}
case $stage in
    setup) setup ;;
    deps) deps ;;
    source) source_ ;;
    check) check_ ;;
    codegen) codegen ;;
    build) build ;;
    pack) pack ;;
    all) setup; deps; source_; codegen; build; pack ;;
    *=*) setup; deps; source_; codegen; build; pack ;;
    *) die "unknown stage « $stage »: setup, deps, source, codegen, build, pack or all" ;;
esac
