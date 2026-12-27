// SPDX-License-Identifier: GPL-2.0-only
// Retro Switch's cheats for NX2 BreRun (br_cheats.h): the codes' files (parsed as Atmosphère's dmnt parses them), the VM run 12
// times a second, and the search of the game's memory.
#include "br_cheats.h"
#include "br_cheat_host.h"
#include "br_cheat_vm.hpp"
#include <cctype>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <strings.h>

using br::cheat::CheatEntry;
using br::cheat::CheatProcessMetadata;
using br::cheat::CheatVirtualMachine;

extern "C" {
int br_lang_fr;  // (the menu and its messages in French: br_cheat_nx.c sets it, from the console's language)
}

namespace {
const char *T(const char *en, const char *fr) { return br_lang_fr ? fr : en; }

// Text made without the C library: the game's threads (where the VM, the search and the menu run) have the console's own
// thread-local storage, not the C library's, so snprintf and the like aren't for them (nx2.h). These only write into `out`.
struct Out {
    char *p;
    size_t room, at;
    Out(char *b, size_t r) : p(b), room(r), at(0) {
        if (room) p[0] = 0;
    }
    Out &s(const char *t) {
        while (t && *t && at + 1 < room) p[at++] = *t++;
        if (room) p[at] = 0;
        return *this;
    }
    Out &c(char ch) {
        if (at + 1 < room) p[at++] = ch, p[at] = 0;
        return *this;
    }
    Out &u(uint64_t v) {
        char d[21];
        int n = 0;
        do d[n++] = (char)('0' + v % 10), v /= 10;
        while (v);
        while (n) c(d[--n]);
        return *this;
    }
    Out &x(uint64_t v, int digits = 0) {  // (upper case; at least `digits`)
        char d[16];
        int n = 0;
        do d[n++] = "0123456789ABCDEF"[v & 15], v >>= 4;
        while (v);
        while (n < digits) d[n++] = '0';
        while (n) c(d[--n]);
        return *this;
    }
    Out &f3(double v) {  // (three decimals)
        if (v != v) return s("nan");
        if (v < 0) c('-'), v = -v;
        if (v > 1e15) return s("big");
        uint64_t whole = (uint64_t)v, frac = (uint64_t)((v - (double)whole) * 1000 + 0.5);
        if (frac >= 1000) whole++, frac -= 1000;
        u(whole).c('.');
        c((char)('0' + frac / 100)).c((char)('0' + frac / 10 % 10)).c((char)('0' + frac % 10));
        return *this;
    }
};

CheatEntry entries[BR_CHEATS_MAX];  // (0: the master code, as dmnt keeps it)
unsigned entry_count;               // (the last one used + 1)
CheatVirtualMachine vm;
CheatProcessMetadata meta;
char dir[256], codes_path[320], toggles_path[320], build[17], message[160];
char text[64 * 1024];
volatile bool reload, any_on;
uint64_t keys, last_run;

void say(const char *a, const char *b = "", const char *c = "") {
    Out(message, sizeof message).s(a).s(b).s(c);
    br_plat_log(message);
}

// ---------------------------------------------------------------- the files (dmnt_cheat_api.cpp's ParseCheats, ParseCheatToggles)
CheatEntry *free_entry() {
    for (unsigned i = 1; i < BR_CHEATS_MAX; i++)
        if (!entries[i].definition.num_opcodes && !entries[i].definition.readable_name[0]) {
            if (i + 1 > entry_count) entry_count = i + 1;
            return &entries[i];
        }
    return nullptr;
}

bool parse_cheats(const char *s, size_t len) {
    size_t i = 0;
    CheatEntry *cur = nullptr;
    while (i < len) {
        if (std::isspace((unsigned char)s[i])) {
            i++;
        } else if (s[i] == '[' || s[i] == '{') {
            const char close = s[i] == '[' ? ']' : '}';
            if (close == ']') {
                cur = free_entry();
                if (!cur) return false;
            } else {
                cur = &entries[0];
                if (cur->definition.num_opcodes > 0) return false;  // (one master code)
                if (!entry_count) entry_count = 1;
            }
            size_t j = i + 1;
            while (j < len && s[j] != close) j++;
            if (j >= len) return false;
            size_t n = j - i - 1;
            if (n >= sizeof cur->definition.readable_name) n = sizeof cur->definition.readable_name - 1;
            memcpy(cur->definition.readable_name, s + i + 1, n);
            cur->definition.readable_name[n] = 0;
            if (!cur->definition.readable_name[0]) strcpy(cur->definition.readable_name, "?");
            i = j + 1;
        } else if (std::isxdigit((unsigned char)s[i])) {
            if (!cur || cur->definition.num_opcodes >= 0x100) return false;
            for (size_t j = 1; j < 8; j++)
                if (i + j >= len || !std::isxdigit((unsigned char)s[i + j])) return false;
            char hex[9] = {0};
            memcpy(hex, s + i, 8);
            cur->definition.opcodes[cur->definition.num_opcodes++] = (uint32_t)strtoul(hex, nullptr, 16);
            i += 8;
        } else {
            return false;
        }
    }
    if (entries[0].definition.num_opcodes) entries[0].enabled = true;
    return true;
}

CheatEntry *by_name(const char *name) {
    for (unsigned i = 1; i < entry_count; i++)
        if (entries[i].definition.num_opcodes && !strcmp(entries[i].definition.readable_name, name)) return &entries[i];
    return nullptr;
}

void parse_toggles(const char *s, size_t len) {
    size_t i = 0;
    while (i < len) {
        if (std::isspace((unsigned char)s[i])) {
            i++;
            continue;
        }
        if (s[i] != '[') return;
        size_t j = i + 1;
        while (j < len && s[j] != ']') j++;
        if (j >= len) return;
        char name[0x40] = {0};
        size_t n = j - i - 1 < sizeof name - 1 ? j - i - 1 : sizeof name - 1;
        memcpy(name, s + i + 1, n);
        i = j + 1;
        while (i < len && std::isspace((unsigned char)s[i])) i++;
        j = i;
        while (j < len && !std::isspace((unsigned char)s[j])) j++;
        char word[8] = {0};
        memcpy(word, s + i, j - i < 7 ? j - i : 7);
        if (CheatEntry *e = by_name(name)) {
            if (!strcasecmp(word, "1") || !strcasecmp(word, "true") || !strcasecmp(word, "on")) e->enabled = true;
            else if (!strcasecmp(word, "0") || !strcasecmp(word, "false") || !strcasecmp(word, "off")) e->enabled = false;
        }
        i = j;
    }
}

void save_toggles() {
    Out o(text, sizeof text);
    for (unsigned i = 1; i < entry_count; i++)
        if (entries[i].definition.num_opcodes)
            o.c('[').s(entries[i].definition.readable_name).s("]\n").s(entries[i].enabled ? "true" : "false").s("\n\n");
    if (!br_plat_save(toggles_path, text, o.at)) say(T("toggles.txt could not be written", "toggles.txt n'a pas pu être écrit"));
}

// The codes as text, as Atmosphère's files have them (to add one to the file)
size_t write_codes(char *out, size_t room) {
    Out o(out, room);
    for (unsigned i = 0; i < entry_count; i++) {
        const auto &d = entries[i].definition;
        if (!d.num_opcodes) continue;
        o.c(i ? '[' : '{').s(d.readable_name).s(i ? "]\n" : "}\n");
        for (unsigned k = 0; k < d.num_opcodes; k++) o.x(d.opcodes[k], 8).c((k % 3 == 2 || k + 1 == d.num_opcodes) ? '\n' : ' ');
        o.c('\n');
    }
    return o.at;
}

void load_program() {
    bool on = false;
    for (unsigned i = 0; i < entry_count; i++) on |= entries[i].enabled && entries[i].definition.num_opcodes;
    if (!vm.LoadProgram(entries, entry_count)) say(T("Too many code lines are on at once (more than 1024)", "Trop de lignes de code actives à la fois (plus de 1024)"));
    any_on = on;
}

// ---------------------------------------------------------------- the search
struct Hit {
    uint64_t address, value;
};
Hit hits[BR_SEARCH_MAX];
unsigned hit_count;
bool hit_more, started;
BrSearchType hit_type;
volatile int request;  // 0 none, 1 new, 2 filter
BrSearchType request_type;
BrSearchFilter request_filter;
uint64_t request_value;

unsigned width_of(BrSearchType t) { return t == BR_T_U8 ? 1 : t == BR_T_U16 ? 2 : t == BR_T_U64 ? 8 : 4; }

uint64_t load(const void *p, unsigned w) {
    switch (w) {
    case 1: return *(const uint8_t *)p;
    case 2: { uint16_t v; memcpy(&v, p, 2); return v; }
    case 4: { uint32_t v; memcpy(&v, p, 4); return v; }
    default: { uint64_t v; memcpy(&v, p, 8); return v; }
    }
}

double as_number(BrSearchType t, uint64_t v) {
    if (t == BR_T_F32) {
        float f;
        uint32_t b = (uint32_t)v;
        memcpy(&f, &b, 4);
        return f;
    }
    return (double)v;
}

// (a float matches a whole number typed when it rounds to it)
bool equals(BrSearchType t, uint64_t now, uint64_t want) {
    if (t != BR_T_F32) return now == want;
    const double f = as_number(t, now);
    return std::isfinite(f) && std::fabs(f - (double)want) < 0.5;
}

void search_new(BrSearchType t, uint64_t value) {
    static BrRange ranges[1024];
    const unsigned n = br_plat_ranges(ranges, 1024);
    const unsigned w = width_of(t);
    hit_count = 0;
    hit_more = false;
    hit_type = t;
    started = true;
    uint64_t scanned = 0;
    for (unsigned r = 0; r < n; r++) {
        uint64_t a = (ranges[r].base + w - 1) & ~(uint64_t)(w - 1);
        const uint64_t end = ranges[r].base + ranges[r].size;
        scanned += ranges[r].size;
        for (; a + w <= end; a += w) {
            const uint64_t v = load((const void *)(uintptr_t)a, w);
            if (!equals(t, v, value)) continue;
            if (hit_count < BR_SEARCH_MAX) hits[hit_count++] = {a, v};
            else hit_more = true;
        }
    }
    char what[64];
    Out(what, sizeof what).u(hit_count).s(T(" found in ", " trouvés dans ")).u(scanned >> 20).s(T(" MiB", " Mio"));
    say(what, hit_more ? T(" (more were left out: narrow it down)", " (d'autres laissés de côté : affine)") : "");
}

void search_filter(BrSearchFilter f, uint64_t value) {
    const unsigned w = width_of(hit_type);
    unsigned kept = 0;
    for (unsigned i = 0; i < hit_count; i++) {
        const uint64_t a = hits[i].address;
        if (!br_plat_access(a, w, false)) continue;
        const uint64_t now = load((const void *)(uintptr_t)a, w), was = hits[i].value;
        const double n = as_number(hit_type, now), o = as_number(hit_type, was);
        bool keep = false;
        switch (f) {
        case BR_F_EQUAL: keep = equals(hit_type, now, value); break;
        case BR_F_CHANGED: keep = now != was; break;
        case BR_F_UNCHANGED: keep = now == was; break;
        case BR_F_INCREASED: keep = n > o; break;
        case BR_F_DECREASED: keep = n < o; break;
        default: break;
        }
        if (keep) hits[kept++] = {a, now};
    }
    hit_count = kept;
    hit_more = false;
    char what[32];
    Out(what, sizeof what).u(kept).s(T(" left", " restants"));
    say(what);
}
}  // namespace

