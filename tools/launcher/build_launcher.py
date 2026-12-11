#!/usr/bin/env python3
"""Retro Switch's launcher (port/launcher): retro-switch.nro, the menu of every game on the card, 3DS ports and older consoles' ROMs.

    python tools/launcher/build_launcher.py [--out <folder>]     the .nro, with devkitPro's Switch tools (switch-dev)
    python tools/launcher/build_launcher.py --host               a PC build to test it (tools/launcher/nx_host_pc.cpp stands in for
                                                                 the console): run it as  <exe> <a folder laid out as the card>

The card: sdmc:/switch/retro-switch.nro (the Homebrew Menu lists it), its state in sdmc:/retro-switch/launcher/."""
import argparse
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).replace('\\', '/')
SRC = ROOT + '/port/launcher'
VERSION = '0.1.0'


def devkitpro():
    d = os.environ.get('DEVKITPRO') or ('C:/devkitPro' if os.name == 'nt' else '/opt/devkitpro')
    if os.name == 'nt' and not os.path.isdir(d + '/devkitA64') and os.path.isdir('C:/devkitPro'):  # (msys2's /opt/devkitpro from Windows)
        d = 'C:/devkitPro'
    return d.replace('\\', '/')


def run(argv, env=None):
    r = subprocess.run(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors='replace', env=env)
    if r.returncode:
        sys.exit(f'{" ".join(argv[:3])} ... failed:\n{r.stdout[-4000:]}')
    return r.stdout


def build(host=False, out=None, jobs=4):
    out = (out or f'{ROOT}/build_launcher' + ('_host' if host else '')).replace('\\', '/')
    os.makedirs(out, exist_ok=True)
    srcs = [SRC + '/launcher.cpp', SRC + '/ftp_server.cpp', SRC + '/mtp_server.cpp', SRC + '/ui.cpp']
    if host:
        cxx = os.environ.get('CXX', 'g++')
        srcs += [ROOT + '/tools/launcher/nx_host_pc.cpp', ROOT + '/tools/launcher/mtp_usb_pc.cpp']
        flags = [cxx, '-std=gnu++20', '-O2', '-w', '-D__SWITCH__', f'-I{SRC}']
        env = None
    else:
        dkp = devkitpro()
        exe = '.exe' if os.name == 'nt' else ''
        cxx = f'{dkp}/devkitA64/bin/aarch64-none-elf-g++{exe}'
        libnx = f'{dkp}/libnx'
        for need in (cxx, libnx + '/include/switch.h', f'{dkp}/tools/bin/elf2nro{exe}'):
            if not os.path.exists(need):
                sys.exit(f"devkitPro's Switch tools are missing ({need}): (dkp-)pacman -S switch-dev, and set DEVKITPRO")
        srcs += [SRC + '/nx_host.cpp', SRC + '/mtp_usb.cpp']
        flags = [cxx, '-std=gnu++20', '-O2', '-w', '-ffunction-sections', '-D__SWITCH__', '-march=armv8-a+crc+crypto', '-mtune=cortex-a57',
                 '-mtp=soft', '-fPIE', f'-I{SRC}', '-isystem', libnx + '/include']
        env = dict(os.environ, DEVKITPRO=dkp)
    objs = [f'{out}/{os.path.basename(s)}.o' for s in srcs]
    with ThreadPoolExecutor(jobs) as ex:
        for _ in ex.map(lambda so: run(flags + ['-c', so[0], '-o', so[1]], env), zip(srcs, objs)):
            pass
    if host:
        exe_path = f'{out}/retro-switch'
        run([cxx] + objs + ['-lpthread', '-o', exe_path])
        print(f'{exe_path}: run it as  {exe_path} <a folder laid out as the card>')
        return exe_path
    elf, nacp = f'{out}/retro-switch.elf', f'{out}/retro-switch.nacp'
    run([cxx, f'-specs={libnx}/switch.specs', '-march=armv8-a+crc+crypto', '-mtune=cortex-a57', '-mtp=soft', '-fPIE'] + objs +
        [f'-L{libnx}/lib', '-lnx', '-lm', '-o', elf], env)
    sd = f'{out}/sd/switch'
    os.makedirs(sd, exist_ok=True)
    nro = f'{sd}/retro-switch.nro'
    run([f'{dkp}/tools/bin/nacptool{exe}', '--create', 'Retro Switch', 'Retro Switch', VERSION, nacp], env)
    run([f'{dkp}/tools/bin/elf2nro{exe}', elf, nro, f'--nacp={nacp}', f'--icon={SRC}/icon.jpg'], env)
    print(f'{nro}: copy it to /switch/ on the SD card')
    return nro


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--host', action='store_true')
    ap.add_argument('--out')
    ap.add_argument('--jobs', type=int, default=4)
    a = ap.parse_args()
    build(a.host, a.out, a.jobs)


if __name__ == '__main__':
    main()
