# mg_syms.h for mg_shim.c: the SDL2 and OpenAL functions that MonoGame looks up by name (the names in MonoGame.Framework.dll),
# those the linked libraries define (their `nm`):
#   python3 mg_syms.py <MonoGame.Framework.dll> <libSDL2.a> <libopenal.a> <nm> > mg_syms.h
import re
import subprocess
import sys

dll, sdl, al, nm = sys.argv[1:5]
data = open(dll, 'rb').read()
# (the names are in the assembly's strings, UTF-16 for the ones given to dlsym, ASCII for its [DllImport]s)
names = set(re.findall(r'(?:[A-Za-z0-9_]\x00){4,}', data.decode('latin1')))
names = {n.replace('\x00', '') for n in names} | set(re.findall(r'[A-Za-z0-9_]{4,}', data.decode('latin1')))


def defined(lib):
    out = subprocess.run([nm, '-g', '--defined-only', lib], capture_output=True, text=True).stdout
    return {line.split()[-1] for line in out.splitlines() if len(line.split()) == 3 and line.split()[1] in 'TW'}


def table(var, lib, pattern):
    found = sorted(n for n in names & defined(lib) if re.fullmatch(pattern, n))
    print(''.join(f'extern char mg_s_{n}[] __asm__("{n}");\n' for n in found))  # (by their link names: mg_shim.c declares some as functions)
    print(f'static const struct mg_sym {var}[] = {{')
    print(''.join(f'    {{ "{n}", (void*)mg_s_{n} }},\n' for n in found) + '    { 0, 0 }\n};')
    print(f'// {var}: {len(found)} functions', file=sys.stderr)


table('mg_sdl', sdl, r'SDL_\w+')
table('mg_al', al, r'alc?[A-Z]\w+')
