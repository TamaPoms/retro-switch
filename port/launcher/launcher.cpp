// Retro Switch (sdmc:/switch/retro-switch.nro): every game on the SD card, one console at a time. L and R (or a tap on its name) go from
// console to console; left and right choose a game; A starts it through the homebrew loader. Y turns between the covers in a cover flow,
// the chosen one facing and the others turned towards it, and the icons in a row (kept in sdmc:/retro-switch/launcher/view.txt).
//
// - Nintendo 3DS: the recompiled games, sdmc:/switch/retro-switch/<name>.nro with their files in sdmc:/retro-switch/games/<name>/
//   (tools/switch/build_switch.py --sd lays them out so). Their names and icons come from the game's own exefs/icon.bin, a cover from
//   cover.png (or cover.rgba, "CVR1") there. Started as they are: the game's own start screen has its options.
// - The older consoles: their ROMs in sdmc:/retro-switch/roms/<console>/ (gb, nes, snes, sms, gg, md), each started in an emulator
//   core, an .nro of its own that takes the ROM's path (RetroArch's for the Switch: sdmc:/retroarch/cores/<core>_libretro_libnx.nro). The
//   first core of the console's list that is on the card, or the one sdmc:/retro-switch/cores.txt names ("md = sdmc:/.../x.nro"). A
//   ROM's cover is covers/<the ROM's name>.png (or .jpg) beside it; the PC app puts them there.
//
// The last game played on each console comes first (sdmc:/retro-switch/launcher/last_<console>.txt), and the launcher opens on the console
// last used (console.txt).
//
// While it is on screen the card is reachable from a PC: by USB, as a phone's storage (mtp_server.cpp, MTP: no driver to install), and on
// the network by FTP (ftp_server.cpp, port 5000, its address at the bottom; X turns it off and on, kept in ftp.txt). The PC app sends
// games and ROMs, and brings logs back, either way. The lists are read again once files stop arriving.
//
// A game needs the console's whole memory: an application's, so the launcher is started from a game's icon with R held (title
// takeover), not from the album; it says so when it isn't.
#include <dirent.h>
#include <sys/stat.h>

#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <exception>
#include <string>
#include <utility>
#include <vector>

#define STB_IMAGE_IMPLEMENTATION
#define STBI_ONLY_PNG
#define STBI_ONLY_JPEG
#define STBI_NO_LINEAR
#define STBI_NO_HDR
#include "../../third_party/stb/stb_image.h"

#include "ftp_server.h"
#include "layout.h"
#include "mtp_server.h"
#include "nx_host.h"
#include "ra_settings.h"
#include "smdh.h"
#include "ui.h"

long switch_utc_offset();  // nx_host.cpp: seconds east of UTC, from the console's settings

namespace {

// ---------------------------------------------------------------- the consoles and their games
struct Item {
    std::string key;    // what last_<console>.txt keeps: the 3DS game's name, the ROM's file name
    std::string title, detail;
    std::string nro, rom;  // what starts it: the .nro, and for a ROM the ROM given to it
    std::vector<uint32_t> icon;  // 48x48 (3DS), or empty
    std::string art;             // a cover picture's path, loaded when first shown
    bool art_tried = false;
    std::vector<uint32_t> cover;  // cw x ch, or empty
    int cw = 0, ch = 0;
};

struct System {
    const char *id, *name, *tag;  // the folder under roms/, what the tabs show, what a box without a cover shows
    uint32_t accent;
    const char *exts;             // the ROMs' extensions, space-separated (none: the 3DS's own games)
    std::vector<const char *> cores;  // RetroArch's cores, in the order they're tried
    std::string core, core_note;  // the core found, or why there is none
    std::vector<Item> items;
};

std::vector<System> systems() {
    return {
        {"3ds", "Nintendo 3DS", "3DS", ui::rgb(206, 32, 41), nullptr, {}},
        {"gb", "Game Boy", "GB", ui::rgb(120, 160, 20), ".gb .sgb .zip", {"gambatte", "sameboy", "gearboy", "mgba"}},
        {"gbc", "Game Boy Color", "GBC", ui::rgb(200, 60, 140), ".gbc .zip", {"gambatte", "sameboy", "gearboy", "mgba"}},
        {"gba", "Game Boy Advance", "GBA", ui::rgb(90, 70, 170), ".gba .zip", {"mgba", "gpsp", "vba_next"}},
        {"nes", "NES", "NES", ui::rgb(230, 120, 30), ".nes .fds .unf .zip", {"mesen", "nestopia", "fceumm", "quicknes"}},
        {"snes", "Super Nintendo", "SNES", ui::rgb(124, 77, 255), ".sfc .smc .fig .swc .zip", {"snes9x", "snes9x2010", "bsnes"}},
        {"sms", "Master System", "SMS", ui::rgb(0, 137, 204), ".sms .zip", {"genesis_plus_gx", "picodrive", "gearsystem"}},
        {"gg", "Game Gear", "GG", ui::rgb(0, 160, 130), ".gg .zip", {"genesis_plus_gx", "picodrive", "gearsystem"}},
        {"md", "Mega Drive", "MD", ui::rgb(40, 90, 220), ".md .gen .smd .bin .zip", {"genesis_plus_gx", "picodrive"}},
        {"nds", "Nintendo DS", "DS", ui::rgb(150, 152, 165), ".nds .zip", {"melonds", "desmume"}},
        // (a game on several discs: the .m3u the PC app writes for them, its discs then not listed apart; a .cue's tracks aren't)
        {"psx", "PlayStation", "PS1", ui::rgb(70, 90, 160), ".m3u .cue .chd .pbp .iso", {"pcsx_rearmed"}},
        // (the consoles below are the heavier ones: at their best on a Switch 2, with RetroArch's port for it, retroarch-s2, whose
        // cores have the same names and place)
        {"n64", "Nintendo 64", "N64", ui::rgb(0, 150, 70), ".n64 .z64 .v64 .zip", {"mupen64plus_next", "parallel_n64"}},
        {"dc", "Dreamcast", "DC", ui::rgb(240, 120, 20), ".chd .cdi .gdi .m3u", {"flycast"}},
        {"32x", "Mega Drive 32X", "32X", ui::rgb(190, 40, 40), ".32x .zip", {"picodrive"}},
        {"pce", "PC Engine", "PCE", ui::rgb(220, 90, 40), ".pce .sgx .cue .chd .zip", {"mednafen_pce_fast", "mednafen_supergrafx"}},
        {"arcade", "Arcade", "ARC", ui::rgb(200, 170, 20), ".zip .7z", {"fbneo"}},
        {"a2600", "Atari 2600", "2600", ui::rgb(160, 90, 50), ".a26 .bin .zip", {"stella", "stella2014"}},
        {"a7800", "Atari 7800", "7800", ui::rgb(120, 70, 50), ".a78 .zip", {"prosystem"}},
        {"lynx", "Atari Lynx", "LYNX", ui::rgb(240, 150, 30), ".lnx .zip", {"handy"}},
        // the player's Switch and Switch 2 dumps, in NX2 BreRun's library folder (SD:/Games/): BreRun starts them, on a Switch 2 under
        // kaiHEN. Its only way to be told a game from outside is IZ2S's, so A opens BreRun and the game is chosen there. Two BreRuns:
        // SW1 (the release, with the Switch 1 part, in /switch/nx2-brerun-sw1/) for the Switch 1 dumps, SW2 (the lighter Switch 2
        // build, in /switch/nx2-brerun/, where its mods, settings and saves are) for the Switch 2 ones: a .nup, or a [04…] title id
        {"switch", "Switch", "NSW", ui::rgb(230, 0, 18), ".nsp .xci .nsz .xcz", {}},
        {"switch2", "Switch 2", "NS2", ui::rgb(0, 156, 222), ".nup .nsp .xci .nsz .xcz", {}},
        // GameCube and Wii: Dolphin, a program of its own (dolphin-nx2 on a Switch 2, dolphin-nx on a Switch), given the game as RetroArch's
        // cores are (a path after its own: it takes it as --game does)
        {"gc", "GameCube", "GC", ui::rgb(106, 90, 205), ".iso .gcm .rvz .gcz .ciso .tgc .nfs", {}},
        {"wii", "Wii", "WII", ui::rgb(63, 169, 224), ".wbfs .rvz .wia .iso .gcz .wad", {}},
        // PlayStation 2: SW2PS2, a program of its own, on a Switch 2 (its games in /roms/ps2, where it looks itself)
        {"ps2", "PlayStation 2", "PS2", ui::rgb(46, 58, 140), ".iso .chd .cso .zso .ciso .gz .cue", {}},
        // PSP: PPSSPP (NaGaa95's ppsspp-nx: PPSSPP-NX2.nro on a Switch 2, PPSSPP.nro on a Switch), given the game's path; its games in
        // its own library folder, /switch/ppsspp-nx/games
        {"psp", "PSP", "PSP", ui::rgb(30, 30, 36), ".iso .cso .chd .pbp .zso", {}},
        // PS Vita: Vita3K (NaGaa95's Vita3K-nx), its games as it installed them (ux0/app/<title id>/, their name and icon in sce_sys),
        // started with -g <title id>; the packages still to install (in its install/ folder) as one more entry that opens it
        {"vita", "PS Vita", "VITA", ui::rgb(0, 112, 204), ".vpk .pkg .zip .7z .vci", {}},
    };
}

// a console whose emulator is a program of its own: its name, where it is on the card (the PC app puts it there), how it's given the
// game: not at all (BreRun: the game chosen in it), after --game (Dolphin), or in its launch.json (SW2PS2: what it reads at its start
// to begin with a game, {"dir", "name"})
enum class Give { none, game_flag, launch_json, path, vita_id };
struct App {
    const char *name, *install;
    std::vector<const char *> paths;
    Give give;
};
const App *app_of(const char *id) {
    // (SW1: the release, put by the PC app in a folder of its own; on a card without it, a BreRun in its usual place)
    static const App brerun1{"NX2 BreRun SW1", "NX2 BreRun SW1", {"/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro", "/switch/nx2-brerun/nx2-brerun.nro"},
                             Give::none};
    static const App brerun2{"NX2 BreRun SW2", "NX2 BreRun", {"/switch/nx2-brerun/nx2-brerun.nro"}, Give::none};
    static const App dolphin{"Dolphin", "Dolphin", {"/switch/dolphin/dolphin.nro", "/switch/dolphin.nro"}, Give::game_flag};
    static const App sw2ps2{"SW2PS2", "SW2PS2", {"/switch/sw2ps2/sw2ps2.nro"}, Give::launch_json};
#ifdef __SWITCH2__
    static const App ppsspp{"PPSSPP", "PPSSPP", {"/switch/ppsspp-nx/PPSSPP-NX2.nro"}, Give::path};
    static const App vita3k{"Vita3K", "Vita3K", {"/switch/vita3k/Vita3K-NX2.nro"}, Give::vita_id};
#else
    static const App ppsspp{"PPSSPP", "PPSSPP", {"/switch/ppsspp-nx/PPSSPP.nro"}, Give::path};
    static const App vita3k{"Vita3K", "Vita3K", {"/switch/vita3k/Vita3K.nro"}, Give::vita_id};
#endif
    if (!strcmp(id, "psp")) return &ppsspp;
    if (!strcmp(id, "vita")) return &vita3k;
    if (!strcmp(id, "switch")) return &brerun1;
    if (!strcmp(id, "switch2")) return &brerun2;
    if (!strcmp(id, "gc") || !strcmp(id, "wii")) return &dolphin;
    if (!strcmp(id, "ps2")) return &sw2ps2;
    return nullptr;
}

std::string json_text(const std::string &s) {
    std::string o = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') o += '\\';
        if ((unsigned char)c >= 0x20) o += c;
    }
    return o + "\"";
}

