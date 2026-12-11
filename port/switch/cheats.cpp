// Cheat codes and a memory search: cheats.h.
#include "cheats.h"

#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <sstream>

#ifndef CHEATS_TEST
#include "kernel.h"
#include "loader.h"
#include "rt.h"
#endif

namespace cheats {

// ---------------------------------------------------------------- the engine
void execute(const Code &code, uint32_t buttons, Memory &m) {
    uint32_t offset = 0, reg = 0, loop_count = 0;
    size_t loop_line = 0;
    bool looping = false;
    int skip = 0;  // > 0: inside a condition that failed, this deep
    auto r32 = [&](uint32_t a) { uint32_t v = 0; m.read(a, &v, 4); return v; };
    auto r16 = [&](uint32_t a) { uint16_t v = 0; m.read(a, &v, 2); return v; };
    auto r8 = [&](uint32_t a) { uint8_t v = 0; m.read(a, &v, 1); return v; };
    auto w32 = [&](uint32_t a, uint32_t v) { m.write(a, &v, 4); };
    auto w16 = [&](uint32_t a, uint16_t v) { m.write(a, &v, 2); };
    auto w8 = [&](uint32_t a, uint8_t v) { m.write(a, &v, 1); };
    for (size_t i = 0, guard = 0; i < code.size() && guard < 100000; i++, guard++) {
        const uint32_t a = code[i].first, v = code[i].second;
        const uint32_t type = a >> 28, sub = a >> 24, addr = (a & 0x0FFFFFFF) + offset;
        const bool cond = (type >= 3 && type <= 0xA) || sub == 0xDD;
        if (type == 0xE) {  // patch: v bytes from the lines below, whatever the conditions
            const size_t lines = (v + 7) / 8;
            if (!skip) {
                uint32_t left = v, at = addr;
                for (size_t k = 1; k <= lines && i + k < code.size() && left; k++) {
                    const uint32_t words[2] = {code[i + k].first, code[i + k].second};
                    for (uint32_t w : words)
                        for (int b = 0; b < 4 && left; b++, left--, at++) w8(at, (uint8_t)(w >> (b * 8)));
                }
            }
            i += lines;
            continue;
        }
        if (skip) {
            if (cond) skip++;
            else if (sub == 0xD0) skip--;
            else if (sub == 0xD2) skip = 0;  // and below, as an active line
            if (skip || sub == 0xD0) continue;
        }
        if (cond) {
            bool pass;
            if (sub == 0xDD) pass = (buttons & v) == v;
            else if (type <= 6) {
                const uint32_t w = r32(addr);
                pass = type == 3 ? v > w : type == 4 ? v < w : type == 5 ? v == w : v != w;
            } else {
                const uint16_t h = r16(addr) & (uint16_t)~(v >> 16), y = (uint16_t)v;
                pass = type == 7 ? y > h : type == 8 ? y < h : type == 9 ? y == h : y != h;
            }
            if (!pass) skip = 1;
            continue;
        }
        switch (type) {
        case 0: w32(addr, v); continue;
        case 1: w16(addr, (uint16_t)v); continue;
        case 2: w8(addr, (uint8_t)v); continue;
        case 0xB: offset = r32(addr); continue;
        case 0xC:
            loop_line = i;
            loop_count = v;
            looping = true;
            continue;
        default: break;
        }
        switch (sub) {
        case 0xD0: break;  // the end of a condition that held
        case 0xD1:
        case 0xD2:
            if (looping && loop_count > 0) {
                loop_count--;
                i = loop_line;
                break;
            }
            looping = false;
            if (sub == 0xD2) {
                offset = 0;
                reg = 0;
                skip = 0;
            }
            break;
        case 0xD3: offset = v; break;
        case 0xD4: reg += v; break;
        case 0xD5: reg = v; break;
        case 0xD6: w32(v + offset, reg); offset += 4; break;
        case 0xD7: w16(v + offset, (uint16_t)reg); offset += 2; break;
        case 0xD8: w8(v + offset, (uint8_t)reg); offset += 1; break;
        case 0xD9: reg = r32(v + offset); break;
        case 0xDA: reg = r16(v + offset); break;
        case 0xDB: reg = r8(v + offset); break;
        case 0xDC: offset += v; break;
        default: break;  // (F types and the rest: not the Gateway's)
        }
    }
}

// ---------------------------------------------------------------- files
static std::string trim(const std::string &s) {
    size_t a = s.find_first_not_of(" \t\r\n"), b = s.find_last_not_of(" \t\r\n");
    return a == std::string::npos ? std::string() : s.substr(a, b - a + 1);
}

std::vector<Cheat> parse(const std::string &text) {
    std::vector<Cheat> out;
    std::istringstream in(text);
    bool note = false;
    for (std::string line; std::getline(in, line);) {
        line = trim(line);
        if (note) {
            if (line.find('}') != std::string::npos) note = false;
            continue;
        }
        if (line.empty() || line[0] == '#') continue;
        if (line[0] == '{') {
            note = line.find('}') == std::string::npos;
            continue;
        }
        if (line[0] == '[') {
            const size_t e = line.rfind(']');
            out.push_back({trim(line.substr(1, e == std::string::npos ? std::string::npos : e - 1)), {}, false});
            continue;
        }
        if (out.empty()) continue;
        if (line == "*citra_enabled") {
            out.back().on = true;
            continue;
        }
        if (line == "*removed") {
            out.back().removed = true;
            continue;
        }
        if (line[0] == '*') continue;
        unsigned a, b;
        char rest;
        if (sscanf(line.c_str(), "%8x %8x%c", &a, &b, &rest) == 2 && line.size() >= 17) out.back().code.push_back({a, b});
    }
    out.erase(std::remove_if(out.begin(), out.end(), [](const Cheat &c) { return c.code.empty() && !c.removed; }), out.end());
    return out;
}

std::string code_text(const Code &code) {
    std::string s;
    char buf[32];
    for (auto &[a, b] : code) {
        snprintf(buf, sizeof buf, "%s%08X %08X", s.empty() ? "" : " ", a, b);
        s += buf;
    }
    return s;
}

bool code_from_text(const std::string &text, Code &out) {
    std::vector<uint32_t> words;
    std::string w;
    for (size_t i = 0; i <= text.size(); i++) {
        const char ch = i < text.size() ? text[i] : ' ';
        if (isxdigit((unsigned char)ch)) {
            w += ch;
            if (w.size() > 8) return false;
        } else if (ch == ' ' || ch == '\t' || ch == '\n' || ch == '\r' || ch == ',' || ch == ';') {
            if (!w.empty()) words.push_back((uint32_t)strtoul(w.c_str(), nullptr, 16));
            w.clear();
        } else {
            return false;
        }
    }
    if (words.empty() || words.size() % 2) return false;
    out.clear();
    for (size_t i = 0; i < words.size(); i += 2) out.push_back({words[i], words[i + 1]});
    return true;
}

std::string format(const std::vector<Cheat> &list) {
    std::string s;
    char buf[32];
    for (const Cheat &c : list) {
        s += "[" + c.name + "]\n";
        if (c.removed) {
            s += "*removed\n\n";
            continue;
        }
        if (c.on) s += "*citra_enabled\n";
        for (auto &[a, b] : c.code) {
            snprintf(buf, sizeof buf, "%08X %08X\n", a, b);
            s += buf;
        }
        s += "\n";
    }
    return s;
}

namespace {
std::mutex mtx;
std::vector<Cheat> list;
std::vector<Cheat> removed;  // the names taken away, kept in cheats.txt so that Luma's file doesn't bring them back

#ifndef CHEATS_TEST
struct GuestMemory : Memory {
    bool read(uint32_t a, void *out, uint32_t n) override {
        if (!kernel::guest_readable(a, n)) return false;
        memcpy(out, gptr(a), n);
        return true;
    }
    bool write(uint32_t a, const void *in, uint32_t n) override {
        if (!kernel::guest_readable(a, n)) return false;
        memcpy(gptr(a), in, n);
        return true;
    }
} guest;

std::string read_file(const std::string &p) {
    std::ifstream f(p, std::ios::binary);
    std::stringstream ss;
    ss << f.rdbuf();
    return ss.str();
}

void save_locked() {
    std::ofstream f(file_path(), std::ios::binary | std::ios::trunc);
    f << format(list) << format(removed);
}
#endif
}  // namespace

#ifndef CHEATS_TEST
// Retro Switch: beside the game's saves (sdmc:/retro-switch/saves/<title id>/cheats.txt). The codes a 3Dii U build of the game kept
// (sdmc:/switch/<game>/save/cheats.txt) are taken while this one has none yet.
static std::string own_root, old_file;
static uint64_t own_title;
void for_title(const std::string &save_base, uint64_t title_id) {
    char tid[24];
    snprintf(tid, sizeof tid, "%016llx", (unsigned long long)title_id);
    own_root = save_base + "/" + tid, own_title = title_id;
}
std::string file_path() { return ((own_root.empty() ? std::filesystem::path(kernel::save_root()) : std::filesystem::path(own_root)) / "cheats.txt").string(); }
void also_from(const std::string &path) { old_file = path; }

void load() {
    std::error_code ec;
    const bool mine = std::filesystem::exists(file_path(), ec);
    std::vector<Cheat> got = parse(read_file(mine || old_file.empty() ? file_path() : old_file)), gone;
    for (auto it = got.begin(); it != got.end();)
        if (it->removed) {
            gone.push_back(*it);
            it = got.erase(it);
        } else {
            ++it;
        }
    char luma[64];
    snprintf(luma, sizeof luma, "sdmc:/cheats/%016llX.txt", (unsigned long long)(own_title ? own_title : g_game.program_id));
    const auto named = [](const std::vector<Cheat> &v, const std::string &n) {
        return std::any_of(v.begin(), v.end(), [&](const Cheat &g) { return g.name == n; });
    };
    for (Cheat &c : parse(read_file(luma)))
        if (!c.removed && !named(got, c.name) && !named(gone, c.name)) {
            c.on = false;
            got.push_back(c);
        }
    std::lock_guard<std::mutex> lk(mtx);
    const bool first = list.empty();
    list = std::move(got);
    removed = std::move(gone);
    if (first && !list.empty()) {
        size_t on = 0;
        for (auto &c : list) on += c.on;
        LOG("[cheats] %zu codes (%zu on), from %s and %s\n", list.size(), on, file_path().c_str(), luma);
    }
}

size_t count() {
    std::lock_guard<std::mutex> lk(mtx);
    return list.size();
}

Cheat get(size_t i) {
    std::lock_guard<std::mutex> lk(mtx);
    return i < list.size() ? list[i] : Cheat{};
}

void set_on(size_t i, bool on) {
    std::lock_guard<std::mutex> lk(mtx);
    if (i >= list.size()) return;
    list[i].on = on;
    save_locked();
}

void add(const Cheat &c) {
    std::lock_guard<std::mutex> lk(mtx);
    removed.erase(std::remove_if(removed.begin(), removed.end(), [&](const Cheat &r) { return r.name == c.name; }), removed.end());
    list.push_back(c);
    save_locked();
}

void replace(size_t i, const Cheat &c) {
    std::lock_guard<std::mutex> lk(mtx);
    if (i >= list.size()) return;
    // a renamed code: its old name stays away (one of Luma's would come back under it)
    if (list[i].name != c.name) removed.push_back({list[i].name, {}, false, true});
    removed.erase(std::remove_if(removed.begin(), removed.end(), [&](const Cheat &r) { return r.name == c.name; }), removed.end());
    list[i] = c;
    save_locked();
}

void remove(size_t i) {
    std::lock_guard<std::mutex> lk(mtx);
    if (i >= list.size()) return;
    removed.push_back({list[i].name, {}, false, true});
    list.erase(list.begin() + (long)i);
    save_locked();
}

void run(uint32_t buttons) {
    std::unique_lock<std::mutex> lk(mtx, std::try_to_lock);  // the menu may be saving: next VBlank then
    if (!lk.owns_lock()) return;
    for (const Cheat &c : list)
        if (c.on) execute(c.code, buttons, guest);
}
#endif

// ---------------------------------------------------------------- the search
namespace search {
namespace {
struct Range {
    uint32_t base, size;
    std::vector<uint8_t> copy;   // the values at the last step
    std::vector<uint64_t> keep;  // a bit for each value still in the running
};
std::mutex smtx;
std::vector<Range> ranges;
Type cur = U32;
bool on = false;
uint64_t kept = 0;
std::vector<std::pair<uint32_t, uint32_t>> test_ranges;
Memory *test_mem = nullptr;

constexpr uint64_t kMaxBytes = 256ull << 20;  // the copy's limit: a 3DS game has 64 MB (128 on a New 3DS) and the Switch has room

bool mem_read(uint32_t a, void *out, uint32_t n) {
#ifndef CHEATS_TEST
    if (!test_mem) {
        if (!kernel::guest_readable(a, n)) return false;
        memcpy(out, gptr(a), n);
        return true;
    }
#endif
    return test_mem && test_mem->read(a, out, n);
}

uint32_t load_value(const uint8_t *p, Type t) {
    switch (t) {
    case U8: return p[0];
    case U16: { uint16_t v; memcpy(&v, p, 2); return v; }
    default: { uint32_t v; memcpy(&v, p, 4); return v; }
    }
}

float as_float(uint32_t v) {
    float f;
    memcpy(&f, &v, 4);
    return f;
}

bool passes(Type t, Cmp c, uint32_t now, uint32_t before, uint32_t value) {
    if (t == F32) {
        const float n = as_float(now), b = as_float(before);
        switch (c) {
        case EQUAL: return std::fabs(n - as_float(value)) <= std::fabs(as_float(value)) * 1e-4f + 1e-6f;
        case CHANGED: return now != before;
        case UNCHANGED: return now == before;
        case INCREASED: return n > b;
        case DECREASED: return n < b;
        }
    }
    switch (c) {
    case EQUAL: return now == value;
    case CHANGED: return now != before;
    case UNCHANGED: return now == before;
    case INCREASED: return now > before;
    case DECREASED: return now < before;
    }
    return false;
}

// a new copy of a range's memory; false if it can't be read
bool take(Range &r) {
    r.copy.resize(r.size);
    for (uint32_t at = 0; at < r.size; at += 0x1000) {
        const uint32_t n = std::min<uint32_t>(0x1000, r.size - at);
        if (!mem_read(r.base + at, r.copy.data() + at, n)) memset(r.copy.data() + at, 0, n);
    }
    return true;
}
}  // namespace

const char *type_name(Type t) {
    static const char *const names[] = {"8 bits", "16 bits", "32 bits", "Flottant"};
    return names[t];
}

uint32_t type_size(Type t) { return t == U8 ? 1 : t == U16 ? 2 : 4; }

bool parse_value(Type t, const std::string &text_in, uint32_t &out) {
    const std::string text = trim(text_in);
    if (text.empty()) return false;
    char *end = nullptr;
    if (t == F32) {
        const float f = strtof(text.c_str(), &end);
        if (*end) return false;
        memcpy(&out, &f, 4);
        return true;
    }
    const long long v = strtoll(text.c_str(), &end, 0);
    if (*end) return false;
    const uint32_t mask = t == U8 ? 0xFF : t == U16 ? 0xFFFF : 0xFFFFFFFF;
    out = (uint32_t)v & mask;
    return true;
}

std::string show_value(Type t, uint32_t v) {
    char buf[48];
    if (t == F32) snprintf(buf, sizeof buf, "%g", as_float(v));
    else snprintf(buf, sizeof buf, "%u (0x%X)", v, v);
    return buf;
}

bool start(Type t, bool known, uint32_t value, std::string &error) {
    std::vector<std::pair<uint32_t, uint32_t>> rs;
#ifndef CHEATS_TEST
    if (!test_mem) kernel::guest_data_ranges(rs);
#endif
    if (test_mem) rs = test_ranges;
    uint64_t total = 0;
    for (auto &r : rs) total += r.second;
    std::lock_guard<std::mutex> lk(smtx);
    ranges.clear();
    on = false;
    kept = 0;
    if (rs.empty()) {
        error = "Pas de mémoire du jeu à chercher.";
        return false;
    }
    if (total > kMaxBytes) {
        error = "Trop de mémoire à copier.";
        return false;
    }
    cur = t;
    const uint32_t es = type_size(t);
    for (auto &[base, size] : rs) {
        Range r{base, size, {}, {}};
        take(r);
        const uint64_t n = size / es;
        r.keep.assign((n + 63) / 64, 0);
        for (uint64_t k = 0; k < n; k++) {
            const uint32_t now = load_value(&r.copy[k * es], t);
            if (!known || passes(t, EQUAL, now, now, value)) {
                r.keep[k >> 6] |= 1ull << (k & 63);
                kept++;
            }
        }
        ranges.push_back(std::move(r));
    }
    on = true;
    return true;
}

void filter(Cmp c, uint32_t value) {
    std::lock_guard<std::mutex> lk(smtx);
    if (!on) return;
    const uint32_t es = type_size(cur);
    kept = 0;
    // a page at a time (the ranges start on pages, so no value straddles two): the copy is brought up to date as it goes, no second one
    uint8_t page[0x1000];
    for (Range &r : ranges) {
        for (uint32_t at = 0; at < r.size; at += 0x1000) {
            const uint32_t n = std::min<uint32_t>(0x1000, r.size - at);
            const uint64_t k0 = at / es, k1 = (at + n) / es;
            bool any = false;
            for (uint64_t w = k0 >> 6; w <= (k1 - 1) >> 6 && !any; w++) any = r.keep[w] != 0;
            if (!any) continue;  // nothing left here: its copy is no longer looked at
            if (!mem_read(r.base + at, page, n)) memset(page, 0, n);
            for (uint64_t k = k0; k < k1; k++) {
                uint64_t &word = r.keep[k >> 6];
                const uint64_t bit = 1ull << (k & 63);
                if (!(word & bit)) continue;
                const uint32_t o = (uint32_t)(k * es) - at;
                const uint32_t now = load_value(&page[o], cur), before = load_value(&r.copy[k * es], cur);
                if (passes(cur, c, now, before, value)) kept++;
                else word &= ~bit;
            }
            memcpy(r.copy.data() + at, page, n);
        }
    }
}

void reset() {
    std::lock_guard<std::mutex> lk(smtx);
    ranges.clear();
    on = false;
    kept = 0;
}

bool active() {
    std::lock_guard<std::mutex> lk(smtx);
    return on;
}

Type type() {
    std::lock_guard<std::mutex> lk(smtx);
    return cur;
}

uint64_t count() {
    std::lock_guard<std::mutex> lk(smtx);
    return kept;
}

std::vector<Result> results(size_t max) {
    std::lock_guard<std::mutex> lk(smtx);
    std::vector<Result> out;
    const uint32_t es = type_size(cur);
    for (const Range &r : ranges) {
        for (size_t w = 0; w < r.keep.size() && out.size() < max; w++) {
            uint64_t bits = r.keep[w];
            while (bits && out.size() < max) {
                const int b = __builtin_ctzll(bits);
                bits &= bits - 1;
                const uint64_t k = (uint64_t)w * 64 + b;
                const uint32_t addr = r.base + (uint32_t)(k * es);
                uint8_t cur_bytes[4] = {0, 0, 0, 0};
                mem_read(addr, cur_bytes, es);
                out.push_back({addr, load_value(cur_bytes, cur), load_value(&r.copy[k * es], cur)});
            }
        }
    }
    return out;
}

Code code_for(Type t, uint32_t addr, uint32_t value) {
    Code c;
    const uint32_t hi = addr & 0xF0000000, lo = addr & 0x0FFFFFFF;
    if (hi) c.push_back({0xD3000000, hi});
    const uint32_t op = t == U8 ? 0x20000000 : t == U16 ? 0x10000000 : 0;
    const uint32_t v = t == U8 ? value & 0xFF : t == U16 ? value & 0xFFFF : value;
    c.push_back({op | lo, v});
    if (hi) c.push_back({0xD2000000, 0});
    return c;
}

bool write_now(Type t, uint32_t addr, uint32_t value) {
    const uint32_t n = type_size(t);
#ifndef CHEATS_TEST
    if (!test_mem) {
        if (!kernel::guest_readable(addr, n)) return false;
        memcpy(gptr(addr), &value, n);
        return true;
    }
#endif
    return test_mem && test_mem->write(addr, &value, n);
}

void set_ranges_for_test(const std::vector<std::pair<uint32_t, uint32_t>> &rs, Memory *m) {
    test_ranges = rs;
    test_mem = m;
}
}  // namespace search

}  // namespace cheats
