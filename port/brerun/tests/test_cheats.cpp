// The cheats of port/brerun/cheats/ on a PC: Atmosphère's file format and VM against a stand-in for the game's memory (its main module,
// its data apart from its code as the Direct loader maps it, a heap), the search, a code made from it and saved.
//   g++ -std=gnu++20 -I../cheats test_cheats.cpp ../cheats/br_cheats.cpp ../cheats/br_cheat_vm.cpp -o /tmp/t && /tmp/t
#include "br_cheats.h"
#include "br_cheat_host.h"
#include <cstdarg>
#include <cstdio>
#include <cstring>
#include <map>
#include <string>

static uint8_t text_seg[0x4000], data_seg[0x4000], heap[0x10000], alias[0x2000];
static const uint64_t MAIN = 0x8000000;  // (the main module as the game counts it: code 0..0x4000, data 0x4000..0x8000)
static std::map<std::string, std::string> files;
static int fails;
static void check(bool ok, const char *what) {
    printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    fails += !ok;
}

extern "C" void br_plat_regions(BrRegions *r) {
    *r = {};
    r->main = {MAIN, 0x8000};
    r->heap = {(uint64_t)(uintptr_t)heap, sizeof heap};
    r->alias = {(uint64_t)(uintptr_t)alias, sizeof alias};
}
extern "C" uint64_t br_plat_translate(uint64_t a) {
    if (a >= MAIN && a < MAIN + 0x4000) return (uint64_t)(uintptr_t)text_seg + (a - MAIN);
    if (a >= MAIN + 0x4000 && a < MAIN + 0x8000) return (uint64_t)(uintptr_t)data_seg + (a - MAIN - 0x4000);
    return a;
}
static bool in(uint64_t a, size_t n, const void *p, size_t size) {
    const uint64_t b = (uint64_t)(uintptr_t)p;
    return a >= b && a + n <= b + size;
}
extern "C" bool br_plat_access(uint64_t a, size_t n, bool write) {
    return in(a, n, data_seg, sizeof data_seg) || in(a, n, heap, sizeof heap) || in(a, n, alias, sizeof alias) || (!write && in(a, n, text_seg, sizeof text_seg));
}
extern "C" unsigned br_plat_ranges(BrRange *out, unsigned) {
    out[0] = {(uint64_t)(uintptr_t)data_seg, sizeof data_seg};
    out[1] = {(uint64_t)(uintptr_t)heap, sizeof heap};
    out[2] = {(uint64_t)(uintptr_t)alias, sizeof alias};
    return 3;
}
extern "C" bool br_plat_load(const char *path, char *buf, size_t room, size_t *got) {
    auto f = files.find(path);
    if (f == files.end()) return false;
    *got = f->second.size() < room ? f->second.size() : room;
    memcpy(buf, f->second.data(), *got);
    return true;
}
extern "C" bool br_plat_save(const char *path, const char *data, size_t size) {
    files[path] = std::string(data, size);
    return true;
}
extern "C" void br_plat_log(const char *line) { printf("[cheats] %s\n", line); }
static uint32_t u32_at(const void *p) {
    uint32_t v;
    memcpy(&v, p, 4);
    return v;
}