bool is_switch_dumps(const System &s) { return !strcmp(s.id, "switch") || !strcmp(s.id, "switch2"); }


// where a console's ROMs are on the card
std::string rom_dir(const std::string &root, const System &s) {
    return is_switch_dumps(s) ? root + "/Games" : !strcmp(s.id, "ps2") ? root + "/roms/ps2" : !strcmp(s.id, "psp") ? root + "/switch/ppsspp-nx/games"
           : !strcmp(s.id, "vita") ? root + "/switch/vita3k/install" : root + "/retro-switch/roms/" + s.id;
}

bool is_file(const std::string &p) {
    struct stat st;
    return stat(p.c_str(), &st) == 0 && S_ISREG(st.st_mode);
}

std::string read_line(const std::string &path) {
    std::string s;
    if (FILE *f = fopen(path.c_str(), "rb")) {
        char buf[512];
        if (fgets(buf, sizeof buf, f)) s = buf;
        fclose(f);
    }
    while (!s.empty() && (s.back() == '\n' || s.back() == '\r' || s.back() == ' ')) s.pop_back();
    return s;
}

void write_line(const std::string &path, const std::string &s) {
    if (FILE *f = fopen(path.c_str(), "wb")) {
        fprintf(f, "%s\n", s.c_str());
        fclose(f);
    }
}

std::string lower(std::string s) {
    for (char &c : s) c = (char)std::tolower((unsigned char)c);
    return s;
}

// a dump of a Switch 2 game: a NUP (a Switch 2 game's own form), or a name with a Switch 2 title id ([04…]); the rest are Switch 1's
bool switch2_dump(const std::string &file, const std::string &name) {
    std::string n = lower(name), f = lower(file);
    if (n.size() > 4 && n.compare(n.size() - 4, 4, ".nup") == 0) return true;
    for (size_t o = f.find('['); o != std::string::npos; o = f.find('[', o + 1))
        if (f.size() > o + 17 && f[o + 17] == ']' && f.compare(o + 1, 2, "04") == 0 &&
            f.find_first_not_of("0123456789abcdef", o + 1) >= o + 17)
            return true;
    return false;
}

// cores.txt: "<console> = <path to an .nro>" lines, # comments
std::string core_override(const std::string &root, const char *id) {
    std::string found;
    if (FILE *f = fopen((root + "/retro-switch/cores.txt").c_str(), "rb")) {
        char line[512];
        while (fgets(line, sizeof line, f)) {
            std::string l = line;
            if (const size_t h = l.find('#'); h != std::string::npos) l.resize(h);
            const size_t eq = l.find('=');
            if (eq == std::string::npos) continue;
            auto trim = [](std::string s) {
                while (!s.empty() && std::isspace((unsigned char)s.back())) s.pop_back();
                size_t i = 0;
                while (i < s.size() && std::isspace((unsigned char)s[i])) i++;
                return s.substr(i);
            };
            if (lower(trim(l.substr(0, eq))) == id) found = trim(l.substr(eq + 1));
        }
        fclose(f);
    }
    return found;
}

// a ROM's name as people read it: the file's name without its extension, "_" as spaces
std::string rom_title(const std::string &file) {
    std::string t = file.substr(0, file.rfind('.'));
    for (char &c : t)
        if (c == '_') c = ' ';
    return t;
}

bool ends_with(const std::string &s, const char *end) {
    const size_t n = strlen(end);
    return s.size() >= n && !s.compare(s.size() - n, n, end);
}

// The 3DS games: their .nro in switch/retro-switch/. A game built for both consoles has two: <name>.nro (the Switch's; <name>-dk.nro
// for its deko3d build) and <name>-switch2.nro, its files the same (retro-switch/games/<name>/). This menu lists the ones for the
// console it was built for: on a Switch 2 the -switch2 ones, on a Switch the others.
void find_3ds(const std::string &root, System &s) {
    const std::string dir = root + "/switch/retro-switch";
    DIR *d = opendir(dir.c_str());
    if (!d) return;
    while (dirent *e = readdir(d)) {
        const std::string file = e->d_name;
        if (file.size() < 5 || file.compare(file.size() - 4, 4, ".nro")) continue;
#ifdef __SWITCH2__
        if (!ends_with(file, "-switch2.nro")) continue;
        const std::string key = file.substr(0, file.size() - 12);
#else
        if (ends_with(file, "-switch2.nro")) continue;
        const std::string key = file.substr(0, file.size() - 4);
#endif
        Item g;
        g.key = ends_with(key, "-dk") ? key.substr(0, key.size() - 3) : key;  // (its files: retro-switch/games/<name>/)
        if (g.key != key && std::any_of(s.items.begin(), s.items.end(), [&](const Item &o) { return o.key == g.key; })) continue;
        s.items.erase(std::remove_if(s.items.begin(), s.items.end(), [&](const Item &o) { return o.key == g.key; }), s.items.end());
        g.nro = dir + "/" + file;
        g.title = g.key;
        const std::string data = root + "/retro-switch/games/" + g.key;
        smdh::Info info;
        if (smdh::load(data + "/exefs/icon.bin", info) || smdh::load(data + "/icon.bin", info)) {
            g.title = info.title;
            g.detail = info.publisher;
            g.icon = info.icon;
        }
        for (const char *c : {"/cover.png", "/cover.jpg", "/cover.rgba"})
            if (is_file(data + c)) {
                g.art = data + c;
                break;
            }
        s.items.push_back(std::move(g));
    }
    closedir(d);
}

