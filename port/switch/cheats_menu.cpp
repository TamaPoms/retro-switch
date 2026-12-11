// The in-game menu's "Cheat codes" view: cheats_menu.h.
#include "cheats_menu.h"

#include <switch.h>

#include <algorithm>
#include <atomic>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <thread>

#include "cheats.h"

namespace cheats_menu {
namespace {

using namespace cheats::search;

enum Page { CODES, SEARCH };
std::atomic<int> page{CODES};
std::atomic<int> item{0};
std::atomic<bool> running{false};
std::atomic<int> search_type{U32};
int delete_armed = -1;  // the code row a first Y chose (a second one there takes it away)
std::mutex note_mtx;
std::string note;  // the last step's outcome, shown in place of the help line
constexpr size_t kShownResults = 40;
enum SearchRow { S_TYPE, S_KNOWN, S_UNKNOWN, S_EQUAL, S_CHANGED, S_UNCHANGED, S_INCREASED, S_DECREASED, S_FIRST_RESULT };

void set_note(const std::string &n) {
    std::lock_guard<std::mutex> lk(note_mtx);
    note = n;
}
std::string get_note() {
    std::lock_guard<std::mutex> lk(note_mtx);
    return note;
}

// the overlay's font is ASCII: accented letters (Citra's files are often French, Spanish...) without their accent, the rest as '?'
std::string ascii(const std::string &s) {
    static const char *const k_from[] = {"à", "â", "ä", "á", "ã", "å", "ç", "é", "è", "ê", "ë", "í", "ì", "î", "ï", "ñ", "ó", "ò", "ô", "ö",
                                         "õ", "ú", "ù", "û", "ü", "ÿ", "À", "Â", "Ä", "Á", "Ç", "É", "È", "Ê", "Ë", "Î", "Ï", "Í", "Ñ", "Ô",
                                         "Ö", "Ó", "Ù", "Û", "Ü", "Ú", "œ", "Œ", "æ", "Æ", "ß", "«", "»", "’", "‘", "“", "”", "…", "–", "—"};
    static const char *const k_to[] = {"a", "a", "a", "a", "a", "a", "c", "e", "e", "e", "e", "i", "i", "i", "i", "n", "o", "o", "o", "o",
                                       "o", "u", "u", "u", "u", "y", "A", "A", "A", "A", "C", "E", "E", "E", "E", "I", "I", "I", "N", "O",
                                       "O", "O", "U", "U", "U", "U", "oe", "OE", "ae", "AE", "ss", "\"", "\"", "'", "'", "\"", "\"", "...", "-", "-"};
    std::string out;
    for (size_t i = 0; i < s.size();) {
        const unsigned char c = (unsigned char)s[i];
        if (c < 0x80) {
            out += (char)c, i++;
            continue;
        }
        bool done = false;
        for (size_t k = 0; k < sizeof k_from / sizeof *k_from && !done; k++) {
            const size_t n = strlen(k_from[k]);
            if (!s.compare(i, n, k_from[k])) out += k_to[k], i += n, done = true;
        }
        if (done) continue;
        out += '?', i++;
        while (i < s.size() && ((unsigned char)s[i] & 0xC0) == 0x80) i++;
    }
    return out;
}

// a step on a thread of its own (the keyboard waits for the player; a copy of the memory takes a moment)
template <typename F>
void in_background(F fn) {
    if (running.exchange(true)) return;
    std::thread([fn] {
        fn();
        running = false;
    }).detach();
}

// the console's keyboard (UTF-8 text); false on a cancel
bool ask(const char *hint, const std::string &initial, bool numbers, std::string &out, int max_len = 60) {
    SwkbdConfig kbd;
    if (R_FAILED(swkbdCreate(&kbd, 0))) return false;
    swkbdConfigMakePresetDefault(&kbd);
    if (numbers) swkbdConfigSetType(&kbd, SwkbdType_NumPad);
    swkbdConfigSetGuideText(&kbd, hint);
    if (!initial.empty()) swkbdConfigSetInitialText(&kbd, initial.c_str());
    swkbdConfigSetStringLenMax(&kbd, (u32)max_len);
    std::vector<char> buf((size_t)max_len * 4 + 8, 0);
    const bool ok = R_SUCCEEDED(swkbdShow(&kbd, buf.data(), buf.size()));
    swkbdClose(&kbd);
    if (ok) out = buf.data();
    return ok;
}

constexpr int kCodeChars = 1000;  // a code's lines on the keyboard: 55 lines of "XXXXXXXX YYYYYYYY"

// a code's name and lines asked for (index -1: a new one); its old ones kept on a cancel
void edit_code(int index) {
    in_background([index] {
        cheats::Cheat c = index >= 0 ? cheats::get((size_t)index) : cheats::Cheat{"", {}, true};
        std::string name, text;
        if (!ask("Nom du code", c.name, false, name)) return;
        if (!name.empty()) c.name = name;
        if (c.name.empty()) {
            set_note("A code needs a name.");
            return;
        }
        if (!ask("Le code : XXXXXXXX YYYYYYYY XXXXXXXX YYYYYYYY...", cheats::code_text(c.code), false, text, kCodeChars)) {
            if (index < 0) return;
        } else {
            cheats::Code code;
            if (!cheats::code_from_text(text, code)) {
                set_note("That code doesn't read: pairs of 8-digit hex numbers, spaces between them.");
                return;
            }
            c.code = std::move(code);
        }
        if (index >= 0) cheats::replace((size_t)index, c);
        else cheats::add(c);
        set_note("Code \"" + ascii(c.name) + "\" " + (index >= 0 ? "changed." : "added, and on."));
    });
}

std::string count_text(uint64_t n) {
    char b[64];
    snprintf(b, sizeof b, n == 1 ? "%llu result" : "%llu results", (unsigned long long)n);
    return b;
}

int search_rows() {
    if (!active()) return S_EQUAL;
    return S_FIRST_RESULT + (int)std::min<uint64_t>(count(), kShownResults);
}

int page_rows() { return page == CODES ? 2 + (int)cheats::count() : search_rows(); }

void search_step(int row) {
    const Type t = (Type)search_type.load();
    const bool numbers = t != F32;
    if (row == S_KNOWN || row == S_EQUAL) {
        in_background([t, numbers, row] {
            std::string text;
            uint32_t v;
            if (!ask("La valeur que tu vois en jeu", "", numbers, text)) return;
            if (!parse_value(t, text, v)) {
                set_note("\"" + ascii(text) + "\" isn't a value.");
                return;
            }
            std::string err;
            if (row == S_KNOWN) {
                if (!start(t, true, v, err)) {
                    set_note(ascii(err));
                    return;
                }
            } else {
                filter(EQUAL, v);
            }
            set_note(count_text(count()) + ". Play, then come back to keep what moved.");
        });
    } else if (row == S_UNKNOWN) {
        in_background([t] {
            std::string err;
            if (!start(t, false, 0, err)) set_note(ascii(err));
            else set_note("Memory copied: play to make the value change, then come back.");
        });
    } else if (row >= S_CHANGED && row <= S_DECREASED) {
        static const Cmp cmps[] = {CHANGED, UNCHANGED, INCREASED, DECREASED};
        const Cmp c = cmps[row - S_CHANGED];
        in_background([c] {
            filter(c, 0);
            set_note(count_text(count()) + (count() > kShownResults ? ". Keep narrowing it." : "."));
        });
    } else if (row >= S_FIRST_RESULT) {
        const auto rs = results(kShownResults);
        const size_t k = (size_t)(row - S_FIRST_RESULT);
        if (k >= rs.size()) return;
        const cheats::search::Result r = rs[k];
        const Type at = type();
        in_background([r, at] {
            std::string text, name;
            uint32_t v;
            const std::string now = show_value(at, r.now);
            if (!ask("Nouvelle valeur", now.substr(0, now.find(' ')), at != F32, text)) return;
            if (!parse_value(at, text, v)) {
                set_note("\"" + ascii(text) + "\" isn't a value.");
                return;
            }
            write_now(at, r.addr, v);
            if (!ask("Nom du code (vide : seulement cette fois)", "", false, name) || name.empty()) {
                set_note("Value written once.");
                return;
            }
            cheats::add({name, code_for(at, r.addr, v), true});
            set_note("Code \"" + ascii(name) + "\" made, and on.");
        });
    }
}

}  // namespace

void open() {
    cheats::load();
    set_note("");
    page = CODES;
    item = 0;
    delete_armed = -1;
}

bool busy() { return running; }

std::string summary() {
    const size_t n = cheats::count();
    if (!n) return "none";
    size_t on = 0;
    for (size_t i = 0; i < n; i++) on += cheats::get(i).on;
    return std::to_string(on) + " of " + std::to_string(n) + " on";
}

bool input(uint64_t down) {
    if (running) return true;
    const int n = page_rows();
    if (down & HidNpadButton_Up) item = (item + n - 1) % n;
    if (down & HidNpadButton_Down) item = (item + 1) % n;
    const int dir = (down & HidNpadButton_Right) ? 1 : (down & HidNpadButton_Left) ? -1 : 0;
    const int sel = item;
    if (down & HidNpadButton_B) {
        set_note("");
        delete_armed = -1;
        if (page == SEARCH) {
            page = CODES;
            item = 0;
            return true;
        }
        return false;
    }
    if (page == CODES) {
        if (sel != delete_armed && delete_armed >= 0) {
            delete_armed = -1;
            set_note("");
        }
        if (sel == 0 && (down & HidNpadButton_A)) {
            set_note("");
            page = SEARCH;
            item = active() ? S_EQUAL : S_KNOWN;
        } else if (sel == 1 && (down & HidNpadButton_A)) {
            edit_code(-1);
        } else if (sel > 1) {
            const size_t i = (size_t)(sel - 2);
            if ((down & HidNpadButton_A) || dir) {
                cheats::set_on(i, !cheats::get(i).on);
            } else if (down & HidNpadButton_X) {
                edit_code((int)i);
            } else if (down & HidNpadButton_Y) {
                if (delete_armed == sel) {
                    const std::string name = cheats::get(i).name;
                    cheats::remove(i);
                    delete_armed = -1;
                    item = std::min(sel, page_rows() - 1);
                    set_note("Code \"" + ascii(name) + "\" removed.");
                } else {
                    delete_armed = sel;
                    set_note("Y once more to remove \"" + ascii(cheats::get(i).name) + "\".");
                }
            }
        }
        return true;
    }
    if (sel == S_TYPE && dir) {
        search_type = (search_type + dir + 4) % 4;
        reset();
        set_note("");
        return true;
    }
    if (down & HidNpadButton_A) search_step(sel);
    return true;
}

void content(std::vector<Row> &rows, std::string &title, std::string &help, int &sel) {
    rows.clear();
    const std::string said = get_note();
    if (page == CODES) {
        title = "Cheat codes";
        rows.push_back({"Search the memory for a value...", ""});
        rows.push_back({"Add a code...", ""});
        for (size_t i = 0, n = cheats::count(); i < n; i++) {
            const cheats::Cheat c = cheats::get(i);
            rows.push_back({ascii(c.name), c.on ? "On" : "Off"});
        }
        sel = std::min<int>(item, (int)rows.size() - 1);
        if (!said.empty()) help = said;
        else if (sel == 0)
            help = cheats::count() ? "Find where the game keeps a value (lives, rupees...) and make it a code."
                                   : "No code yet: add one, or put them (Citra's format) in " + ascii(cheats::file_path()) + ".";
        else if (sel == 1) help = "A name, then the Action Replay (Gateway) code: pairs XXXXXXXX YYYYYYYY.";
        else help = "A: on or off  X: change it  Y: remove it. The codes: " + ascii(cheats::file_path());
        if (running) help = "...";
        return;
    }
    const Type t = (Type)search_type.load();
    title = running ? "Search: wait..." : active() ? "Search: " + count_text(count()) : "Search";
    rows.push_back({"Kind of value", type_name(t)});
    rows.push_back({"New search: a value I know...", ""});
    rows.push_back({"New search: a value I don't know", ""});
    static const char *const k_help[] = {
        "8 bits for a small value (0 to 255), 32 bits most often. Changing it ends the search.",
        "Type the value you see in the game (rupees, arrows...).",
        "Copies the memory; play so the value changes, then come back.",
        "Keeps what is now the value you type.",
        "Keeps what changed since the step before.",
        "Keeps what didn't change since the step before.",
        "Keeps what went up since the step before.",
        "Keeps what went down since the step before.",
    };
    if (active()) {
        rows.push_back({"Keep: equal to...", ""});
        rows.push_back({"Keep: changed", ""});
        rows.push_back({"Keep: didn't change", ""});
        rows.push_back({"Keep: went up", ""});
        rows.push_back({"Keep: went down", ""});
        const Type at = type();
        char addr[16];
        for (const cheats::search::Result &r : results(kShownResults)) {
            snprintf(addr, sizeof addr, "%08X", r.addr);
            rows.push_back({addr, show_value(at, r.now)});
        }
    }
    sel = std::min<int>(item, (int)rows.size() - 1);
    help = !said.empty() ? said : sel < S_FIRST_RESULT ? k_help[std::min(sel, (int)S_DECREASED)] : "A: give it a value, and make it a code if you name it.";
    if (running) help = "...";
}

}  // namespace cheats_menu
