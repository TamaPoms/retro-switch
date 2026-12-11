// port/switch/cheats.cpp on a PC: the Gateway engine on a fake memory, the files' text, and the search.
//   g++ -std=c++20 -DCHEATS_TEST -Iport/switch tools/switch/test_cheats.cpp port/switch/cheats.cpp -o /tmp/test_cheats && /tmp/test_cheats
#include <cassert>
#include <cstdio>
#include <cstring>
#include <map>

#include "cheats.h"

using namespace cheats;

struct Fake : Memory {
    std::map<uint32_t, uint8_t> m;  // unset bytes read 0; [lo, hi) is all there is
    uint32_t lo = 0x00100000, hi = 0x40000000;
    bool read(uint32_t a, void *out, uint32_t n) override {
        if (a < lo || a + n > hi) return false;
        for (uint32_t i = 0; i < n; i++) ((uint8_t *)out)[i] = m.count(a + i) ? m[a + i] : 0;
        return true;
    }
    bool write(uint32_t a, const void *in, uint32_t n) override {
        if (a < lo || a + n > hi) return false;
        for (uint32_t i = 0; i < n; i++) m[a + i] = ((const uint8_t *)in)[i];
        return true;
    }
    uint32_t r32(uint32_t a) { uint32_t v; read(a, &v, 4); return v; }
    uint16_t r16(uint32_t a) { uint16_t v; read(a, &v, 2); return v; }
    uint8_t r8(uint32_t a) { uint8_t v; read(a, &v, 1); return v; }
    void w32(uint32_t a, uint32_t v) { write(a, &v, 4); }
};

