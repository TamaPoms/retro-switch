// Where the 3DS's two screens go on the Switch's 1280x720 picture, the scaling into it, and touches back to the bottom screen.
// Plain C++ with no libnx, so the PC can test it (tools/switch/test_layout.cpp).
#pragma once
#include <cstdint>
#include <vector>

namespace layout {

constexpr int OUT_W = 1280, OUT_H = 720;
constexpr int TOP_W = 400, BOTTOM_W = 320, SCREEN_H = 240;

struct Rect {
    int x, y, w, h;
    bool visible() const { return w > 0 && h > 0; }
    bool contains(int px, int py) const { return visible() && px >= x && py >= y && px < x + w && py < y + h; }
};

// rot: how the console is held. 0: as usual. 1: turned a quarter to the left (its left side down), 3: a quarter to the right; the
// rectangles are then in the picture as the player sees it, 720 wide and 1280 high (view_w, view_h), and go onto the Switch's picture
// turned (to_picture).
struct Layout {
    const char *name;
    Rect top, bottom;
    int rot = 0;
};

// The right stick's click goes to the next one (nx_host.cpp). The first is the default.
inline constexpr Layout kLayouts[] = {
    // both at the same height, side by side across the whole width: (400 + 320) x 1.78 = 1280
    {"side by side", {0, 146, 711, 427}, {711, 146, 569, 427}},
    // the top screen at 2.4x, the bottom one at 1x in the corner beside it: 960 + 320 = 1280
    {"large top", {0, 72, 960, 576}, {960, 408, 320, 240}},
    // as on a 3DS, the top over the bottom, at 1.5x
    {"stacked", {340, 0, 600, 360}, {400, 360, 480, 360}},
    // the top screen alone at 3x; no touches
    {"top only", {40, 0, 1200, 720}, {0, 0, 0, 0}},
    // the console held upright, like a book: the top over the bottom, as on a 3DS, at 1.8x (the screen's whole width)
    {"vertical left", {0, 208, 720, 432}, {72, 640, 576, 432}, 1},
    {"vertical right", {0, 208, 720, 432}, {72, 640, 576, 432}, 3},
};
constexpr int kLayoutCount = (int)(sizeof kLayouts / sizeof kLayouts[0]);

inline int view_w(const Layout &l) { return l.rot ? OUT_H : OUT_W; }
inline int view_h(const Layout &l) { return l.rot ? OUT_W : OUT_H; }

// The player's view (vx, vy) and the Switch's picture (px, py), one to the other.
inline void to_picture(const Layout &l, int vx, int vy, int &px, int &py) {
    if (l.rot == 1) px = OUT_W - 1 - vy, py = vx;       // the view's top is the picture's right side
    else if (l.rot == 3) px = vy, py = OUT_H - 1 - vx;  // the view's top is the picture's left side
    else px = vx, py = vy;
}
inline void to_view(const Layout &l, int px, int py, int &vx, int &vy) {
    if (l.rot == 1) vx = py, vy = OUT_W - 1 - px;
    else if (l.rot == 3) vx = OUT_H - 1 - py, vy = px;
    else vx = px, vy = py;
}
// where a rectangle of the view lands on the Switch's picture
inline Rect picture_rect(const Layout &l, const Rect &r) {
    if (l.rot == 1) return {OUT_W - (r.y + r.h), r.x, r.h, r.w};
    if (l.rot == 3) return {r.y, OUT_H - (r.x + r.w), r.h, r.w};
    return r;
}

// A point of the Switch's picture (its touch screen's coordinates are the same) on the 3DS's bottom screen, if it's on it.
inline bool to_bottom(const Layout &l, int qx, int qy, uint16_t &tx, uint16_t &ty) {
    int px, py;
    to_view(l, qx, qy, px, py);
    if (!l.bottom.contains(px, py)) return false;
    // from the centre of the picture's pixel, so that a bottom-screen pixel's centre (from_bottom) comes back to that pixel
    tx = (uint16_t)((2 * (px - l.bottom.x) + 1) * BOTTOM_W / (2 * l.bottom.w));
    ty = (uint16_t)((2 * (py - l.bottom.y) + 1) * SCREEN_H / (2 * l.bottom.h));
    return true;
}

// The bottom screen's point (tx, ty) on the Switch's picture: where the docked cursor is drawn.
inline void from_bottom(const Layout &l, int tx, int ty, int &px, int &py) {
    const int vx = l.bottom.x + (2 * tx + 1) * l.bottom.w / (2 * BOTTOM_W);
    const int vy = l.bottom.y + (2 * ty + 1) * l.bottom.h / (2 * SCREEN_H);
    to_picture(l, vx, vy, px, py);
}

// Scaling of an upright 32-bit picture (any byte order: the four bytes are mixed alike) into r of dst: bilinear (smooth), or each output
// pixel the source pixel under its centre (sharp: the 3DS's pixels, as blocks). Bilinear mixes two channels at a time in each half of a
// word, with 8-bit weights; the column weights are worked out once per size.
class Scaler {
  public:
    void blit(const uint32_t *src, int sw, int sh, uint32_t *dst, int dst_stride, const Rect &r, bool smooth = true) {
        if (!r.visible()) return;
        if (r.w != cw || sw != csw) columns(sw, r.w);
        // the columns on the picture: a rectangle partly off its sides (a launcher tile scrolling past) is cut there
        const int ox0 = r.x < 0 ? -r.x : 0, ox1 = r.x + r.w > OUT_W ? OUT_W - r.x : r.w;
        if (ox0 >= ox1) return;
        if (!smooth) {
            for (int oy = 0; oy < r.h; oy++) {
                const int y = r.y + oy;
                if (y < 0 || y >= OUT_H) continue;
                const uint32_t *row = src + (size_t)((2 * oy + 1) * sh / (2 * r.h)) * sw;
                uint32_t *out = dst + (size_t)y * dst_stride + r.x;
                for (int ox = ox0; ox < ox1; ox++) out[ox] = row[nx[ox]];
            }
            return;
        }
        for (int oy = 0; oy < r.h; oy++) {
            const int y = r.y + oy;
            if (y < 0 || y >= OUT_H) continue;
            // the centre of the output pixel, in source pixels, 8 fractional bits
            int fy = ((2 * oy + 1) * sh * 256 / r.h - 256) / 2;
            if (fy < 0) fy = 0;
            int y0 = fy >> 8, wy = fy & 255;
            if (y0 >= sh - 1) y0 = sh - 1, wy = 0;
            const uint32_t *row0 = src + y0 * sw, *row1 = src + (y0 + (y0 < sh - 1)) * sw;
            uint32_t *out = dst + (size_t)y * dst_stride + r.x;
            for (int ox = ox0; ox < ox1; ox++) {
                const int x0 = cx[ox], wx = cwx[ox], x1 = x0 + (x0 < sw - 1);
                const uint32_t top = mix(row0[x0], row0[x1], wx), bottom = mix(row1[x0], row1[x1], wx);
                out[ox] = mix(top, bottom, wy);
            }
        }
    }