// the files a folder's .m3u lists (a game's discs: the game is its .m3u, not each disc)
std::vector<std::string> in_playlists(const std::string &dir) {
    std::vector<std::string> out;
    if (DIR *d = opendir(dir.c_str())) {
        while (dirent *e = readdir(d)) {
            const std::string file = e->d_name;
            if (file.size() < 5 || lower(file.substr(file.size() - 4)) != ".m3u") continue;
            if (FILE *f = fopen((dir + "/" + file).c_str(), "rb")) {
                char buf[512];
                while (fgets(buf, sizeof buf, f)) {
                    std::string l = buf;
                    while (!l.empty() && (l.back() == '\n' || l.back() == '\r' || l.back() == ' ')) l.pop_back();
                    if (!l.empty() && l[0] != '#') out.push_back(lower(l));
                }
                fclose(f);
            }
        }
        closedir(d);
    }
    return out;
}

void find_roms(const std::string &root, System &s) {
    const std::string dir = rom_dir(root, s);
    const std::string exts = std::string(" ") + s.exts + " ";
    const std::vector<std::string> discs = in_playlists(dir);
    const bool dumps = is_switch_dumps(s);
    if (DIR *d = opendir(dir.c_str())) {
        while (dirent *e = readdir(d)) {
            const std::string file = e->d_name;
            size_t dot = file.rfind('.');
            if (file.empty() || file[0] == '.' || dot == std::string::npos) continue;
            std::string name = file;  // (a dump in 7-Zip's parts, game.nup.001, .002...: its first part stands for it)
            if ((dumps || !strcmp(s.id, "ps2")) && lower(file.substr(dot)) == ".001") name = file.substr(0, dot), dot = name.rfind('.');
            if (dot == std::string::npos || exts.find(" " + lower(name.substr(dot)) + " ") == std::string::npos) continue;
            if (std::find(discs.begin(), discs.end(), lower(file)) != discs.end()) continue;  // (one disc of a game listed by its .m3u)
            if (dumps && switch2_dump(file, name) != !strcmp(s.id, "switch2")) continue;  // (each to its tab, and its BreRun)
            Item g;
            g.key = file;
            g.rom = dumps ? "" : dir + "/" + file;  // (BreRun is opened alone)
            g.title = rom_title(name);
            if (dumps)  // (a dump's [title id][v0] tags: not in its name as shown)
                for (size_t o; (o = g.title.find('[')) != std::string::npos;) {
                    const size_t c = g.title.find(']', o);
                    if (c == std::string::npos) break;
                    g.title.erase(o > 0 && g.title[o - 1] == ' ' ? o - 1 : o, c + 1 - (o > 0 && g.title[o - 1] == ' ' ? o - 1 : o));
                }
            const std::string base = file.substr(0, file.rfind('.'));
            for (const std::string &c : {dir + "/covers/" + base + ".png", dir + "/covers/" + base + ".jpg", dir + "/" + file + ".png",
                                         dir + "/" + file + ".jpg"})  // (the app's covers, or BreRun's own beside the dump: game.nsp.jpg)
                if (is_file(c)) {
                    g.art = c;
                    break;
                }
            s.items.push_back(std::move(g));
        }
        closedir(d);
    }
    if (const App *app = app_of(s.id)) {
        s.core.clear();
        for (const char *p : app->paths)
            if (s.core.empty() && is_file(root + p)) s.core = root + p;
        if (s.core.empty())
            s.core_note = std::string(app->name) + " n'est pas sur la carte : l'app PC l'installe (Consoles rétro → " + s.name + " → Installer " +
                          app->install + ").";
        for (Item &g : s.items) {
            g.nro = s.core;
            if (dumps && !s.core.empty())
                g.detail = std::string("s'ouvre dans ") +
                           (s.core.find("nx2-brerun-sw1") != std::string::npos ? "NX2 BreRun SW1" : !strcmp(s.id, "switch2") ? "NX2 BreRun SW2" : "NX2 BreRun") +
                           ", où tu choisis le jeu";
        }
        return;
    }
    // the emulator: cores.txt's, else the first of the list that is on the card
    s.core.clear();
    const std::string chosen = core_override(root, s.id);
    if (!chosen.empty()) {
        if (is_file(chosen)) s.core = chosen;
        else s.core_note = "cores.txt nomme " + chosen + ", absent de la carte.";
    }
    for (const char *c : s.cores) {
        if (!s.core.empty()) break;
        const std::string p = root + "/retroarch/cores/" + c + "_libretro_libnx.nro";
        if (is_file(p)) s.core = p;
    }
    if (s.core.empty() && s.core_note.empty())
        s.core_note = std::string("Émulateur absent (") + s.cores[0] + ") : dans l'app PC, « Vérifier les émulateurs » le met sur la carte, sans Internet ici.";
    for (Item &g : s.items) g.nro = s.core;
}

// A PS Vita game's name, from its param.sfo (a PSF: keys and values; TITLE)
std::string sfo_title(const std::string &path) {
    std::vector<uint8_t> b;
    if (FILE *f = fopen(path.c_str(), "rb")) {
        uint8_t buf[4096];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0 && b.size() < (1u << 20)) b.insert(b.end(), buf, buf + n);
        fclose(f);
    }
    auto u32 = [&](size_t o) { return o + 4 <= b.size() ? (uint32_t)b[o] | b[o + 1] << 8 | b[o + 2] << 16 | (uint32_t)b[o + 3] << 24 : 0u; };
    auto u16 = [&](size_t o) { return o + 2 <= b.size() ? (uint32_t)(b[o] | b[o + 1] << 8) : 0u; };
    if (b.size() < 20 || memcmp(b.data(), "\0PSF", 4)) return "";
    const uint32_t keys = u32(8), data = u32(12), count = u32(16);
    std::string title, stitle;
    for (uint32_t i = 0; i < count && 20 + i * 16 + 16 <= b.size(); i++) {
        const size_t e = 20 + i * 16, k = keys + u16(e), v = data + u32(e + 12), len = u32(e + 4);
        if (k >= b.size() || v + len > b.size()) continue;
        const std::string key((const char *)&b[k], strnlen((const char *)&b[k], b.size() - k));
        std::string val((const char *)&b[v], len);
        val.resize(strnlen(val.c_str(), val.size()));
        for (char &c : val)
            if (c == '\n' || c == '\r') c = ' ';
        if (key == "TITLE") title = val;
        if (key == "STITLE") stitle = val;
    }
    return !title.empty() ? title : stitle;
}

// The PS Vita games Vita3K installed (sdmc:/switch/vita3k/vita/ux0/app/<title id>/), and the packages waiting in its install/ folder
void find_vita(const std::string &root, System &s) {
    const std::string apps = root + "/switch/vita3k/vita/ux0/app";
    if (DIR *d = opendir(apps.c_str())) {
        while (dirent *e = readdir(d)) {
            const std::string id = e->d_name;
            if (id.size() != 9 || id[0] == '.') continue;  // (PCSB00245: four letters, five digits)
            const std::string sys = apps + "/" + id + "/sce_sys";
            if (!is_file(sys + "/param.sfo")) continue;
            Item g;
            g.key = id;
            g.title = sfo_title(sys + "/param.sfo");
            if (g.title.empty()) g.title = id;
            g.detail = id;
            g.rom = id;  // (Vita3K is given its title id)
            for (const std::string &c : {root + "/switch/vita3k/covers/" + id + ".png", root + "/switch/vita3k/covers/" + id + ".jpg",
                                         sys + "/icon0.png"})
                if (is_file(c)) {
                    g.art = c;
                    break;
                }
            s.items.push_back(std::move(g));
        }
        closedir(d);
    }
    // the packages sent and not installed yet: one entry, which opens Vita3K (its file manager installs them, offline)
    int waiting = 0;
    const std::string exts = std::string(" ") + s.exts + " ";
    if (DIR *d = opendir(rom_dir(root, s).c_str())) {
        while (dirent *e = readdir(d)) {
            const std::string file = e->d_name;
            const size_t dot = file.rfind('.');
            if (dot != std::string::npos && file[0] != '.' && exts.find(" " + lower(file.substr(dot)) + " ") != std::string::npos) waiting++;
        }
        closedir(d);
    }
    if (waiting) {
        Item g;
        g.key = "~install";
        g.title = "Installer " + std::to_string(waiting) + (waiting > 1 ? " jeux" : " jeu");
        g.detail = "Vita3K s'ouvre : Fichiers → switch/vita3k/install → le jeu → Installer";
        s.items.push_back(std::move(g));
    }
    const App *app = app_of(s.id);
    s.core.clear();
    for (const char *p : app->paths)
        if (s.core.empty() && is_file(root + p)) s.core = root + p;
    if (s.core.empty())
        s.core_note = std::string(app->name) + " n'est pas sur la carte : l'app PC l'installe (Consoles rétro → " + s.name + " → Installer " +
                      app->install + ").";
    for (Item &g : s.items) g.nro = s.core;
}

