// The Switch itself, through libnx (nx_host.cpp): the screen, the controllers and touch screen, sound, cores, time, the system font,
// keyboard and error messages, and starting another .nro. The runtime's side (frontend_switch.cpp, menu.cpp, audio_switch.cpp) and the
// launcher see only this header, never <switch.h>: libnx's Thread, Event, Mutex and Service would meet the runtime's own. On a PC,
// tools/switch/nx_host_pc.cpp stands in for nx_host.cpp to test the rest.
#pragma once
#include <cstddef>
#include <cstdint>
#include <string>

namespace nxhost {

// Started as an application (a title held at launch, "title override"), not from the album: only an application has the memory.
bool is_application();
// The controllers, the touch screen and the picture; sound too when asked. False, with the reason in *why, if one can't start.
bool init(const char **why, bool sound = true);
// The system's error dialog, with a message (any thread; for errors that end the game).
void error_dialog(const char *short_text, const char *long_text);
// False once the system asks the program to end (HOME Menu, "Close software").
bool main_loop();

// One read of the controllers and touch screen (the HID thread's, 234 a second; the launcher's, once a frame).
struct Input {
    // for the 3DS's HID service: its buttons (the 3DS's bit order), circle pad (+-155, up positive) and touch on the bottom screen
    uint32_t buttons;
    int16_t cx, cy;
    bool touch;
    uint16_t tx, ty;
    // the right stick as the New 3DS's C-stick (-1..1, up positive): 0 while it moves the docked cursor instead
    float rx, ry;
    // the motion sensors, in the 3DS's units and frame (hid.cpp: accel 512 = 1 g, gyro 14.375 = 1 degree/s); motion false: none read
    bool motion;
    int16_t accel[3], gyro[3];
    // for menus: the Switch's buttons as ui::Button bits (the left stick counts as the d-pad), held and newly pressed
    uint32_t held, down;
    // the touch screen itself, in the picture's pixels (handheld only)
    bool screen_touch;
    int16_t sx, sy;
};
void read_input(Input &in);

// The screens' layout (layout::kLayouts) and scaling, as the menu sets them.
void set_layout(int index);
int get_layout();
void set_smooth(bool smooth);

// Draws on the picture after the screens; true if it drew anything (the next picture is then cleared of it).
using Overlay = bool (*)(uint32_t *px, int stride);
// One picture of the two screens, upright, 32 bits per pixel as R, G, B, A in memory (bottom may be null: nothing shown there).
// Waits for the Switch's display to take it, so it paces the thread it's called from at 60 Hz.
void present(const uint32_t *top, const uint32_t *bottom, Overlay overlay = nullptr);
// Whether the picture would differ from the last one presented for the host's own reasons (the layout, the docked cursor), the 3DS's
// screens and the overlay aside: the present thread skips presents that would show the same again (the PC test build: always true).
bool redraw_needed();
// The GPU renderer's own presentation (port/switch/gpu_render.cpp, on the GPU thread) in place of present(): the picture's window, its
// framebuffer closed (an NWindow*; on the PC test build any non-null value), or given back if OpenGL can't use it after all. present()
// then does nothing.
void *take_window();
void give_back_window();
// what the picture shows besides the screens: the layout, scaling, the docked cursor (in the bottom screen's pixels)
struct PictureState {
    int layout;
    bool smooth, cursor;
    int cx, cy;
};
PictureState picture_state();
// a picture the GPU renderer showed: on the PC test build its pixels (shots, frame counts), on a Switch nothing (eglSwapBuffers showed it)
void gl_frame_done(const uint32_t *rgba);
// The picture itself, for the launcher: 1280x720, stride in pixels. frame_end shows it (and waits, as present does).
uint32_t *frame_begin(int &stride);
void frame_end();

// Sound: stereo 16-bit samples at the 3DS's 32728 Hz (any one thread). Resampled to the Switch's 48 kHz on a thread of its own.
void audio_push(const int16_t *stereo, size_t frames);
int audio_queued();  // frames waiting, -1 with no output
void audio_volume(float v);
std::string system_language();  // the console's language, if it's one of the menu's: "fr", else "en"
bool audio_start();          // the sound output started if it isn't (a game's is at init; the menu's, for its music, when it plays)
void audio_rate(int hz);     // the rate of the samples pushed (the DSP's 32728 Hz unless told; the menu's music: 48000)
void audio_mute(bool mute);  // silence, while the menu is open, without losing the volume

// The CPU's boost mode: 1785 MHz in place of 1020, the GPU throttled meanwhile (the screens are drawn by the CPU for now, so it costs
// nothing but heat and battery). An application's only (a title held at launch); false when the system refused.
bool set_cpu_boost(bool on);
// The console kept awake (no auto sleep, no screen dimming) while files come in or go by USB or Wi-Fi: asleep, the USB link and Wi-Fi
// go, and the PC starts the file it was sending again. Asked again from time to time: the FTP server's own start and stop set it too.
void keep_awake(bool on);
// The GPU in handheld mode at 460.8 MHz (the highest of the system's own handheld clocks) instead of 384, while the processor's boost is
// on: for a game drawn larger than the 3DS's size (the menu's Résolution). Docked, 768 MHz either way.
void set_gpu_fast(bool on);
// How busy each of the three cores was over the last second, in percent (-1 while not known yet): 0 the game's code, 1 the GPU thread,
// 2 the rasterizer's worker with input, sound and the screens.
void core_load(int out[3]);

// The Switch's keyboard, for the 3DS's software keyboard applet. Blocks until the player is done; false when they cancelled.
bool keyboard(const char *hint, const char *initial, int max_len, bool numpad, char *out, size_t out_size);

// The console's own font (a TrueType file in memory, kept for the program's life); false without one.
bool system_font(const void **data, size_t *size);

// The .nro to start when this one ends, with its command line (the path first, as argv[0]); false when the homebrew loader can't.
bool set_next_load(const char *nro, const char *command_line);

// Before returning to the homebrew loader (the launcher): the picture's memory given back as it was, the font and sound closed. libnx
// marks the framebuffer's memory uncached for the GPU; left so, the loader's next copy into it stops on a data abort (2168-0002).
void shutdown();
// The game's way out: the whole process ends, the homebrew loader with it, back to the HOME Menu. Returning to the loader isn't safe for
// the game: its threads would go on running, and their stacks (memory libnx maps away from the heap) would stay where the loader puts
// the next .nro.
[[noreturn]] void exit_process();

// The battery: its charge (0-100) and whether a charger is in; false when the console doesn't say (asked again every two seconds).
bool battery(int *percent, bool *charging);

// The calling thread above the guest's and the GPU's (for input, sound and VBlank, which share a core with the rasterizer's worker).
void raise_priority();

// What shim.h declares for the runtime: switch_pin_thread and switch_utc_offset.

}  // namespace nxhost