static int checks;
#define CHECK(x)                                                         \
    do {                                                                 \
        if (!(x)) {                                                      \
            fprintf(stderr, "FAILED line %d: %s\n", __LINE__, #x);       \
            return 1;                                                    \
        }                                                                \
        checks++;                                                        \
    } while (0)

int main() {
    {  // writes, and an offset for addresses past 28 bits
        Fake f;
        execute({{0x08000010, 0x11223344}, {0x18000020, 0xAABBCCDD}, {0x28000030, 0x1234}}, 0, f);
        CHECK(f.r32(0x08000010) == 0x11223344 && f.r16(0x08000020) == 0xCCDD && f.r8(0x08000030) == 0x34 && f.r8(0x08000031) == 0);
        execute({{0xD3000000, 0x30000000}, {0x00000100, 7}, {0xD2000000, 0}, {0x00100200, 9}}, 0, f);
        CHECK(f.r32(0x30000100) == 7 && f.r32(0x00100200) == 9);
    }
    {  // conditions: 32 and 16 bits (with a mask), nested, D0 and D2
        Fake f;
        f.w32(0x08000000, 5);
        execute({{0x58000000, 5}, {0x08000004, 1}, {0xD0000000, 0}, {0x58000000, 6}, {0x08000008, 1}, {0xD0000000, 0}, {0x0800000C, 1}}, 0, f);
        CHECK(f.r32(0x08000004) == 1 && f.r32(0x08000008) == 0 && f.r32(0x0800000C) == 1);
        // 3: value > word; 4: value < word
        execute({{0x38000000, 6}, {0x08000010, 1}, {0xD0000000, 0}, {0x48000000, 6}, {0x08000014, 1}, {0xD2000000, 0}}, 0, f);
        CHECK(f.r32(0x08000010) == 1 && f.r32(0x08000014) == 0);
        // a failed condition skips the conditions inside it, and their D0s
        execute({{0x68000000, 5}, {0x58000000, 5}, {0x08000018, 1}, {0xD0000000, 0}, {0x0800001C, 1}, {0xD0000000, 0}, {0x08000020, 1}}, 0, f);
        CHECK(f.r32(0x08000018) == 0 && f.r32(0x0800001C) == 0 && f.r32(0x08000020) == 1);
        f.w32(0x08000100, 0xFF12);
        execute({{0x98000100, 0xFF000012}, {0x08000024, 1}, {0xD2000000, 0}}, 0, f);  // the high byte masked off
        CHECK(f.r32(0x08000024) == 1);
        execute({{0xA8000100, 0x0000FF12}, {0x08000028, 1}, {0xD2000000, 0}}, 0, f);
        CHECK(f.r32(0x08000028) == 0);
    }
    {  // buttons
        Fake f;
        execute({{0xDD000000, 0x0300}, {0x08000000, 1}, {0xD2000000, 0}}, 0x0100, f);
        CHECK(f.r32(0x08000000) == 0);
        execute({{0xDD000000, 0x0300}, {0x08000000, 1}, {0xD2000000, 0}}, 0x0301, f);
        CHECK(f.r32(0x08000000) == 1);
    }
    {  // a pointer (B), the register and its writes, a loop
        Fake f;
        f.w32(0x08000000, 0x08001000);
        execute({{0xB8000000, 0}, {0x00000010, 42}, {0xD2000000, 0}}, 0, f);
        CHECK(f.r32(0x08001010) == 42);
        execute({{0xD5000000, 3}, {0xD4000000, 4}, {0xD3000000, 0x08002000}, {0xD6000000, 0}, {0xD6000000, 0}, {0xD2000000, 0}}, 0, f);
        CHECK(f.r32(0x08002000) == 7 && f.r32(0x08002004) == 7);
        execute({{0xD3000000, 0x08001000}, {0xD9000000, 0x10}, {0xD3000000, 0}, {0xD6000000, 0x08003000}, {0xD2000000, 0}}, 0, f);
        CHECK(f.r32(0x08003000) == 42);
        // C with 3: the block runs four times, as Citra's engine does
        execute({{0xD5000000, 1}, {0xD3000000, 0x08004000}, {0xC0000000, 3}, {0xD6000000, 0}, {0xD1000000, 0}, {0xD2000000, 0}}, 0, f);
        CHECK(f.r32(0x08004000) == 1 && f.r32(0x0800400C) == 1 && f.r32(0x08004010) == 0);
    }
    {  // a patch: bytes from the lines below, also skipped whole when a condition fails
        Fake f;
        execute({{0xE8000000, 6}, {0x44332211, 0x88776655}, {0x08000100, 1}}, 0, f);
        CHECK(f.r32(0x08000000) == 0x44332211 && f.r16(0x08000004) == 0x6655 && f.r8(0x08000006) == 0 && f.r32(0x08000100) == 1);
        execute({{0x58000200, 1}, {0xE8000300, 8}, {0x0D000000, 0}, {0xD0000000, 0}, {0x08000204, 1}}, 0, f);
        CHECK(f.r32(0x08000300) == 0 && f.r32(0x08000204) == 1);
    }
    {  // the files' text
        const char *text = "{a note\nover two lines}\n[Infinite health]\n*citra_enabled\n0814A2B0 00000140\n\n[Rupees 999]\n# a comment\n"
                           "1814A2B4 000003E7\n[Empty]\n[  Moon jump ]\nDD000002 00000000\n08000000 00000001\nD2000000 00000000\n";
        auto l = parse(text);
        CHECK(l.size() == 3 && l[0].name == "Infinite health" && l[0].on && l[0].code.size() == 1 && l[0].code[0].second == 0x140);
        CHECK(l[1].name == "Rupees 999" && !l[1].on && l[1].code[0].first == 0x1814A2B4);
        CHECK(l[2].name == "Moon jump" && l[2].code.size() == 3);
        auto again = parse(format(l));
        CHECK(again.size() == 3 && again[0].on && !again[2].on && again[2].code == l[2].code && again[1].name == "Rupees 999");
    }
    {  // the search: an exact value, then changed / unchanged / increased, and the code it makes
        Fake f;
        search::set_ranges_for_test({{0x08000000, 0x1000}, {0x30000000, 0x100}}, &f);
        f.w32(0x08000010, 100);
        f.w32(0x08000020, 100);
        f.w32(0x300000F0, 100);
        std::string err;
        uint32_t v;
        CHECK(search::parse_value(search::U32, "100", v) && v == 100);
        CHECK(search::start(search::U32, true, 100, err) && search::count() == 3);
        f.w32(0x08000010, 99);
        f.w32(0x300000F0, 101);
        search::filter(search::UNCHANGED, 0);
        CHECK(search::count() == 1 && search::results(10)[0].addr == 0x08000020);
        f.w32(0x08000010, 100);
        f.w32(0x300000F0, 100);
        CHECK(search::start(search::U32, true, 100, err) && search::count() == 3);
        f.w32(0x300000F0, 105);
        search::filter(search::INCREASED, 0);
        auto r = search::results(10);
        CHECK(search::count() == 1 && r[0].addr == 0x300000F0 && r[0].now == 105 && r[0].before == 105);  // (the copy is now the new one)
        auto c = search::code_for(search::U32, 0x300000F0, 999);
        CHECK(c.size() == 3 && c[0] == std::make_pair(0xD3000000u, 0x30000000u) && c[1] == std::make_pair(0x000000F0u, 999u));
        execute(c, 0, f);
        CHECK(f.r32(0x300000F0) == 999);
        // unknown value, 16 bits: decreased then equal
        CHECK(search::start(search::U16, false, 0, err) && search::count() == (0x1000 + 0x100) / 2);
        f.w32(0x08000400, 0);  // already 0: unchanged
        uint16_t h = 50;
        f.write(0x08000402, &h, 2);
        search::filter(search::CHANGED, 0);
        CHECK(search::count() == 1 && search::results(5)[0].addr == 0x08000402);
        h = 40;
        f.write(0x08000402, &h, 2);
        search::filter(search::DECREASED, 0);
        CHECK(search::count() == 1);
        search::filter(search::EQUAL, 41);
        CHECK(search::count() == 0);
        auto c16 = search::code_for(search::U16, 0x08000402, 0x1234);
        CHECK(c16.size() == 1 && c16[0] == std::make_pair(0x18000402u, 0x1234u));
        // floats
        CHECK(search::parse_value(search::F32, "1.5", v));
        f.write(0x08000800, &v, 4);
        CHECK(search::start(search::F32, true, v, err) && search::count() >= 1 && search::results(1)[0].addr == 0x08000800);
        CHECK(!search::parse_value(search::U8, "abc", v) && search::parse_value(search::U8, "0x1FF", v) && v == 0xFF);
    }
    {
        // a code's lines as text and back; a removed one kept by name
        Code c;
        CHECK(code_from_text("d3000000 10000000  00123456 000003E7\n", c) && c.size() == 2 && c[1] == std::make_pair(0x00123456u, 0x3E7u));
        CHECK(code_text(c) == "D3000000 10000000 00123456 000003E7");
        CHECK(!code_from_text("D3000000", c) && !code_from_text("XYZ 1", c) && !code_from_text("123456789 0", c) && !code_from_text("", c));
        auto l = parse("[gone]\n*removed\n\n[kept]\n00000001 00000002\n");
        CHECK(l.size() == 2 && l[0].removed && l[0].code.empty() && !l[1].removed);
        CHECK(parse(format(l)).size() == 2 && parse(format(l))[0].removed);
    }
    printf("cheats: %d checks passed\n", checks);
    return 0;
}
