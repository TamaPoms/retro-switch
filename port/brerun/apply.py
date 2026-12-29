"""Retro Switch's cheats put into a checkout of NX2 BreRun (its tag v1.3): the files of port/brerun/cheats/ copied into its src/ (the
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
        failed.append(f'apply.py: {name} no longer has, once ({text.count(old)} times), what the cheats change there:\n{old}')
        return
    path.write_text(text.replace(old, new))


failed = []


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
change(pad, 'enum { BR_VISIBILITY, BR_VIDEO, BR_SETTINGS, BR_MEASURE, BR_PATCHES, BR_RESUME, BR_ROWS,',
       'enum { BR_VISIBILITY, BR_VIDEO, BR_SETTINGS, BR_MEASURE, BR_CHEATS, BR_PATCHES, BR_RESUME, BR_ROWS,')
change(pad, 'enum BrMenuPage { BR_HOME_PAGE, BR_GRAPHICS_PAGE, BR_VIEW_PAGE, BR_TEST_PAGE, BR_PATCH_PAGE };',
       'enum BrMenuPage { BR_HOME_PAGE, BR_GRAPHICS_PAGE, BR_VIEW_PAGE, BR_TEST_PAGE, BR_PATCH_PAGE, BR_CHEAT_PAGE };\n'
       'static bool br_cheat_key(uint64_t down);  // (br_cheats_menu.inc)\n'
       'static void bc_enter(void);\n'
       'static void br_cheat_screen(BrPaint *paint, const BrStats *s, int side);\n'
       'void br_cheats_keys(uint64_t buttons);')
change(pad, 'static unsigned br_count(const BrMenu *m) {\n',
       'static unsigned br_count(const BrMenu *m) {\n    if(m->page==BR_CHEAT_PAGE) return 1;\n')
change(pad, '        m->row=m->page==BR_TEST_PAGE?BR_MEASURE:m->page==BR_GRAPHICS_PAGE?BR_VIDEO:m->page==BR_PATCH_PAGE?BR_PATCHES:BR_SETTINGS;',
       '        m->row=m->page==BR_TEST_PAGE?BR_MEASURE:m->page==BR_GRAPHICS_PAGE?BR_VIDEO:m->page==BR_PATCH_PAGE?BR_PATCHES:'
       'm->page==BR_CHEAT_PAGE?BR_CHEATS:BR_SETTINGS;')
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
change(draw, '"Performance HUD","Graphics","Overlay settings","Measure 30 s","IPS patches","Resume game",',
       '"Performance HUD","Graphics","Overlay settings","Measure 30 s","Cheats","IPS patches","Resume game",')
change(draw, '"Compare two gameplay samples.","Changes apply at the next launch.","Return to the game.",',
       '"Compare two gameplay samples.","Codes, and a search of the game\'s memory.","Changes apply at the next launch.",'
       '"Return to the game.",')
change(draw, 'const char *values[BR_END]={"",">",">",bv_measure_status(measure_status,0),">","",',
       'const char *values[BR_END]={"",">",">",bv_measure_status(measure_status,0),">",">","",')
change(draw, '    br_fill(p,0,0,p.width,p.height,BR_BG);\n    if (m->page==BR_TEST_PAGE) {',
       '    br_fill(p,0,0,p.width,p.height,BR_BG);\n'
       '    if(m->page==BR_CHEAT_PAGE) { br_cheat_screen(&paint,&s,m->sidebar); return; }\n'
       '    if (m->page==BR_TEST_PAGE) {')

# The menu in French when the console is (br_lang.h): each caption looked up whole as it's printed; and the letters past ASCII
# (é, à, ç...) printed, as the font has them (font.py puts Latin and more in each of its tables, sorted: found by their code)
change(draw, '#include "font.h"\n', '#include "font.h"\n#include "br_lang.h"\n')
change(draw, '// All captions are ASCII. The common glyphs start at space in each table.\n',
       '// (Retro Switch: a letter of UTF-8, and its glyph in a table: ASCII where it is, the others by their code)\n'
       'static unsigned br_utf8(const char **s) {\n'
       '    const unsigned char *p=(const unsigned char *)*s;\n'
       '    unsigned c=*p++, n=c>=0xF0?3:c>=0xE0?2:c>=0xC0?1:0;\n'
       '    if (n) c&=0x3F>>n;\n'
       '    while (n-- && (*p&0xC0)==0x80) c=c<<6|(*p++&0x3F);\n'
       '    *s=(const char *)p;\n'
       '    return c;\n'
       '}\n'
       'static const unsigned char *br_glyph(const unsigned char *table,unsigned count,unsigned ch) {\n'
       '    uint32_t point;\n'
       '    if (ch>=32 && ch<=126 && ch-32<count) {\n'
       '        memcpy(&point,table+(ch-32)*FONT_RECORD,4);\n'
       '        if (point==ch) return table+(ch-32)*FONT_RECORD;\n'
       '    }\n'
       '    unsigned lo=0, hi=count;\n'
       '    while (lo<hi) {\n'
       '        const unsigned mid=(lo+hi)/2;\n'
       '        memcpy(&point,table+mid*FONT_RECORD,4);\n'
       '        if (point==ch) return table+mid*FONT_RECORD;\n'
       '        if (point<ch) lo=mid+1; else hi=mid;\n'
       '    }\n'
       '    return 0;\n'
       '}\n'
       '// All captions are ASCII. The common glyphs start at space in each table.\n')
change(draw, '    int base=y+(size*17+10)/20, advance=0;\n'
             '    for (;*label;++label) {\n'
             '        unsigned ch=(unsigned char)*label;\n'
             '        if (ch<32 || ch>126) continue;\n'
             '        const unsigned char *entry=table+(ch-32)*FONT_RECORD;\n'
             '        if (*entry!=ch) continue;\n',
       '    int base=y+(size*17+10)/20, advance=0;\n'
       '    const unsigned count=face==46?FONT_BIG_COUNT:face==25?FONT_FOOTER_COUNT:FONT_DETAIL_COUNT;\n'
       '    label=br_tr(label);\n'
       '    for (;*label;) {\n'
       '        const unsigned ch=br_utf8(&label);\n'
       '        if (ch<32) continue;\n'
       '        const unsigned char *entry=br_glyph(table,count,ch);\n'
       '        if (!entry) continue;\n')
# (the Y key's label in the footer: « Edit » on the cheats' pages, set there)
design = 'src/overlay_design.h'
change(design, 'static inline void bv_footer(BrPaint *p,int side,const char *hint,int warn) {\n'
               '    static const char *const keys[]={"A","B","Y"}, *const labels[]={"Select","Back","Defaults"};\n',
       'static const char *bv_y_label;\n'
       'static inline void bv_footer(BrPaint *p,int side,const char *hint,int warn) {\n'
       '    static const char *const keys[]={"A","B","Y"};\n'
       '    const char *const labels[]={"Select","Back",bv_y_label?bv_y_label:"Defaults"};\n')

hud = 'src/direct_hud.inc'
change(hud, '#include "direct_hud_draw.inc"\n', '#include "direct_hud_draw.inc"\n#include "br_cheats_menu.inc"\n')
change(hud, 'static void br_present(u64 queue, u64 window, unsigned index) {\n',
       'static void br_present(u64 queue, u64 window, unsigned index) {\n'
       '    { extern void br_cheats_tick(void); br_cheats_tick(); }  // (the codes that are on, and a search asked for)\n')
# (a diagnosis, while the Direct mods don't open with this build: which step of reading the game's RomFS tables fails, said in the
# log's « [mods] using unmodified RomFS » line)
rom = 'src/layered/prepared_romfs.cpp'
# (the game's own RomFS has more than 150000 files: Zelda's Switch 2 one, 2026-12-27, « step 6 », the 150000th file record. The
# limit is a bound against a damaged image, not a need of the view's: raised, and the room for the paths with it)
change(rom, 'constexpr size_t MaxNodes = 150000, MaxNames = 24 * 1024 * 1024;',
       'constexpr size_t MaxNodes = 600000, MaxNames = 96 * 1024 * 1024;')
change(rom, 'struct Tables {\n', 'uint64_t br_tables_why[4];\n'
       'static bool br_why(uint64_t step, uint64_t a = 0, uint64_t b = 0, uint64_t c = 0) {\n'
       '    br_tables_why[0] = step, br_tables_why[1] = a, br_tables_why[2] = b, br_tables_why[3] = c;\n    return false;\n}\n'
       'struct Tables {\n')
change(rom, '        if (!image.read(0, header, sizeof header) || !romfs_image_fits(header, image.size)) return false;\n',
       '        if (!image.read(0, header, sizeof header)) return br_why(1, image.size);\n'
       '        if (!romfs_image_fits(header, image.size)) return br_why(2, iz_le64(header), iz_le64(header + 72), image.size);\n')
change(rom, '            if (len > NUP_TOC_LIMIT - bytes) return false;\n',
       '            if (len > NUP_TOC_LIMIT - bytes) return br_why(3, i, len, bytes);\n')
change(rom, '            if (!w.running() || !image.read(off, table[i].data(), len)) return false;\n',
       '            if (!w.running() || !image.read(off, table[i].data(), len)) return br_why(4, i, off, len);\n')
change(rom, '        if (!records(dirs, table[1], true) || !records(files, table[3], false) || !buckets(table[0], dirs) ||\n'
            '            !buckets(table[2], files))\n            return false;\n',
       '        if (!records(dirs, table[1], true)) return br_why(5, dirs.size(), table[1].size());\n'
       '        if (!records(files, table[3], false)) return br_why(6, files.size(), table[3].size(), total - data);\n'
       '        if (!buckets(table[0], dirs)) return br_why(7);\n'
       '        if (!buckets(table[2], files)) return br_why(8);\n')
change(rom, '        if (!walk(tree, index, "", 0, 0, w)) return false;\n', '        if (!walk(tree, index, "", 0, 0, w)) return br_why(9);\n')
change('src/layered/direct_view.inc', '        work.fail("Could not read the base RomFS tables.");\n',
       '        static char why[160];\n'
       '        snprintf(why, sizeof why, "Could not read the base RomFS tables (step %llu: %llx %llx %llx).", (unsigned long long)br_tables_why[0],\n'
       '                 (unsigned long long)br_tables_why[1], (unsigned long long)br_tables_why[2], (unsigned long long)br_tables_why[3]);\n'
       '        work.fail(why);\n')

# ---------------------------------------------------------------- BreRun 1.3's Switch 2 build alone (no IZ_HAS_SWITCH1) doesn't compile
# as it is: session.c's guest_language is inside its Switch 1 part, and its Switch 2 LayeredFS launch calls it too. The same function
# for that build (a copy of BreRun's, unchanged)
session = 'src/layered/session.c'
change(session, '    l->nsz_importing = false;\n}\n#endif\n\nbool iz_layered_switch_kit_location(',
       '    l->nsz_importing = false;\n}\n#else\n'
       '// (Retro Switch, apply.py: BreRun\'s guest_language above, for the build without Switch 1)\n'
       'static uint64_t guest_language(const char *folder, IzGameLanguage selected) {\n'
       '    const uint64_t original = iz_game_language_code(selected);\n'
       '    char path[544];\n'
       '    struct stat st;\n'
       '    if (!original || !folder || !*folder ||\n'
       '        snprintf(path, sizeof path, "%s/control.nacp", folder) >= (int)sizeof path ||\n'
       '        lstat(path, &st) || !S_ISREG(st.st_mode) || st.st_size != 0x4000) return original;\n'
       '    FILE *f = fopen(path, "rb");\n'
       '    if (!f) return original;\n'
       '    unsigned char bytes[4];\n'
       '    bool ok = !fseek(f, 0x302c, SEEK_SET) && fread(bytes, 1, sizeof bytes, f) == sizeof bytes && !ferror(f);\n'
       '    if (fclose(f) || !ok) return original;\n'
       '    return iz_game_language_code(iz_supported_language(selected, 0, iz_le32(bytes)));\n'
       '}\n'
       '#endif\n\nbool iz_layered_switch_kit_location(')

# ---------------------------------------------------------------- BreRun's own screens in French when the console is
# (lang/fr.txt: the English as BreRun writes it, a tab, the French; made into a table sorted as strcmp sorts, looked up for each
# text drawn: browser.c's text and text_width, which draw the launcher's library and menus)
pairs = {}
for line in (here / 'lang' / 'fr.txt').read_text(encoding='utf-8').splitlines():
    if not line.strip() or line.startswith('#'):
        continue
    en, fr = line.split('\t')
    if en in pairs:
        sys.exit(f'apply.py: lang/fr.txt has « {en} » twice')
    pairs[en] = fr


def c_string(t):
    return '"' + ''.join('\\' + ch if ch in '"\\' else ch for ch in t) + '"'


rows = sorted(pairs.items(), key=lambda kv: kv[0].encode('utf-8'))
(src / 'br_lang_ui.h').write_text(
    "// Made by Retro Switch's port/brerun/apply.py from its lang/fr.txt: BreRun's screens in French (sorted as strcmp sorts)\n"
    + "#pragma once\n#include <string.h>\n"
    + "static const char *const br_ui_fr[][2] = {\n"
    + ''.join(f'    {{{c_string(en)}, {c_string(fr)}}},\n' for en, fr in rows) + "};\n"
    + (here / 'lang' / 'br_lang_ui.inc').read_text(encoding='utf-8'), encoding='utf-8')
browser = 'src/browser.c'
change(browser, 'static int text_width(const char *label, int scale) {\n    return measure_text(label, scale',
       '#include "br_lang_ui.h"\n'
       'const char *br_ui_label(const char *label) { return br_ui_tr(label); }  // (ui_labels.h\'s ui_label)\n'
       'static int text_width(const char *label, int scale) {\n    label = br_ui_tr(label);\n    return measure_text(label, scale')
# (BreRun 1.3's own hook for its labels, English only there: the labels it builds with a number, "Transfers 40%", go through it)
change('src/ui_labels.h', 'static inline const char *ui_label(const char *label) {\n    return label;\n}\n',
       'const char *br_ui_label(const char *label);  // (Retro Switch: browser.c, lang/fr.txt)\n'
       'static inline const char *ui_label(const char *label) {\n    return br_ui_label(label);\n}\n')
change(browser, 'static void text(int x, int y, const char *label, unsigned ink, unsigned background,\n'
                '                 int scale, int width) {\n    (void)background;\n',
       'static void text(int x, int y, const char *label, unsigned ink, unsigned background,\n'
       '                 int scale, int width) {\n    (void)background;\n    label = br_ui_tr(label);\n')

# ---------------------------------------------------------------- only Switch 2 games in the library (this build runs no other)
# (a Switch 1 game stays hidden unless sdmc:/switch/nx2-brerun/show-switch1 is there: lang/br_switch2_only.inc)
change('src/library_cache.c', 'size_t iz_library_filter_switch1(IzLibraryEntry *entries, size_t count) {\n'
                              '    size_t kept = 0;\n    for (size_t i = 0; i < count; ++i) {\n'
                              '        const IzLibraryEntry *entry = &entries[i];\n',
       (here / 'lang' / 'br_switch2_only.inc').read_text(encoding='utf-8')
       + 'size_t iz_library_filter_switch1(IzLibraryEntry *entries, size_t count) {\n'
       '    size_t kept = 0;\n    for (size_t i = 0; i < count; ++i) {\n'
       '        const IzLibraryEntry *entry = &entries[i];\n'
       '        if (br_hide_switch1(entry)) continue;\n')

if failed:
    sys.exit('\n\n'.join(failed))
print('apply.py: the cheats are in', brerun)
