# PKForge for Switch 2's host (switch2/host, GPL-3.0) made the host of a MonoGame program (the test, then Triforge itself):
#   python3 host.py <switch2/host> <name>     the .nro <name>.nro, its files and logs in sdmc:/switch/<name>/
# As the player's TamaDotNet and Triforge 0.4 did: full AOT with the interpreter beside it (mono_aot: what AOT lacks, such as
# code made at run time by reflection, runs interpreted), the third-party libraries trimmed, no Skia. And for MonoGame:
#   SDL2 (devkitPro's switch-sdl2), OpenGL (OunceVK's, Zink over its Vulkan, as Zelda 3 HD-2D) and OpenAL (switch-openal-soft)
#   linked in; MonoGame finds SDL2's functions with dlopen/dlsym and the system with uname (mg_shim.c answers both).
import os
import shutil
import sys

h, name = sys.argv[1], sys.argv[2]
here = os.path.dirname(os.path.abspath(__file__))


def change(rel, pairs):
    p = os.path.join(h, rel)
    s = open(p).read()
    for a, b in pairs:
        if a not in s:
            sys.exit(f'{p}: not found: {a!r}')
        s = s.replace(a, b)
    open(p, 'w').write(s)


change('source/main.c', [
    ('#define PKF_LOGS "sdmc:/switch/PKForge/logs"', f'#define PKF_LOGS "sdmc:/switch/{name}/logs"'),
    ('mkdir("sdmc:/switch/PKForge", 0777);', f'mkdir("sdmc:/switch/{name}", 0777);'),
    ('#define PKF_MONO_MODE MONO_AOT_MODE_FULL\n#define PKF_AOT_MODE_NAME "full"',
     '#define PKF_MONO_MODE MONO_AOT_MODE_INTERP\n#define PKF_AOT_MODE_NAME "AOT+INTERP"'),
    ('mono_jit_init("PKForge")', f'mono_jit_init("{name}")'),
])
change('romfs/aot_config.ini', [('sdmc:/switch/PKForge/logs/mono.txt', f'sdmc:/switch/{name}/logs/mono.txt')])
change('Makefile', [
    ('TARGET		:=	PKForge', f'TARGET		:=	{name}'),
    ('APP_TITLE	=	PKForge', f'APP_TITLE	=	{name}'),
    ('APP_AUTHOR	:=	PKForge', 'APP_AUTHOR	:=	Retro Switch'),
    ('APP_VERSION	:=	0.5.2', 'APP_VERSION	:=	1.0.0'),
    ('			$(PKF_DEPS)/skia/out/libnx/switch/libSkiaSharp.a \\\n', ''),
    ('			-lEGL \\\n', '			$(shell $(PREFIX)pkg-config --libs sdl2) -lopenal -lEGL -lglapi -ldrm_nouveau \\\n'),
    ('-Wl,--wrap=fchmod', '-Wl,--wrap=fchmod -Wl,--wrap=dlopen -Wl,--wrap=dlsym -Wl,--wrap=dlerror -Wl,--wrap=dlclose -Wl,--wrap=uname -Wl,--wrap=SystemNative_GetPwUidR -Wl,--wrap=SystemNative_GetHostName'),
    (' --icon=$(CURDIR)/icon.jpg', ''),
])
change('build.sh', [
    ('dotnet publish "$project" -c Release', 'dotnet publish "$project" -m:1 -c Release'),
    ('for dll in "$build"/publish/*.dll; do keep="$keep --action copy $(basename "$dll" .dll)"; done',
     'for dll in "$build"/publish/*.dll; do\n'
     '        case "$(basename "$dll")" in\n'
     '            MonoGame.Framework.dll|LiteNetLib.dll|Concentus.dll|Concentus.Oggfile.dll|NLayer.dll|NVorbis.dll|SharpCompress.dll) keep="$keep --action link $(basename "$dll" .dll)" ;;\n'
     '            *) keep="$keep --action copy $(basename "$dll" .dll)" ;;\n'
     '        esac\n'
     '    done\n'
     # (the catalogue's mods, RS_MOD_DLLS (mod_dlls.py): roots of the trimming, so that what they use of the framework and of
     # MonoGame stays; not kept themselves: the game loads them from its Mods folder)
     '    mods_a=""; mods_d=""; mods_n=""\n'
     '    for dll in "${RS_MOD_DLLS:-/nonexistent}"/*/*.dll; do\n'
     '        [ -f "$dll" ] || continue\n'
     '        n=$(basename "$dll" .dll)\n'
     '        if [ -f "$build/publish/$n.dll" ] || [ -f "$framework/$n.dll" ] || [ -f "$corelib/$n.dll" ]; then continue; fi\n'
     '        case " $mods_n " in *" $n "*) continue ;; esac\n'
     '        mods_a="$mods_a -a $dll"; mods_n="$mods_n $n"\n'
     '        case " $mods_d " in *" -d $(dirname "$dll") "*) ;; *) mods_d="$mods_d -d $(dirname "$dll")" ;; esac\n'
     '    done\n'
     '    echo "mods kept in view by the trimming:$mods_n"'),
    ('-a "$build/publish/$root.dll" -out "$build/linked" > "$build/illink.log" 2>&1',
     '-a "$build/publish/$root.dll" $mods_a $mods_d --skip-unresolved true -out "$build/linked" > "$build/illink.log" 2>&1\n'
     '    for n in $mods_n; do rm -f "$build/linked/$n.dll" "$build/linked/$n.pdb"; done'),
    ('printf \'%s\\n\' libSystem.Native libSystem.IO.Compression.Native libSystem.Globalization.Native pkfhost \\',
     'printf \'%s\\n\' libSystem.Native libSystem.IO.Compression.Native libSystem.Globalization.Native pkfhost SDL2 openal libdl.so.2!dlopen libdl.so.2!dlsym libdl.so.2!dlerror libdl.so.2!dlclose libc!uname \\'),
    ('aot_args=full,static,', 'aot_args=full,interp,static,'),
    # (the game's files beside it: Content/, Branding/, Languages/... from the publish folder into the romfs root, where
    # MonoGame and the game look for them: AppContext.BaseDirectory is "/")
    ('if [ "$mode" = aot ]; then',
     'for d in "$build"/publish/*/; do\n'
     '    [ -d "$d" ] || continue\n'
     '    case "$(basename "$d")" in runtimes|app|refs) ;; *) cp -r "$d" "$build/romfs/" ;; esac\n'
     'done\n'
     'cp "$build"/publish/*.txt "$build/romfs/" 2>/dev/null || true\n'
     'if [ "$mode" = aot ]; then'),
    ('ls -l "$here/PKForge.nro"', f'ls -l "$here/{name}.nro"'),
])
shutil.copy(os.path.join(here, 'mg_shim.c'), os.path.join(h, 'source', 'mg_shim.c'))