// ---------------------------------------------------------------- the VM's view of the game
extern "C" bool br_cheat_read(uint64_t address, void *out, size_t size) {
    const uint64_t a = br_plat_translate(address);
    if (!br_plat_access(a, size, false)) return false;
    memcpy(out, (const void *)(uintptr_t)a, size);
    return true;
}

// (what the codes wrote at their first run as they are now: said in the log, a code that reaches nothing is seen so)
static unsigned written, refused;
static uint64_t refused_at;
extern "C" bool br_cheat_write(uint64_t address, const void *in, size_t size) {
    const uint64_t a = br_plat_translate(address);
    if (!br_plat_access(a, size, true)) {
        if (!refused++) refused_at = address;
        return false;
    }
    memcpy((void *)(uintptr_t)a, in, size);
    written++;
    return true;
}

extern "C" uint64_t br_cheat_keys_held(void) { return keys; }

extern "C" void br_cheat_debug_log(uint32_t id, uint64_t value) {
    char line[48];
    Out(line, sizeof line).s("debug log ").x(id, 8).s(": ").x(value, 16);
    br_plat_log(line);
}

// ---------------------------------------------------------------- the API
extern "C" void br_cheats_open(const char *data_dir, uint64_t title_id, const uint8_t build_id[32]) {
    memset(entries, 0, sizeof entries);
    entry_count = 0;
    hit_count = 0;
    started = hit_more = false;
    message[0] = 0;
    Out(dir, sizeof dir).s(data_dir);
    Out b(build, sizeof build);
    for (unsigned i = 0; i < 8; i++) b.x(build_id[i], 2);
    Out(codes_path, sizeof codes_path).s(dir).s("/cheats/").s(build).s(".txt");
    Out(toggles_path, sizeof toggles_path).s(dir).s("/cheats/toggles.txt");
    BrRegions r;
    br_plat_regions(&r);
    meta = {};
    meta.program_id = title_id;
    meta.main_nso_extents = {r.main.base, r.main.size};
    meta.heap_extents = {r.heap.base, r.heap.size};
    meta.alias_extents = {r.alias.base, r.alias.size};
    meta.aslr_extents = {r.aslr.base, r.aslr.size};
    memcpy(meta.main_nso_module_id, build_id, 0x20);
    size_t got = 0;
    const char *from = codes_path;
    char other[200];
    if (!br_plat_load(codes_path, text, sizeof text - 1, &got)) {
        Out(other, sizeof other).s("sdmc:/atmosphere/contents/").x(title_id, 16).s("/cheats/").s(build).s(".txt");
        from = br_plat_load(other, text, sizeof text - 1, &got) ? other : nullptr;
    }
    if (!from) {
        char why[80];
        Out(why, sizeof why).s(build).s(T(" yet (cheats/", " pour l'instant (cheats/")).s(build).s(".txt)");
        say(T("No codes for build ", "Pas de codes pour la version "), why);
    } else if (!parse_cheats(text, got)) {
        memset(entries, 0, sizeof entries);
        entry_count = 0;
        say(T("The codes file can't be read as Atmosphere's: ", "Le fichier de codes ne se lit pas comme ceux d'Atmosphère : "), from);
    } else {
        say(from);
        message[0] = 0;  // (in the log only: the menu's own help is said instead)
        if (br_plat_load(toggles_path, text, sizeof text - 1, &got)) parse_toggles(text, got);
    }
    load_program();
    char line[128];
    Out(line, sizeof line).s("main ").x(r.main.base).s(" (+").x(r.main.size).s("), heap ").x(r.heap.base).s(" (+").x(r.heap.size)
        .s("), ").u(br_cheats_count()).s(" codes");
    br_plat_log(line);
}

