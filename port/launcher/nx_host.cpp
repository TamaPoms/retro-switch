// The Switch's side of the port, through libnx (see nx_host.h). No runtime headers here.
#include <switch.h>

#include <malloc.h>

#include <atomic>
#include <cmath>
#include <cstring>
#include <mutex>
#include <thread>

#include "layout.h"
#include "nx_host.h"
#include "spawn.h"
#include "ui.h"

// ---------------------------------------------------------------- cores, priorities, time (declared for the runtime in shim.h)
void switch_pin_thread(int core) { svcSetThreadCoreMask(CUR_THREAD_HANDLE, core, 1u << core); }
void switch_thread_priority(int prio) { svcSetThreadPriority(CUR_THREAD_HANDLE, prio); }

long switch_utc_offset() {
    // asked again once a minute: the runtime asks every second (update_shared_page_time), and the zone only changes in the settings
    static long cached;
    static u32 asks;
    if (asks++ % 60) return cached;
    u64 now;
    TimeCalendarTime cal;
    TimeCalendarAdditionalInfo info;
    if (R_SUCCEEDED(timeGetCurrentTime(TimeType_UserSystemClock, &now)) && R_SUCCEEDED(timeToCalendarTimeWithMyRule(now, &cal, &info)))
        cached = info.offset;
    return cached;
}

// the runtime's log (rt.h); weak: the launcher has no runtime, and logs nothing
void rt_log(const char *fmt, ...) __attribute__((weak, format(printf, 1, 2)));

