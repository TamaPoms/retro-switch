#!/usr/bin/env python3
"""FF XIII-2 Switch 2, GitHub Actions only: every hand-written source of the patched fnxf_xiii-2 compiled for the Switch 2, without the
game. The game's code (app/generated/) is made from the player's xex files; here there is none, so app/generated/rexglue.cmake (which
the code generator writes from the SDK's template, init/rexglue_cmake.inja) is rendered from that template alone: without the
generated sources, the build is configured, then ninja -k 0 compiles everything it can. The link and the few files that include the
generated headers fail as they must; any other failure is the patch's, and fails the check.

    python3 ci_compile_check.py <fnxf_xiii-2> <drako prefix> <glslang prefix>"""
import os
import re
import subprocess
import sys
from pathlib import Path

src, prefix, glslang = (Path(a) for a in sys.argv[1:4])
tpl = (src / 'sdk/resources/templates/init/rexglue_cmake.inja').read_text()
version = re.search(r'project\(ReXGlue\s+VERSION\s+([\d.]+)', (src / 'sdk/CMakeLists.txt').read_text()).group(1)
out = re.sub(r'\{\{\s*cmake_var\("(\w+)"\)\s*\}\}', r'${\1}', tpl)
out = out.replace('{{ sdk_version }}', version).replace('{{ entrypoint_out_dir }}', 'generated/default')
out = out.replace('{{ names.snake_case }}', 'fnxf_xiii_2')
left = re.findall(r'\{\{.*?\}\}|\{%.*?%\}', out)
if left:
    sys.exit(f'ci_compile_check: the template has more than this script renders: {left[:5]}')
gen = src / 'app/generated'
if (gen / 'default').exists():
    sys.exit('ci_compile_check: app/generated/default exists: this check is for a tree without the game')
gen.mkdir(exist_ok=True)
(gen / 'rexglue.cmake').write_text(out)
# (a cross build wants generated sources: one empty file stands for them, under generated/, its result not counted)
(gen / 'default').mkdir()
(gen / 'default/ci_stub.cpp').write_text('// ci_compile_check.py: no game code here\n')
(gen / 'default/sources.cmake').write_text('set(GENERATED_SOURCES ${CMAKE_CURRENT_LIST_DIR}/ci_stub.cpp)\n')

env = {k: v for k, v in os.environ.items() if k not in ('CFLAGS', 'CXXFLAGS', 'LDFLAGS', 'CPPFLAGS')}
build = src / 'out/check'
subprocess.run(['cmake', '-S', src / 'app', '-B', build, '-G', 'Ninja', '-DCMAKE_BUILD_TYPE=Release',
                f'-DCMAKE_TOOLCHAIN_FILE={src}/switch2/cmake/switch2-devkitA64.cmake', f'-DREXSDK_DIR={src}/sdk',
                f'-DREX_OUTPUT_DIR={build}/sdk-lib', f'-DFF13_DRAKO3D_ROOT={prefix}', f'-DFF13_DRAKO_GLSLANG={glslang}'],
               check=True, env=env)
jobs = str(os.cpu_count() or 4)
r = subprocess.run(['ninja', '-C', build, '-k', '0', '-j', jobs], env=env, capture_output=True, text=True)
log = r.stdout + r.stderr
(build / 'check.log').write_text(log)
# the objects of the hand-written code that were not built (ninja leaves out what waits for a failed step): built one by one
listing = subprocess.run(['ninja', '-C', build, '-t', 'targets', 'all'], capture_output=True, text=True, env=env).stdout
objs = [l.split(': ')[0] for l in listing.splitlines()
        if re.search(r'\.(c|cc|cpp|cxx|S|s)\.(o|obj): ', l) and 'generated/' not in l]
if not objs:
    print('ci_compile_check: no objects in the listing; its first lines:\n' + '\n'.join(listing.splitlines()[:15]))
dirs = {}
for o in objs:
    d = o.split('.dir/')[0]
    dirs[d] = dirs.get(d, 0) + 1
for d, n in sorted(dirs.items(), key=lambda kv: -kv[1])[:25]:
    print(f'   {n:5} objects  {d}')
missing = [o for o in objs if not (build / o).exists()]
print(f'ci_compile_check: {len(objs)} objects of hand-written code, {len(missing)} not built by the first pass')
if missing:
    r2 = subprocess.run(['ninja', '-C', build, '-k', '0', '-j', jobs] + missing, env=env, capture_output=True, text=True)
    log += '\n----- second pass -----\n' + r2.stdout + r2.stderr
    (build / 'check.log').write_text(log)
    still = [o for o in missing if not (build / o).exists()]
    print(f'ci_compile_check: second pass, {len(still)} still not built:')
    for o in still[:40]:
        print('   ', o)
failed = re.findall(r'^FAILED: (.+)$', log, re.M)
# (what needs the game's code: main.cpp includes generated/default/fnxf_xiii_2_init.h; the executable's link)
expected = re.compile(r'src/main\.cpp|fnxf_xiii_2\.elf|fnxf_xiii_2\.nro|generated/|fnxf_xiii_2_recomp\.dir/cmake_pch')
bad = [f for f in failed if not expected.search(f)]
compiled = len(re.findall(r'Building (?:C|CXX) object', log))
print(f'ci_compile_check: {compiled} files compiled, {len(failed)} failed, {len(bad)} of them not expected')
for f in bad:
    print('  FAILED:', f)
if bad:
    # each unexpected failure's first errors
    for block in re.split(r'^FAILED: ', log, flags=re.M)[1:]:
        head = block.split('\n', 1)[0]
        if head in bad:
            errors = [l for l in block.split('\n') if ' error: ' in l or 'error:' in l][:8]
            print('\n'.join(['--- ' + head] + errors))
    sys.exit(1)