namespace {
extern volatile int edit_op;
void do_edit();
}  // namespace

extern "C" void br_cheats_frame(uint64_t now_ns) {
    const int req = request;
    if (req) {
        if (req == 1) search_new(request_type, request_value);
        else search_filter(request_filter, request_value);
        request = 0;
    }
    static bool tell;
    if (edit_op) {
        do_edit();
        edit_op = 0;
    }
    if (reload) {
        reload = false;
        load_program();
        tell = true;
    }
    if (!any_on || now_ns - last_run < 1000000000ull / 12) return;
    last_run = now_ns;
    written = refused = 0;
    vm.Execute(&meta);
    if (tell) {
        tell = false;
        char line[96];
        Out o(line, sizeof line);
        o.s("the codes on wrote ").u(written).s(" value(s)");
        if (refused) o.s(", ").u(refused).s(" refused (the first at ").x(refused_at).s(": not mapped, or not writable)");
        br_plat_log(line);
    }
}

extern "C" void br_cheats_keys(uint64_t buttons) { keys = buttons; }

extern "C" unsigned br_cheats_count(void) {
    unsigned n = 0;
    for (unsigned i = 0; i < entry_count; i++) n += entries[i].definition.num_opcodes > 0;
    return n;
}

static CheatEntry *nth(unsigned i) {
    for (unsigned k = 0; k < entry_count; k++)
        if (entries[k].definition.num_opcodes && !i--) return &entries[k];
    return nullptr;
}