namespace nxhost {

bool battery(int *percent, bool *charging) {
    static bool ready = R_SUCCEEDED(psmInitialize());
    static u64 asked_at;
    static u32 last_percent;
    static bool last_charging, known;
    if (!ready) return false;
    const u64 now = armGetSystemTick();
    if (!known || armTicksToNs(now - asked_at) > 2000000000ull) {
        asked_at = now;
        u32 p = 0;
        PsmChargerType t = PsmChargerType_Unconnected;
        if (R_SUCCEEDED(psmGetBatteryChargePercentage(&p))) {
            last_percent = p;
            last_charging = R_SUCCEEDED(psmGetChargerType(&t)) && t != PsmChargerType_Unconnected;
            known = true;
        }
    }
    if (!known) return false;
    *percent = (int)last_percent;
    *charging = last_charging;
    return true;
}

void raise_priority() {
    // above the guest's and the GPU's threads (libnx's default, 0x2C): input, sound and VBlank must not wait behind the rasterizer's
    // worker, which shares their core
    svcSetThreadPriority(CUR_THREAD_HANDLE, 0x2A);
}

bool is_application() {
    const AppletType t = appletGetAppletType();
    return t == AppletType_Application || t == AppletType_SystemApplication;
}

bool main_loop() { return appletMainLoop(); }

void error_dialog(const char *short_text, const char *long_text) {
    ErrorApplicationConfig c;
    if (R_SUCCEEDED(errorApplicationCreate(&c, short_text, long_text))) errorApplicationShow(&c);
}

bool keyboard(const char *hint, const char *initial, int max_len, bool numpad, char *out, size_t out_size) {
    SwkbdConfig kbd;
    if (R_FAILED(swkbdCreate(&kbd, 0))) return false;
    swkbdConfigMakePresetDefault(&kbd);
    if (numpad) swkbdConfigSetType(&kbd, SwkbdType_NumPad);
    if (hint && *hint) swkbdConfigSetGuideText(&kbd, hint);
    if (initial && *initial) swkbdConfigSetInitialText(&kbd, initial);
    if (max_len > 0) swkbdConfigSetStringLenMax(&kbd, (u32)max_len);
    out[0] = 0;
    const Result rc = swkbdShow(&kbd, out, out_size);
    swkbdClose(&kbd);
    return R_SUCCEEDED(rc);
}

// ---------------------------------------------------------------- the picture
static Framebuffer fb;
static bool fb_ok;
static std::atomic<int> layout_index{0};
static std::atomic<bool> smooth{true};
static int drawn_layout = -1;
static bool overlay_drew;
static layout::Placer scale_top, scale_bottom;
// the docked cursor, in the bottom screen's pixels (read_input moves it, present draws it)
static std::atomic<int> cursor_x{160}, cursor_y{120};
static std::atomic<bool> cursor_shown{false};
static int drawn_cx = -1, drawn_cy = -1;
static bool drawn_cursor = false;

bool redraw_needed() {
    if (layout_index.load() != drawn_layout || cursor_shown.load() != drawn_cursor) return true;
    return drawn_cursor && (cursor_x.load() != drawn_cx || cursor_y.load() != drawn_cy);
}

void set_layout(int index) { layout_index = ((index % layout::kLayoutCount) + layout::kLayoutCount) % layout::kLayoutCount; }
int get_layout() { return layout_index; }
void set_smooth(bool on) { smooth = on; }

uint32_t *frame_begin(int &stride) {
    if (!fb_ok) return nullptr;
    u32 bytes = 0;
    uint32_t *out = (uint32_t *)framebufferBegin(&fb, &bytes);  // waits for a free buffer: 60 Hz
    stride = (int)(bytes / 4);
    return out;
}
void frame_end() {
    if (fb_ok) framebufferEnd(&fb);
}

static bool window_taken;
void *take_window() {
    if (!fb_ok) return nullptr;
    framebufferClose(&fb);
    fb_ok = false;
    window_taken = true;
    NWindow *w = nwindowGetDefault();
    nwindowSetDimensions(w, layout::OUT_W, layout::OUT_H);
    return w;
}
void give_back_window() {
    if (!window_taken) return;
    window_taken = false;
    if (R_SUCCEEDED(framebufferCreate(&fb, nwindowGetDefault(), layout::OUT_W, layout::OUT_H, PIXEL_FORMAT_RGBA_8888, 2)) &&
        R_SUCCEEDED(framebufferMakeLinear(&fb))) {
        fb_ok = true;
        drawn_layout = -1;
    }
}
PictureState picture_state() { return {layout_index.load(), smooth.load(), cursor_shown.load(), cursor_x.load(), cursor_y.load()}; }
void gl_frame_done(const uint32_t *) {}

void present(const uint32_t *top, const uint32_t *bottom, Overlay overlay) {
    int sp = 0;
    uint32_t *out = frame_begin(sp);
    if (!out) return;
    const int li = layout_index.load();
    const layout::Layout &l = layout::kLayouts[li];
    // framebufferMakeLinear: one buffer of ours behind both of the display's, so the borders need clearing only when the layout changes
    // or an overlay drew on them
    if (li != drawn_layout || overlay_drew) {
        for (int y = 0; y < layout::OUT_H; y++) memset(out + (size_t)y * sp, 0, layout::OUT_W * 4);
        drawn_layout = li;
    }
    const bool sm = smooth.load();
    if (top) scale_top.place(top, layout::TOP_W, layout::SCREEN_H, out, sp, l, l.top, sm);
    if (l.bottom.visible()) {
        if (bottom) {
            scale_bottom.place(bottom, layout::BOTTOM_W, layout::SCREEN_H, out, sp, l, l.bottom, sm);
        } else {
            const layout::Rect b = layout::picture_rect(l, l.bottom);
            for (int y = b.y; y < b.y + b.h; y++) memset(out + (size_t)y * sp + b.x, 0, (size_t)b.w * 4);
        }
        drawn_cursor = cursor_shown;
        drawn_cx = cursor_x;
        drawn_cy = cursor_y;
        if (drawn_cursor) {
            int px, py;
            layout::from_bottom(l, drawn_cx, drawn_cy, px, py);
            layout::draw_cursor(out, sp, px, py, 0xFFFFFFFFu, 0xFF000000u);
        }
    }
    overlay_drew = overlay && overlay(out, sp);
    frame_end();
}

// ---------------------------------------------------------------- input
static PadState pad;

// The motion sensors: the console's own in handheld, else player 1's controller (a Pro Controller, or the right Joy-Con of a pair).
static HidSixAxisSensorHandle six_handheld, six_fullkey, six_dual[2];
static bool six_ok;

static void six_init() {
    six_ok = R_SUCCEEDED(hidGetSixAxisSensorHandles(&six_handheld, 1, HidNpadIdType_Handheld, HidNpadStyleTag_NpadHandheld)) &&
             R_SUCCEEDED(hidGetSixAxisSensorHandles(&six_fullkey, 1, HidNpadIdType_No1, HidNpadStyleTag_NpadFullKey)) &&
             R_SUCCEEDED(hidGetSixAxisSensorHandles(six_dual, 2, HidNpadIdType_No1, HidNpadStyleTag_NpadJoyDual));
    if (!six_ok) return;
    hidStartSixAxisSensor(six_handheld);
    hidStartSixAxisSensor(six_fullkey);
    hidStartSixAxisSensor(six_dual[0]);
    hidStartSixAxisSensor(six_dual[1]);
}

// The Switch's frame: x right, y to the top edge, z out of the face; g and turns a second. The 3DS's: x right, y out of the face (lying
// face up it reads -1 g there, hid.cpp), z to the bottom edge. The console in handheld is held as a 3DS is; a controller is held flat,
// as a 3DS stood up before the player would be, so its face is the 3DS's top edge.
static void read_motion(Input &in) {
    in.motion = false;
    if (!six_ok) return;
    HidSixAxisSensorState st{};
    const u32 styles = padGetStyleSet(&pad);
    bool console = false;
    size_t n = 0;
    if (padIsHandheld(&pad)) {
        n = hidGetSixAxisSensorStates(six_handheld, &st, 1);
        console = true;
    } else if (styles & HidNpadStyleTag_NpadFullKey) {
        n = hidGetSixAxisSensorStates(six_fullkey, &st, 1);
    } else if (styles & HidNpadStyleTag_NpadJoyDual) {
        n = hidGetSixAxisSensorStates(six_dual[1], &st, 1);
    }
    if (!n) return;
    auto raw = [](float v, float scale) { return (int16_t)std::fmin(std::fmax(v * scale, -32767.0f), 32767.0f); };
    const float ka = 512.0f, kg = 360.0f * 14.375f;
    const HidVector &a = st.acceleration, &g = st.angular_velocity;
    if (console) {
        in.accel[0] = raw(a.x, ka), in.accel[1] = raw(a.z, ka), in.accel[2] = raw(-a.y, ka);
        in.gyro[0] = raw(g.x, kg), in.gyro[1] = raw(g.z, kg), in.gyro[2] = raw(-g.y, kg);
    } else {
        in.accel[0] = raw(a.x, ka), in.accel[1] = raw(-a.y, ka), in.accel[2] = raw(-a.z, ka);
        in.gyro[0] = raw(g.x, kg), in.gyro[1] = raw(-g.y, kg), in.gyro[2] = raw(-g.z, kg);
    }
    in.motion = true;
}

static int16_t axis(s32 v) {
    // the 3DS's circle pad reads about +-155; a small dead zone, as Switch sticks rest a little off centre
    if (v > -2500 && v < 2500) return 0;
    s32 r = v * 155 / JOYSTICK_MAX;
    return (int16_t)(r > 155 ? 155 : r < -155 ? -155 : r);
}

void read_input(Input &in) {
    padUpdate(&pad);
    read_motion(in);
    const u64 held = padGetButtons(&pad);
    // The 3DS's bits (services/hid.cpp): A B Select Start Right Left Up Down R L X Y. The Switch's buttons are where the 3DS's are.
    static const struct {
        u64 nx;
        u32 bit;
    } map[] = {{HidNpadButton_A, 1u << 0},     {HidNpadButton_B, 1u << 1},    {HidNpadButton_Minus, 1u << 2}, {HidNpadButton_Plus, 1u << 3},
               {HidNpadButton_Right, 1u << 4}, {HidNpadButton_Left, 1u << 5}, {HidNpadButton_Up, 1u << 6},    {HidNpadButton_Down, 1u << 7},
               {HidNpadButton_R, 1u << 8},     {HidNpadButton_L, 1u << 9},    {HidNpadButton_X, 1u << 10},    {HidNpadButton_Y, 1u << 11}};
    u32 b = 0;
    for (const auto &m : map)
        if (held & m.nx) b |= m.bit;
    in.buttons = b;
    // for menus: ui::Button bits, the left stick as the d-pad
    static const struct {
        u64 nx;
        u32 bit;
    } menu_map[] = {{HidNpadButton_A, ui::BTN_A},         {HidNpadButton_B, ui::BTN_B},         {HidNpadButton_X, ui::BTN_X},
                    {HidNpadButton_Y, ui::BTN_Y},         {HidNpadButton_L, ui::BTN_L},         {HidNpadButton_R, ui::BTN_R},
                    {HidNpadButton_ZL, ui::BTN_ZL},       {HidNpadButton_ZR, ui::BTN_ZR},       {HidNpadButton_Plus, ui::BTN_PLUS},
                    {HidNpadButton_Minus, ui::BTN_MINUS}, {HidNpadButton_Up, ui::BTN_UP},       {HidNpadButton_Down, ui::BTN_DOWN},
                    {HidNpadButton_Left, ui::BTN_LEFT},   {HidNpadButton_Right, ui::BTN_RIGHT}, {HidNpadButton_StickL, ui::BTN_LS},
                    {HidNpadButton_StickR, ui::BTN_RS},   {HidNpadButton_StickLUp, ui::BTN_UP}, {HidNpadButton_StickLDown, ui::BTN_DOWN},
                    {HidNpadButton_StickLLeft, ui::BTN_LEFT}, {HidNpadButton_StickLRight, ui::BTN_RIGHT}};
    static u32 menu_prev;
    u32 mb = 0;
    for (const auto &m : menu_map)
        if (held & m.nx) mb |= m.bit;
    in.held = mb;
    in.down = mb & ~menu_prev;
    menu_prev = mb;

    const HidAnalogStickState ls = padGetStickPos(&pad, 0), rs = padGetStickPos(&pad, 1);
    in.cx = axis(ls.x);
    in.cy = axis(ls.y);

    // The right stick is the New 3DS's C-stick (the camera, in games and mods that read it). Clicking it hands it to the docked cursor
    // instead (ZL with the click: the next layout, menu.cpp); the cursor gives it back after three seconds unused, or on another click.
    static u64 prev_held;
    static bool cursor_mode;
    static u32 idle = 1000000;
    const bool click = (held & HidNpadButton_StickR) && !(prev_held & HidNpadButton_StickR) && !(held & HidNpadButton_ZL);
    prev_held = held;
    const layout::Layout &l = layout::kLayouts[layout_index.load()];
    if (click) {
        cursor_mode = !cursor_mode && l.bottom.visible();
        idle = cursor_mode ? 0 : 1000000;
    }
    const float sx = std::abs(rs.x) > 4000 ? (float)rs.x / JOYSTICK_MAX : 0, sy = std::abs(rs.y) > 4000 ? (float)rs.y / JOYSTICK_MAX : 0;
    in.rx = cursor_mode ? 0 : sx;
    in.ry = cursor_mode ? 0 : sy;

    in.touch = in.screen_touch = false;
    in.tx = in.ty = 0;
    in.sx = in.sy = 0;
    // the touch screen (handheld): its coordinates are the picture's
    HidTouchScreenState ts = {};
    if (hidGetTouchScreenStates(&ts, 1) && ts.count > 0) {
        in.screen_touch = true;
        in.sx = (int16_t)ts.touches[0].x;
        in.sy = (int16_t)ts.touches[0].y;
        if (layout::to_bottom(l, in.sx, in.sy, in.tx, in.ty)) {
            in.touch = true;
            cursor_mode = false;
            cursor_shown = false;
            return;
        }
    }
    // docked: the cursor over the bottom screen, moved by the right stick in cursor mode; ZR touches where it is, in either mode
    static float fx = 160, fy = 120;
    if ((cursor_mode && (sx != 0 || sy != 0)) || (held & HidNpadButton_ZR)) idle = 0;
    else if (idle < 1000000) idle++;
    if (cursor_mode && (idle >= 234 * 3 || !l.bottom.visible())) cursor_mode = false;  // three seconds unused
    if (cursor_mode) {
        // about 300 of the bottom screen's pixels a second at full tilt, at 234 reads a second
        fx = std::fmin(std::fmax(fx + sx * 1.3f, 0.0f), (float)layout::BOTTOM_W - 1);
        fy = std::fmin(std::fmax(fy - sy * 1.3f, 0.0f), (float)layout::SCREEN_H - 1);
    }
    cursor_x = (int)fx;
    cursor_y = (int)fy;
    cursor_shown = l.bottom.visible() && (cursor_mode || idle < 234 * 3);
    // ZL with ZR is the menu's shortcut, not a touch
    if ((held & HidNpadButton_ZR) && !(held & HidNpadButton_ZL) && l.bottom.visible()) {
        in.touch = true;
        in.tx = (uint16_t)fx;
        in.ty = (uint16_t)fy;
    }
}

// ---------------------------------------------------------------- sound
// The DSP's samples (32728 Hz) go into a ring; a thread of ours takes them out at the Switch's 48 kHz, through audout's buffers.
constexpr u32 RING = 1 << 15;  // frames: a second
static int16_t ring[RING][2];
static std::atomic<u32> ring_w{0}, ring_r{0};
static std::atomic<float> volume{1.0f};
static std::atomic<bool> muted{false};
static bool audio_ok;

void audio_push(const int16_t *stereo, size_t frames) {
    if (!audio_ok) return;
    u32 w = ring_w.load(std::memory_order_relaxed);
    const u32 r = ring_r.load(std::memory_order_acquire);
    for (size_t i = 0; i < frames; i++) {
        if (w - r >= RING) break;  // full: the newest go (it can only fill if output stopped)
        ring[w % RING][0] = stereo[2 * i];
        ring[w % RING][1] = stereo[2 * i + 1];
        w++;
    }
    ring_w.store(w, std::memory_order_release);
}

int audio_queued() { return audio_ok ? (int)(ring_w.load() - ring_r.load()) : -1; }
void audio_volume(float v) { volume = v; }
static std::atomic<int> src_rate{32728};
void audio_rate(int hz) { src_rate = hz > 0 ? hz : 32728; }
void audio_mute(bool m) { muted = m; }

constexpr u32 OUT_FRAMES = 1024;  // 4 KB a buffer, audout's alignment: 21 ms at 48 kHz
constexpr int OUT_BUFFERS = 4;
static AudioOutBuffer out_buf[OUT_BUFFERS];

static void fill(AudioOutBuffer &b, u32 out_rate) {
    // linear interpolation between the last two source frames taken
    static double pos = 1.0;
    static int16_t prev[2], cur[2];
    const double step = (double)src_rate.load() / out_rate;
    int16_t *out = (int16_t *)b.buffer;
    u32 r = ring_r.load(std::memory_order_relaxed);
    // a ring that grew past a quarter of a second (a clock drifting, a stall) is brought back, or the delay would stay (a quarter of
    // the rate pushed: the DSP's 32728 Hz, the menu's music 48000)
    const u32 w = ring_w.load(std::memory_order_acquire);
    if (w - r > (u32)src_rate.load() / 4) r = w - 2048;
    const float g = muted ? 0.0f : volume.load();
    for (u32 i = 0; i < OUT_FRAMES; i++) {
        while (pos >= 1.0) {
            prev[0] = cur[0];
            prev[1] = cur[1];
            if (r != w) {
                cur[0] = ring[r % RING][0];
                cur[1] = ring[r % RING][1];
                r++;
            }  // else: nothing yet, the last frame is held
            pos -= 1.0;
        }
        for (int c = 0; c < 2; c++) {
            float v = ((float)prev[c] + (float)(cur[c] - prev[c]) * (float)pos) * g;
            out[2 * i + c] = (int16_t)(v > 32767 ? 32767 : v < -32768 ? -32768 : v);
        }
        pos += step;
    }
    ring_r.store(r, std::memory_order_release);
    b.data_size = OUT_FRAMES * 4;
}

static void audio_thread() {
    switch_pin_thread(2);
    raise_priority();
    const u32 rate = audoutGetSampleRate() ? audoutGetSampleRate() : 48000;
    for (auto &b : out_buf) {
        fill(b, rate);
        audoutAppendAudioOutBuffer(&b);
    }
    for (;;) {
        AudioOutBuffer *done = nullptr;
        u32 count = 0;
        if (R_FAILED(audoutWaitPlayFinish(&done, &count, UINT64_MAX))) continue;
        // each call hands back one buffer: any others released meanwhile are taken now, or they'd never be queued again
        while (done && count) {
            fill(*done, rate);
            audoutAppendAudioOutBuffer(done);
            done = nullptr;
            count = 0;
            if (R_FAILED(audoutGetReleasedAudioOutBuffer(&done, &count))) break;
        }
    }
}

static bool audio_init() {
    for (auto &b : out_buf) {
        b.next = nullptr;
        b.buffer = memalign(0x1000, OUT_FRAMES * 4);
        if (!b.buffer) return false;
        memset(b.buffer, 0, OUT_FRAMES * 4);
        b.buffer_size = OUT_FRAMES * 4;
        b.data_size = OUT_FRAMES * 4;
        b.data_offset = 0;
    }
    if (R_FAILED(audoutInitialize())) return false;
    if (audoutGetChannelCount() != 2 || audoutGetPcmFormat() != PcmFormat_Int16 || R_FAILED(audoutStartAudioOut())) {
        audoutExit();
        return false;
    }
    audio_ok = true;
    spawn(audio_thread);
    return true;
}

std::string system_language() {
    static std::string got;
    if (!got.empty()) return got;
    got = "en";
    u64 code = 0;
    SetLanguage l;
    if (R_SUCCEEDED(setInitialize())) {
        if (R_SUCCEEDED(setGetSystemLanguage(&code)) && R_SUCCEEDED(setMakeLanguage(code, &l)) && (l == SetLanguage_FR || l == SetLanguage_FRCA))
            got = "fr";
        setExit();
    }
    return got;
}

bool audio_start() {
    static bool tried;  // (once: an output that won't start isn't asked again)
    if (audio_ok || tried) return audio_ok;
    tried = true;
    return audio_init();
}

// ---------------------------------------------------------------- the CPU
// The system's boost mode (the one games use while loading) raises the CPU to 1785 MHz but drops the GPU to 76.8 MHz, a tenth of its
// docked clock (switchbrew, PPC services: "Boost CPU. Additionally, throttle GPU to minimum"). The GPU's own clock is put back through
// clkrst, as sys-clk does, and checked again each second (load_thread): the system may set it again on docking.
static std::atomic<bool> boosted{false}, gpu_fast{false};
static void keep_gpu_clock() {
    static int state;  // 0 not tried, 1 a session, -1 none to be had
    static ClkrstSession gpu;
    if (!boosted) return;
    if (state == 0) {
        state = hosversionAtLeast(8, 0, 0) && R_SUCCEEDED(clkrstInitialize()) && R_SUCCEEDED(clkrstOpenSession(&gpu, PcvModuleId_GPU, 3)) ? 1 : -1;
        if (state < 0 && rt_log) rt_log("[switch] the GPU's clock can't be set (clkrst): with the processor's boost it stays at 76.8 MHz\n");
    }
    if (state != 1) return;
    // The processor's own clock: the boost ends by itself five or six minutes after the start (every game's log of 2026-12-04, from
    // then on 1020 MHz, every game slower), and asking the system for it again (appletSetCpuBoostMode) keeps it at 1020 and takes some
    // seconds. Set through clkrst, as sys-clk does, each second it's below.
    static ClkrstSession cpu;
    static int cpu_state;
    if (cpu_state == 0) cpu_state = R_SUCCEEDED(clkrstOpenSession(&cpu, PcvModuleId_CpuBus, 3)) ? 1 : -1;
    u32 chz = 0;
    if (cpu_state == 1 && R_SUCCEEDED(clkrstGetClockRate(&cpu, &chz)) && chz && chz < 1700000000) {
        const bool set = R_SUCCEEDED(clkrstSetClockRate(&cpu, 1785000000));
        u32 now = 0;
        clkrstGetClockRate(&cpu, &now);
        static int told_cpu;  // the first five times, then one in a hundred (if the system keeps taking it back)
        if ((told_cpu < 5 || told_cpu % 100 == 0) && rt_log)
            rt_log("[switch] processor clock %u MHz: %s, now %u MHz (%d times)\n", chz / 1000000, set ? "set to 1785" : "could not set",
                   now / 1000000, told_cpu + 1);
        told_cpu++;
    }
    // the system's own, out of boost (handheld: 384 MHz, or 460.8 for a game drawn larger: set_gpu_fast)
    const u32 want = appletGetOperationMode() == AppletOperationMode_Console ? 768000000 : gpu_fast ? 460800000 : 384000000;
    u32 hz = 0;
    if (R_FAILED(clkrstGetClockRate(&gpu, &hz)) || hz >= want) return;
    const bool ok = R_SUCCEEDED(clkrstSetClockRate(&gpu, want));
    static int told;
    if (told++ < 10 && rt_log) rt_log("[switch] GPU clock %u MHz under the processor's boost: %s %u MHz\n", hz / 1000000, ok ? "back to" : "could not set", want / 1000000);
}

void set_gpu_fast(bool on) { gpu_fast = on; }

void keep_awake(bool on) {
    appletSetAutoSleepDisabled(on);
    appletSetMediaPlaybackState(on);
}

bool set_cpu_boost(bool on) {
    const bool ok = R_SUCCEEDED(appletSetCpuBoostMode(on ? ApmCpuBoostMode_FastLoad : ApmCpuBoostMode_Normal));
    boosted = on && ok;
    keep_gpu_clock();
    return ok;
}

// The kernel tells a core's idle time only to a thread running on that core: one thread visits the three, once a second.
static std::atomic<int> load[3] = {{-1}, {-1}, {-1}};

static void load_thread() {
    svcSetThreadPriority(CUR_THREAD_HANDLE, 0x28);  // above everything of ours, so its readings come on time
    u64 idle_then[3] = {}, tick_then[3] = {};
    for (;;) {
        for (int core = 0; core < 3; core++) {
            svcSetThreadCoreMask(CUR_THREAD_HANDLE, core, 1u << core);
            svcSleepThread(1000000);  // to be moved there
            u64 idle = 0;
            if (R_FAILED(svcGetInfo(&idle, InfoType_IdleTickCount, INVALID_HANDLE, UINT64_MAX))) continue;
            const u64 tick = armGetSystemTick();
            if (tick_then[core] && tick > tick_then[core]) {
                const double busy = 1.0 - (double)(idle - idle_then[core]) / (double)(tick - tick_then[core]);
                load[core] = (int)(std::fmin(std::fmax(busy, 0.0), 1.0) * 100 + 0.5);
            }
            idle_then[core] = idle;
            tick_then[core] = tick;
        }
        keep_gpu_clock();
        svcSleepThread(1000000000ll);
    }
}

void core_load(int out[3]) {
    for (int i = 0; i < 3; i++) out[i] = load[i];
}

// ---------------------------------------------------------------- the font, the next .nro
bool system_font(const void **data, size_t *size) {
    static bool tried, ok;
    static PlFontData font;
    if (!tried) {
        tried = true;
        ok = R_SUCCEEDED(plInitialize(PlServiceType_User)) && R_SUCCEEDED(plGetSharedFontByType(&font, PlSharedFontType_Standard)) && font.address;
    }
    if (!ok) return false;
    *data = font.address;
    *size = font.size;
    return true;
}

bool set_next_load(const char *nro, const char *command_line) { return envHasNextLoad() && R_SUCCEEDED(envSetNextLoad(nro, command_line)); }

// ---------------------------------------------------------------- the end
void shutdown() {
    static bool done;
    if (done) return;
    done = true;
    if (fb_ok) {
        fb_ok = false;
        framebufferClose(&fb);  // the memory back to cached, unmapped from the GPU
    }
    if (audio_ok) {
        audio_ok = false;
        audoutStopAudioOut();
        audoutExit();
    }
    plExit();  // its shared memory unmapped (nothing if it was never opened)
}

void exit_process() { svcExitProcess(); }

// ---------------------------------------------------------------- start
bool init(const char **why, bool sound) {
    padConfigureInput(1, HidNpadStyleSet_NpadStandard);
    padInitializeDefault(&pad);
    six_init();
    hidInitializeTouchScreen();
    if (R_FAILED(framebufferCreate(&fb, nwindowGetDefault(), layout::OUT_W, layout::OUT_H, PIXEL_FORMAT_RGBA_8888, 2)) || R_FAILED(framebufferMakeLinear(&fb))) {
        *why = "the picture could not be set up (framebufferCreate)";
        return false;
    }
    fb_ok = true;
    if (sound) {  // the game (the launcher has no sound and needs no readings)
        audio_init();  // a game without sound still plays
        spawn(load_thread);
    }
    return true;
}

}  // namespace nxhost