// the plain boxes made so far, by their game's address (find_all drops them: a new list may put another game there)
std::vector<std::pair<const Item *, std::vector<uint32_t>>> boxes;

// The consoles with games on the card (the 3DS always), their games found
void find_all(const std::string &root, std::vector<System> &all, const std::string &state) {
    boxes.clear();
    all = systems();
    for (System &s : all) {
        s.items.clear();
        s.core_note.clear();
        if (!s.exts) find_3ds(root, s);
        else if (!strcmp(s.id, "vita")) find_vita(root, s);
        else find_roms(root, s);
        const std::string last = read_line(state + "/last_" + s.id + ".txt");
        std::sort(s.items.begin(), s.items.end(), [&](const Item &a, const Item &b) {
            if ((a.key == "~install") != (b.key == "~install")) return b.key == "~install";  // (the Vita's packages to install: last)
            if ((a.key == last) != (b.key == last)) return a.key == last;
            return lower(a.title) < lower(b.title);
        });
    }
    all.erase(std::remove_if(all.begin() + 1, all.end(), [](const System &s) { return s.items.empty(); }), all.end());
}

// ---------------------------------------------------------------- covers
constexpr int kFlowY = 340, kFlowH = 300, kFlowStep = 120, kFlowSide = 260;

// A cover picture into g.cover, at most kFlowH tall (cover.rgba: "CVR1", width and height, R G B A; else a PNG or JPEG)
void load_art(Item &g) {
    if (g.art_tried) return;
    g.art_tried = true;
    if (g.art.empty()) return;
    int w = 0, h = 0;
    std::vector<uint32_t> px;
    if (g.art.size() > 5 && !g.art.compare(g.art.size() - 5, 5, ".rgba")) {
        if (FILE *f = fopen(g.art.c_str(), "rb")) {
            char magic[4];
            uint32_t wh[2];
            if (fread(magic, 1, 4, f) == 4 && !memcmp(magic, "CVR1", 4) && fread(wh, 4, 2, f) == 2 && wh[0] >= 8 && wh[1] >= 8 && wh[0] <= 1024 &&
                wh[1] <= 1024) {
                px.resize((size_t)wh[0] * wh[1]);
                if (fread(px.data(), 4, px.size(), f) == px.size()) w = (int)wh[0], h = (int)wh[1];
            }
            fclose(f);
        }
    } else {
        int n = 0;
        if (unsigned char *d = stbi_load(g.art.c_str(), &w, &h, &n, 4)) {
            px.assign((const uint32_t *)d, (const uint32_t *)d + (size_t)w * h);
            stbi_image_free(d);
        }
    }
    if (w < 8 || h < 8 || px.size() != (size_t)w * h) return;
    // at most the flow's height: averaged down, so a big scan stays sharp and costs little to draw
    const int th = std::min(h, kFlowH), tw = std::max(1, (int)std::lround((double)w * th / h));
    g.cover.assign((size_t)tw * th, 0);
    for (int y = 0; y < th; y++)
        for (int x = 0; x < tw; x++) {
            const int x0 = x * w / tw, x1 = std::max(x0 + 1, (x + 1) * w / tw), y0 = y * h / th, y1 = std::max(y0 + 1, (y + 1) * h / th);
            uint32_t s[4] = {};
            for (int yy = y0; yy < y1; yy++)
                for (int xx = x0; xx < x1; xx++) {
                    const uint32_t c = px[(size_t)yy * w + xx];
                    for (int k = 0; k < 4; k++) s[k] += c >> (8 * k) & 255;
                }
            const uint32_t n = (uint32_t)((x1 - x0) * (y1 - y0));
            g.cover[(size_t)y * tw + x] = s[0] / n | (s[1] / n) << 8 | (s[2] / n) << 16 | 0xFF000000u;
        }
    g.cw = tw, g.ch = th;
}

// ---------------------------------------------------------------- drawing
constexpr uint32_t kGround = ui::rgb(40, 42, 48), kGroundLow = ui::rgb(24, 25, 29), kAccent = ui::rgb(0, 195, 227), kText = ui::rgb(255, 255, 255),
                   kDim = ui::rgb(170, 170, 180), kTile = ui::rgb(66, 68, 76), kBar = ui::rgb(32, 33, 38), kBadge = ui::rgb(235, 235, 240),
                   kWarn = ui::rgb(255, 196, 0);
constexpr int kTileSize = 240, kGap = 28, kRowY = 210, kTabsY = 100, kTabH = 44;

int hint(const ui::Canvas &cv, ui::Font &f, int x, int y, const char *button, const char *what) {
    const int d = 32;
    ui::round_rect(cv, x, y, d, d, d / 2, kBadge);
    f.draw_centred(cv, button, x + d / 2, y + 4, 21, kGround);
    return f.draw(cv, what, x + d + 10, y + 4, 22, kText) + 36;
}

// the consoles' tabs: where each is, for taps
struct TabPlace {
    int x, w;
};
// a tab's text: the console's name, or its short tag (all but the chosen one) when the names don't fit between L and R
const char *tab_text(ui::Font &f, const std::vector<System> &all, size_t i, int chosen) {
    int total = 0;
    for (const System &s : all) total += f.width(s.name, 22) + 40 + 12;
    return total <= layout::OUT_W - 160 || (int)i == chosen ? all[i].name : all[i].tag;
}
std::vector<TabPlace> tab_places(ui::Font &f, const std::vector<System> &all, int chosen) {
    std::vector<TabPlace> out;
    int total = 0;
    for (size_t i = 0; i < all.size(); i++) total += f.width(tab_text(f, all, i, chosen), 22) + 40 + 12;
    int x = std::max(64, (layout::OUT_W - total) / 2);
    for (size_t i = 0; i < all.size(); i++) {
        const int w = f.width(tab_text(f, all, i, chosen), 22) + 40;
        out.push_back({x, w});
        x += w + 12;
    }
    return out;
}

// a box for a game without a cover: its icon (3DS) or the console's tag on a card of the console's colour, its name below
std::vector<uint32_t> plain_box(const Item &g, const System &s, ui::Font &f, int &w, int &h) {
    w = 300, h = 330;
    std::vector<uint32_t> px((size_t)w * h, kTile | 0xFF000000u);
    const ui::Canvas c{px.data(), w, h, w};
    ui::fill(c, 0, 0, w, 10, s.accent);
    if (!g.icon.empty()) ui::image(c, g.icon.data(), 48, 48, {54, 46, 192, 192}, false);
    else f.draw_centred(c, s.tag, w / 2, 96, 64, kDim);
    if (g.icon.empty()) f.draw_centred(c, g.title, w / 2, 250, 22, kText, w - 30);
    return px;
}

// A cover turned about its upright axis: column x of [x0, x1) shows the picture's column t of the way across, between heights h0 at x0 and
// h1 at x1, centred on kFlowY; below it the same upside down, fading out. shade: 256 as it is, less darker.
void draw_turned(const ui::Canvas &cv, const uint32_t *src, int sw, int sh, float x0, float x1, float h0, float h1, int shade) {
    const int a = std::max(0, (int)std::floor(std::min(x0, x1))), b = std::min(cv.w, (int)std::ceil(std::max(x0, x1)));
    for (int x = a; x < b; x++) {
        const float t = (x + 0.5f - x0) / (x1 - x0);
        if (t < 0 || t >= 1) continue;
        const float u = t * h1 / (h0 + (h1 - h0) * t);  // (the far edge's columns closer together, as a turned box shows them)
        const int sx = std::min(sw - 1, (int)(u * sw));
        const float h = h0 + (h1 - h0) * t;
        const int top = (int)std::lround(kFlowY - h / 2), bottom = (int)std::lround(kFlowY + h / 2), ih = std::max(1, bottom - top);
        for (int y = std::max(0, top); y < std::min(cv.h, bottom); y++) {
            uint32_t c = src[(size_t)((y - top) * sh / ih) * sw + sx];
            if (shade < 256) {
                const uint32_t rb = ((c & 0x00FF00FFu) * shade >> 8) & 0x00FF00FFu, g = ((c & 0x0000FF00u) * shade >> 8) & 0x0000FF00u;
                c = rb | g;
            }
            cv.row(y)[x] = c | 0xFF000000u;
        }
        const int rh = ih / 4;  // the reflection: a quarter of the height, from a third of the brightness to nothing
        for (int k = 0; k < rh; k++) {
            const int y = bottom + k;
            if (y < 0 || y >= cv.h) continue;
            const uint32_t c = src[(size_t)((ih - 1 - k) * sh / ih) * sw + sx];
            ui::blend(cv.row(y)[x], c | 0xFF000000u, 80 * (rh - k) / rh * shade / 256);
        }
    }
}