extern "C" const char *br_cheats_name(unsigned i) {
    CheatEntry *e = nth(i);
    return e ? e->definition.readable_name : "";
}
extern "C" bool br_cheats_on(unsigned i) {
    CheatEntry *e = nth(i);
    return e && e->enabled;
}
extern "C" bool br_cheats_master(unsigned i) {
    CheatEntry *e = nth(i);
    return e == &entries[0];
}
extern "C" void br_cheats_toggle(unsigned i) {
    CheatEntry *e = nth(i);
    if (!e || e == &entries[0]) return;
    e->enabled = !e->enabled;
    reload = true;
    save_toggles();
}
// ---------------------------------------------------------------- a code changed from the menu: its name, its value, or gone
// (asked from the menu, done at the next frame as the search is: the VM isn't running then)
namespace {
volatile int edit_op;  // 0 none, 1 name, 2 value, 3 delete
unsigned edit_index;
uint64_t edit_value;
char edit_name[sizeof entries[0].definition.readable_name];

// One value kept, as a code made by the search is: a type 0 code alone (0TMR00AA AAAAAAAA VVVVVVVV, or VVVVVVVV VVVVVVVV for 8 bytes)
bool one_value(const CheatEntry *e, unsigned *width) {
    const auto &d = e->definition;
    if (!d.num_opcodes || d.opcodes[0] >> 28) return false;
    const unsigned w = d.opcodes[0] >> 24 & 0xF;
    if ((w == 8 && d.num_opcodes != 4) || ((w == 1 || w == 2 || w == 4) && d.num_opcodes != 3)) return false;
    *width = w;
    return true;
}
// (a float's code, as the search makes one: its name says the value in decimals)
bool float_named(const char *name) {
    const char *eq = strstr(name, " = ");
    return eq && strchr(eq, '.');
}

bool save_codes() {
    const size_t n = write_codes(text, sizeof text);
    if (!br_plat_save(codes_path, text, n)) {
        say(T("This couldn't be written: ", "Ceci n'a pas pu être écrit : "), codes_path);
        return false;
    }
    save_toggles();
    return true;
}

void do_edit() {
    const int op = edit_op;
    CheatEntry *e = nth(edit_index);
    if (!e || e == &entries[0]) return;
    auto &d = e->definition;
    if (op == 1) {
        if (!edit_name[0]) return;
        Out(d.readable_name, sizeof d.readable_name).s(edit_name);
        if (save_codes()) say(T("Renamed: ", "Renommé : "), d.readable_name);
    } else if (op == 2) {
        unsigned w = 0;
        if (!one_value(e, &w)) return;
        uint64_t v = edit_value;
        if (float_named(d.readable_name)) {
            const float f = (float)v;
            uint32_t b;
            memcpy(&b, &f, 4);
            v = b;
        }
        if (w == 8) d.opcodes[2] = (uint32_t)(v >> 32), d.opcodes[3] = (uint32_t)v;
        else d.opcodes[2] = (uint32_t)(w == 1 ? v & 0xFF : w == 2 ? v & 0xFFFF : v);
        // (a name the search made says the value: said again)
        if (!strncmp(d.readable_name, "Retro Switch: ", 14))
            if (char *eq = strstr(d.readable_name, " = ")) {
                const size_t at = (size_t)(eq - d.readable_name) + 3;
                char shown[32];
                br_search_format(float_named(d.readable_name) ? BR_T_F32 : BR_T_U64, v, shown, sizeof shown);
                Out o(d.readable_name + at, sizeof d.readable_name - at);
                o.s(shown);
            }
        reload = true;
        if (save_codes()) say(T("Value changed: ", "Valeur changée : "), d.readable_name);
    } else if (op == 3) {
        char gone[sizeof d.readable_name];
        Out(gone, sizeof gone).s(d.readable_name);
        const unsigned at = (unsigned)(e - entries);
        for (unsigned k = at; k + 1 < entry_count; k++) entries[k] = entries[k + 1];
        entries[--entry_count] = CheatEntry{};
        reload = true;
        if (save_codes()) say(T("Deleted: ", "Supprimé : "), gone);
    }
}
}  // namespace

