// What the in-game menu and the launcher draw with: a 32-bit picture in memory (the Switch's framebuffer, or a PC test's), shapes with
// soft edges, text in the console's own font through stb_truetype, and the auto-repeat of held directions. No libnx: the PC tests use it.
// Colours are R, G, B, A bytes in memory, so as a little-endian word: R | G << 8 | B << 16 | A << 24.
#pragma once
#include <cstddef>
#include <cstdint>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include "layout.h"

namespace ui {

constexpr uint32_t rgb(int r, int g, int b, int a = 255) { return (uint32_t)r | (uint32_t)g << 8 | (uint32_t)b << 16 | (uint32_t)a << 24; }

struct Canvas {
    uint32_t *px;
    int w, h, stride;  // stride in pixels
    uint32_t *row(int y) const { return px + (size_t)y * stride; }
};

// c over what's there, at c's alpha times a (0-255)
void blend(uint32_t &dst, uint32_t c, int a = 255);
void fill(const Canvas &cv, int x, int y, int w, int h, uint32_t c);
void round_rect(const Canvas &cv, int x, int y, int w, int h, int radius, uint32_t c);
void round_frame(const Canvas &cv, int x, int y, int w, int h, int radius, int thickness, uint32_t c);  // just the edge
void gradient(const Canvas &cv, int x, int y, int w, int h, uint32_t top, uint32_t bottom);
void darken(const Canvas &cv, int keep);  // everything to keep/256 of its brightness
// an upright picture of sw x sh into the rectangle, scaled
void image(const Canvas &cv, const uint32_t *src, int sw, int sh, const layout::Rect &r, bool smooth);

// The next code point of UTF-8 text, and where the one after starts (a bad byte reads as itself).
uint32_t next_utf8(const char *&s);

class Font {
  public:
    Font();
    ~Font();
    bool load(const void *ttf, size_t size);  // the bytes stay the caller's, and must outlive the font
    bool ok() const { return info != nullptr; }
    int width(const std::string &text, int px);
    int ascent(int px);
    // text with its top at y; returns where it ended. max_w > 0: cut with "..." to fit
    int draw(const Canvas &cv, const std::string &text, int x, int y, int px, uint32_t c, int max_w = 0);
    // the same, centred on cx
    int draw_centred(const Canvas &cv, const std::string &text, int cx, int y, int px, uint32_t c, int max_w = 0);

  private:
    struct Glyph {
        int w, h, ox, oy, advance;  // oy: from the baseline to the bitmap's top
        std::vector<uint8_t> alpha;
    };
    const Glyph &glyph(uint32_t cp, int px);
    std::string fit(const std::string &text, int px, int max_w);
    struct Info;
    std::unique_ptr<Info> info;
    std::unordered_map<uint64_t, Glyph> cache;
};

// The menu's and launcher's buttons, our own bits (nx_host.cpp makes them from libnx's; the left stick counts as the d-pad).
enum Button : uint32_t {
    BTN_A = 1u << 0, BTN_B = 1u << 1, BTN_X = 1u << 2, BTN_Y = 1u << 3,
    BTN_L = 1u << 4, BTN_R = 1u << 5, BTN_ZL = 1u << 6, BTN_ZR = 1u << 7,
    BTN_PLUS = 1u << 8, BTN_MINUS = 1u << 9,
    BTN_UP = 1u << 10, BTN_DOWN = 1u << 11, BTN_LEFT = 1u << 12, BTN_RIGHT = 1u << 13,
    BTN_LS = 1u << 14, BTN_RS = 1u << 15,
};
constexpr uint32_t BTN_DIRS = BTN_UP | BTN_DOWN | BTN_LEFT | BTN_RIGHT;

// Presses of held directions, as a menu wants them: once, then again and again after a pause. step() once per read, rate reads a second.
class Repeat {
  public:
    explicit Repeat(int rate) : first(rate * 2 / 5), every(rate / 9 > 0 ? rate / 9 : 1) {}
    uint32_t step(uint32_t held, uint32_t down) {
        const uint32_t dirs = held & BTN_DIRS;
        if (dirs != last) {
            last = dirs;
            count = 0;
            return down | dirs;
        }
        if (!dirs) return down;
        ++count;
        return down | (count >= first && (count - first) % every == 0 ? dirs : 0);
    }

  private:
    int first, every, count = 0;
    uint32_t last = 0;
};

}  // namespace ui