struct Placed {
    float x0, x1, h0, h1;
    int shade;
};
// where game i sits for the flow at pos (fractional while it slides): its edges and their heights, and how dark
Placed place(float d, float aspect) {
    const float ad = std::fabs(d), near = std::min(ad, 1.0f), s = d < 0 ? -1.0f : 1.0f;
    const float w = kFlowH * aspect;
    const float cx = layout::OUT_W / 2.0f + s * (near * kFlowSide + std::max(0.0f, ad - 1) * kFlowStep);
    const float half = w / 2 * (1 - 0.55f * near);
    const float inner = kFlowH * (1 - 0.18f * near), outer = kFlowH * (1 - 0.02f * near);
    Placed p = d < 0 ? Placed{cx - half, cx + half, outer, inner, 0} : Placed{cx - half, cx + half, inner, outer, 0};
    if (ad < 0.001f) p.h0 = p.h1 = kFlowH;
    p.shade = (int)(256 * (1 - 0.45f * std::min(ad, 1.5f) / 1.5f));
    return p;
}

// the picture a game shows: its cover, or a plain box (made once)
const uint32_t *picture(Item &g, const System &s, ui::Font &f, int &w, int &h) {
    load_art(g);
    if (!g.cover.empty()) {
        w = g.cw, h = g.ch;
        return g.cover.data();
    }
    for (auto &[k, v] : boxes)
        if (k == &g) {
            w = 300, h = 330;
            return v.data();
        }
    if (boxes.size() > 64) boxes.clear();
    boxes.emplace_back(&g, plain_box(g, s, f, w, h));
    return boxes.back().second.data();
}

int tile_x(int i, float scroll) { return (int)std::lround(64 + i * (kTileSize + kGap) - scroll); }

void draw_flow(const ui::Canvas &cv, ui::Font &f, System &s, float pos, int sel) {
    std::vector<int> order(s.items.size());
    for (size_t i = 0; i < order.size(); i++) order[i] = (int)i;
    std::sort(order.begin(), order.end(), [&](int a, int b) { return std::fabs(a - pos) > std::fabs(b - pos); });
    for (int i : order) {
        const float d = i - pos;
        if (std::fabs(d) > 6) continue;
        int sw, sh;
        const uint32_t *src = picture(s.items[i], s, f, sw, sh);
        const Placed p = place(d, (float)sw / sh);
        draw_turned(cv, src, sw, sh, p.x0, p.x1, p.h0, p.h1, p.shade);
    }
    const Item &g = s.items[sel];
    f.draw_centred(cv, g.title, cv.w / 2, kFlowY + kFlowH / 2 + 50, 30, kText, cv.w - 160);
    if (!g.detail.empty()) f.draw_centred(cv, g.detail, cv.w / 2, kFlowY + kFlowH / 2 + 90, 22, kDim, cv.w - 160);
}

int flow_hit(System &s, float pos, int x, int y) {
    if (y < kFlowY - kFlowH / 2 || y > kFlowY + kFlowH / 2) return -1;
    int best = -1;
    float best_d = 1e9f;
    for (int i = 0; i < (int)s.items.size(); i++) {
        const float d = i - pos;
        if (std::fabs(d) > 6) continue;
        const Item &g = s.items[i];
        const Placed p = place(d, g.cover.empty() ? 300.0f / 330 : (float)g.cw / g.ch);
        if (x >= std::min(p.x0, p.x1) && x < std::max(p.x0, p.x1) && std::fabs(d) < best_d) best = i, best_d = std::fabs(d);
    }
    return best;
}

// ---------------------------------------------------------------- « Réglages » (−): RetroArch's settings, in French (ra_settings.h)
// Two pages: those for every console (retroarch.cfg), and those of the console shown: its emulator (cores.txt) and its core's options.
// A change is written at once; RetroArch reads it at the next game.
struct Row {
    std::string label, help, file, key, def, value;
    std::vector<std::pair<std::string, std::string>> choices;  // (value, what it reads as)
    bool emulator = false;                                       // the console's core: cores.txt
};

struct SettingsView {
    bool open = false;
    int page = 0;  // 0: every console, 1: the console shown
    int row = 0;
    float scroll = 0;
    std::vector<Row> rows;
    std::string intro;  // under the title: what the page changes, or why it has nothing
    bool cores_changed = false;
};

std::string core_name(const std::string &core) {
    const ra::CoreSpec *c = ra::core_spec(core);
    return c ? c->name : core;
}

// cores.txt with the console's line set to the core's .nro ("": its line out, the first core on the card again)
void set_core_override(const std::string &root, const char *id, const std::string &nro) {
    const std::string file = root + "/retro-switch/cores.txt";
    std::vector<std::string> keep;
    if (FILE *f = fopen(file.c_str(), "rb")) {
        char line[512];
        while (fgets(line, sizeof line, f)) {
            std::string l = line;
            while (!l.empty() && (l.back() == '\n' || l.back() == '\r')) l.pop_back();
            std::string k = l.substr(0, l.find('='));
            while (!k.empty() && std::isspace((unsigned char)k.back())) k.pop_back();
            size_t i = 0;
            while (i < k.size() && std::isspace((unsigned char)k[i])) i++;
            if (l.find('=') != std::string::npos && l[i] != '#' && lower(k.substr(i)) == id) continue;
            keep.push_back(l);
        }
        fclose(f);
    }
    if (!nro.empty()) keep.push_back(std::string(id) + " = " + nro);
    if (FILE *f = fopen(file.c_str(), "wb")) {
        for (const std::string &l : keep) fprintf(f, "%s\n", l.c_str());
        fclose(f);
    }
}

std::vector<Row> settings_rows(const std::string &root, const System &s, int page, std::string &intro) {
    std::vector<Row> rows;
    auto add = [&](const ra::Setting &st, const std::string &file) {
        Row r{st.label, st.help, file, st.key, st.def, ra::cfg_get(file, st.key), {}};
        for (const ra::Choice &c : st.choices) r.choices.emplace_back(c.value, c.label);
        rows.push_back(std::move(r));
    };
    if (page == 0) {
        intro = "Pour toutes les consoles de RetroArch. Compte au prochain lancement d'un jeu.";
        for (const ra::Setting &st : ra::global()) add(st, root + "/retroarch/retroarch.cfg");
        return rows;
    }
    if (!s.exts) {
        intro = "Les jeux 3DS ont leurs réglages dans leur propre menu, en jeu.";
        return rows;
    }
    if (const App *app = app_of(s.id)) {
        intro = std::string(app->name) + " n'est pas RetroArch : ses réglages sont dans son propre menu.";
        return rows;
    }
    // the emulator: automatic (the first of the list on the card), or one of those on the card
    Row emu{"Émulateur", "Le core de RetroArch qui lance les jeux " + std::string(s.name) + ". Automatique : le premier présent sur la carte.",
            root + "/retro-switch/cores.txt", s.id, "", ra::core_of(core_override(root, s.id)), {}};
    emu.emulator = true;
    std::string first;
    for (const char *c : s.cores)
        if (is_file(root + "/retroarch/cores/" + c + "_libretro_libnx.nro")) {
            if (first.empty()) first = c;
            emu.choices.emplace_back(c, core_name(c));
        }
    emu.choices.insert(emu.choices.begin(), {"", first.empty() ? "Automatique" : "Automatique (" + core_name(first) + ")"});
    if (!emu.value.empty() && std::none_of(emu.choices.begin(), emu.choices.end(), [&](auto &c) { return c.first == emu.value; }))
        emu.choices.emplace_back(emu.value, core_name(emu.value) + " (absent)");
    rows.push_back(std::move(emu));
    const std::string core = ra::core_of(s.core);
    const ra::CoreSpec *spec = ra::core_spec(core);
    if (core.empty()) {
        intro = "Aucun émulateur de cette console sur la carte : l'app PC l'installe (« Vérifier les émulateurs »).";
    } else if (!spec) {
        intro = core_name(core) + " : pas de réglages préparés ici, ils sont dans le menu RetroArch en jeu.";
    } else {
        intro = std::string(spec->name) + ". Compte au prochain lancement d'un jeu.";
        const std::string file = root + "/retroarch/config/" + spec->library + "/" + spec->library + ".opt";
        for (const ra::Setting &st : spec->settings) add(st, file);
    }
    return rows;
}