extern "C" bool br_cheats_value(unsigned i, uint64_t *value) {
    CheatEntry *e = nth(i);
    unsigned w = 0;
    if (!e || e == &entries[0] || !one_value(e, &w)) return false;
    const auto &d = e->definition;
    uint64_t v = w == 8 ? (uint64_t)d.opcodes[2] << 32 | d.opcodes[3] : d.opcodes[2];
    if (float_named(d.readable_name)) {
        float f;
        uint32_t b = (uint32_t)v;
        memcpy(&f, &b, 4);
        v = f > 0 && f < 1e10f ? (uint64_t)(f + 0.5f) : 0;
    }
    *value = v;
    return true;
}
extern "C" void br_cheats_rename(unsigned i, const char *name) {
    Out(edit_name, sizeof edit_name).s(name);
    edit_index = i;
    edit_op = 1;
}
extern "C" void br_cheats_set_value(unsigned i, uint64_t value) {
    edit_value = value, edit_index = i;
    edit_op = 2;
}
extern "C" void br_cheats_delete(unsigned i) {
    edit_index = i;
    edit_op = 3;
}
extern "C" bool br_cheats_editing(void) { return edit_op != 0; }

extern "C" const char *br_cheats_build(void) { return build; }
extern "C" const char *br_cheats_message(void) { return message; }

