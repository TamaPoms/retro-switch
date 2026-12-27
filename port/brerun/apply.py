"""Retro Switch's cheats put into a checkout of NX2 BreRun (its tag v1.2): the files of port/brerun/cheats/ copied into its src/ (the
C++ ones into src/layered/, where its build.sh compiles C++), and the few places of BreRun's own sources that reach them changed,
each where it is now: a change that no longer matches stops the build (BreRun changed there).

    python3 apply.py <BreRun's checkout>"""
import shutil
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
brerun = Path(sys.argv[1])
cheats = here / 'cheats'
src = brerun / 'src'
for f in cheats.iterdir():
    dest = src / 'layered' if f.suffix == '.cpp' else src
    shutil.copyfile(f, dest / f.name)


def change(name, old, new):
    path = brerun / name
    text = path.read_text()
    if text.count(old) != 1:
        sys.exit(f'apply.py: {name} no longer has, once, what the cheats change there:\n{old}')
    path.write_text(text.replace(old, new))


# nx2-relink's runtime, as BreRun adapts it (its adapt_runtime.py runs at build time): the heap's place for the codes (the game's
# own heap, after the host's part), and the cheats read before the game starts, on the host's thread
with open(brerun / 'adapt_runtime.py', 'a') as f:
    f.write('''
# Retro Switch's cheats (port/brerun/apply.py)
replace("svc.c", "static u64 live_base, live_host;\\n",
        "static u64 live_base, live_host;\\n"
        "void br_heap_extent(u64 *base, u64 *most) { *base = live_base ? live_base + live_host : (u64)heap_base; *most = heap_max; }\\n")
replace("main.c", "    if (game_stack.address) {\\n        nx2_log_flush();\\n        iz_stack_enter(",
        "    { extern void br_cheats_start(void); br_cheats_start(); }\\n"
        "    if (game_stack.address) {\\n        nx2_log_flush();\\n        iz_stack_enter(")
''')

# the main module's build id, as it is read (the codes' file is named by it)
change('src/nso.c', '    if (applied) nx2_log("[mods] %s: %u Direct patches applied\\n", name, (uint64_t)applied);\n#endif\n',
       '    if (applied) nx2_log("[mods] %s: %u Direct patches applied\\n", name, (uint64_t)applied);\n#endif\n'
       '    if (!strcmp(name, "main")) { extern void br_cheats_note_build(const unsigned char *); br_cheats_note_build(source + 0x40); }\n')

# the in-game menu: a « Cheats » row on its first page, before « IPS patches », opening the cheats' pages (br_cheats_menu.inc)
pad = 'src/direct_hud_pad.inc'
change(pad, 'enum { BR_VISIBILITY, BR_VIDEO, BR_SETTINGS, BR_PATCHES, BR_RESUME, BR_ROWS,',
       'enum { BR_VISIBILITY, BR_VIDEO, BR_SETTINGS, BR_CHEATS, BR_PATCHES, BR_RESUME, BR_ROWS,')
change(pad, 'enum BrMenuPage { BR_HOME_PAGE, BR_GRAPHICS_PAGE, BR_VIEW_PAGE, BR_PATCH_PAGE };',
       'enum BrMenuPage { BR_HOME_PAGE, BR_GRAPHICS_PAGE, BR_VIEW_PAGE, BR_PATCH_PAGE, BR_CHEAT_PAGE };\n'
       'static bool br_cheat_key(uint64_t down);  // (br_cheats_menu.inc)\n'
       'static void bc_enter(void);\n'
       'static void br_cheat_screen(BrPaint *paint, const BrStats *s, int side);\n'
       'void br_cheats_keys(uint64_t buttons);')
change(pad, 'static unsigned br_count(const BrMenu *m) {\n',
       'static unsigned br_count(const BrMenu *m) {\n    if(m->page==BR_CHEAT_PAGE) return 1;\n')
change(pad, '        m->row=m->page==BR_GRAPHICS_PAGE?BR_VIDEO:m->page==BR_PATCH_PAGE?BR_PATCHES:BR_SETTINGS;',
       '        m->row=m->page==BR_GRAPHICS_PAGE?BR_VIDEO:m->page==BR_PATCH_PAGE?BR_PATCHES:m->page==BR_CHEAT_PAGE?BR_CHEATS:BR_SETTINGS;')
change(pad, 'static void br_action(BrMenu *m,bool back) {\n',
       'static void br_action(BrMenu *m,bool back) {\n    if(m->page==BR_CHEAT_PAGE) return;\n')
change(pad, '    case BR_RESUME: m->open=false; break;',
       '    case BR_CHEATS: m->page=BR_CHEAT_PAGE; bc_enter(); break;\n    case BR_RESUME: m->open=false; break;')
change(pad, '    uint64_t old=br_keys.previous[id], down=keys & ~old;\n',
       '    uint64_t old=br_keys.previous[id], down=keys & ~old;\n    br_cheats_keys(keys);  // (the codes\' key conditions)\n')
change(pad, '            if (id==br_keys.owner) {\n                if (combo ||',
       '            if (id==br_keys.owner) {\n'
       '                if (m->page==BR_CHEAT_PAGE && !combo) {\n'
       '                    if (br_cheat_key(down)) { m->page=BR_HOME_PAGE; m->row=BR_CHEATS; }\n'
       '                } else if (combo ||')

draw = 'src/direct_hud_draw.inc'
change(draw, '"Performance HUD","Graphics","Overlay settings","IPS patches","Resume game",',
       '"Performance HUD","Graphics","Overlay settings","Cheats","IPS patches","Resume game",')
change(draw, '"Change the view, position and layout.","Changes apply at the next launch.","Return to the game.",',
       '"Change the view, position and layout.","Codes, and a search of the game\'s memory.","Changes apply at the next launch.","Return to the game.",')
change(draw, 'const char *values[BR_END]={"",">",">",">","",', 'const char *values[BR_END]={"",">",">",">",">","",')
change(draw, '    br_fill(p,0,0,p.width,p.height,BR_BG);\n    if(m->page==BR_PATCH_PAGE) {',
       '    br_fill(p,0,0,p.width,p.height,BR_BG);\n'
       '    if(m->page==BR_CHEAT_PAGE) { br_cheat_screen(&paint,&s,m->sidebar); return; }\n'
       '    if(m->page==BR_PATCH_PAGE) {')

hud = 'src/direct_hud.inc'
change(hud, '#include "direct_hud_draw.inc"\n', '#include "direct_hud_draw.inc"\n#include "br_cheats_menu.inc"\n')
change(hud, 'static void br_present(u64 queue, u64 window, unsigned index) {\n',
       'static void br_present(u64 queue, u64 window, unsigned index) {\n'
       '    { extern void br_cheats_tick(void); br_cheats_tick(); }  // (the codes that are on, and a search asked for)\n')
print('apply.py: the cheats are in', brerun)
