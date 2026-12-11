// ui.h: shapes, pictures and text on a 32-bit canvas.
#include "ui.h"

#include <algorithm>
#include <cmath>
#include <cstring>

#define STB_TRUETYPE_IMPLEMENTATION
#define STBTT_STATIC
#include "../../third_party/stb/stb_truetype.h"

namespace ui {

void blend(uint32_t &dst, uint32_t c, int a) {
    a = a * (int)(c >> 24) / 255;
    if (a <= 0) return;
    if (a >= 255) {
        dst = c | 0xFF000000u;
        return;
    }
    const uint32_t rb = ((dst & 0x00FF00FFu) * (256 - a) + (c & 0x00FF00FFu) * a) >> 8 & 0x00FF00FFu;
    const uint32_t g = ((dst & 0x0000FF00u) * (256 - a) + (c & 0x0000FF00u) * a) >> 8 & 0x0000FF00u;
    dst = rb | g | 0xFF000000u;
}

// the part of a rectangle on the canvas
static bool clip(const Canvas &cv, int &x0, int &y0, int &x1, int &y1) {
    x0 = std::max(x0, 0), y0 = std::max(y0, 0), x1 = std::min(x1, cv.w), y1 = std::min(y1, cv.h);
    return x0 < x1 && y0 < y1;
}

void fill(const Canvas &cv, int x, int y, int w, int h, uint32_t c) {
    int x0 = x, y0 = y, x1 = x + w, y1 = y + h;
    if (!clip(cv, x0, y0, x1, y1)) return;
    for (int yy = y0; yy < y1; yy++) {
        uint32_t *r = cv.row(yy);
        if ((c >> 24) == 255) std::fill(r + x0, r + x1, c);
        else
            for (int xx = x0; xx < x1; xx++) blend(r[xx], c);
    }
}

// how much of the pixel (px, py) a rounded rectangle covers, 0-255: inside the straight edges all of it, in a corner by the distance
// from the corner's centre, with a one-pixel soft edge
static int coverage(int px, int py, int x, int y, int w, int h, int radius) {
    const float fx = px + 0.5f, fy = py + 0.5f;
    const float cx = std::clamp(fx, (float)(x + radius), (float)(x + w - radius)), cy = std::clamp(fy, (float)(y + radius), (float)(y + h - radius));
    const float d = std::sqrt((fx - cx) * (fx - cx) + (fy - cy) * (fy - cy));
    const float a = std::clamp(radius + 0.5f - d, 0.0f, 1.0f);
    return (int)(a * 255 + 0.5f);
}

void round_rect(const Canvas &cv, int x, int y, int w, int h, int radius, uint32_t c) {
    radius = std::min({radius, w / 2, h / 2});
    if (radius <= 0) return fill(cv, x, y, w, h, c);
    // the middle band has straight sides; only the rows of the corners need the distances
    fill(cv, x, y + radius, w, h - 2 * radius, c);
    for (int yy = y; yy < y + h; yy++) {
        if (yy >= y + radius && yy < y + h - radius) continue;
        if (yy < 0 || yy >= cv.h) continue;
        uint32_t *r = cv.row(yy);
        for (int xx = std::max(x, 0); xx < std::min(x + w, cv.w); xx++) {
            const bool corner = xx < x + radius || xx >= x + w - radius;
            const int a = corner ? coverage(xx, yy, x, y, w, h, radius) : 255;
            blend(r[xx], c, a);
        }
    }
}

void round_frame(const Canvas &cv, int x, int y, int w, int h, int radius, int t, uint32_t c) {
    radius = std::min({radius, w / 2, h / 2});
    const int ri = std::max(radius - t, 0);
    for (int yy = std::max(y, 0); yy < std::min(y + h, cv.h); yy++) {
        uint32_t *r = cv.row(yy);
        const bool band = yy >= y + t && yy < y + h - t;
        for (int xx = std::max(x, 0); xx < std::min(x + w, cv.w); xx++) {
            // inside the inner rectangle's straight part: nothing to draw
            if (band && xx >= x + t + ri && xx < x + w - t - ri) continue;
            if (band && yy >= y + t + ri && yy < y + h - t - ri && xx >= x + t && xx < x + w - t) continue;
            const int outer = coverage(xx, yy, x, y, w, h, radius);
            const int inner = coverage(xx, yy, x + t, y + t, w - 2 * t, h - 2 * t, ri);
            blend(r[xx], c, std::max(outer - inner, 0));
        }
    }
}

void gradient(const Canvas &cv, int x, int y, int w, int h, uint32_t top, uint32_t bottom) {
    for (int i = 0; i < h; i++) {
        const int k = h > 1 ? i * 256 / (h - 1) : 0;
        auto mix = [&](int shift) { return (int)(((top >> shift & 255) * (256 - k) + (bottom >> shift & 255) * k) >> 8); };
        fill(cv, x, y + i, w, 1, rgb(mix(0), mix(8), mix(16), mix(24)));
    }
}

void darken(const Canvas &cv, int keep) {
    for (int y = 0; y < cv.h; y++) {
        uint32_t *r = cv.row(y);
        for (int x = 0; x < cv.w; x++) {
            const uint32_t p = r[x];
            r[x] = ((((p & 0x00FF00FFu) * keep) >> 8) & 0x00FF00FFu) | ((((p & 0x0000FF00u) * keep) >> 8) & 0x0000FF00u) | 0xFF000000u;
        }
    }
}

void image(const Canvas &cv, const uint32_t *src, int sw, int sh, const layout::Rect &r, bool smooth) {
    // layout::Scaler clips to the Switch's picture; a canvas of another size gets the same rows by hand
    static thread_local layout::Scaler s;
    if (cv.w == layout::OUT_W && cv.h == layout::OUT_H) return s.blit(src, sw, sh, cv.px, cv.stride, r, smooth);
    for (int oy = 0; oy < r.h; oy++) {
        const int y = r.y + oy;
        if (y < 0 || y >= cv.h) continue;
        const uint32_t *row = src + (size_t)((2 * oy + 1) * sh / (2 * r.h)) * sw;
        for (int ox = 0; ox < r.w; ox++) {
            const int x = r.x + ox;
            if (x >= 0 && x < cv.w) cv.row(y)[x] = row[(2 * ox + 1) * sw / (2 * r.w)];
        }
    }
}

uint32_t next_utf8(const char *&s) {
    const unsigned char c = (unsigned char)*s;
    if (!c) return 0;
    int n = c < 0x80 ? 0 : (c & 0xE0) == 0xC0 ? 1 : (c & 0xF0) == 0xE0 ? 2 : (c & 0xF8) == 0xF0 ? 3 : -1;
    if (n < 0) {
        s++;
        return c;
    }
    uint32_t cp = n == 0 ? c : c & (0x3F >> n);
    s++;
    for (int i = 0; i < n; i++) {
        if (((unsigned char)*s & 0xC0) != 0x80) return 0xFFFD;
        cp = cp << 6 | ((unsigned char)*s++ & 0x3F);
    }
    return cp;
}

// ---------------------------------------------------------------- text
struct Font::Info {
    stbtt_fontinfo f;
};

Font::Font() = default;
Font::~Font() = default;

bool Font::load(const void *ttf, size_t size) {
    if (!ttf || size < 12) return false;
    const auto *data = static_cast<const unsigned char *>(ttf);
    const int offset = stbtt_GetFontOffsetForIndex(data, 0);
    auto i = std::make_unique<Info>();
    if (offset < 0 || (size_t)offset >= size || !stbtt_InitFont(&i->f, data, offset)) return false;
    info = std::move(i);
    cache.clear();
    return true;
}

int Font::ascent(int px) {
    if (!info) return px * 3 / 4;
    int a, d, g;
    stbtt_GetFontVMetrics(&info->f, &a, &d, &g);
    return (int)std::lround(a * stbtt_ScaleForPixelHeight(&info->f, (float)px));
}

const Font::Glyph &Font::glyph(uint32_t cp, int px) {
    const uint64_t key = (uint64_t)px << 32 | cp;
    auto it = cache.find(key);
    if (it != cache.end()) return it->second;
    Glyph g{};
    if (info) {
        const float scale = stbtt_ScaleForPixelHeight(&info->f, (float)px);
        int adv, lsb, x0, y0, x1, y1;
        int index = stbtt_FindGlyphIndex(&info->f, (int)cp);
        if (!index && cp != ' ') index = stbtt_FindGlyphIndex(&info->f, '?');
        stbtt_GetGlyphHMetrics(&info->f, index, &adv, &lsb);
        stbtt_GetGlyphBitmapBox(&info->f, index, scale, scale, &x0, &y0, &x1, &y1);
        g.advance = (int)std::lround(adv * scale);
        g.w = std::max(x1 - x0, 0), g.h = std::max(y1 - y0, 0), g.ox = x0, g.oy = y0;
        g.alpha.resize((size_t)g.w * g.h);
        if (g.w && g.h) stbtt_MakeGlyphBitmap(&info->f, g.alpha.data(), g.w, g.h, g.w, scale, scale, index);
    } else {
        g.advance = px / 2;  // no font: the text's space, so layouts stay put
    }
    return cache.emplace(key, std::move(g)).first->second;
}

int Font::width(const std::string &text, int px) {
    int w = 0;
    for (const char *s = text.c_str(); *s;) w += glyph(next_utf8(s), px).advance;
    return w;
}

std::string Font::fit(const std::string &text, int px, int max_w) {
    if (max_w <= 0 || width(text, px) <= max_w) return text;
    std::string t = text;
    while (!t.empty() && width(t + "...", px) > max_w) {
        size_t end = t.size() - 1;
        while (end && ((unsigned char)t[end] & 0xC0) == 0x80) --end;
        t.resize(end);
    }
    return t + "...";
}

int Font::draw(const Canvas &cv, const std::string &text, int x, int y, int px, uint32_t c, int max_w) {
    const std::string t = fit(text, px, max_w);
    const int base = y + ascent(px);
    for (const char *s = t.c_str(); *s;) {
        const Glyph &g = glyph(next_utf8(s), px);
        for (int gy = 0; gy < g.h; gy++) {
            const int yy = base + g.oy + gy;
            if (yy < 0 || yy >= cv.h) continue;
            uint32_t *r = cv.row(yy);
            for (int gx = 0; gx < g.w; gx++) {
                const int xx = x + g.ox + gx;
                if (xx >= 0 && xx < cv.w) blend(r[xx], c, g.alpha[(size_t)gy * g.w + gx]);
            }
        }
        x += g.advance;
    }
    return x;
}

int Font::draw_centred(const Canvas &cv, const std::string &text, int cx, int y, int px, uint32_t c, int max_w) {
    const std::string t = fit(text, px, max_w);
    return draw(cv, t, cx - width(t, px) / 2, y, px, c);
}

}  // namespace ui