extern "C" const char *br_search_type_name(BrSearchType t) {
    static const char *const names[] = {"8-bit", "16-bit", "32-bit", "64-bit", "Float"};
    static const char *const fr[] = {"8 bits", "16 bits", "32 bits", "64 bits", "Flottant"};
    return t < BR_T_COUNT ? (br_lang_fr ? fr : names)[t] : "?";
}
extern "C" const char *br_search_filter_name(BrSearchFilter f) {
    static const char *const names[] = {"Equal to the value", "Changed", "Unchanged", "Increased", "Decreased"};
    static const char *const fr[] = {"Égal à la valeur", "A changé", "N'a pas changé", "A augmenté", "A diminué"};
    return f < BR_F_COUNT ? (br_lang_fr ? fr : names)[f] : "?";
}
extern "C" void br_search_request_new(BrSearchType t, uint64_t value) {
    request_type = t, request_value = value;
    request = 1;
}
extern "C" void br_search_request_filter(BrSearchFilter f, uint64_t value) {
    if (!started) return;
    request_filter = f, request_value = value;
    request = 2;
}
extern "C" bool br_search_busy(void) { return request != 0; }
extern "C" bool br_search_started(void) { return started; }
extern "C" unsigned br_search_count(void) { return hit_count; }
extern "C" bool br_search_more(void) { return hit_more; }
extern "C" BrSearchType br_search_type(void) { return hit_type; }
extern "C" uint64_t br_search_address(unsigned i) { return i < hit_count ? hits[i].address : 0; }
extern "C" bool br_search_now(unsigned i, uint64_t *value) {
    const unsigned w = width_of(hit_type);
    if (i >= hit_count || !br_plat_access(hits[i].address, w, false)) return false;
    *value = load((const void *)(uintptr_t)hits[i].address, w);
    return true;
}
extern "C" void br_search_clear(void) {
    hit_count = 0;
    started = hit_more = false;
}