  private:
    static uint32_t mix(uint32_t a, uint32_t b, int w) {
        if (w == 0 || a == b) return a;
        const uint32_t rb = (((a & 0x00FF00FFu) * (256 - w) + (b & 0x00FF00FFu) * w) >> 8) & 0x00FF00FFu;
        const uint32_t ga = ((((a >> 8) & 0x00FF00FFu) * (256 - w) + ((b >> 8) & 0x00FF00FFu) * w) >> 8) & 0x00FF00FFu;
        return rb | ga << 8;
    }
    void columns(int sw, int w) {
        cw = w;
        csw = sw;
        cx.resize(w);
        cwx.resize(w);
        nx.resize(w);
        for (int ox = 0; ox < w; ox++) {
            nx[ox] = (2 * ox + 1) * sw / (2 * w);
            int fx = ((2 * ox + 1) * sw * 256 / w - 256) / 2;
            if (fx < 0) fx = 0;
            cx[ox] = fx >> 8;
            cwx[ox] = (uint8_t)(fx & 255);
            if (cx[ox] >= sw - 1) cx[ox] = sw - 1, cwx[ox] = 0;
        }
    }
    int cw = 0, csw = 0;
    std::vector<int> cx, nx;  // the bilinear's left column, the sharp one's column
    std::vector<uint8_t> cwx;
};

// A screen into its rectangle r of layout l on the Switch's picture: scaled upright, then turned if the console is held upright.
class Placer {
  public:
    void place(const uint32_t *src, int sw, int sh, uint32_t *dst, int dst_stride, const Layout &l, const Rect &r, bool smooth = true) {
        if (!r.visible()) return;
        if (!l.rot) return s.blit(src, sw, sh, dst, dst_stride, r, smooth);
        tmp.resize((size_t)r.w * r.h);
        s.blit(src, sw, sh, tmp.data(), r.w, {0, 0, r.w, r.h}, smooth);
        // one row of the picture is one column of the scaled screen
        for (int x = 0; x < r.w; x++) {
            const int py = l.rot == 1 ? r.x + x : OUT_H - 1 - (r.x + x);
            if (py < 0 || py >= OUT_H) continue;
            uint32_t *row = dst + (size_t)py * dst_stride;
            const uint32_t *col = tmp.data() + x;
            if (l.rot == 1)
                for (int y = 0, px = OUT_W - 1 - r.y; y < r.h; y++, px--) row[px] = col[(size_t)y * r.w];
            else
                for (int y = 0, px = r.y; y < r.h; y++, px++) row[px] = col[(size_t)y * r.w];
        }
    }

  private:
    Scaler s;
    std::vector<uint32_t> tmp;
};

// A small cross with a dark outline, for the docked cursor.
inline void draw_cursor(uint32_t *dst, int dst_stride, int px, int py, uint32_t light, uint32_t dark) {
    auto put = [&](int x, int y, uint32_t c) {
        if (x >= 0 && y >= 0 && x < OUT_W && y < OUT_H) dst[(size_t)y * dst_stride + x] = c;
    };
    for (int pass = 0; pass < 2; pass++) {
        const int grow = pass == 0 ? 1 : 0;
        const uint32_t c = pass == 0 ? dark : light;
        for (int d = -9 - grow; d <= 9 + grow; d++)
            for (int t = -1 - grow; t <= 1 + grow; t++) {
                put(px + d, py + t, c);
                put(px + t, py + d, c);
            }
    }
}

}  // namespace layout
