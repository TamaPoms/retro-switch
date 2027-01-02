# The SDL2 and OpenAL functions the game's own [DllImport]s name (Triforge calls SDL2 and OpenAL itself, beside MonoGame) that
# the linked libraries lack (newer than devkitPro's SDL 2.28 or OpenAL Soft 1.21): a stub each, answering 0, so that the
# .nro links. A call to one does nothing (the game asks for those only on some computers and pads):
#   python3 native_stubs.py <src folder> <libSDL2.a> <libopenal.a> <nm> > native_stubs.c
import os
import re
import subprocess
import sys

src, sdl, al, nm = sys.argv[1:5]
projects = ['Triforge', 'Triforge.Presentation', 'Triforge.Engine', 'Triforge.Api', 'Triforge.Game']
imp = re.compile(r'\[DllImport\(\s*("SDL2"|Sdl|SdlLib|"openal"|OpenAl|Al)(?=[\s,)])([^\]]*)\]\s*(?:\[[^\]]*\]\s*)*'
                 r'(?:(?:public|internal|private|static|unsafe|extern|partial)\s+)*extern\s+[\w<>\[\]*.?]+\s+(\w+)\s*\(')
wanted = {}
for p in projects:
    for base, _dirs, files in os.walk(os.path.join(src, p)):
        if '/bin' in base or '/obj' in base:
            continue
        for f in files:
            if f.endswith('.cs'):
                text = open(os.path.join(base, f), encoding='utf-8', errors='replace').read()
                for lib, rest, name in imp.findall(text):
                    entry = re.search(r'EntryPoint\s*=\s*"(\w+)"', rest)
                    wanted[entry.group(1) if entry else name] = 'al' if 'al' in lib.lower() else 'sdl'


def defined(lib):
    out = subprocess.run([nm, '-g', '--defined-only', lib], capture_output=True, text=True).stdout
    return {line.split()[-1] for line in out.splitlines() if len(line.split()) == 3 and line.split()[1] in 'TW'}


have = defined(sdl) | defined(al)
missing = sorted(n for n in wanted if n not in have)
print('// made by native_stubs.py: the functions the game imports that the libraries lack')
for n in missing:
    print(f'long {n}(void) {{ return 0; }}')
print(f'// {len(wanted)} imported, {len(missing)} stubbed: {" ".join(missing)}', file=sys.stderr)