// Where an address is, as a code counts it: the main module (its own offset: br_plat_translate is the other way), else the heap
static unsigned region_of(uint64_t a, uint64_t *offset) {
    BrRegions r;
    br_plat_regions(&r);
    for (uint64_t off = 0; off < r.main.size; off += 0x1000) {  // (the module's pages: its data may be apart from its code)
        const uint64_t page = br_plat_translate(r.main.base + off);
        if (a >= page && a < page + 0x1000) {
            *offset = off + (a - page);
            return 0;
        }
    }
    if (a >= r.heap.base && a < r.heap.base + r.heap.size) {
        *offset = a - r.heap.base;
        return 1;
    }
    if (a >= r.alias.base && a < r.alias.base + r.alias.size) {
        *offset = a - r.alias.base;
        return 2;
    }
    *offset = a;
    return 4;  // (an address of its own: Atmosphère's "non-relative")
}

extern "C" const char *br_search_where(unsigned i, uint64_t *offset) {
    const unsigned region = region_of(br_search_address(i), offset);
    return region == 0 ? "main" : region == 1 ? "heap" : region == 2 ? "alias" : "addr";
}

extern "C" bool br_search_make_code(unsigned i, uint64_t value) {
    if (i >= hit_count) return false;
    uint64_t off = 0;
    const unsigned region = region_of(hits[i].address, &off), w = width_of(hit_type);
    if (hit_type == BR_T_F32) {
        const float f = (float)value;
        uint32_t b;
        memcpy(&b, &f, 4);
        value = b;
    }
    CheatEntry *e = free_entry();
    if (!e) {
        say(T("No room for another code (127 at most)", "Plus de place pour un code (127 au plus)"));
        return false;
    }
    const char *where = region == 0 ? "main" : region == 1 ? "heap" : region == 2 ? "alias" : "addr";
    char shown[32];
    br_search_format(hit_type, value, shown, sizeof shown);
    Out(e->definition.readable_name, sizeof e->definition.readable_name).s("Retro Switch: ").s(where).c('+').x(off).s(" = ").s(shown);
    // Type 0, "store static": 0TMR00AA AAAAAAAA VVVVVVVV (VVVVVVVV): T the width, M the region, R the offset register (none)
    auto &d = e->definition;
    d.num_opcodes = 0;
    d.opcodes[d.num_opcodes++] = (uint32_t)(w << 24 | region << 20 | ((off >> 32) & 0xFF));
    d.opcodes[d.num_opcodes++] = (uint32_t)off;
    if (w == 8) d.opcodes[d.num_opcodes++] = (uint32_t)(value >> 32);
    d.opcodes[d.num_opcodes++] = (uint32_t)value;
    e->enabled = true;
    reload = true;
    const size_t n = write_codes(text, sizeof text);
    if (!br_plat_save(codes_path, text, n)) {
        say(T("The code is on, but this couldn't be written: ", "Le code est actif, mais ceci n'a pas pu être écrit : "), codes_path);
        return false;
    }
    save_toggles();
    say(T("Code made and saved: ", "Code créé et enregistré : "), d.readable_name);
    return true;
}

extern "C" void br_search_format(BrSearchType t, uint64_t value, char *out, size_t room) {
    if (t == BR_T_F32) Out(out, room).f3(as_number(t, value));
    else Out(out, room).u(value);
}
