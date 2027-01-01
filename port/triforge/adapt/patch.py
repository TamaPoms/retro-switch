from pathlib import Path
import sys
h=Path(sys.argv[1])
def change(file,pairs):
    p=h/file
    s=p.read_text()
    for a,b in pairs:
        if a not in s: raise SystemExit(f"Source v0.1 inattendue dans {p} : {a}")
        s=s.replace(a,b)
    p.write_text(s)
p=h/'source/main.c'
s=p.read_text()
i=s.index('    char* monoargs[]')
j=s.index('    int code = mono_jit_exec',i)
p.write_text(s[:i]+'    char* monoargs[] = {g_config.default_assembly, NULL};\n    int monoargc = 1;\n'+s[j:])
change('source/main.c',[
('TamaDotNet','Triforge'),
('#include "adapter.h"',''),
('#include "pkf_host.h"','#include "pkf_host.h"\n#include "dashboard.h"'),
('    SYM_RESOLVE_EXISTING(pkf_poll);','    SYM_RESOLVE_EXISTING(tf_call);\n    SYM_RESOLVE_EXISTING(pkf_poll);'),
('#define PKF_MONO_MODE MONO_AOT_MODE_FULL','#define PKF_MONO_MODE MONO_AOT_MODE_INTERP'),
('#define PKF_AOT_MODE_NAME "full"','#define PKF_AOT_MODE_NAME "AOT+INTERP"')])
change('romfs/aot_config.ini',[('sdmc:/switch/TamaDotNet/','sdmc:/switch/Triforge/')])
change('Makefile',[('TamaDotNet','Triforge'),('0.1.0','0.4.0')])
change('build.sh',[('TamaDotNet.nro','Triforge.nro'),('aot_args=full,static,','aot_args=full,interp,static,')])
change('build.sh',[('dotnet publish "$project"', 'dotnet publish "$project" -m:1')])
change('../pkfhost/pkf_video.c',[('sdmc:/switch/PKForge/cache/mesa','sdmc:/switch/Triforge/cache/mesa')])
change('build.sh',[('for dll in "$build"/publish/*.dll; do keep="$keep --action copy $(basename "$dll" .dll)"; done','''for dll in "$build"/publish/*.dll; do
        case "$(basename "$dll")" in
            MonoGame.Framework.dll|LiteNetLib.dll|Concentus.dll|Concentus.Oggfile.dll|NLayer.dll|NVorbis.dll) keep="$keep --action link $(basename "$dll" .dll)" ;;
            *) keep="$keep --action copy $(basename "$dll" .dll)" ;;
        esac
    done''')])