// what a row shows: its value's words, and whether it's the default
std::string row_text(const Row &r, bool &is_default) {
    const std::string v = r.value.empty() ? r.def : r.value;
    is_default = r.value.empty() || r.value == r.def;
    for (const auto &c : r.choices)
        if (c.first == v) return c.second;
    return v.empty() ? "Automatique" : v;
}

// a row's value moved by step (+1, -1), written at once
void row_step(const std::string &root, const System &s, Row &r, int step) {
    if (r.choices.empty()) return;
    const std::string v = r.value.empty() ? r.def : r.value;
    int i = 0;
    for (size_t k = 0; k < r.choices.size(); k++)
        if (r.choices[k].first == v) i = (int)k;
    i = ((i + step) % (int)r.choices.size() + (int)r.choices.size()) % (int)r.choices.size();
    r.value = r.choices[i].first;
    if (r.emulator)
        set_core_override(root, s.id, r.value.empty() ? "" : root + "/retroarch/cores/" + r.value + "_libretro_libnx.nro");
    else
        ra::cfg_set(r.file, r.key, r.value);
}

// text cut into lines that fit max_w
std::vector<std::string> wrap(ui::Font &f, const std::string &text, int px, int max_w) {
    std::vector<std::string> out;
    std::string line, word;
    auto flush_word = [&] {
        if (word.empty()) return;
        const std::string tried = line.empty() ? word : line + " " + word;
        if (!line.empty() && f.width(tried, px) > max_w) out.push_back(line), line = word;
        else line = tried;
        word.clear();
    };
    for (char ch : text) {
        if (ch == ' ') flush_word();
        else word += ch;
    }
    flush_word();
    if (!line.empty()) out.push_back(line);
    return out;
}

constexpr int kSetTop = 200, kSetRowH = 62;

int settings_bottom(const ui::Canvas &cv) { return cv.h - 72 - 130; }

void draw_settings(const ui::Canvas &cv, ui::Font &f, const System &s, SettingsView &sv) {
    ui::gradient(cv, 0, 0, cv.w, cv.h, kGround, kGroundLow);
    f.draw(cv, "Réglages", 64, 34, 34, kText);
    // the two pages
    const std::string names[2] = {"Toutes les consoles", s.name};
    int x = 64;
    for (int p = 0; p < 2; p++) {
        const int w = f.width(names[p], 22) + 48;
        const bool on = p == sv.page;
        ui::round_rect(cv, x, kTabsY, w, kTabH, kTabH / 2, on ? (p ? s.accent : kAccent) : ui::rgb(56, 58, 66));
        if (on) ui::round_frame(cv, x, kTabsY, w, kTabH, kTabH / 2, 2, kText);
        f.draw_centred(cv, names[p], x + w / 2, kTabsY + 10, 22, on ? kText : kDim);
        x += w + 16;
    }
    f.draw(cv, "L / R : changer de page", x + 12, kTabsY + 12, 19, kDim);
    f.draw(cv, sv.intro, 64, kTabsY + kTabH + 16, 20, kDim, cv.w - 128);
    // the rows
    const int top = kSetTop, bottom = settings_bottom(cv);
    for (int i = 0; i < (int)sv.rows.size(); i++) {
        const int y = top + i * kSetRowH - (int)sv.scroll;
        if (y < top - 4 || y + kSetRowH - 8 > bottom + 4) continue;  // (whole rows only: none over the title or the help)
        const Row &r = sv.rows[i];
        const bool sel = i == sv.row;
        if (sel) {
            ui::round_rect(cv, 48, y, cv.w - 96, kSetRowH - 8, 14, ui::rgb(58, 61, 70));
            ui::round_frame(cv, 48, y, cv.w - 96, kSetRowH - 8, 14, 2, sv.page ? s.accent : kAccent);
        }
        f.draw(cv, r.label, 76, y + 14, 24, kText, cv.w / 2 - 90);
        bool def;
        const std::string v = row_text(r, def);
        const std::string shown = sel ? "‹  " + v + "  ›" : v;
        const int vw = f.width(shown, 23);
        f.draw(cv, shown, cv.w - 76 - std::min(vw, cv.w / 2 - 40), y + 15, 23, def ? kDim : kText, cv.w / 2 - 40);
    }
    if (sv.rows.empty() && !sv.intro.empty()) f.draw_centred(cv, "Rien à régler ici.", cv.w / 2, 320, 28, kDim);
    // what the chosen setting does
    if (sv.row < (int)sv.rows.size()) {
        const Row &r = sv.rows[sv.row];
        ui::round_rect(cv, 48, bottom + 10, cv.w - 96, 112, 14, ui::rgb(34, 35, 40));
        int y = bottom + 24;
        for (const std::string &l : wrap(f, r.help, 21, cv.w - 140)) {
            if (y > bottom + 100) break;
            f.draw(cv, l, 70, y, 21, kDim);
            y += 28;
        }
    }
    ui::fill(cv, 0, cv.h - 72, cv.w, 72, kBar);
    int hx = 64;
    hx = hint(cv, f, hx, cv.h - 52, "A", "Changer");
    hx = hint(cv, f, hx, cv.h - 52, "Y", "Par défaut");
    hint(cv, f, hx, cv.h - 52, "B", "Retour aux jeux");
    f.draw(cv, "Les valeurs en gris sont celles par défaut.", cv.w - 64 - f.width("Les valeurs en gris sont celles par défaut.", 19), cv.h - 46, 19, kDim);
}

struct View {
    int sys = 0;
    std::vector<int> sel;  // the chosen game, on each console
    float scroll = 0, pos = 0;
    bool flow = true;
};

