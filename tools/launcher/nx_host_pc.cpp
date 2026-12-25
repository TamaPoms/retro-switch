// port/switch/nx_host.cpp's stand-in on a PC (build_switch.py --host): the Switch frontend, the in-game menu and the launcher run as a Linux
// program, with no controller and no sound, so they can be tested without a console. Environment variables drive it:
//   RECOMP_FRAMES=<n>           end after n pictures
//   RECOMP_SHOT_EVERY=<n>       write the picture the Switch would show as switch_<k>.ppm every n pictures (default 300)
//   RECOMP_SHOT_AT=<a>,<b>,...  and at these pictures (named switch_at<a>.ppm)
//   RECOMP_PRESS=<n>:<button>,...  hold a button during picture n: a b x y l r zl zr plus minus up down left right ls rs
//   RECOMP_FONT=<file.ttf>      the "system font" (default: DejaVu Sans, where Linux has it)
#include <sys/mman.h>

#include <algorithm>
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <thread>
#include <vector>

#include "layout.h"
#include "nx_host.h"
#include "ui.h"

void switch_pin_thread(int) {}
void switch_thread_priority(int) {}
long switch_utc_offset() { return 0; }

namespace nxhost {
static std::atomic<long> pictures;  // shown so far

static long env_long(const char *name, long fallback) { return getenv(name) ? atol(getenv(name)) : fallback; }

bool is_application() { return true; }

bool battery(int *percent, bool *charging) {  // NX_BATTERY=<percent>[c]: what the launcher shows (c: on its charger)
    const char *b = getenv("NX_BATTERY");
    *percent = b ? atoi(b) : 76;
    *charging = b && strchr(b, 'c');
    return true;
}
bool init(const char **, bool) { return true; }
void error_dialog(const char *short_text, const char *long_text) { fprintf(stderr, "[error dialog] %s\n%s\n", short_text, long_text); }
bool main_loop() {
    static const long frames = env_long("RECOMP_FRAMES", 0);
    return !frames || pictures < frames;
}
// RECOMP_KEYBOARD="mario|zelda": what is typed on the console's keyboard, one entry each time it's shown (then: cancelled)
bool keyboard(const char *hint, const char *, int, bool, char *out, size_t out_size) {
    static size_t at = 0;
    out[0] = 0;
    const char *spec = getenv("RECOMP_KEYBOARD");
    if (!spec) return false;
    const std::string s = spec;
    if (at > s.size()) return false;
    size_t bar = s.find('|', at);
    if (bar == std::string::npos) bar = s.size();
    const std::string typed = s.substr(at, bar - at);
    at = bar + 1;
    snprintf(out, out_size, "%s", typed.c_str());
    printf("[keyboard] %s: %s\n", hint ? hint : "", out);
    fflush(stdout);
    return true;
}
void raise_priority() {}
bool set_cpu_boost(bool) { return true; }
void keep_awake(bool) {}
void set_gpu_fast(bool) {}
void core_load(int out[3]) { out[0] = out[1] = out[2] = -1; }
void shutdown() {}
void exit_process() {
    fflush(nullptr);
    _exit(0);
}

// ---------------------------------------------------------------- scripted buttons
static uint32_t scripted(long picture) {
    static const struct {
        const char *name;
        uint32_t bit;
    } names[] = {{"a", ui::BTN_A},       {"b", ui::BTN_B},       {"x", ui::BTN_X},   {"y", ui::BTN_Y},       {"l", ui::BTN_L},
                 {"r", ui::BTN_R},       {"zl", ui::BTN_ZL},     {"zr", ui::BTN_ZR}, {"plus", ui::BTN_PLUS}, {"minus", ui::BTN_MINUS},
                 {"up", ui::BTN_UP},     {"down", ui::BTN_DOWN}, {"left", ui::BTN_LEFT}, {"right", ui::BTN_RIGHT},
                 {"ls", ui::BTN_LS},     {"rs", ui::BTN_RS}};
    const char *spec = getenv("RECOMP_PRESS");
    if (!spec) return 0;
    uint32_t held = 0;
    std::string s = spec;
    size_t at = 0;
    while (at < s.size()) {
        size_t comma = s.find(',', at);
        if (comma == std::string::npos) comma = s.size();
        const std::string item = s.substr(at, comma - at);
        const size_t colon = item.find(':');
        if (colon != std::string::npos && atol(item.c_str()) == picture)
            for (const auto &n : names)
                if (item.substr(colon + 1) == n.name) held |= n.bit;
        at = comma + 1;
    }
    return held;
}

void read_input(Input &in) {
    static uint32_t prev;
    in = {};
    in.held = scripted(pictures);
    in.down = in.held & ~prev;
    prev = in.held;
    // RECOMP_TOUCH="frame:x:y,...": the screen touched there on that picture (the Switch's pixels)
    if (const char *t = getenv("RECOMP_TOUCH")) {
        const std::string spec = t;
        for (size_t at = 0; at < spec.size();) {
            size_t comma = spec.find(',', at);
            if (comma == std::string::npos) comma = spec.size();
            int f = -1, x = 0, y = 0;
            if (sscanf(spec.substr(at, comma - at).c_str(), "%d:%d:%d", &f, &x, &y) == 3 && f == pictures)
                in.screen_touch = true, in.sx = x, in.sy = y;
            at = comma + 1;
        }
    }
    // the game's buttons too (the 3DS's bit order, as nx_host.cpp maps the Switch's): a game can be played through by script
    static const struct {
        uint32_t ui, bit;
    } map[] = {{ui::BTN_A, 1u << 0},     {ui::BTN_B, 1u << 1},    {ui::BTN_MINUS, 1u << 2}, {ui::BTN_PLUS, 1u << 3},
               {ui::BTN_RIGHT, 1u << 4}, {ui::BTN_LEFT, 1u << 5}, {ui::BTN_UP, 1u << 6},    {ui::BTN_DOWN, 1u << 7},
               {ui::BTN_R, 1u << 8},     {ui::BTN_L, 1u << 9},    {ui::BTN_X, 1u << 10},    {ui::BTN_Y, 1u << 11}};
    for (const auto &m : map)
        if (in.held & m.ui) in.buttons |= m.bit;
}

// ---------------------------------------------------------------- the picture
static std::atomic<int> layout_index{0};
static std::atomic<bool> smooth{true};
void set_layout(int index) { layout_index = ((index % layout::kLayoutCount) + layout::kLayoutCount) % layout::kLayoutCount; }
int get_layout() { return layout_index; }
void set_smooth(bool on) { smooth = on; }

static std::vector<uint32_t> pic(layout::OUT_W *layout::OUT_H);

uint32_t *frame_begin(int &stride) {
    std::this_thread::sleep_for(std::chrono::microseconds(16667));
    stride = layout::OUT_W;
    return pic.data();
}

static bool wanted(long n) {
    static const long every = env_long("RECOMP_SHOT_EVERY", 300);
    if (every > 0 && n % every == 0) return true;
    const char *at = getenv("RECOMP_SHOT_AT");
    for (const char *p = at; p && *p;) {
        if (atol(p) == n) return true;
        p = strchr(p, ',');
        if (p) p++;
    }
    return false;
}

static std::atomic<long> pushed, taken;
void frame_end() {
    taken = std::min(pushed.load(), taken.load() + 800);
    if (const char *p = getenv("RECOMP_AUDIO_LOG"))
        if (FILE *f = fopen(p, "w")) fprintf(f, "%ld\n", pushed.load()), fclose(f);
    const long n = ++pictures;
    if (!wanted(n)) return;
    const std::string name = "switch_at" + std::to_string(n) + ".ppm";
    FILE *f = fopen(name.c_str(), "wb");
    if (!f) return;
    fprintf(f, "P6\n%d %d\n255\n", layout::OUT_W, layout::OUT_H);
    for (uint32_t c : pic) {
        const unsigned char rgb[3] = {(unsigned char)c, (unsigned char)(c >> 8), (unsigned char)(c >> 16)};
        fwrite(rgb, 1, 3, f);
    }
    fclose(f);
}

bool redraw_needed() { return true; }

static int window_dummy;
void *take_window() { return getenv("RECOMP_CPU_PRESENT") ? nullptr : &window_dummy; }
void give_back_window() {}
PictureState picture_state() { return {layout_index.load(), smooth.load(), false, 160, 120}; }
void gl_frame_done(const uint32_t *rgba) {
    if (rgba) std::copy(rgba, rgba + pic.size(), pic.begin());
    frame_end();
}  // every picture, as the frame counts of the tests expect

void present(const uint32_t *top, const uint32_t *bottom, Overlay overlay) {
    static layout::Placer st, sb;
    int sp;
    uint32_t *out = frame_begin(sp);
    std::fill(pic.begin(), pic.end(), 0xFF000000u);
    const layout::Layout &l = layout::kLayouts[layout_index.load()];
    if (top) st.place(top, layout::TOP_W, layout::SCREEN_H, out, sp, l, l.top, smooth);
    if (bottom) sb.place(bottom, layout::BOTTOM_W, layout::SCREEN_H, out, sp, l, l.bottom, smooth);
    if (overlay) overlay(out, sp);
    frame_end();
}

// ---------------------------------------------------------------- the rest
// (the PC build: what's pushed counted, 800 frames taken each frame, as 48 kHz at 60 frames a second; RECOMP_AUDIO_LOG: their sum written
// there at the end, for a test)
void audio_push(const int16_t *, size_t frames) { pushed += (long)frames; }
int audio_queued() { return (int)std::max(0L, pushed - taken); }
void audio_rate(int) {}
bool audio_start() { return true; }
std::string system_language() {  // (the PC test build: RECOMP_LANG, else French)
    const char *l = getenv("RECOMP_LANG");
    return l && !strcmp(l, "en") ? "en" : "fr";
}
void audio_volume(float) {}
void audio_mute(bool) {}

bool system_font(const void **data, size_t *size) {
    static std::vector<unsigned char> bytes;
    static bool tried;
    if (!tried) {
        tried = true;
        const char *path = getenv("RECOMP_FONT") ? getenv("RECOMP_FONT") : "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf";
        if (FILE *f = fopen(path, "rb")) {
            fseek(f, 0, SEEK_END);
            bytes.resize((size_t)ftell(f));
            fseek(f, 0, SEEK_SET);
            if (fread(bytes.data(), 1, bytes.size(), f) != bytes.size()) bytes.clear();
            fclose(f);
        }
    }
    if (bytes.empty()) return false;
    *data = bytes.data();
    *size = bytes.size();
    return true;
}

bool set_next_load(const char *nro, const char *command_line) {
    printf("[next load] %s  (%s)\n", nro, command_line);
    return true;
}
}  // namespace nxhost

// The console's code memory for the vertex programs compiled to the processor's code (runtime/gpu/shader_jit.inc, on 64-bit ARM): mmap
namespace gpu {
void *switch_jit_place(const void *code, size_t bytes) {
    const size_t size = (bytes + 0xfff) & ~(size_t)0xfff;
    void *p = mmap(nullptr, size, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    if (p == MAP_FAILED) return nullptr;
    memcpy(p, code, bytes);
    if (mprotect(p, size, PROT_READ | PROT_EXEC) != 0) return nullptr;
    __builtin___clear_cache((char *)p, (char *)p + bytes);
    return p;
}
}  // namespace gpu
