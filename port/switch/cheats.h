// Cheat codes and a memory search (cheats.cpp), for the in-game menu (cheats_menu.cpp, in frontend_switch.cpp's menu).
//
// The codes are Action Replay codes in the Gateway format, the one Luma3DS, CTRPF and Citra read: "XXXXXXXX YYYYYYYY" lines under a
// "[name]" line. They come from <the game's saves>/cheats.txt, which the menu also writes (Citra's layout: "*citra_enabled" marks the
// codes that are on), and from Luma's sdmc:/cheats/<title id>.txt, read as well. The codes that are on run at each VBlank.
//
// The search keeps a copy of the game's data (kernel::guest_data_ranges) and a bit for each value still in the running: a new search
// takes the copy, each step compares the memory with it and keeps the values that pass. A value kept becomes a code that writes it.
#pragma once
#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace cheats {

using Code = std::vector<std::pair<uint32_t, uint32_t>>;

struct Cheat {
    std::string name;
    Code code;
    bool on = false;
    bool removed = false;  // (in cheats.txt: "*removed") taken away from the menu: one of Luma's file of that name stays away too
};

// The guest memory a code reads and writes; a test gives its own
struct Memory {
    virtual ~Memory() = default;
    virtual bool read(uint32_t addr, void *out, uint32_t n) = 0;
    virtual bool write(uint32_t addr, const void *in, uint32_t n) = 0;
};

// one run of a code, as the Gateway's engine runs it; buttons are the 3DS's (hid:USER's bits), for DD lines
void execute(const Code &code, uint32_t buttons, Memory &m);

// Citra/Luma text: [name] lines, then code lines; *citra_enabled marks a code that's on, *removed one taken away, {...} lines are notes
std::vector<Cheat> parse(const std::string &text);
std::string format(const std::vector<Cheat> &list);

// the game's codes (the files above): loaded at start and each time the menu shows them
void load();
size_t count();
Cheat get(size_t i);
void set_on(size_t i, bool on);  // saved at once
void add(const Cheat &c);        // saved at once
void replace(size_t i, const Cheat &c);  // a code changed (its name, its lines); saved at once
void remove(size_t i);                   // saved at once
// a code's lines as one line of text ("XXXXXXXX YYYYYYYY XXXXXXXX YYYYYYYY..."), and back (pairs of hex numbers, any spacing; false if
// it doesn't read, or has none)
std::string code_text(const Code &code);
bool code_from_text(const std::string &text, Code &out);
std::string file_path();         // <the game's saves>/cheats.txt (sdmc:/retro-switch/saves/<title id>/cheats.txt)
void also_from(const std::string &path);
// the game's codes before the game is loaded (the screen before it, launch_switch.cpp, shows them): its saves' folder and title ID
void for_title(const std::string &save_base, uint64_t title_id);  // an older file of the game's codes, read while file_path() has none (3Dii U's)
// (VBlank) the codes that are on, once
void run(uint32_t buttons);

namespace search {
enum Type { U8, U16, U32, F32 };
enum Cmp { EQUAL, CHANGED, UNCHANGED, INCREASED, DECREASED };
struct Result {
    uint32_t addr, now, before;
};
const char *type_name(Type t);
uint32_t type_size(Type t);
// value text -> its bits for the type (decimal, 0x hex, a float for F32); false if it doesn't read
bool parse_value(Type t, const std::string &text, uint32_t &out);
std::string show_value(Type t, uint32_t v);

// A new search over the game's data; known: keep only what equals value. Error text on failure (too much memory, no data).
bool start(Type t, bool known, uint32_t value, std::string &error);
// keep the values that pass (EQUAL: against value, the others: against the last step's copy), then take a new copy
void filter(Cmp c, uint32_t value);
void reset();
bool active();
Type type();
uint64_t count();
std::vector<Result> results(size_t max);
// the code that keeps addr at value: Gateway lines for the type (with an offset line above 0x10000000)
Code code_for(Type t, uint32_t addr, uint32_t value);
bool write_now(Type t, uint32_t addr, uint32_t value);

// for tests: the ranges searched, instead of the game's
void set_ranges_for_test(const std::vector<std::pair<uint32_t, uint32_t>> &ranges, Memory *m);
}  // namespace search

}  // namespace cheats