// Executable memory for the vertex programs compiled to the processor's code (runtime/gpu/shader_jit.inc). One region of libnx's code
// memory for them all, 32 MB (whole runs of the programs take more than their blocks), filled from the start: with the system's code
// memory objects (JitType_CodeMemory) it's mapped twice, once to write and once to run, so code is added while other threads run what's
// there. A region a call (the other kind, where writing means unmapping what runs) is the fallback, as before: Kid Icarus and NSMB2 ran
// out of those after 3 and 10 minutes (the system's code memory objects are few), the interpreter doing the rest. Null when there's
// none (the interpreter then does the work).
namespace gpu {
void *switch_jit_place(const void *code, size_t bytes) {
    static std::mutex m;
    std::lock_guard<std::mutex> lk(m);
    static Jit arena;
    static int state;  // 0 not tried, 1 the shared region, -1 a region a call
    static size_t used, calls;
    if (state == 0) {
        const Result rc = jitCreate(&arena, 32u << 20);
        if (R_SUCCEEDED(rc) && arena.type == JitType_CodeMemory && R_SUCCEEDED(jitTransitionToExecutable(&arena))) {
            state = 1;
        } else {
            if (R_SUCCEEDED(rc)) jitClose(&arena);
            state = -1;
            if (rt_log) rt_log("[switch] no shared code memory for the vertex programs (%x, kind %d): a region each\n", rc, R_SUCCEEDED(rc) ? (int)arena.type : -1);
        }
    }
    calls++;
    if (state == 1) {
        const size_t at = (used + 63) & ~(size_t)63;
        if (at + bytes <= arena.size) {
            used = at + bytes;
            u8 *rw = (u8 *)jitGetRwAddr(&arena) + at, *rx = (u8 *)jitGetRxAddr(&arena) + at;
            memcpy(rw, code, bytes);
            armDCacheFlush(rw, bytes);
            armICacheInvalidate(rx, bytes);
            return rx;
        }
        static bool said;
        if (!said && rt_log) rt_log("[switch] the vertex programs' code memory is full (%zu KB, %zu programs)\n", used >> 10, calls);
        said = true;
        return nullptr;
    }
    Jit *j = new Jit;
    const Result rc = jitCreate(j, (bytes + 0xfff) & ~(size_t)0xfff);
    if (R_FAILED(rc)) {
        static bool said;
        if (!said && rt_log) rt_log("[switch] no more code memory for the vertex programs (%x) after %zu of them\n", rc, calls - 1);
        said = true;
        delete j;
        return nullptr;
    }
    memcpy(jitGetRwAddr(j), code, bytes);
    if (R_FAILED(jitTransitionToExecutable(j))) {
        jitClose(j);
        delete j;
        return nullptr;
    }
    return jitGetRxAddr(j);
}
}  // namespace gpu
