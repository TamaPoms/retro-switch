// A 3DS game's SMDH (exefs/icon.bin): its titles in each language and its 48x48 icon, for the launcher and the in-game menu.
#pragma once
#include <cstdint>
#include <cstdio>
#include <string>
#include <vector>

namespace smdh {

// SMDH languages: 0 Japanese, 1 English, 2 French, 3 German, 4 Italian, 5 Spanish, 6 Simplified Chinese, 7 Korean, 8 Dutch, 9 Portuguese,
// 10 Russian, 11 Traditional Chinese
constexpr int FRENCH = 2, ENGLISH = 1;

struct Info {
    std::string title, long_title, publisher;
    std::vector<uint32_t> icon;  // 48x48, upright, R G B A bytes; empty without one
};

inline std::string utf16_to_utf8(const uint8_t *p, size_t chars) {
    std::string out;
    for (size_t i = 0; i < chars; i++) {
        uint32_t c = p[2 * i] | p[2 * i + 1] << 8;
        if (!c) break;
        if (c >= 0xD800 && c < 0xDC00 && i + 1 < chars) {  // a surrogate pair
            const uint32_t lo = p[2 * i + 2] | p[2 * i + 3] << 8;
            c = 0x10000 + ((c - 0xD800) << 10) + (lo - 0xDC00);
            i++;
        }
        if (c == '\n') c = ' ';
        if (c < 0x80) out += (char)c;
        else if (c < 0x800) out += (char)(0xC0 | c >> 6), out += (char)(0x80 | (c & 0x3F));
        else if (c < 0x10000) out += (char)(0xE0 | c >> 12), out += (char)(0x80 | (c >> 6 & 0x3F)), out += (char)(0x80 | (c & 0x3F));
        else out += (char)(0xF0 | c >> 18), out += (char)(0x80 | (c >> 12 & 0x3F)), out += (char)(0x80 | (c >> 6 & 0x3F)), out += (char)(0x80 | (c & 0x3F));
    }
    return out;
}

// The title in that language, else English, else the first one there is.
inline bool parse(const std::vector<uint8_t> &d, Info &info, int language = FRENCH) {
    if (d.size() < 0x36C0 || d[0] != 'S' || d[1] != 'M' || d[2] != 'D' || d[3] != 'H') return false;
    auto title = [&](int lang, size_t off, size_t chars) { return utf16_to_utf8(&d[8 + lang * 0x200 + off], chars); };
    int use = -1;
    for (int lang : {language, ENGLISH, 0, 3, 4, 5, 8, 9, 10, 6, 7, 11})
        if (!title(lang, 0, 64).empty()) {
            use = lang;
            break;
        }
    if (use < 0) return false;
    info.title = title(use, 0, 64);
    info.long_title = title(use, 0x80, 128);
    info.publisher = title(use, 0x180, 64);
    // the large icon: RGB565, in 8x8 tiles, each in Morton order
    info.icon.assign(48 * 48, 0);
    const uint8_t *px = &d[0x24C0];
    for (int tile = 0; tile < 36; tile++)
        for (int i = 0; i < 64; i++) {
            const int x = (tile % 6) * 8 + ((i & 1) | (i >> 1 & 2) | (i >> 2 & 4)), y = (tile / 6) * 8 + ((i >> 1 & 1) | (i >> 2 & 2) | (i >> 3 & 4));
            const uint32_t v = px[(tile * 64 + i) * 2] | px[(tile * 64 + i) * 2 + 1] << 8;
            const uint32_t r = (v >> 11 & 31) * 255 / 31, g = (v >> 5 & 63) * 255 / 63, b = (v & 31) * 255 / 31;
            info.icon[y * 48 + x] = r | g << 8 | b << 16 | 0xFF000000u;
        }
    return true;
}

inline bool load(const std::string &path, Info &info, int language = FRENCH) {
    FILE *f = fopen(path.c_str(), "rb");
    if (!f) return false;
    std::vector<uint8_t> d(0x36C0);
    const bool got = fread(d.data(), 1, d.size(), f) == d.size();
    fclose(f);
    return got && parse(d, info, language);
}

}  // namespace smdh