void draw(const ui::Canvas &cv, ui::Font &f, std::vector<System> &all, View &v, bool app_mode, const std::string &note, bool ftp_on,
          const ftp::Status &fs, const mtp::Status &us) {
    System &s = all[v.sys];
    ui::gradient(cv, 0, 0, cv.w, cv.h, kGround, kGroundLow);
    f.draw(cv, "Retro Switch", 64, 34, 34, kText);
    // the time and the battery
    const time_t now = time(nullptr) + switch_utc_offset();
    char clock[16];
    strftime(clock, sizeof clock, "%H:%M", gmtime(&now));
    const int clock_x = cv.w - 64 - f.width(clock, 28);
    f.draw(cv, clock, clock_x, 38, 28, kText);
    int percent = 0;
    bool charging = false;
    if (nxhost::battery(&percent, &charging)) {
        percent = std::clamp(percent, 0, 100);
        const uint32_t c = charging ? kAccent : percent <= 15 ? ui::rgb(255, 80, 70) : kText;
        char figure[16];
        snprintf(figure, sizeof figure, "%d %%", percent);
        const int bw = 46, bh = 24, by = 43, bx = clock_x - 28 - bw - 6;
        ui::round_frame(cv, bx, by, bw, bh, 5, 2, c);
        ui::fill(cv, bx + bw + 1, by + 7, 4, bh - 14, c);
        if (percent > 0) ui::round_rect(cv, bx + 4, by + 4, std::max(3, (bw - 8) * percent / 100), bh - 8, 2, c);
        f.draw(cv, figure, bx - 12 - f.width(figure, 22), 46, 22, charging ? kAccent : kDim);
    }
    // the consoles' tabs, L and R at their ends
    const auto tabs = tab_places(f, all, v.sys);
    for (size_t i = 0; i < all.size(); i++) {
        const bool on = (int)i == v.sys;
        ui::round_rect(cv, tabs[i].x, kTabsY, tabs[i].w, kTabH, kTabH / 2, on ? all[i].accent : ui::rgb(56, 58, 66));
        if (on) ui::round_frame(cv, tabs[i].x, kTabsY, tabs[i].w, kTabH, kTabH / 2, 2, kText);
        f.draw_centred(cv, tab_text(f, all, i, v.sys), tabs[i].x + tabs[i].w / 2, kTabsY + 10, 22, on ? kText : kDim);
    }
    if (!tabs.empty()) {
        f.draw_centred(cv, "L", tabs.front().x - 30, kTabsY + 10, 22, kDim);
        f.draw_centred(cv, "R", tabs.back().x + tabs.back().w + 30, kTabsY + 10, 22, kDim);
    }
    char count[64];
    snprintf(count, sizeof count, s.items.size() == 1 ? "%zu jeu" : "%zu jeux", s.items.size());
    f.draw_centred(cv, count, cv.w / 2, kTabsY + kTabH + 12, 19, kDim);

    if (s.items.empty()) {
        f.draw_centred(cv, "Aucun jeu " + std::string(s.name), cv.w / 2, 300, 34, kText);
        if (!s.exts) {
            f.draw_centred(cv, "Compilez-en avec l'app Retro Switch sur le PC : elle les envoie par USB ou Wi-Fi.", cv.w / 2, 360, 22, kDim);
            f.draw_centred(cv, "/switch/retro-switch/<nom>.nro et /retro-switch/games/<nom>/", cv.w / 2, 394, 22, kDim);
        } else {
            f.draw_centred(cv, "Ajoutez vos ROM avec l'app Retro Switch, ou copiez-les dans :", cv.w / 2, 360, 22, kDim);
            f.draw_centred(cv, rom_dir("", s) + "/", cv.w / 2, 394, 22, kDim);
        }
    } else if (v.flow) {
        draw_flow(cv, f, s, v.pos, v.sel[v.sys]);
    } else {
        const int sel = v.sel[v.sys];
        for (int i = 0; i < (int)s.items.size(); i++) {
            const int x = tile_x(i, v.scroll);
            if (x + kTileSize < 0 || x > cv.w) continue;
            Item &g = s.items[i];
            if (i == sel) ui::round_rect(cv, x - 10, kRowY - 10, kTileSize + 20, kTileSize + 20, 18, s.accent);
            ui::round_rect(cv, x, kRowY, kTileSize, kTileSize, 10, kTile);
            if (!g.icon.empty()) {
                ui::image(cv, g.icon.data(), 48, 48, {x, kRowY, kTileSize, kTileSize}, false);
            } else {
                int w, h;
                const uint32_t *p = picture(g, s, f, w, h);
                const int room = kTileSize - 20, dw = w >= h ? room : room * w / h, dh = w >= h ? room * h / w : room;  // (fitted, its shape kept)
                ui::image(cv, p, w, h, {x + (kTileSize - dw) / 2, kRowY + (kTileSize - dh) / 2, dw, dh}, true);
            }
        }
        const Item &g = s.items[sel];
        f.draw_centred(cv, g.title, cv.w / 2, kRowY + kTileSize + 44, 30, kText, cv.w - 160);
        if (!g.detail.empty()) f.draw_centred(cv, g.detail, cv.w / 2, kRowY + kTileSize + 88, 22, kDim, cv.w - 160);
    }
    int warn_y = cv.h - 72 - 64;
    if (s.exts && !s.core_note.empty() && !s.items.empty()) f.draw_centred(cv, s.core_note, cv.w / 2, warn_y, 20, kWarn, cv.w - 100), warn_y -= 28;
    if (!app_mode && !s.exts) f.draw_centred(cv, "Lancé depuis l'album : un jeu 3DS a besoin du mode application (R en lançant un jeu).", cv.w / 2, warn_y, 20, kWarn, cv.w - 100), warn_y -= 28;
    if (!note.empty()) f.draw_centred(cv, note, cv.w / 2, warn_y, 20, kWarn, cv.w - 100);

    ui::fill(cv, 0, cv.h - 72, cv.w, 72, kBar);
    // the buttons' hints, right-aligned: their width measured
    std::vector<std::pair<const char *, std::string>> hints = {{"X", ftp_on ? "Couper FTP" : "FTP"}};
    if (!s.items.empty()) {
        hints.push_back({"Y", v.flow ? "Icônes" : "Jaquettes"});
        hints.push_back({"A", is_switch_dumps(s) ? "BreRun" : "Lancer"});
    }
    hints.push_back({"−", "Réglages"});
    hints.push_back({"+", "Quitter"});
    int hx = cv.w - 64 + 36;
    for (const auto &h : hints) hx -= 32 + 10 + f.width(h.second, 22) + 36;
    const std::string line1 = !us.available ? us.why
                              : !us.activity.empty() ? "USB  " + us.activity
                              : us.connected ? "USB  connecté au PC : la carte SD est dans son explorateur de fichiers"
                                             : "USB : câble à brancher au PC (jeux, ROM et logs depuis l'app)";
    const std::string ftp_line = !ftp_on ? "FTP coupé (X pour l'allumer)"
                                 : !fs.activity.empty() ? "FTP  " + fs.activity
                                 : !fs.client.empty() ? "FTP  " + fs.address + " · connecté : " + fs.client
                                 : fs.listening ? "FTP  " + fs.address : "FTP : " + fs.address;
    f.draw(cv, line1, 64, cv.h - 64, 20, us.available && us.connected ? kAccent : kDim, hx - 64 - 16);
    f.draw(cv, ftp_line, 64, cv.h - 34, 17, ftp_on && fs.listening ? kAccent : kDim, hx - 64 - 16);
    for (const auto &h : hints) hx = hint(cv, f, hx, cv.h - 52, h.first, h.second.c_str());
}
}  // namespace