int main() {
    const char *dir = "sdmc:/switch/nx2-brerun/contents/0100000000010000";
    uint8_t bid[32] = {0x12, 0x34, 0x56, 0x78, 0x9a, 0xbc, 0xde, 0xf0};
    files[std::string(dir) + "/cheats/123456789ABCDEF0.txt"] =
        "{Master}\n04000000 00004010 00000007\n\n"
        "[99 coins]\n04000000 00004000 00000063\n\n"
        "[A: 1000 HP]\n80000001\n04100000 00000020 000003E8\n20000000\n";
    files[std::string(dir) + "/cheats/toggles.txt"] = "[99 coins]\ntrue\n";
    br_cheats_open(dir, 0x0100000000010000ull, bid);
    check(br_cheats_count() == 3 && br_cheats_master(0) && !strcmp(br_cheats_name(1), "99 coins") && br_cheats_on(1) && !br_cheats_on(2),
          "Atmosphere's file read: the master code, two codes, which are on (toggles.txt)");
    br_cheats_frame(1000000000ull);
    check(u32_at(data_seg + 0x10) == 7 && u32_at(data_seg) == 99, "the codes that are on run: main+offset reaches the module's data, apart from its code");
    br_cheats_toggle(2);
    br_cheats_frame(2000000000ull);
    const bool waited = u32_at(heap + 0x20) == 0;
    br_cheats_keys(1);  // (A held)
    br_cheats_frame(3000000000ull);
    check(waited && u32_at(heap + 0x20) == 1000 && files[std::string(dir) + "/cheats/toggles.txt"].find("[A: 1000 HP]\ntrue") != std::string::npos,
          "a code turned on: saved in toggles.txt; its key condition (A) waits for the key, then the heap is written");
    // the search: 100 in three places, one of them goes down to 99, the others stay
    uint32_t v = 100;
    memcpy(heap + 0x100, &v, 4), memcpy(heap + 0x204, &v, 4), memcpy(data_seg + 0x40, &v, 4);
    br_search_request_new(BR_T_U32, 100);
    br_cheats_frame(4000000000ull);
    const unsigned first = br_search_count();
    v = 99;
    memcpy(heap + 0x204, &v, 4);
    br_search_request_filter(BR_F_DECREASED, 0);
    br_cheats_frame(4000000001ull);
    uint64_t off = 0;
    const char *where = br_search_where(0, &off);
    check(first == 3 && br_search_count() == 1 && !strcmp(where, "heap") && off == 0x204, "the search: a known value, then what decreased: one left, heap+204");
    check(br_search_make_code(0, 100), "a code made from it");
    br_cheats_frame(5000000000ull);
    const std::string saved = files[std::string(dir) + "/cheats/123456789ABCDEF0.txt"];
    check(u32_at(heap + 0x204) == 100 && saved.find("[Retro Switch: heap+204 = 100]\n04100000 00000204 00000064") != std::string::npos &&
          saved.find("{Master}") == 0 && br_cheats_count() == 4, "the code runs, saved in the file with the others (Atmosphere's format)");
    // the main module's data found by the search, as a code counts it (main+offset)
    br_search_request_new(BR_T_U32, 100);
    br_cheats_frame(6000000000ull);
    bool main_found = false;
    for (unsigned i = 0; i < br_search_count(); i++) {
        if (!strcmp(br_search_where(i, &off), "main")) main_found = off == 0x4040;
    }
    check(main_found, "a value in the main module's data: main+4040, as the game counts it");
    // a float
    float f = 250.0f;
    memcpy(heap + 0x300, &f, 4);
    br_search_request_new(BR_T_F32, 250);
    br_cheats_frame(7000000000ull);
    char shown[32];
    uint64_t now = 0;
    br_search_now(0, &now);
    br_search_format(BR_T_F32, now, shown, sizeof shown);
    check(br_search_count() == 1 && !strcmp(shown, "250.000"), "a float found by the whole number typed");
    // in the memory the game mapped in the alias region: a code of region 2, as Atmosphère's
    uint32_t hp = 77777;
    memcpy(alias + 0x120, &hp, 4);
    br_search_request_new(BR_T_U32, 77777);
    br_cheats_frame(8000000000ull);
    const bool in_alias = br_search_count() == 1 && !strcmp(br_search_where(0, &off), "alias") && off == 0x120;
    check(in_alias && br_search_make_code(0, 99), "a value in the alias region: alias+120, a code made from it");
    br_cheats_frame(9000000000ull);
    check(u32_at(alias + 0x120) == 99 && files[std::string(dir) + "/cheats/" + "123456789ABCDEF0.txt"].find("04200000 00000120 00000063") != std::string::npos,
          "the alias code: written as 04200000 (region 2), and the game's value held");
    // a code renamed, its value changed, then deleted (from the menu: done at the next frame)
    const std::string codes = std::string(dir) + "/cheats/123456789ABCDEF0.txt";
    unsigned alias_code = br_cheats_count();
    for (unsigned i = 0; i < br_cheats_count(); i++)
        if (strstr(br_cheats_name(i), "alias+120")) alias_code = i;
    uint64_t kept = 0;
    check(br_cheats_value(alias_code, &kept) && kept == 99, "the value a code keeps, read back");
    br_cheats_rename(alias_code, "Cœurs infinis");
    br_cheats_frame(9100000000ull);
    check(!strcmp(br_cheats_name(alias_code), "Cœurs infinis") && files[codes].find("[Cœurs infinis]\n04200000 00000120 00000063") != std::string::npos &&
              files[std::string(dir) + "/cheats/toggles.txt"].find("[Cœurs infinis]\ntrue") != std::string::npos,
          "renamed: the file and toggles.txt say the new name");
    br_cheats_set_value(alias_code, 20);
    br_cheats_frame(9200000000ull);
    br_cheats_frame(9300000000ull);
    check(u32_at(alias + 0x120) == 20 && files[codes].find("04200000 00000120 00000014") != std::string::npos, "its value changed: written, and held");
    const unsigned before = br_cheats_count();
    br_cheats_delete(alias_code);
    br_cheats_frame(9400000000ull);
    check(br_cheats_count() == before - 1 && files[codes].find("Cœurs") == std::string::npos, "deleted: gone from the list and the file");
    // in French
    br_lang_fr = 1;
    check(!strcmp(br_search_filter_name(BR_F_CHANGED), "A changé"), "the menu's words in French when the console is");
    br_lang_fr = 0;
    // no file: said
    br_cheats_open("sdmc:/x", 1, bid);
    check(br_cheats_count() == 0 && strstr(br_cheats_message(), "No codes for build 123456789ABCDEF0"), "no codes file: said, with the build id");
    files["sdmc:/x/cheats/123456789ABCDEF0.txt"] = "[bad]\n0400ZZZZ\n";
    br_cheats_open("sdmc:/x", 1, bid);
    check(br_cheats_count() == 0 && strstr(br_cheats_message(), "can't be read"), "a broken file: nothing run, said");
    printf(fails ? "%d FAILED\n" : "PASS\n", fails);
    return fails != 0;
}