int main(int argc, char **argv) {
    std::set_terminate([] {
        nxhost::shutdown();
        nxhost::error_dialog("Retro Switch s'est arrêté sur une erreur interne.", "");
        nxhost::exit_process();
    });
    const std::string self = argc > 0 && argv[0] ? argv[0] : "sdmc:/switch/retro-switch.nro";
    // the card's root: sdmc:, or the folder given (the PC test build)
    const std::string root = argc > 1 && argv[1][0] != '-' ? argv[1] : "sdmc:";
    const std::string state = root + "/retro-switch/launcher";
    mkdir((root + "/retro-switch").c_str(), 0777);
    mkdir(state.c_str(), 0777);

    const char *why = nullptr;
    if (!nxhost::init(&why, false)) {
        nxhost::error_dialog("La Switch n'a pas pu préparer l'affichage.", why ? why : "");
        return 0;
    }
    ui::Font font;
    const void *ttf;
    size_t ttf_size;
    if (nxhost::system_font(&ttf, &ttf_size)) font.load(ttf, ttf_size);

    std::vector<System> all = systems();
    find_all(root, all, state);
    View v;
    v.sel.assign(all.size(), 0);
    const std::string last_sys = read_line(state + "/console.txt");
    for (size_t i = 0; i < all.size(); i++)
        if (last_sys == all[i].id) v.sys = (int)i;
    v.flow = read_line(state + "/view.txt") != "icons";
    const bool app_mode = nxhost::is_application();
    std::string note;
    ui::Repeat repeat(60);
    bool touching = false;
    const std::string ftp_file = state + "/ftp.txt";
    bool ftp_on = read_line(ftp_file) != "off";
    if (ftp_on) ftp::start(root);
    uint64_t ftp_seen = 0, usb_seen = 0;
    mtp::start(root + "/");

    auto switch_to = [&](int sys) {
        v.sys = (sys % (int)all.size() + (int)all.size()) % (int)all.size();
        v.pos = (float)v.sel[v.sys];
        v.scroll = 0;
        note.clear();
        write_line(state + "/console.txt", all[v.sys].id);
    };

    SettingsView sv;
    auto settings_load = [&] {
        sv.rows = settings_rows(root, all[v.sys], sv.page, sv.intro);
        sv.row = std::clamp(sv.row, 0, std::max(0, (int)sv.rows.size() - 1));
    };

    while (nxhost::main_loop()) {
        nxhost::Input in{};
        nxhost::read_input(in);
        const uint32_t press = repeat.step(in.held, in.down);
        if (sv.open) {  // « Réglages »: up and down choose, left, right and A change, Y back to the default, L and R the page, B out
            if (in.down & (ui::BTN_B | ui::BTN_MINUS | ui::BTN_PLUS)) {
                sv.open = false;
                if (sv.cores_changed) {  // (another emulator: the lists again, the console shown stays)
                    const std::string shown = all[v.sys].id;
                    find_all(root, all, state);
                    v.sel.assign(all.size(), 0);
                    v.sys = 0;
                    for (size_t i = 0; i < all.size(); i++)
                        if (all[i].id == shown) v.sys = (int)i;
                    v.pos = v.scroll = 0;
                    sv.cores_changed = false;
                }
                in.down = 0;  // (B or + closed the page, nothing more)
            } else {
                if (in.down & (ui::BTN_L | ui::BTN_ZL | ui::BTN_R | ui::BTN_ZR)) sv.page = 1 - sv.page, sv.row = 0, sv.scroll = 0, settings_load();
                const int n = (int)sv.rows.size();
                if (n) {
                    if (press & ui::BTN_DOWN) sv.row = std::min(sv.row + 1, n - 1);
                    if (press & ui::BTN_UP) sv.row = std::max(sv.row - 1, 0);
                    int step = (press & ui::BTN_RIGHT) || (in.down & ui::BTN_A) ? 1 : (press & ui::BTN_LEFT) ? -1 : 0;
                    if (in.screen_touch && !touching && in.sy >= kSetTop && in.sy < settings_bottom({nullptr, layout::OUT_W, layout::OUT_H, 0})) {
                        const int i = (int)((in.sy - kSetTop + sv.scroll) / kSetRowH);
                        if (i >= 0 && i < n) step = i == sv.row ? 1 : 0, sv.row = i;
                    }
                    Row &cur = sv.rows[sv.row];
                    if (step) {
                        row_step(root, all[v.sys], cur, step);
                        if (cur.emulator) sv.cores_changed = true, find_all(root, all, state), settings_load();
                    }
                    if ((in.down & ui::BTN_Y) && !cur.emulator) cur.value.clear(), ra::cfg_set(cur.file, cur.key, "");
                    if ((in.down & ui::BTN_Y) && cur.emulator) set_core_override(root, all[v.sys].id, ""), cur.value.clear(), sv.cores_changed = true;
                }
                if (in.screen_touch && !touching && in.sy >= kTabsY && in.sy < kTabsY + kTabH && in.sx < 700) {
                    const int p = in.sx < 64 + font.width("Toutes les consoles", 22) + 48 ? 0 : 1;
                    if (p != sv.page) sv.page = p, sv.row = 0, sv.scroll = 0, settings_load();
                }
            }
            touching = in.screen_touch;
            const int view_h = settings_bottom({nullptr, layout::OUT_W, layout::OUT_H, 0}) - kSetTop;
            const float want = std::clamp((float)(sv.row * kSetRowH) - view_h / 2.0f + kSetRowH / 2.0f, 0.0f,
                                          std::max(0.0f, (float)(sv.rows.size() * kSetRowH) - view_h));
            sv.scroll += (want - sv.scroll) * 0.3f;
            if (sv.open) {
                int stride = 0;
                uint32_t *px = nxhost::frame_begin(stride);
                if (!px) break;
                draw_settings({px, layout::OUT_W, layout::OUT_H, stride}, font, all[v.sys], sv);
                nxhost::frame_end();
                continue;
            }
        }
        if (in.down & ui::BTN_MINUS && !sv.open) {
            sv.open = true;
            sv.page = all[v.sys].exts && !app_of(all[v.sys].id) ? 1 : 0;
            sv.row = 0, sv.scroll = 0;
            settings_load();
            in.down = 0;
        }
        if (in.down & ui::BTN_PLUS) break;
        if (in.down & (ui::BTN_L | ui::BTN_ZL)) switch_to(v.sys - 1);
        if (in.down & (ui::BTN_R | ui::BTN_ZR)) switch_to(v.sys + 1);
        if (in.down & ui::BTN_X) {
            ftp_on = !ftp_on;
            if (ftp_on) ftp::start(root);
            else ftp::stop();
            write_line(ftp_file, ftp_on ? "on" : "off");
        }
        if (in.down & ui::BTN_Y) {
            v.flow = !v.flow;
            write_line(state + "/view.txt", v.flow ? "covers" : "icons");
        }
        const ftp::Status fs = ftp::status();
        const mtp::Status us = mtp::status();
        {  // the FTP server's address on the card (launcher/address.txt): the PC app reads it over USB, to go on by Wi-Fi when USB fails
            static std::string written;
            if (fs.listening && fs.address != written) write_line(state + "/address.txt", fs.address), written = fs.address;
        }
        // files came in or went: the lists again, once they've stopped coming (the chosen games stay chosen)
        if ((fs.changes != ftp_seen && fs.idle_s > 1.5 && fs.activity.empty()) || (us.changes != usb_seen && us.idle_s > 1.5 && us.activity.empty())) {
            ftp_seen = fs.changes;
            usb_seen = us.changes;
            for (size_t i = 0; i < all.size(); i++)
                if (!all[i].items.empty()) write_line(state + "/last_" + all[i].id + ".txt", all[i].items[std::min<size_t>(v.sel[i], all[i].items.size() - 1)].key);
            const std::string shown = all[v.sys].id;  // (a console whose games came or went: its tab comes or goes, the one shown stays)
            find_all(root, all, state);
            v.sel.assign(all.size(), 0);
            v.sys = 0;
            for (size_t i = 0; i < all.size(); i++)
                if (all[i].id == shown) v.sys = (int)i;
            v.pos = v.scroll = 0;
        }
        // a tap on a console's name
        if (in.screen_touch && !touching && in.sy >= kTabsY && in.sy < kTabsY + kTabH) {
            const auto tabs = tab_places(font, all, v.sys);
            for (size_t i = 0; i < tabs.size(); i++)
                if (in.sx >= tabs[i].x && in.sx < tabs[i].x + tabs[i].w) switch_to((int)i);
        }
        System &s = all[v.sys];
        int &sel = v.sel[v.sys];
        const int n = (int)s.items.size();
        if (n) {
            sel = std::min(sel, n - 1);
            if (press & ui::BTN_RIGHT) sel = std::min(sel + 1, n - 1);
            if (press & ui::BTN_LEFT) sel = std::max(sel - 1, 0);
            bool launch = in.down & ui::BTN_A;
            if (in.screen_touch && !touching) {
                if (v.flow) {
                    const int i = flow_hit(s, v.pos, in.sx, in.sy);
                    if (i >= 0) launch |= i == sel, sel = i;
                } else if (in.sy >= kRowY && in.sy < kRowY + kTileSize) {
                    for (int i = 0; i < n; i++) {
                        const int x = tile_x(i, v.scroll);
                        if (in.sx >= x && in.sx < x + kTileSize) launch |= i == sel, sel = i;
                    }
                }
            }
            if (launch) {
                const Item &g = s.items[sel];
                write_line(state + "/last_" + s.id + ".txt", g.key);
                if (g.nro.empty()) {
                    note = s.core_note;
                } else {
                    // a 3DS game: the .nro alone (its own start screen); a ROM: the core with the ROM's path, as RetroArch's take it
                    const App *app = app_of(s.id);
                    std::string line = g.rom.empty() ? "\"" + g.nro + "\"" : "\"" + g.nro + "\" \"" + g.rom + "\"";
                    if (app && app->give == Give::game_flag) line = "\"" + g.nro + "\" --game \"" + g.rom + "\"";  // (Dolphin, as its forwarders)
                    if (app && app->give == Give::vita_id)  // (Vita3K's launcher: -g <title id> starts the game; the install entry, it alone)
                        line = g.key == "~install" ? "\"" + g.nro + "\"" : "\"" + g.nro + "\" -g " + g.rom;
                    if (app && app->give == Give::launch_json) {  // (SW2PS2: the game in its launch.json, the program alone)
                        const size_t slash = g.rom.rfind('/');
                        write_line(root + "/switch/sw2ps2/launch.json",
                                   "{\"dir\":" + json_text(g.rom.substr(0, slash)) + ",\"name\":" + json_text(g.rom.substr(slash + 1)) + "}");
                        line = "\"" + g.nro + "\"";
                    }
                    if (nxhost::set_next_load(g.nro.c_str(), line.c_str())) break;
                    note = "Le chargeur homebrew ne permet pas de lancer un autre .nro : ouvrez Retro Switch depuis le menu homebrew.";
                }
            }
        }
        touching = in.screen_touch;
        const float want = std::max(0.0f, (float)(sel * (kTileSize + kGap)) - (layout::OUT_W - 128 - kTileSize) / 2.0f);
        v.scroll += (want - v.scroll) * 0.25f;
        v.pos += (sel - v.pos) * 0.22f;
        if (std::fabs(sel - v.pos) < 0.002f) v.pos = (float)sel;
        int stride = 0;
        uint32_t *px = nxhost::frame_begin(stride);
        if (!px) break;
        draw({px, layout::OUT_W, layout::OUT_H, stride}, font, all, v, app_mode, note, ftp_on, fs, us);
        nxhost::frame_end();
    }
    ftp::stop();
    mtp::stop();
    // back to the homebrew loader, which starts the game next: the framebuffer's memory must be cached again first (nx_host.h shutdown)
    nxhost::shutdown();
    return 0;
}
