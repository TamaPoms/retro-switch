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
#include <deque>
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
#include "logo_png.h"

#include "ftp_server.h"
#include "layout.h"
#include "mtp_server.h"
#include "nx_host.h"
#include "lang.h"
#include "music.h"
#include "ra_settings.h"
#include "smdh.h"
#include "ui.h"
#include "usb_store.h"

long switch_utc_offset();  // nx_host.cpp: seconds east of UTC, from the console's settings

namespace {

// ---------------------------------------------------------------- the consoles and their games
// a picture with its transparency (the logo, a console's), made small once
struct Pic {
    std::vector<uint32_t> px;  // w x h, R G B A
    int w = 0, h = 0;
    // dark: what it shows is dark (a theme's logo made for a light ground): shown on a light plate
    bool dark() const {
        uint64_t sum = 0, n = 0;
        for (uint32_t c : px)
            if ((c >> 24) > 128) sum += (c & 255) * 3 + (c >> 8 & 255) * 6 + (c >> 16 & 255), n += 10;
        return n && sum / n < 80;
    }
};

struct Item {
    std::string key;    // what last_<console>.txt keeps: the 3DS game's name, the ROM's file name
    std::string title, detail;
    std::string nro, rom;  // what starts it: the .nro, and for a ROM the ROM given to it
    std::string dump;      // a Switch dump's path (SD:/Games/...): the launcher chosen may be given it (direct_start)
    bool direct = false;   // (and A starts it so, as the list was read)
    std::vector<uint32_t> icon;  // 48x48 (3DS), or empty
    std::string art;             // a cover picture's path, loaded when first shown
    bool art_tried = false;
    std::vector<uint32_t> cover;  // cw x ch, or empty
    int cw = 0, ch = 0;
    // in a collection: the game's own console (its id, tag and colour, and why it can't start), its key there "<console>/<key>"
    const char *sys_id = nullptr, *sys_tag = nullptr;
    uint32_t sys_accent = 0;
    std::string sys_note;
    // what Skraper gave the PC app (app/extras.py), beside the ROM: its folder and the ROM's name without extension ("": none looked for)
    std::string dir, base;
    bool ex_tried = false, support_tried = false;  // (the cartridge's looked for only by « Cartouches »)
    Pic spine, support, logo;  // the box's side (the shelf), the cartridge or disc (« Cartouches »), the game's logo (in place of its name)
    // gamelist.xml's year and genre (info/<ROM>.txt), read when a sort or a collection needs them
    mutable std::string year, genre;
    mutable bool meta_tried = false;
    // its files from the card's root ("/Games/x.nup", a .m3u's discs, a .cue's tracks, a port's data folder): what « Envoyer vers
    // l'USB » moves; on_usb: they are on the USB drive (usb_store.h), at the same place, not on the card
    std::vector<std::string> files;
    bool on_usb = false;
    std::string usb_id;       // which drive (its serial number, usb_store.h)
    bool usb_absent = false;  // that drive isn't there: the game as it was last seen on it
};

struct System {
    const char *id, *name, *tag;  // the folder under roms/, what the tabs show, what a box without a cover shows
    uint32_t accent;
    const char *exts;             // the ROMs' extensions, space-separated (none: the 3DS's own games)
    std::vector<const char *> cores;  // RetroArch's cores, in the order they're tried
    std::string core, core_note;  // the core found, or why there is none
    std::vector<Item> items;
    bool collection = false;      // a collection of the player's (collections.txt), its games from every console
    bool search = false;          // the games a search found (the left stick's click), on every console
    Pic pic;                      // its picture in the column (launcher/consoles/<id>.png, the PC app's), once looked for
    Pic logo_wide, logo_small;    // the theme's logo of it (themes/<theme>/logos/<id>.png): in place of its name, or of its picture
    bool logo_dark = false;       // (a dark logo: on a light plate)
    bool pic_tried = false;
};

std::vector<System> systems() {
    return {
        {"3ds", L("Nintendo 3DS"), "3DS", ui::rgb(206, 32, 41), nullptr, {}},
        {"gb", L("Game Boy"), "GB", ui::rgb(120, 160, 20), ".gb .sgb .zip", {"gambatte", "sameboy", "gearboy", "mgba"}},
        {"gbc", L("Game Boy Color"), "GBC", ui::rgb(200, 60, 140), ".gbc .zip", {"gambatte", "sameboy", "gearboy", "mgba"}},
        {"gba", L("Game Boy Advance"), "GBA", ui::rgb(90, 70, 170), ".gba .zip", {"mgba", "gpsp", "vba_next"}},
        {"nes", "NES", "NES", ui::rgb(230, 120, 30), ".nes .fds .unf .zip", {"mesen", "nestopia", "fceumm", "quicknes"}},
        {"snes", L("Super Nintendo"), "SNES", ui::rgb(124, 77, 255), ".sfc .smc .fig .swc .zip", {"snes9x", "snes9x2010", "bsnes"}},
        {"sms", L("Master System"), "SMS", ui::rgb(0, 137, 204), ".sms .zip", {"genesis_plus_gx", "picodrive", "gearsystem"}},
        {"gg", L("Game Gear"), "GG", ui::rgb(0, 160, 130), ".gg .zip", {"genesis_plus_gx", "picodrive", "gearsystem"}},
        {"md", L("Mega Drive"), "MD", ui::rgb(40, 90, 220), ".md .gen .smd .bin .zip", {"genesis_plus_gx", "picodrive"}},
        {"nds", L("Nintendo DS"), "DS", ui::rgb(150, 152, 165), ".nds .zip", {"melonds", "desmume"}},
        // (a game on several discs: the .m3u the PC app writes for them, its discs then not listed apart; a .cue's tracks aren't)
        {"psx", "PlayStation", "PS1", ui::rgb(70, 90, 160), ".m3u .cue .chd .pbp .iso", {"pcsx_rearmed"}},
        // (the consoles below are the heavier ones: at their best on a Switch 2, with RetroArch's port for it, retroarch-s2, whose
        // cores have the same names and place)
        {"n64", L("Nintendo 64"), "N64", ui::rgb(0, 150, 70), ".n64 .z64 .v64 .zip", {"mupen64plus_next", "parallel_n64"}},
        {"dc", L("Dreamcast"), "DC", ui::rgb(240, 120, 20), ".chd .cdi .gdi .m3u", {"flycast"}},
        {"32x", L("Mega Drive 32X"), "32X", ui::rgb(190, 40, 40), ".32x .zip", {"picodrive"}},
        {"pce", L("PC Engine"), "PCE", ui::rgb(220, 90, 40), ".pce .sgx .cue .chd .zip", {"mednafen_pce_fast", "mednafen_supergrafx"}},
        {"arcade", L("Arcade"), "ARC", ui::rgb(200, 170, 20), ".zip .7z", {"fbneo"}},
        {"a2600", L("Atari 2600"), "2600", ui::rgb(160, 90, 50), ".a26 .bin .zip", {"stella", "stella2014"}},
        {"a7800", L("Atari 7800"), "7800", ui::rgb(120, 70, 50), ".a78 .zip", {"prosystem"}},
        {"lynx", L("Atari Lynx"), "LYNX", ui::rgb(240, 150, 30), ".lnx .zip", {"handy"}},
        // the player's Switch and Switch 2 dumps, in NX2 BreRun's library folder (SD:/Games/): BreRun starts them, on a Switch 2 under
        // kaiHEN. Its only way to be told a game from outside is IZ2S's, so A opens BreRun and the game is chosen there. Two BreRuns:
        // SW1 (the release, with the Switch 1 part, in /switch/nx2-brerun-sw1/) for the Switch 1 dumps, SW2 (the lighter Switch 2
        // build, in /switch/nx2-brerun/, where its mods, settings and saves are) for the Switch 2 ones: a .nup, or a [04…] title id
        {"switch", L("Switch"), "NSW", ui::rgb(230, 0, 18), ".nsp .xci .nsz .xcz", {}},
        {"switch2", L("Switch 2"), "NS2", ui::rgb(0, 156, 222), ".nup .nsp .xci .nsz .xcz", {}},
        // GameCube and Wii: Dolphin, a program of its own (dolphin-nx2 on a Switch 2, dolphin-nx on a Switch), given the game as RetroArch's
        // cores are (a path after its own: it takes it as --game does)
        {"gc", "GameCube", "GC", ui::rgb(106, 90, 205), ".iso .gcm .rvz .gcz .ciso .tgc .nfs", {}},
        {"wii", L("Wii"), "WII", ui::rgb(63, 169, 224), ".wbfs .rvz .wia .iso .gcz .wad", {}},
        // PlayStation 2: SW2PS2, a program of its own, on a Switch 2 (its games in /roms/ps2, where it looks itself)
        {"ps2", "PlayStation 2", "PS2", ui::rgb(46, 58, 140), ".iso .chd .cso .zso .ciso .gz .cue", {}},
        // PSP: PPSSPP (NaGaa95's ppsspp-nx: PPSSPP-NX2.nro on a Switch 2, PPSSPP.nro on a Switch), given the game's path; its games in
        // its own library folder, /switch/ppsspp-nx/games
        {"psp", "PSP", "PSP", ui::rgb(30, 30, 36), ".iso .cso .chd .pbp .zso", {}},
        // PS Vita: Vita3K (NaGaa95's Vita3K-nx), its games as it installed them (ux0/app/<title id>/, their name and icon in sce_sys),
        // started with -g <title id>; the packages still to install (in its install/ folder) as one more entry that opens it
        {"vita", L("PS Vita"), "VITA", ui::rgb(0, 112, 204), ".vpk .pkg .zip .7z .vci", {}},
        // Wii U: Cemu NX2 (TheAJLive's, a Switch 2 under kaiHEN), its games in its own folder (/switch/cemu/games), given the game's
        // path after its own (it starts it at once)
        {"wiiu", L("Wii U"), "WIIU", ui::rgb(0, 170, 210), ".wua .wud .wux .wuhb .rpx", {}},
        // M.U.G.E.N: Mugen-NX2 (MEGASLAVMAN's), a fighting game's engine: one entry, which opens it (its characters and stages in its
        // folder, /switch/Mugen-NX2/chars and stages)
        {"mugen", "M.U.G.E.N", "MUGEN", ui::rgb(200, 40, 40), "", {}},
        // the ports: games remade to run as programs of their own, from the player's own copy (ports() below), all in one tab
        {"ports", L("Portages"), "PORT", ui::rgb(245, 165, 36), "", {}},
    };
}

// the ports the « Portages » tab knows: the game, its program, where it is, the copy of the game it's started on (beside it: the PC app
// puts it there), given as a path after its own. Zelda: Twilight Princess: Dusklight (Tenno6's Dusklight Ounce on a Switch 2,
// Pyro1992's Dusklight NX2 or Alexgg1014's on a Switch: the same place), from the GameCube or Wii disc
struct Port {
    const char *id, *title, *program, *nro, *dir, *exts, *needs;
};
const std::vector<Port> &ports() {
    static const std::vector<Port> v{
        {"tp", L("Zelda : Twilight Princess"), L("Dusklight"), "/switch/dusklight/dusklight.nro", "/switch/dusklight", ".iso .gcm .rvz .wia .gcz",
         L("ton disque de Twilight Princess (GameCube ou Wii)")},
    };
    return v;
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
// the programs of their own that can take a console's games in place of RetroArch (Réglages → Émulateur: cores.txt names their .nro):
// melonDS NX2, mGBA NX2 (both started on the game, its path after theirs), SW2SNES (opened alone: the game chosen in it); for the Switch
// and Switch 2 dumps, N Launcher (github.com/davidkalil10/n-launcher) in place of NX2 BreRun (opened alone too, on SD:/Games)
struct Alt {
    const char *id, *name;
    std::vector<const char *> paths;
    bool takes_game;
    const char *consoles;  // (" nds ", " gba gb gbc "...)
};
const std::vector<Alt> &alts() {
    static const std::vector<Alt> a = {
        {"melonds-nx2", L("melonDS NX2"), {"/switch/melonDS-NX2/melonDS-NX2.nro", "/switch/melonDS-NX2.nro"}, true, " nds "},
        {"mgba-nx2", L("mGBA NX2"), {"/switch/mgba/mgba.nro", "/switch/mgba.nro"}, true, " gba gb gbc "},
        {"sw2snes", "SW2SNES", {"/switch/sw2snes/sw2snes.nro"}, false, " snes "},
        {"n-launcher", L("N Launcher"), {"/switch/n-launcher/n-launcher.nro"}, false, " switch switch2 "},
        // (NX2 BreRun with Retro Switch's cheats, port/brerun/: the Switch 2's games alone)
        {"brerun-triches", L("NX2 BreRun (triches)"), {"/switch/nx2-brerun/nx2-brerun-triches.nro"}, false, " switch2 "},
        // (NX2 Flow, github.com/Olmectron/nx2-flow: its game loader starts a 64-bit Switch game of an .nsp or .xci by itself)
        {"nx2-flow", L("NX2 Flow (Direct 64 bits)"), {"/switch/nx2-flow/nx2-flow.nro"}, false, " switch "},
    };
    return a;
}
// the program a core's path is (cores.txt's line), or none
const Alt *alt_of(const std::string &nro) {
    for (const Alt &a : alts())
        for (const char *p : a.paths)
            if (nro.size() >= strlen(p) && nro.compare(nro.size() - strlen(p), std::string::npos, p) == 0) return &a;
    return nullptr;
}

const App *app_of(const char *id) {
    // (SW1: the release, put by the PC app in a folder of its own; on a card without it, a BreRun in its usual place)
    static const App brerun1{L("NX2 BreRun SW1"), L("NX2 BreRun SW1"), {"/switch/nx2-brerun-sw1/nx2-brerun-sw1.nro", "/switch/nx2-brerun/nx2-brerun.nro"},
                             Give::none};
    static const App brerun2{L("NX2 BreRun SW2"), "NX2 BreRun", {"/switch/nx2-brerun/nx2-brerun.nro"}, Give::none};
    static const App dolphin{L("Dolphin"), L("Dolphin"), {"/switch/dolphin/dolphin.nro", "/switch/dolphin.nro"}, Give::game_flag};
    static const App sw2ps2{"SW2PS2", "SW2PS2", {"/switch/sw2ps2/sw2ps2.nro"}, Give::launch_json};
    static const App cemu{L("Cemu NX2"), L("Cemu NX2"), {"/switch/cemu/cemu.nro", "/switch/cemu.nro", "/switch/cemu-switch2.nro"}, Give::path};
    static const App mugen{"Mugen-NX2", "Mugen-NX2", {"/switch/Mugen-NX2/Mugen-NX2.nro", "/switch/Mugen-NX2.nro"}, Give::none};
    static const App port{L("Un portage"), L("le portage"), {}, Give::path};  // (each its own program: ports())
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
    if (!strcmp(id, "wiiu")) return &cemu;
    if (!strcmp(id, "mugen")) return &mugen;
    if (!strcmp(id, "ports")) return &port;
    for (const Port &p : ports())
        if (!strcmp(id, p.id)) return &port;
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

// a JSON file's string value set (made with it alone if there's none): « "key": "value" », the rest as it was
void json_set(const std::string &path, const std::string &key, const std::string &value) {
    std::string t;
    if (FILE *f = fopen(path.c_str(), "rb")) {
        char buf[4096];
        size_t n;
        while ((n = fread(buf, 1, sizeof buf, f)) > 0) t.append(buf, n);
        fclose(f);
    }
    const std::string k = "\"" + key + "\"";
    const size_t at = t.find(k);
    if (at != std::string::npos) {
        const size_t q1 = t.find('"', t.find(':', at + k.size()) + 1);
        size_t q2 = q1 == std::string::npos ? q1 : q1 + 1;
        while (q2 != std::string::npos && q2 < t.size() && t[q2] != '"') q2 += t[q2] == '\\' ? 2 : 1;
        if (q1 == std::string::npos || q2 >= t.size()) return;
        t = t.substr(0, q1) + json_text(value) + t.substr(q2 + 1);
    } else {
        const size_t brace = t.find('{');
        if (brace == std::string::npos) t = "{" + k + ":" + json_text(value) + "}\n";
        else {
            const bool empty = t.find_first_not_of(" \t\r\n", brace + 1) == t.find('}', brace);
            t.insert(brace + 1, k + ":" + json_text(value) + (empty ? "" : ","));
        }
    }
    if (FILE *f = fopen(path.c_str(), "wb")) {
        fwrite(t.data(), 1, t.size(), f);
        fclose(f);
    }
}

// a « key=value » settings file's line set (N Launcher's menu.cfg), the other lines as they were
void kv_set(const std::string &path, const std::string &key, const std::string &value) {
    std::string out;
    bool done = false;
    if (FILE *f = fopen(path.c_str(), "rb")) {
        char line[1024];
        while (fgets(line, sizeof line, f)) {
            std::string l = line;
            while (!l.empty() && (l.back() == '\n' || l.back() == '\r')) l.pop_back();
            std::string k = l.substr(0, l.find('='));
            while (!k.empty() && std::isspace((unsigned char)k.back())) k.pop_back();
            if (l.find('=') != std::string::npos && k == key) {
                if (done) continue;
                l = key + "=" + value, done = true;
            }
            out += l + "\n";
        }
        fclose(f);
    }
    if (!done) out += key + "=" + value + "\n";
    if (FILE *f = fopen(path.c_str(), "wb")) {
        fwrite(out.data(), 1, out.size(), f);
        fclose(f);
    }
}

bool is_switch_dumps(const System &s) { return !strcmp(s.id, "switch") || !strcmp(s.id, "switch2"); }


std::string port_dir(const std::string &root, const char *id) {
    for (const Port &p : ports())
        if (!strcmp(id, p.id)) return root + p.dir;
    return root + "/retro-switch/roms/" + id;
}

// where a console's ROMs are on the card
std::string rom_dir(const std::string &root, const System &s) {
    return is_switch_dumps(s) ? root + "/Games" : !strcmp(s.id, "ps2") ? root + "/roms/ps2" : !strcmp(s.id, "psp") ? root + "/switch/ppsspp-nx/games"
           : !strcmp(s.id, "vita") ? root + "/switch/vita3k/install" : !strcmp(s.id, "wiiu") ? root + "/switch/cemu/games"
           : !strcmp(s.id, "mugen") ? root + "/switch/Mugen-NX2" : port_dir(root, s.id);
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
std::string upper(std::string s) {
    for (char &c : s) c = (char)toupper((unsigned char)c);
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

// « Direct » (after the player's Retro Switch Direct): a Switch dump started at once by the launcher chosen for its tab, its menu
// skipped. A + X on the game, or a file named as the dump with .menu after it (SD:/Games/Zelda.nup.menu), opens the menu instead.
//   Switch 2, NX2 BreRun (triches): the .nup as BreRun's own library starts it, "<BreRun>" --nup=<the path's bytes in hex>
//     room=<MiB> (its boot.c): the game's loader room from its loader.cfg (contents/<title id>/, the title id of the dump's name),
//     else BreRun's first, 384, from which BreRun starts itself again with more when the game needs it
//   Switch, NX2 Flow: a 64-bit .nsp or .xci given to its game loader, "<nx2-game.nro>" "<the dump>" menu=<this launcher> (its
//     docs/layout.md: started again when the game is closed); not a 32-bit game (LayeredFS: chosen in a menu), nor an XCI of several
// Nothing else: the menu, as before. Returns the .nro and its arguments, or nothing
struct DirectStart {
    std::string nro, args;
};
DirectStart usb_start(const std::string &root, const Item &g);  // (a dump on the USB drive started by BreRun from it: below)
DirectStart direct_start(const std::string &root, const char *sys, const std::string &front, const std::string &dump, const std::string &self,
                         bool menu) {
    auto plain = [](const std::string &p) {
        if (p.empty() || p.size() >= 512 || p.find("/../") != std::string::npos || p.find("/./") != std::string::npos) return false;
        for (unsigned char c : p)
            if (c < 32 || c == 127 || c == '"' || c == '\\') return false;
        return true;
    };
    const std::string games = root + "/Games/";
    if (menu || dump.compare(0, games.size(), games) || !plain(dump) || !plain(front) || !is_file(dump) || is_file(dump + ".menu")) return {};
    const std::string ext = lower(dump.substr(dump.rfind('.') == std::string::npos ? dump.size() : dump.rfind('.')));
    DirectStart d;
    if (!strcmp(sys, "switch2") && ends_with(front, "/switch/nx2-brerun/nx2-brerun-triches.nro") && ext == ".nup") {
        unsigned room = 384;
        const size_t o = dump.find("[04");
        if (o != std::string::npos && o + 18 <= dump.size() && dump[o + 17] == ']') {
            std::string tid = dump.substr(o + 1, 16);
            for (char &c : tid) c = (char)toupper((unsigned char)c);
            if (FILE *f = fopen((root + "/switch/nx2-brerun/contents/" + tid + "/loader.cfg").c_str(), "rb")) {
                char buf[256];
                while (fgets(buf, sizeof buf, f))
                    if (!strncmp(buf, "room=", 5)) {
                        const unsigned v = (unsigned)strtoul(buf + 5, nullptr, 10);
                        if (v >= 384 && v <= 4096) room = v;
                    }
                fclose(f);
            }
        }
        static const char hex[] = "0123456789abcdef";
        d.nro = front;
        d.args = "\"" + front + "\" --nup=";
        for (unsigned char c : dump) d.args += hex[c >> 4], d.args += hex[c & 15];
        d.args += " room=" + std::to_string(room);
    } else if (!strcmp(sys, "switch") && ends_with(front, "/switch/nx2-flow/nx2-flow.nro") && (ext == ".nsp" || ext == ".xci") &&
               dump.find('#') == std::string::npos) {
        const std::string game = front.substr(0, front.size() - strlen("nx2-flow.nro")) + "nx2-game.nro";
        if (!is_file(game)) return {};
        d.nro = game;
        d.args = "\"" + game + "\" \"" + dump + "\"";
        if (plain(self) && self.find(' ') == std::string::npos && ends_with(lower(self), ".nro")) d.args += " menu=" + self;
    }
    if (d.args.size() >= 1024) return {};
    return d;
}

// the USB drive's root while the lists are made ("": none, or not on this console), its id; the card's
std::string g_usb, g_usb_id, g_sd_root;

// The USB drives seen: each told apart by its serial number, its name, colour and mark (Réglages), its games as last seen on it.
// Kept on the card in /retro-switch/launcher/usb/: <id>.name, <id>.color, <id>.mark, <id>.list (a game a line: its files, tab between)
struct UsbColour {
    const char *id, *name;
    uint32_t rgb;
};
const UsbColour kUsbColours[] = {{"blue", "Bleu", ui::rgb(0, 112, 210)},    {"red", "Rouge", ui::rgb(214, 48, 49)},
                                 {"green", "Vert", ui::rgb(32, 160, 80)},   {"orange", "Orange", ui::rgb(235, 130, 20)},
                                 {"purple", "Violet", ui::rgb(130, 70, 200)}, {"pink", "Rose", ui::rgb(225, 80, 160)},
                                 {"yellow", "Jaune", ui::rgb(215, 175, 10)}, {"grey", "Gris", ui::rgb(110, 115, 125)}};
struct UsbDrive {
    std::string id, name, colour, mark;
    std::vector<std::vector<std::string>> games;
    uint32_t rgb() const {
        for (const UsbColour &c : kUsbColours)
            if (colour == c.id) return c.rgb;
        return kUsbColours[0].rgb;
    }
};
std::vector<UsbDrive> g_drives;

std::vector<UsbDrive> usb_drives(const std::string &state) {
    std::vector<UsbDrive> out;
    const std::string dir = state + "/usb";
    std::vector<std::string> ids;
    if (DIR *d = opendir(dir.c_str())) {
        while (dirent *e = readdir(d)) {
            const std::string n = e->d_name;
            if (n.size() > 5 && n.compare(n.size() - 5, 5, ".name") == 0) ids.push_back(n.substr(0, n.size() - 5));
        }
        closedir(d);
    }
    std::sort(ids.begin(), ids.end());
    for (const std::string &id : ids) {
        UsbDrive u;
        u.id = id, u.name = read_line(dir + "/" + id + ".name"), u.colour = read_line(dir + "/" + id + ".color");
        u.mark = read_line(dir + "/" + id + ".mark");
        if (FILE *f = fopen((dir + "/" + id + ".list").c_str(), "rb")) {
            char buf[4096];
            while (fgets(buf, sizeof buf, f)) {
                std::string l = buf;
                while (!l.empty() && (l.back() == '\n' || l.back() == '\r')) l.pop_back();
                std::vector<std::string> files;
                for (size_t a = 0; a <= l.size();) {
                    const size_t b = std::min(l.find('\t', a), l.size());
                    if (b > a) files.push_back(l.substr(a, b - a));
                    a = b + 1;
                }
                if (!files.empty() && files[0][0] == '/') u.games.push_back(files);
            }
            fclose(f);
        }
        out.push_back(std::move(u));
    }
    return out;
}
const UsbDrive *usb_drive(const std::string &id) {
    for (const UsbDrive &u : g_drives)
        if (u.id == id) return &u;
    return nullptr;
}
// the drive there seen for the first time: named after its label (or « Disque 2 »), the next colour, its number as its mark
void usb_register(const std::string &state, const std::string &id, const std::string &label) {
    const std::string dir = state + "/usb";
    if (is_file(dir + "/" + id + ".name")) return;
    mkdir(dir.c_str(), 0777);
    const size_t n = usb_drives(state).size();
    write_line(dir + "/" + id + ".name", label.empty() ? std::string(L("Disque ")) + std::to_string(n + 1) : label);
    write_line(dir + "/" + id + ".color", kUsbColours[n % (sizeof kUsbColours / sizeof *kUsbColours)].id);
    write_line(dir + "/" + id + ".mark", n < 9 ? std::to_string(n + 1) : "");
}

// a game's files in its folder, the file first: a .m3u's discs (and their .cue's tracks), a .cue's tracks, a dump's 7-Zip parts
std::vector<std::string> game_files(const std::string &dir, const std::string &file) {
    std::vector<std::string> out{file};
    auto add = [&](const std::string &f) {
        if (!f.empty() && f.find('/') == std::string::npos && f.find('\\') == std::string::npos && std::find(out.begin(), out.end(), f) == out.end() &&
            is_file(dir + "/" + f))
            out.push_back(f);
    };
    auto lines = [&](const std::string &f) {
        std::vector<std::string> l;
        if (FILE *fp = fopen((dir + "/" + f).c_str(), "rb")) {
            char buf[512];
            while (fgets(buf, sizeof buf, fp)) {
                std::string t = buf;
                while (!t.empty() && (t.back() == '\n' || t.back() == '\r' || t.back() == ' ')) t.pop_back();
                l.push_back(t);
            }
            fclose(fp);
        }
        return l;
    };
    auto cue = [&](const std::string &f) {  // (FILE "track.bin" BINARY)
        for (const std::string &t : lines(f)) {
            const size_t a = t.find("FILE \""), b = a == std::string::npos ? a : t.find('"', a + 6);
            if (b != std::string::npos) add(t.substr(a + 6, b - a - 6));
        }
    };
    const std::string ext = lower(file.substr(file.rfind('.') + 1));
    if (ext == "m3u")
        for (const std::string &t : lines(file))
            if (!t.empty() && t[0] != '#') {
                add(t);
                if (t.size() > 4 && lower(t.substr(t.size() - 4)) == ".cue") cue(t);
            }
    if (ext == "cue") cue(file);
    if (ext == "001") {  // (game.nup.001: its .002, .003...)
        const std::string stem = file.substr(0, file.size() - 3);
        for (int k = 2; k < 1000; k++) {
            char n[8];
            snprintf(n, sizeof n, "%03d", k);
            if (!is_file(dir + "/" + stem + n)) break;
            add(stem + n);
        }
    }
    return out;
}

void find_roms(const std::string &root, System &s) {
    const std::string dir = rom_dir(root, s);
    const std::string exts = std::string(" ") + s.exts + " ";
    const bool dumps = is_switch_dumps(s);
    const std::string rel = dir.substr(root.size());  // (its folder from the root: the same on the USB drive)
    // a game's file in a folder: the card's, the USB drive's there (usb_id), or a drive not there, as it was seen (its files given)
    auto add = [&](const std::string &file, const std::string &here, const std::string &usb_id, const std::vector<std::string> *seen,
                   const std::vector<std::string> &discs) {
        size_t dot = file.rfind('.');
        if (file.empty() || file[0] == '.' || dot == std::string::npos) return;
        std::string name = file;  // (a dump in 7-Zip's parts, game.nup.001, .002...: its first part stands for it)
        if ((dumps || !strcmp(s.id, "ps2")) && lower(file.substr(dot)) == ".001") name = file.substr(0, dot), dot = name.rfind('.');
        if (dot == std::string::npos || exts.find(" " + lower(name.substr(dot)) + " ") == std::string::npos) return;
        if (std::find(discs.begin(), discs.end(), lower(file)) != discs.end()) return;  // (one disc of a game listed by its .m3u)
        if (dumps && switch2_dump(file, name) != !strcmp(s.id, "switch2")) return;  // (each to its tab, and its BreRun)
        if (!usb_id.empty() && std::any_of(s.items.begin(), s.items.end(), [&](const Item &o) { return o.key == file; })) return;
        Item g;
        g.key = file;
        g.rom = dumps ? "" : here + "/" + file;  // (BreRun is opened alone)
        if (dumps) g.dump = here + "/" + file;
        g.on_usb = !usb_id.empty(), g.usb_id = usb_id, g.usb_absent = seen != nullptr;
        if (seen) g.files = *seen;
        else
            for (const std::string &f : game_files(here, file)) g.files.push_back(rel + "/" + f);
        g.title = rom_title(name);
        if (dumps)  // (a dump's [title id][v0] tags: not in its name as shown)
            for (size_t o; (o = g.title.find('[')) != std::string::npos;) {
                const size_t c = g.title.find(']', o);
                if (c == std::string::npos) break;
                g.title.erase(o > 0 && g.title[o - 1] == ' ' ? o - 1 : o, c + 1 - (o > 0 && g.title[o - 1] == ' ' ? o - 1 : o));
            }
        const std::string base = file.substr(0, file.rfind('.'));
        g.dir = dir, g.base = base;
        for (const std::string &c : {dir + "/covers/" + base + ".png", dir + "/covers/" + base + ".jpg", dir + "/" + file + ".png",
                                     dir + "/" + file + ".jpg"})  // (the app's covers, or BreRun's own beside the dump: game.nsp.jpg)
            if (is_file(c)) {
                g.art = c;
                break;
            }
        s.items.push_back(std::move(g));
    };
    auto scan = [&](const std::string &here, const std::string &usb_id) {
        const std::vector<std::string> discs = in_playlists(here);
        if (DIR *d = opendir(here.c_str())) {
            std::vector<std::string> names;
            while (dirent *e = readdir(d)) names.push_back(e->d_name);
            closedir(d);
            for (const std::string &n : names) add(n, here, usb_id, nullptr, discs);
        }
    };
    scan(dir, "");
    if (!g_usb.empty()) scan(g_usb + rel, g_usb_id);  // (the drive there)
    for (const UsbDrive &u : g_drives)  // (the drives not there: their games as they were seen, still shown)
        if (u.id != g_usb_id || g_usb.empty())
            for (const std::vector<std::string> &files : u.games)
                if (!files.empty() && files[0].size() > rel.size() + 1 && !files[0].compare(0, rel.size() + 1, rel + "/") &&
                    files[0].find('/', rel.size() + 1) == std::string::npos)
                    add(files[0].substr(rel.size() + 1), "usb:" + rel, u.id, &files, {});
    if (dumps) {  // (the dumps in N Launcher if Réglages chose it: cores.txt's line)
        const std::string chosen = core_override(root, s.id);
        if (const Alt *alt = alt_of(chosen); alt && is_file(chosen)) {
            s.core = chosen;
            for (Item &g : s.items) {
                g.nro = s.core, g.detail = std::string(L("s'ouvre dans ")) + alt->name + L(", où tu choisis le jeu");
                g.direct = !direct_start(root, s.id, g.nro, g.dump, "", false).nro.empty();
                if (g.direct)
                    g.detail = std::string(L("A : lancé directement par ")) + alt->name + L("  ·  A + X : son menu");
            }
            return;
        }
    }
    if (const App *app = app_of(s.id)) {
        s.core.clear();
        for (const char *p : app->paths)
            if (s.core.empty() && is_file(root + p)) s.core = root + p;
        if (s.core.empty())
            s.core_note = std::string(app->name) + L(" n'est pas sur la carte : l'app PC l'installe (Consoles rétro → ") + s.name + L(" → Installer ") +
                          app->install + ").";
        for (Item &g : s.items) {
            g.nro = s.core;
            if (dumps && !s.core.empty())
                g.detail = std::string(L("s'ouvre dans ")) +
                           (s.core.find("nx2-brerun-sw1") != std::string::npos ? L("NX2 BreRun SW1") : !strcmp(s.id, "switch2") ? L("NX2 BreRun SW2") : "NX2 BreRun") +
                           L(", où tu choisis le jeu");
        }
        return;
    }
    // the emulator: cores.txt's, else the first of the list that is on the card
    s.core.clear();
    const std::string chosen = core_override(root, s.id);
    if (!chosen.empty()) {
        if (is_file(chosen)) s.core = chosen;
        else s.core_note = L("cores.txt nomme ") + chosen + L(", absent de la carte.");
    }
    for (const char *c : s.cores) {
        if (!s.core.empty()) break;
        const std::string p = root + "/retroarch/cores/" + c + "_libretro_libnx.nro";
        if (is_file(p)) s.core = p;
    }
    if (s.core.empty() && s.core_note.empty())
        s.core_note = std::string(L("Émulateur absent (")) + s.cores[0] + L(") : dans l'app PC, « Vérifier les émulateurs » le met sur la carte, sans Internet ici.");
    const Alt *alt = alt_of(s.core);
    for (Item &g : s.items) {
        g.nro = s.core;
        if (alt && !alt->takes_game) g.detail = std::string(L("s'ouvre dans ")) + alt->name + L(", où tu choisis le jeu");
    }
}

// M.U.G.E.N: one entry, Mugen-NX2 opened (how many characters and stages its folder has, said)
void find_mugen(const std::string &root, System &s) {
    const App *app = app_of(s.id);
    std::string nro;
    for (const char *p : app->paths)
        if (nro.empty() && is_file(root + p)) nro = root + p;
    if (nro.empty()) return;  // (not on the card: no tab)
    auto count = [&](const std::string &dir, bool dirs, const char *ext) {
        int n = 0;
        if (DIR *d = opendir(dir.c_str())) {
            while (dirent *e = readdir(d)) {
                const std::string f = e->d_name;
                if (f.empty() || f[0] == '.') continue;
                if (dirs ? e->d_type == DT_DIR : lower(f).size() > 4 && lower(f).compare(f.size() - 4, 4, ext) == 0) n++;
            }
            closedir(d);
        }
        return n;
    };
    const std::string dir = root + "/switch/Mugen-NX2";
    const int chars = count(dir + "/chars", true, ""), stages = count(dir + "/stages", false, ".def");
    Item g;
    g.key = "mugen";
    g.title = "M.U.G.E.N";
    g.detail = chars || stages ? std::to_string(chars) + L(" personnage(s), ") + std::to_string(stages) + L(" décor(s)")
                               : L("pas encore de personnages : l'app PC met tes packs (chars/, stages/…)");
    g.nro = nro;
    for (const char *c : {"/icon.jpg", "/icon.png", "/cover.jpg", "/cover.png"})
        if (g.art.empty() && is_file(dir + c)) g.art = dir + c;
    s.core = nro;
    s.items.push_back(std::move(g));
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
        g.title = L("Installer ") + std::to_string(waiting) + (waiting > 1 ? L(" jeux") : L(" jeu"));
        g.detail = L("Vita3K s'ouvre : Fichiers → switch/vita3k/install → le jeu → Installer");
        s.items.push_back(std::move(g));
    }
    const App *app = app_of(s.id);
    s.core.clear();
    for (const char *p : app->paths)
        if (s.core.empty() && is_file(root + p)) s.core = root + p;
    if (s.core.empty())
        s.core_note = std::string(app->name) + L(" n'est pas sur la carte : l'app PC l'installe (Consoles rétro → ") + s.name + L(" → Installer ") +
                      app->install + ").";
    for (Item &g : s.items) g.nro = s.core;
}

// the plain boxes made so far, by their game's address (find_all drops them: a new list may put another game there)
std::vector<std::pair<const Item *, std::vector<uint32_t>>> boxes;
std::vector<std::pair<const Item *, std::vector<uint32_t>>> cases;  // (the shelf's and the grid's cases, made once a game)
std::vector<std::pair<const Item *, std::vector<uint32_t>>> carts;  // (« Cartouches »: those made for games Skraper gave none)
// the games whose pictures are loaded, the oldest first: past kLoadedMax, the oldest's are let go (made again if it's shown again), so
// going through a big library doesn't fill the memory (each a few hundred kilobytes). Their addresses: forgotten when the lists are
// made again (find_consoles: the games are new ones there)
std::deque<Item *> loaded;
constexpr size_t kLoadedMax = 48;
void clear_cases() { cases.clear(), carts.clear(), loaded.clear(); }
void note_loaded(Item &g) {
    if (std::find(loaded.begin(), loaded.end(), &g) != loaded.end()) return;
    loaded.push_back(&g);
    while (loaded.size() > kLoadedMax) {
        Item *old = loaded.front();
        loaded.pop_front();
        old->cover = {}, old->cw = old->ch = 0, old->art_tried = false;
        old->spine = {}, old->support = {}, old->logo = {}, old->ex_tried = old->support_tried = false;
        // (its case and cartridge, made from its cover: made again too)
        cases.erase(std::remove_if(cases.begin(), cases.end(), [&](auto &c) { return c.first == old; }), cases.end());
        carts.erase(std::remove_if(carts.begin(), carts.end(), [&](auto &c) { return c.first == old; }), carts.end());
    }
}

// a game's file of what Skraper gave (« Images de Skraper », below)
std::string media(const Item &g, const char *kind, const char *ext) { return g.dir.empty() ? "" : g.dir + "/" + kind + "/" + g.base + ext; }

struct Info {
    std::string name, year, genre, players, developer, publisher, desc;
    int rating = -1;  // (0..100)
    bool any = false;
};

Info read_info(const Item &g, bool with_desc) {
    Info i;
    FILE *f = g.dir.empty() ? nullptr : fopen(media(g, "info", ".txt").c_str(), "rb");
    if (!f) return i;
    char buf[1024];
    bool in_desc = false;
    while (fgets(buf, sizeof buf, f)) {
        std::string l = buf;
        if (in_desc) {
            i.desc += l;
            continue;
        }
        while (!l.empty() && (l.back() == '\n' || l.back() == '\r')) l.pop_back();
        if (l == "desc") {
            if (!with_desc) break;
            in_desc = true;
            continue;
        }
        const size_t eq = l.find('=');
        if (eq == std::string::npos) continue;
        const std::string k = l.substr(0, eq), v = l.substr(eq + 1);
        if (k == "name") i.name = v;
        else if (k == "year") i.year = v;
        else if (k == "genre") i.genre = v;
        else if (k == "players") i.players = v;
        else if (k == "developer") i.developer = v;
        else if (k == "publisher") i.publisher = v;
        else if (k == "rating") i.rating = atoi(v.c_str());
    }
    fclose(f);
    while (!i.desc.empty() && (i.desc.back() == '\n' || i.desc.back() == '\r' || i.desc.back() == ' ')) i.desc.pop_back();
    i.any = true;
    return i;
}

void read_meta(const Item &g) {
    if (g.meta_tried) return;
    g.meta_tried = true;
    const Info i = read_info(g, false);
    g.year = i.year, g.genre = i.genre;
}

// the games' order: by name, or (« Réglages ») by year, Skraper's (those without a year last, by name)
bool sort_by_year = false;
bool game_order(const Item &a, const Item &b) {
    if (sort_by_year) {
        read_meta(a), read_meta(b);
        if (a.year.empty() != b.year.empty()) return b.year.empty();
        if (a.year != b.year) return a.year < b.year;
    }
    return lower(a.title) < lower(b.title);
}

// The ports the PC app put on the card besides those above, listed by it in /retro-switch/launcher/ports.txt as it puts them there:
// a line each, id|game|program|its .nro|what must be there for the game to be ready ("" nothing)|what it needs, said when it isn't.
// Each opens alone (it finds the game's files itself)
struct Listed {
    std::string id, title, program, nro, data, needs;
};
std::vector<Listed> listed_ports(const std::string &root) {
    std::vector<Listed> out;
    FILE *f = fopen((root + "/retro-switch/launcher/ports.txt").c_str(), "rb");
    if (!f) return out;
    char line[1024];
    while (fgets(line, sizeof line, f)) {
        std::vector<std::string> w(1);
        for (char *c = line; *c && *c != '\n' && *c != '\r'; c++) {
            if (*c == '|') w.emplace_back();
            else w.back() += *c;
        }
        if (w.size() < 4 || w[0].empty() || w[3].empty() || w[3][0] != '/') continue;
        w.resize(6);
        out.push_back({w[0], w[1], w[2], w[3], w[4], w[5]});
    }
    fclose(f);
    return out;
}

// a port's picture, the PC app's (« Image… » on its page): /retro-switch/launcher/ports/<id>.jpg (or .png), "" none
std::string port_art(const std::string &root, const std::string &id) {
    for (const char *e : {".jpg", ".png"}) {
        const std::string c = root + "/retro-switch/launcher/ports/" + id + e;
        if (is_file(c)) return c;
    }
    return "";
}

// The consoles with games on the card (the 3DS always), their games found
// The ports on the card: each its copies of the game beside it (one entry each, the program started on it), or, with none yet, one
// entry that opens it alone (it says what it wants); then those of ports.txt
void find_ports(const std::string &root, System &s) {
    for (const Port &p : ports()) {
        const std::string nro = root + p.nro;
        if (!is_file(nro)) continue;
        System t = s;
        t.id = p.id, t.exts = p.exts, t.items.clear();
        find_roms(root, t);
        const std::string art = port_art(root, p.id);
        for (Item &g : t.items) {
            g.nro = nro, g.detail = std::string(p.title) + " · " + p.program;
            if (g.art.empty()) g.art = art;  // (a copy's own cover first)
        }
        if (t.items.empty()) {
            Item g;
            g.key = p.id;
            g.title = p.title;
            g.detail = std::string(p.program) + L(" : pas encore ton disque, il faut ") + p.needs + L(" (l'app PC le met à côté)");
            g.nro = nro;
            g.art = art;
            t.items.push_back(std::move(g));
        }
        for (Item &g : t.items) s.items.push_back(std::move(g));
        if (s.core.empty()) s.core = nro;
    }
    for (const Listed &p : listed_ports(root)) {
        const std::string nro = root + p.nro;
        if (!is_file(nro)) continue;
        struct stat st;
        // (its data: the folder that holds it when that's not the program's own, else the file alone: what goes to the USB drive)
        std::string moved = p.data;
        if (!p.data.empty()) {
            const std::string up = p.data.substr(0, p.data.rfind('/'));
            if (!up.empty() && up != p.nro.substr(0, p.nro.rfind('/')) && std::count(up.begin(), up.end(), '/') >= 3) moved = up;
        }
        const bool on_card = p.data.empty() || stat((root + p.data).c_str(), &st) == 0;
        bool on_usb = !on_card && !g_usb.empty() && stat((g_usb + p.data).c_str(), &st) == 0;
        std::string usb_id = on_usb ? g_usb_id : "";
        bool absent = false;
        if (!on_card && !on_usb && !p.data.empty())  // (on a drive not there, as it was seen)
            for (const UsbDrive &u : g_drives)
                if (u.id != g_usb_id || g_usb.empty())
                    for (const auto &files : u.games)
                        if (!files.empty() && files[0] == moved && !on_usb) on_usb = absent = true, usb_id = u.id;
        const bool ready = on_card || on_usb;
        Item g;
        g.key = p.id;
        g.on_usb = on_usb, g.usb_id = usb_id, g.usb_absent = absent;
        if (!p.data.empty() && ready) g.files.push_back(moved);
        g.title = p.title;
        g.detail = ready ? p.program : p.program + L(" : pas encore ton jeu, il faut ") + p.needs + L(" (« Ajouter ton jeu… » dans l'app PC)");
        g.nro = nro;
        g.art = port_art(root, p.id);
        s.items.push_back(std::move(g));
        if (s.core.empty()) s.core = nro;
    }
}

void find_consoles(const std::string &root, std::vector<System> &all, const std::string &state) {
    boxes.clear();
    clear_cases();
    all = systems();
    for (System &s : all) {
        s.items.clear();
        s.core_note.clear();
        if (!s.exts) find_3ds(root, s);
        else if (!strcmp(s.id, "vita")) find_vita(root, s);
        else if (!strcmp(s.id, "mugen")) find_mugen(root, s);
        else if (!strcmp(s.id, "ports")) find_ports(root, s);
        else find_roms(root, s);
        for (Item &g : s.items)
            if (g.on_usb) {
                const UsbDrive *u = usb_drive(g.usb_id);
                const std::string drive = std::string(L("sur le disque USB « ")) + (u ? u->name : g.usb_id) + " »";
                g.detail = g.usb_absent ? drive + L(" (pas branché)")
                           : !usb_start(root, g).nro.empty() ? drive + L("  ·  A : lancé depuis le disque  ·  X puis R : le remettre sur la SD")
                                                              : drive + L("  ·  X puis R : le remettre sur la SD");
            }
        const std::string last = read_line(state + "/last_" + s.id + ".txt");
        std::sort(s.items.begin(), s.items.end(), [&](const Item &a, const Item &b) {
            if ((a.key == "~install") != (b.key == "~install")) return b.key == "~install";  // (the Vita's packages to install: last)
            if ((a.key == last) != (b.key == last)) return a.key == last;
            return game_order(a, b);
        });
    }
    all.erase(std::remove_if(all.begin() + 1, all.end(), [](const System &s) { return s.items.empty(); }), all.end());
}

// ---------------------------------------------------------------- collections
// The player's collections, in sdmc:/retro-switch/launcher/collections.txt: a [name] line, then its searches ("cherche = mario": every
// game of every console whose name has the word in it, case and accents aside), the games added by hand ("jeu = nes/Duck Tales.nes":
// the console's folder and the game's key, its ROM's file name) and those taken out of what a search found ("sans = …"). Each is a tab
// after the consoles; « Collections » (B) makes, changes and deletes them. The file can be written on a PC too.
struct Collection {
    std::string name;
    std::vector<std::string> searches, games, without;
    std::vector<std::string> genres;  // (« genre = Plates-formes »: the games whose info, Skraper's, says it)
};

std::vector<Collection> load_collections(const std::string &path) {
    std::vector<Collection> out;
    FILE *f = fopen(path.c_str(), "rb");
    if (!f) return out;
    char buf[1024];
    auto trim = [](std::string t) {
        while (!t.empty() && (std::isspace((unsigned char)t.back()))) t.pop_back();
        size_t i = 0;
        while (i < t.size() && std::isspace((unsigned char)t[i])) i++;
        return t.substr(i);
    };
    while (fgets(buf, sizeof buf, f)) {
        std::string l = trim(buf);
        if (l.size() >= 3 && (unsigned char)l[0] == 0xEF && (unsigned char)l[1] == 0xBB && (unsigned char)l[2] == 0xBF) l = trim(l.substr(3));
        if (l.empty() || l[0] == '#') continue;
        if (l[0] == '[' && l.back() == ']') {
            out.push_back({trim(l.substr(1, l.size() - 2)), {}, {}, {}});
            if (out.back().name.empty()) out.pop_back();
            continue;
        }
        const size_t eq = l.find('=');
        if (eq == std::string::npos || out.empty()) continue;
        const std::string k = lower(trim(l.substr(0, eq))), val = trim(l.substr(eq + 1));
        if (val.empty()) continue;
        if (k == "cherche" || k == "search") out.back().searches.push_back(val);
        else if (k == "jeu" || k == "game") out.back().games.push_back(val);
        else if (k == "sans" || k == "without") out.back().without.push_back(val);
        else if (k == "genre") out.back().genres.push_back(val);
    }
    fclose(f);
    return out;
}

void save_collections(const std::string &path, const std::vector<Collection> &cols) {
    const std::string tmp = path + ".tmp";
    FILE *f = fopen(tmp.c_str(), "wb");
    if (!f) return;
    fprintf(f, "# Retro Switch : les collections du menu. [nom], puis « cherche = mot » (tous les jeux dont le nom l'a),\n"
               "# « jeu = <console>/<fichier> » (un jeu ajouté), « sans = <console>/<fichier> » (un jeu retiré de ce que la recherche trouve),\n"
               "# « genre = Plates-formes » (les jeux de ce genre, d'après les fiches de Skraper).\n");
    for (const Collection &c : cols) {
        fprintf(f, "\n[%s]\n", c.name.c_str());
        for (const std::string &x : c.searches) fprintf(f, "cherche = %s\n", x.c_str());
        for (const std::string &x : c.genres) fprintf(f, "genre = %s\n", x.c_str());
        for (const std::string &x : c.games) fprintf(f, "jeu = %s\n", x.c_str());
        for (const std::string &x : c.without) fprintf(f, "sans = %s\n", x.c_str());
    }
    fclose(f);
    remove(path.c_str());
    rename(tmp.c_str(), path.c_str());
}

// a name as a search reads it: small letters without their accents (UTF-8's Latin ones), anything else a space, one at most between words
std::string plain(const std::string &t) {
    static const char *from[] = {"àáâãäå", "ç", "èéêë", "ìíîï", "ñ", "òóôõöø", "ùúûü", "ýÿ", "æ", "œ"};
    static const char *to[] = {"a", "c", "e", "i", "n", "o", "u", "y", "ae", "oe"};
    std::string o = " ";
    for (size_t i = 0; i < t.size();) {
        const unsigned char c = (unsigned char)t[i];
        if (c < 0x80) {
            o += std::isalnum(c) ? (char)std::tolower(c) : ' ';
            i++;
            continue;
        }
        size_t n = c >= 0xF0 ? 4 : c >= 0xE0 ? 3 : 2;
        n = std::min(n, t.size() - i);
        std::string ch = t.substr(i, n);
        if (n == 2) {  // (a capital: the small one is 0x20 above, in U+00C0-U+00DE)
            const unsigned cp = (unsigned)(c & 0x1F) << 6 | ((unsigned char)t[i + 1] & 0x3F);
            if (cp >= 0xC0 && cp <= 0xDE && cp != 0xD7) {
                const unsigned sm = cp + 0x20;
                ch = std::string{(char)(0xC0 | sm >> 6), (char)(0x80 | (sm & 0x3F))};
            }
            if (cp == 0x152) ch = "œ";
        }
        const char *put = nullptr;
        for (size_t k = 0; k < sizeof from / sizeof *from && !put; k++)
            for (const char *p = from[k]; *p; p += 2)  // (all two bytes long)
                if (!ch.compare(0, 2, p, 2)) put = to[k];
        o += put ? put : ch;
        i += n;
    }
    std::string out;
    for (char ch : o)
        if (ch != ' ' || out.empty() || out.back() != ' ') out += ch;
    if (out.back() != ' ') out += ' ';
    return out;  // (" super mario bros ": a space at each end, so that a search can be a whole word)
}

// a collection's tab's id (console.txt, last_<id>.txt): its name in plain letters, « Pokémon » collection_pokemon
std::string collection_id(const std::string &name) {
    std::string id = "collection_";
    for (char ch : plain(name).substr(1)) id += ch == ' ' ? '_' : ch;
    while (id.back() == '_') id.pop_back();
    return id;
}

bool found_by(const std::string &search, const Item &g) {
    std::string q = plain(search);
    if (q.size() <= 2) return false;
    q = q.substr(1, q.size() - 2);  // (inside a word too: « mario » finds « SuperMario »)
    return plain(g.title).find(q) != std::string::npos;
}

// a genre's games: those whose info (Skraper's gamelist.xml) has the word in its genre (« plates » finds « Plates-formes »)
bool of_genre(const std::string &genre, const Item &g) {
    std::string q = plain(genre);
    if (q.size() <= 2) return false;
    read_meta(g);
    return !g.genre.empty() && plain(g.genre).find(q.substr(1, q.size() - 2)) != std::string::npos;
}

std::string game_ref(const System &s, const Item &g) { return std::string(s.id) + "/" + g.key; }

bool in_collection(const Collection &c, const System &s, const Item &g) {
    if (g.key == "~install") return false;
    const std::string ref = game_ref(s, g);
    if (std::find(c.games.begin(), c.games.end(), ref) != c.games.end()) return true;
    if (std::find(c.without.begin(), c.without.end(), ref) != c.without.end()) return false;
    for (const std::string &q : c.searches)
        if (found_by(q, g)) return true;
    for (const std::string &q : c.genres)
        if (of_genre(q, g)) return true;
    return false;
}

// the collections' tabs again, after the consoles: their games copied from the consoles' (the names kept where the tabs point)
std::deque<std::string> collection_names;
constexpr uint32_t kSearchAccent = ui::rgb(0, 150, 200);
void add_collections(std::vector<System> &all, const std::vector<Collection> &cols, const std::string &state) {
    all.erase(std::remove_if(all.begin(), all.end(), [](const System &s) { return s.collection && !s.search; }), all.end());
    boxes.clear();
    clear_cases();
    collection_names.clear();
    std::vector<System> found;  // (the search's tab stays the last)
    for (auto it = all.begin(); it != all.end();)
        if (it->search) found.push_back(std::move(*it)), it = all.erase(it);
        else ++it;
    const size_t consoles = all.size();
    for (const Collection &c : cols) {
        const std::string id = collection_id(c.name);
        std::string tag;
        for (size_t i = 0, chars = 0; i < c.name.size() && chars < 6; chars++) {
            const unsigned char ch = (unsigned char)c.name[i];
            const size_t n = ch < 0x80 ? 1 : ch >= 0xF0 ? 4 : ch >= 0xE0 ? 3 : 2;
            tag += c.name.substr(i, n);
            i += n;
        }
        for (char &ch : tag) ch = (char)std::toupper((unsigned char)ch);
        collection_names.push_back(id);
        const char *cid = collection_names.back().c_str();
        collection_names.push_back(c.name);
        const char *cname = collection_names.back().c_str();
        collection_names.push_back(tag);
        System col{cid, cname, collection_names.back().c_str(), ui::rgb(232, 170, 20), "", {}};
        col.collection = true;
        for (size_t k = 0; k < consoles; k++) {
            const System &s = all[k];
            for (const Item &g : s.items) {
                if (!in_collection(c, s, g)) continue;
                Item copy = g;
                copy.key = game_ref(s, g);
                copy.sys_id = s.id, copy.sys_tag = s.tag, copy.sys_accent = s.accent, copy.sys_note = s.core_note;
                copy.detail = g.detail.empty() ? std::string(s.name) : std::string(s.name) + " · " + g.detail;
                col.items.push_back(std::move(copy));
            }
        }
        const std::string last = read_line(state + "/last_" + id + ".txt");
        std::stable_sort(col.items.begin(), col.items.end(), [&](const Item &a, const Item &b) {
            if ((a.key == last) != (b.key == last)) return a.key == last;
            return game_order(a, b);
        });
        all.push_back(std::move(col));
    }
    for (System &f : found) all.push_back(std::move(f));
}

// the games a search found (the left stick's click): a tab after the collections, the games of every console whose name has the word,
// as a collection's are; none when the search is empty
std::string search_name;
void add_search(std::vector<System> &all, const std::string &q) {
    boxes.clear();
    clear_cases();
    all.erase(std::remove_if(all.begin(), all.end(), [](const System &s) { return s.search; }), all.end());
    if (q.empty()) return;
    search_name = "« " + q + " »";
    System found{"search", search_name.c_str(), "?", kSearchAccent, "", {}};
    found.collection = found.search = true;
    for (const System &s : all) {
        if (s.collection) continue;
        for (const Item &g : s.items) {
            if (g.key == "~install" || !found_by(q, g)) continue;
            Item copy = g;
            copy.key = game_ref(s, g);
            copy.sys_id = s.id, copy.sys_tag = s.tag, copy.sys_accent = s.accent, copy.sys_note = s.core_note;
            copy.detail = g.detail.empty() ? std::string(s.name) : std::string(s.name) + " · " + g.detail;
            found.items.push_back(std::move(copy));
        }
    }
    std::stable_sort(found.items.begin(), found.items.end(), game_order);
    all.push_back(std::move(found));
}

// The consoles with games on the card (the 3DS always), their games found, then the player's collections
void find_all(const std::string &root, std::vector<System> &all, const std::string &state) {
    g_usb = usbstore::root(), g_usb_id = usbstore::drive_id();
    if (!g_usb.empty() && !g_usb_id.empty()) usb_register(state, g_usb_id, usbstore::drive_label());
    g_drives = usb_drives(state);
    find_consoles(root, all, state);
    auto put = [](const std::string &file, const std::string &text) {
        if (FILE *f = fopen((file + ".part").c_str(), "wb")) {
            fwrite(text.data(), 1, text.size(), f);
            fclose(f);
            remove(file.c_str());
            rename((file + ".part").c_str(), file.c_str());
        }
    };
    if (!g_usb.empty() && !g_usb_id.empty()) {  // (the drive there: its games as seen now, for when it's gone)
        std::string list;
        for (const System &s : all)
            for (const Item &g : s.items)
                if (g.on_usb && g.usb_id == g_usb_id && !g.usb_absent && !g.files.empty()) {
                    for (size_t i = 0; i < g.files.size(); i++) list += (i ? "\t" : "") + g.files[i];
                    list += "\n";
                }
        put(state + "/usb/" + g_usb_id + ".list", list);
        for (UsbDrive &u : g_drives)
            if (u.id == g_usb_id) u.games.clear();  // (the lists show it as scanned)
    }
    if (!g_drives.empty()) {  // (the games on the drives, for the PC app: the first file's path from the root, a tab, the drive's name)
        std::string list;
        for (const UsbDrive &u : usb_drives(state))
            for (const auto &files : u.games) list += files[0] + "\t" + u.name + "\n";
        put(state + "/usb.txt", list);
    }
    add_collections(all, load_collections(state + "/collections.txt"), state);
}

// ---------------------------------------------------------------- pictures with their transparency: the logo, the consoles'
// a picture fitted in bw x bh, its shape kept, averaged down (its transparency too: the colours weighed by it)
Pic fit_pic(const uint32_t *src, int w, int h, int bw, int bh) {
    Pic out;
    if (w < 1 || h < 1) return out;
    const double k = std::min(1.0, std::min((double)bw / w, (double)bh / h));
    out.w = std::max(1, (int)std::lround(w * k)), out.h = std::max(1, (int)std::lround(h * k));
    out.px.assign((size_t)out.w * out.h, 0);
    for (int y = 0; y < out.h; y++)
        for (int x = 0; x < out.w; x++) {
            const int x0 = x * w / out.w, x1 = std::max(x0 + 1, (x + 1) * w / out.w), y0 = y * h / out.h, y1 = std::max(y0 + 1, (y + 1) * h / out.h);
            uint64_t r = 0, g = 0, b = 0, a = 0;
            for (int yy = y0; yy < y1; yy++)
                for (int xx = x0; xx < x1; xx++) {
                    const uint32_t c = src[(size_t)yy * w + xx], ca = c >> 24;
                    r += (c & 255) * ca, g += (c >> 8 & 255) * ca, b += (c >> 16 & 255) * ca, a += ca;
                }
            const uint64_t n = (uint64_t)(x1 - x0) * (y1 - y0);
            out.px[(size_t)y * out.w + x] = a ? ui::rgb((int)(r / a), (int)(g / a), (int)(b / a), (int)(a / n)) : 0;
        }
    return out;
}

Pic load_pic(const std::string &path, int bw, int bh) {
    int w = 0, h = 0, n = 0;
    Pic out;
    if (unsigned char *d = stbi_load(path.c_str(), &w, &h, &n, 4)) {
        out = fit_pic((const uint32_t *)d, w, h, bw, bh);
        stbi_image_free(d);
    }
    return out;
}

// drawn as it is, at x, y, over what's there
void draw_pic(const ui::Canvas &cv, const Pic &p, int x, int y) {
    for (int yy = 0; yy < p.h; yy++) {
        if (y + yy < 0 || y + yy >= cv.h) continue;
        uint32_t *row = cv.row(y + yy);
        for (int xx = 0; xx < p.w; xx++)
            if (x + xx >= 0 && x + xx < cv.w) ui::blend(row[x + xx], p.px[(size_t)yy * p.w + xx]);
    }
}

// the Retro Switch logo (logo_png.h): the Joy-Con with « RETRO SWITCH » beside them, or square, the Joy-Con alone
const Pic &logo(bool square) {
    static Pic p[2];
    static bool tried[2];
    if (!tried[square]) {
        tried[square] = true;
        int w = 0, h = 0, n = 0;
        if (unsigned char *d = square ? stbi_load_from_memory(kLogoSquarePng, (int)sizeof kLogoSquarePng, &w, &h, &n, 4)
                                      : stbi_load_from_memory(kLogoPng, (int)sizeof kLogoPng, &w, &h, &n, 4)) {
            p[square].w = w, p[square].h = h;
            p[square].px.assign((const uint32_t *)d, (const uint32_t *)d + (size_t)w * h);
            stbi_image_free(d);
        }
    }
    return p[square];
}

// ---------------------------------------------------------------- covers
// the screen: the consoles in a column at the left (side_w wide), the games beside them, centred on main_cx
// (the column narrow, its pictures alone: the right stick's click; side_set() changes the three)
constexpr int kSideFull = 320, kSideNarrow = 112;
int side_w = kSideFull, main_cx = kSideFull + (layout::OUT_W - kSideFull) / 2, main_w = layout::OUT_W - kSideFull;
void side_set(int w) { side_w = w, main_cx = w + (layout::OUT_W - w) / 2, main_w = layout::OUT_W - w; }
constexpr int kFlowY = 350, kFlowH = 300, kFlowStep = 110, kFlowSide = 240;

// A cover picture into g.cover, at most kFlowH tall (cover.rgba: "CVR1", width and height, R G B A; else a PNG or JPEG)
// The USB mark: the USB trident, white on the drive's colour, in a square of side n at (x, y) (a game on a USB drive, in its picture's
// corner), its mark (a digit or a letter, Réglages) in the bottom right; dim: the drive isn't there
constexpr uint32_t kUsbBlue = ui::rgb(0, 112, 210);
// (5 x 7 dots: 0-9 then A-Z, a row a byte, its 5 low bits from the left)
const uint8_t kMarkFont[36][7] = {
    {14, 17, 19, 21, 25, 17, 14}, {4, 12, 4, 4, 4, 4, 14},     {14, 17, 1, 2, 4, 8, 31},    {31, 2, 4, 2, 1, 17, 14},
    {2, 6, 10, 18, 31, 2, 2},     {31, 16, 30, 1, 1, 17, 14},  {6, 8, 16, 30, 17, 17, 14},  {31, 1, 2, 4, 8, 8, 8},
    {14, 17, 17, 14, 17, 17, 14}, {14, 17, 17, 15, 1, 2, 12},  {14, 17, 17, 31, 17, 17, 17}, {30, 17, 17, 30, 17, 17, 30},
    {14, 17, 16, 16, 16, 17, 14}, {28, 18, 17, 17, 17, 18, 28}, {31, 16, 16, 30, 16, 16, 31}, {31, 16, 16, 30, 16, 16, 16},
    {14, 17, 16, 23, 17, 17, 15}, {17, 17, 17, 31, 17, 17, 17}, {14, 4, 4, 4, 4, 4, 14},     {7, 2, 2, 2, 2, 18, 12},
    {17, 18, 20, 24, 20, 18, 17}, {16, 16, 16, 16, 16, 16, 31}, {17, 27, 21, 21, 17, 17, 17}, {17, 17, 25, 21, 19, 17, 17},
    {14, 17, 17, 17, 17, 17, 14}, {30, 17, 17, 30, 16, 16, 16}, {14, 17, 17, 17, 21, 18, 13}, {30, 17, 17, 30, 20, 18, 17},
    {15, 16, 16, 14, 1, 1, 30},   {31, 4, 4, 4, 4, 4, 4},      {17, 17, 17, 17, 17, 17, 14}, {17, 17, 17, 17, 17, 10, 4},
    {17, 17, 17, 21, 21, 21, 10}, {17, 17, 10, 4, 10, 17, 17}, {17, 17, 10, 4, 4, 4, 4},    {31, 1, 2, 4, 8, 16, 31}};
void usb_mark(const ui::Canvas &c, int x, int y, int n, uint32_t colour = kUsbBlue, char mark = 0, bool dim = false) {
    if (n < 12 || x < 0 || y < 0 || x + n > c.w || y + n > c.h) return;
    const uint32_t w = dim ? ui::rgb(190, 190, 195) : ui::rgb(255, 255, 255);
    if (dim) colour = ui::rgb(((colour & 255) + 2 * 90) / 3, ((colour >> 8 & 255) + 2 * 90) / 3, ((colour >> 16 & 255) + 2 * 96) / 3);
    ui::round_rect(c, x, y, n, n, n / 5, w);
    ui::round_rect(c, x + n / 16 + 1, y + n / 16 + 1, n - 2 * (n / 16 + 1), n - 2 * (n / 16 + 1), n / 6, colour);
    const int t = std::max(2, n / 12), cy = y + n / 2;  // (the stem, across)
    const int x0 = x + n * 22 / 100, x1 = x + n * 74 / 100;
    ui::fill(c, x0, cy - t / 2, x1 - x0, t, w);
    const int dot = std::max(4, n * 16 / 100);  // (its round end, on the left)
    ui::round_rect(c, x0 - dot / 2, cy - dot / 2, dot, dot, dot / 2, w);
    for (int k = 0; k < n * 14 / 100; k++)  // (its arrow, on the right)
        ui::fill(c, x1 + k, cy - (n * 12 / 100 - k * 12 / 14), 1, std::max(1, 2 * (n * 12 / 100 - k * 12 / 14)), w);
    const int a = x + n * 38 / 100, up = y + n * 30 / 100, b = x + n * 56 / 100;  // (the branch above: a ring at its end)
    ui::fill(c, a, up, t, cy - up, w);
    ui::fill(c, a, up, b - a, t, w);
    ui::round_rect(c, b - 1, up - dot / 2 + t / 2, dot, dot, dot / 2, w);
    const int a2 = x + n * 30 / 100, down = y + n * 70 / 100, b2 = x + n * 50 / 100;  // (the branch below: a square at its end)
    ui::fill(c, a2, cy, t, down - cy, w);
    ui::fill(c, a2, down - t, b2 - a2, t, w);
    ui::fill(c, b2, down - t / 2 - dot / 2, dot, dot, w);
    const int g = mark >= '0' && mark <= '9' ? mark - '0' : mark >= 'A' && mark <= 'Z' ? mark - 'A' + 10 : -1;
    if (g >= 0) {  // (its mark: a white tile in the corner, the sign in the drive's colour)
        const int d = std::max(1, n / 18), tw = 5 * d + 2 * d, th = 7 * d + 2 * d, tx = x + n - tw - n / 14, ty = y + n - th - n / 14;
        ui::round_rect(c, tx, ty, tw, th, d, w);
        for (int row = 0; row < 7; row++)
            for (int col = 0; col < 5; col++)
                if (kMarkFont[g][row] >> (4 - col) & 1) ui::fill(c, tx + d + col * d, ty + d + row * d, d, d, colour);
    }
}
// a game's drive: its colour and mark
void drive_look(const std::string &id, uint32_t &colour, char &mark) {
    colour = kUsbBlue, mark = 0;
    if (const UsbDrive *u = usb_drive(id)) colour = u->rgb(), mark = u->mark.empty() ? 0 : u->mark[0];
}
// the mark of a game's drive in the top right corner of a picture (w x h pixels)
void stamp_usb(uint32_t *px, int w, int h, const Item &g) {
    const int n = std::clamp(std::min(w, h) / 4, 14, 64), m = std::max(3, n / 6);
    uint32_t colour;
    char mark;
    drive_look(g.usb_id, colour, mark);
    usb_mark({px, w, h, w}, w - n - m, m, n, colour, mark, g.usb_absent);
}

void load_art(Item &g) {
    if (g.art_tried) return;
    g.art_tried = true;
    if (g.art.empty()) return;
    note_loaded(g);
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
    if (g.on_usb) stamp_usb(g.cover.data(), tw, th, g);
}

// ---------------------------------------------------------------- what Skraper gave (the PC app's app/extras.py, « Images de Skraper »)
// Beside the ROMs, named after each: spines/ backs/ shots/ titles/ (.jpg), supports/ logos/ (.png, their transparency), info/<ROM>.txt
// (gamelist.xml's: key=value lines, then « desc » and the summary), notices/<ROM>/001.jpg… (the manual's pages, « done »: how many).

void load_extras(Item &g) {
    if (g.ex_tried) return;
    g.ex_tried = true;
    if (g.dir.empty()) return;
    note_loaded(g);
    g.spine = load_pic(media(g, "spines", ".jpg"), 120, kFlowH);
    g.logo = load_pic(media(g, "logos", ".png"), 380, 64);
}

// the manual's pages on the card (notices/<ROM>/done: "<the PDF's date> <pages>"), 0 none
int manual_pages(const Item &g) {
    if (g.dir.empty()) return 0;
    const std::string dir = g.dir + "/notices/" + g.base;
    const std::string done = read_line(dir + "/done");
    const size_t sp = done.find(' ');
    if (sp != std::string::npos && atoi(done.c_str() + sp + 1) > 0) return atoi(done.c_str() + sp + 1);
    // (no « done », an older app's sending: its pages counted, 001.jpg, 002.jpg… while they're there)
    int n = 0;
    char name[16];
    for (;; n++) {
        snprintf(name, sizeof name, "/%03d.jpg", n + 1);
        if (!is_file(dir + name)) break;
    }
    return n;
}

// ---------------------------------------------------------------- drawing
constexpr uint32_t kGround = ui::rgb(40, 42, 48), kGroundLow = ui::rgb(24, 25, 29), kAccent = ui::rgb(0, 195, 227), kText = ui::rgb(255, 255, 255),
                   kDim = ui::rgb(170, 170, 180), kTile = ui::rgb(66, 68, 76), kBar = ui::rgb(32, 33, 38), kBadge = ui::rgb(235, 235, 240),
                   kWarn = ui::rgb(255, 196, 0);
constexpr int kTileSize = 240, kGap = 28, kRowY = 210, kTabsY = 100, kTabH = 44;

int hint_badge(ui::Font &f, const char *button) { return std::max(32, f.width(button, 19) + 16); }

int hint(const ui::Canvas &cv, ui::Font &f, int x, int y, const char *button, const char *what) {
    const int d = hint_badge(f, button);
    ui::round_rect(cv, x, y, d, 32, 16, kBadge);
    f.draw_centred(cv, button, x + d / 2, y + 5, 19, kGround);
    return f.draw(cv, what, x + d + 10, y + 4, 22, kText) + 30;
}

// the buttons' hints, right-aligned against `right`, all of them between `left` and it: when they don't fit, closer together, then in
// smaller letters
void draw_hints(const ui::Canvas &cv, ui::Font &f, const std::vector<std::pair<const char *, std::string>> &hints, int y, int left,
                int right) {
    int px = 22, gap = 30, total = 0;
    for (const int try_px : {22, 20, 18, 16})
        for (const int try_gap : {30, 22, 16, 12}) {
            total = 0;
            for (const auto &h : hints) total += hint_badge(f, h.first) + 8 + f.width(h.second, try_px) + try_gap;
            total -= try_gap;
            px = try_px, gap = try_gap;
            if (total <= right - left) goto fits;
        }
fits:
    int x = std::max(left, right - total);
    for (const auto &h : hints) {
        const int d = hint_badge(f, h.first);
        ui::round_rect(cv, x, y, d, 32, 16, kBadge);
        f.draw_centred(cv, h.first, x + d / 2, y + 5, 19, kGround);
        x = f.draw(cv, h.second, x + d + 8, y + 4 + (22 - px) / 2, px, kText) + gap;
    }
}

// a game's name under its cover: its logo (Skraper's) if it has one, else its title; its detail below
void draw_name(const ui::Canvas &cv, ui::Font &f, Item &g, int y, int px, int detail_px) {
    load_extras(g);
    int dy = y + px + 10;
    if (g.logo.w) {
        draw_pic(cv, g.logo, main_cx - g.logo.w / 2, y - 12 + (64 - g.logo.h) / 2);
        dy = y + 56;
    } else {
        f.draw_centred(cv, g.title, main_cx, y, px, kText, main_w - 80);
    }
    if (!g.detail.empty()) f.draw_centred(cv, g.detail, main_cx, dy, detail_px, kDim, main_w - 80);
}

// a box for a game without a cover: its icon (3DS) or the console's tag on a card of the console's colour, its name below
std::vector<uint32_t> plain_box(const Item &g, const System &s, ui::Font &f, int &w, int &h) {
    w = 300, h = 330;
    std::vector<uint32_t> px((size_t)w * h, kTile | 0xFF000000u);
    const ui::Canvas c{px.data(), w, h, w};
    ui::fill(c, 0, 0, w, 10, g.sys_tag ? g.sys_accent : s.accent);  // (in a collection: the game's own console's)
    if (!g.icon.empty()) ui::image(c, g.icon.data(), 48, 48, {54, 46, 192, 192}, false);
    else f.draw_centred(c, g.sys_tag ? g.sys_tag : s.tag, w / 2, 96, 64, kDim);
    if (g.icon.empty()) f.draw_centred(c, g.title, w / 2, 250, 22, kText, w - 30);
    if (g.on_usb) stamp_usb(px.data(), w, h, g);
    return px;
}

// A cover turned about its upright axis: column x of [x0, x1) shows the picture's column t of the way across, between heights h0 at x0 and
// h1 at x1, centred on kFlowY; below it the same upside down, fading out. shade: 256 as it is, less darker. alpha: the picture's
// transparency kept (a cartridge's outline), else drawn whole.
void draw_turned(const ui::Canvas &cv, const uint32_t *src, int sw, int sh, float x0, float x1, float h0, float h1, int shade,
                 bool alpha = false) {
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
            const uint32_t a = c >> 24;
            if (shade < 256) {
                const uint32_t rb = ((c & 0x00FF00FFu) * shade >> 8) & 0x00FF00FFu, g = ((c & 0x0000FF00u) * shade >> 8) & 0x0000FF00u;
                c = rb | g;
            }
            if (!alpha) cv.row(y)[x] = c | 0xFF000000u;
            else if (a) ui::blend(cv.row(y)[x], (c & 0xFFFFFFu) | 0xFF000000u, (int)a);
        }
        const int rh = ih / 4;  // the reflection: a quarter of the height, from a third of the brightness to nothing
        for (int k = 0; k < rh; k++) {
            const int y = bottom + k;
            if (y < 0 || y >= cv.h) continue;
            const uint32_t c = src[(size_t)((ih - 1 - k) * sh / ih) * sw + sx];
            ui::blend(cv.row(y)[x], c | 0xFF000000u, 80 * (rh - k) / rh * shade / 256 * (alpha ? (int)(c >> 24) : 255) / 255);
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
    const float cx = main_cx + s * (near * kFlowSide + std::max(0.0f, ad - 1) * kFlowStep);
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

int tile_x(int i, float scroll) { return (int)std::lround(side_w + 40 + i * (kTileSize + kGap) - scroll); }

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
    draw_name(cv, f, s.items[sel], kFlowY + kFlowH / 2 + 46, 30, 22);
}

// ---------------------------------------------------------------- the shelf and the grid: the games in their cases
// A case: a plastic box, a band of its console's colour along its top with the console's tag, the whole cover in it, made once a game.
// The case takes the cover's shape (a tall European box, a wide American one: nothing cut); the shelf turns them as the covers' flow
// does, their spine on the side seen, the grid shows them flat, ten a page.
constexpr int kCaseW = 210, kCaseH = 300, kCaseBand = 30;  // (kCaseW: a case with no cover)
constexpr int kCaseIn = kCaseH - kCaseBand - 4 - 7, kCaseMinW = 120, kCaseMaxW = 460;  // the cover's height in it; its width's bounds
constexpr uint32_t kCasePlastic = ui::rgb(30, 31, 36), kCaseEdge = ui::rgb(78, 80, 90);

// src (sw x sh) into the canvas's rectangle, all of it, its shape kept (centred: the plastic around it if the shapes differ)
void fit_whole(const ui::Canvas &c, const uint32_t *src, int sw, int sh, int x, int y, int w, int h) {
    const double k = std::min((double)w / sw, (double)h / sh);
    const int dw = std::max(1, (int)std::lround(sw * k)), dh = std::max(1, (int)std::lround(sh * k));
    x += (w - dw) / 2, y += (h - dh) / 2;
    for (int yy = 0; yy < dh; yy++) {
        // (each pixel the mean of the source's under it: the covers come larger than the case, a plain pick would shimmer)
        const double y0 = yy / k, y1 = (yy + 1) / k;
        uint32_t *row = c.row(y + yy) + x;
        for (int xx = 0; xx < dw; xx++) {
            const double x0 = xx / k, x1 = (xx + 1) / k;
            const int a0 = std::min(sw - 1, (int)x0), a1 = std::clamp((int)std::ceil(x1), a0 + 1, sw);
            const int b0 = std::min(sh - 1, (int)y0), b1 = std::clamp((int)std::ceil(y1), b0 + 1, sh);
            uint32_t r = 0, gr = 0, b = 0, n = 0;
            for (int sy = b0; sy < b1; sy++)
                for (int sx = a0; sx < a1; sx++) {
                    const uint32_t p = src[(size_t)sy * sw + sx];
                    r += p >> 16 & 255, gr += p >> 8 & 255, b += p & 255, n++;
                }
            row[xx] = 0xFF000000u | (r / n) << 16 | (gr / n) << 8 | (b / n);
        }
    }
}

// a case's width: the cover's shape at the case's height (kCaseW with no cover)
int case_width(Item &g) {
    load_art(g);
    if (g.cover.empty()) return kCaseW;
    return std::clamp((int)std::lround((double)kCaseIn * g.cw / g.ch), kCaseMinW, kCaseMaxW) + 14;
}

const uint32_t *case_pic(Item &g, const System &s, ui::Font &f, int &w) {
    for (auto &[k, v] : cases)
        if (k == &g) {
            w = (int)(v.size() / kCaseH);
            return v.data();
        }
    if (cases.size() > 48) cases.clear();
    const int cw_all = w = case_width(g);  // (this case's width)
    std::vector<uint32_t> px((size_t)cw_all * kCaseH, kCasePlastic | 0xFF000000u);
    const ui::Canvas c{px.data(), cw_all, kCaseH, cw_all};
    const uint32_t accent = g.sys_tag ? g.sys_accent : s.accent;
    ui::fill(c, 0, 0, cw_all, 3, kCaseEdge), ui::fill(c, 0, kCaseH - 3, cw_all, 3, kCaseEdge);
    ui::fill(c, 0, 0, 3, kCaseH, kCaseEdge), ui::fill(c, cw_all - 3, 0, 3, kCaseH, kCaseEdge);
    ui::fill(c, 7, 7, cw_all - 14, kCaseBand - 6, accent);
    f.draw(c, g.sys_tag ? g.sys_tag : s.tag, 14, 9, 19, kText, cw_all - 28);
    const int cx = 7, cy = kCaseBand + 4, cw = cw_all - 14, ch = kCaseH - cy - 7;
    if (!g.cover.empty()) {
        fit_whole(c, g.cover.data(), g.cw, g.ch, cx, cy, cw, ch);
    } else {
        ui::fill(c, cx, cy, cw, ch, kTile);
        if (!g.icon.empty()) ui::image(c, g.icon.data(), 48, 48, {cx + (cw - 144) / 2, cy + 30, 144, 144}, false);
        else f.draw_centred(c, g.sys_tag ? g.sys_tag : s.tag, cw_all / 2, cy + 60, 52, kDim, cw - 10);
        f.draw_centred(c, g.title, cw_all / 2, cy + ch - 60, 20, kText, cw - 16);
    }
    for (int y = 0; y < kCaseH; y++)  // (the plastic's sheen: a light line down the left of the cover)
        for (int x = 0; x < 3; x++) ui::blend(c.row(y)[cx + 6 + x], ui::rgb(255, 255, 255, 40));
    if (g.on_usb && g.cover.empty()) {  // (a cover has it already)
        uint32_t colour;
        char mark;
        drive_look(g.usb_id, colour, mark);
        usb_mark(c, cw_all - 7 - 48 - 6, cy + 6, 48, colour, mark, g.usb_absent);
    }
    cases.emplace_back(&g, std::move(px));
    return cases.back().second.data();
}

void draw_shelf(const ui::Canvas &cv, ui::Font &f, System &s, float pos, int sel) {
    static uint32_t spine[2 * kCaseH];  // (the spine: the case's plastic, an edge each side)
    if (!spine[0])
        for (int y = 0; y < kCaseH; y++) spine[2 * y] = ui::rgb(18, 19, 22), spine[2 * y + 1] = ui::rgb(52, 54, 62);
    std::vector<int> order(s.items.size());
    for (size_t i = 0; i < order.size(); i++) order[i] = (int)i;
    std::sort(order.begin(), order.end(), [&](int a, int b) { return std::fabs(a - pos) > std::fabs(b - pos); });
    for (int i : order) {
        const float d = i - pos;
        if (std::fabs(d) > 6) continue;
        int w;
        const uint32_t *pic = case_pic(s.items[i], s, f, w);
        const Placed p = place(d, (float)w / kCaseH);
        // the spine seen: on the outer side, as the case turns; Skraper's picture of it if it gave one (its real width), else plastic
        Item &g = s.items[i];
        load_extras(g);
        const Pic &real = g.spine;
        const float thick = real.w ? std::clamp((float)real.w * kCaseH / real.h, 10.0f, 46.0f) : 22.0f;
        const float depth = thick * std::min(std::fabs(d), 1.0f);
        const uint32_t *sp = real.w ? real.px.data() : spine;
        const int spw = real.w ? real.w : 2, sph = real.w ? real.h : kCaseH;
        if (d < -0.02f) draw_turned(cv, sp, spw, sph, p.x0 - depth, p.x0, p.h0 * 0.97f, p.h0, p.shade * 3 / 4);
        if (d > 0.02f) draw_turned(cv, sp, spw, sph, p.x1, p.x1 + depth, p.h1, p.h1 * 0.97f, p.shade * 3 / 4);
        draw_turned(cv, pic, w, kCaseH, p.x0, p.x1, p.h0, p.h1, p.shade);
    }
    draw_name(cv, f, s.items[sel], kFlowY + kFlowH / 2 + 46, 30, 22);
}

int shelf_hit(System &s, float pos, int x, int y) {
    if (y < kFlowY - kFlowH / 2 || y > kFlowY + kFlowH / 2) return -1;
    int best = -1;
    float best_d = 1e9f;
    for (int i = 0; i < (int)s.items.size(); i++) {
        const float d = i - pos;
        if (std::fabs(d) > 6) continue;
        const Placed p = place(d, (float)case_width(s.items[i]) / kCaseH);
        if (x >= std::min(p.x0, p.x1) && x < std::max(p.x0, p.x1) && std::fabs(d) < best_d) best = i, best_d = std::fabs(d);
    }
    return best;
}

// the grid: 5 cases by 2, a page of ten (L R up down: the next page)
constexpr int kGridCols = 5, kGridRows = 2, kGridW = 168, kGridH = 194, kGridGap = 16, kGridTop = 126;  // (a cell: a tall case or a wide one)
layout::Rect grid_cell(int k) {  // k: 0..9 on the page
    const int total = kGridCols * kGridW + (kGridCols - 1) * kGridGap, x0 = main_cx - total / 2;
    return {x0 + (k % kGridCols) * (kGridW + kGridGap), kGridTop + (k / kGridCols) * (kGridH + kGridGap), kGridW, kGridH};
}

void draw_grid(const ui::Canvas &cv, ui::Font &f, System &s, int sel) {
    const int per = kGridCols * kGridRows, page = sel / per, pages = ((int)s.items.size() + per - 1) / per;
    for (int k = 0; k < per; k++) {
        const int i = page * per + k;
        if (i >= (int)s.items.size()) break;
        const layout::Rect cell = grid_cell(k);
        int w;
        const uint32_t *pic = case_pic(s.items[i], s, f, w);
        // (the case in its cell, its shape kept: a wide one lower, all standing on the same line)
        const double z = std::min((double)cell.w / w, (double)cell.h / kCaseH);
        const int rw = (int)std::lround(w * z), rh = (int)std::lround(kCaseH * z);
        const layout::Rect r{cell.x + (cell.w - rw) / 2, cell.y + cell.h - rh, rw, rh};
        if (i == sel) ui::round_rect(cv, r.x - 8, r.y - 8, r.w + 16, r.h + 16, 12, s.items[i].sys_tag ? s.items[i].sys_accent : s.accent);
        ui::image(cv, pic, w, kCaseH, r, true);
        if (i != sel)  // (the others a little darker)
            for (int y = r.y; y < r.y + r.h; y++)
                for (int x = r.x; x < r.x + r.w; x++) ui::blend(cv.row(y)[x], ui::rgb(0, 0, 0, 70));
    }
    if (pages > 1) {
        char pg[32];
        snprintf(pg, sizeof pg, "page %d / %d", page + 1, pages);
        f.draw_centred(cv, pg, main_cx, kGridTop + kGridRows * (kGridH + kGridGap) - 8, 17, kDim);
    }
    draw_name(cv, f, s.items[sel], kGridTop + kGridRows * (kGridH + kGridGap) + 16, 28, 20);
}

int grid_hit(System &s, int sel, int x, int y) {
    const int per = kGridCols * kGridRows, page = sel / per;
    for (int k = 0; k < per && page * per + k < (int)s.items.size(); k++)
        if (grid_cell(k).contains(x, y)) return page * per + k;
    return -1;
}

// ---------------------------------------------------------------- « Cartouches »: each game's cartridge or disc (Skraper's picture of
// it, its outline kept), else one made: a grey cartridge, the cover on its label; turned as the covers' flow turns them
constexpr int kCartW = 250, kCartH = 300;

const uint32_t *cart_pic(Item &g, const System &s, ui::Font &f, int &w, int &h) {
    load_extras(g);
    if (!g.support_tried) {
        g.support_tried = true, g.support = load_pic(media(g, "supports", ".png"), 420, kFlowH);
        if (g.support.w && g.on_usb) stamp_usb(g.support.px.data(), g.support.w, g.support.h, g);
    }
    if (g.support.w) {
        w = g.support.w, h = g.support.h;
        return g.support.px.data();
    }
    w = kCartW, h = kCartH;
    for (auto &[k, v] : carts)
        if (k == &g) return v.data();
    if (carts.size() > 48) carts.clear();
    std::vector<uint32_t> px((size_t)kCartW * kCartH, 0);
    const ui::Canvas c{px.data(), kCartW, kCartH, kCartW};
    const uint32_t body = ui::rgb(176, 178, 184), shade = ui::rgb(138, 140, 148), accent = g.sys_tag ? g.sys_accent : s.accent;
    ui::round_rect(c, 0, 0, kCartW, kCartH, 18, body);
    ui::fill(c, 0, 0, kCartW, 22, shade);  // (its top, with its grip)
    for (int k = 0; k < 7; k++) ui::fill(c, 22, 30 + k * 7, kCartW - 44, 3, shade);
    const int lx = 22, ly = 84, lw = kCartW - 44, lh = 168;
    ui::fill(c, lx - 3, ly - 3, lw + 6, lh + 6, accent);
    ui::fill(c, lx, ly, lw, lh, ui::rgb(16, 16, 20));
    load_art(g);
    if (!g.cover.empty()) fit_whole(c, g.cover.data(), g.cw, g.ch, lx, ly, lw, lh);
    else f.draw_centred(c, g.title, kCartW / 2, ly + lh / 2 - 12, 20, kText, lw - 12);
    f.draw_centred(c, g.sys_tag ? g.sys_tag : s.tag, kCartW / 2, ly + lh + 12, 18, ui::rgb(90, 92, 100), lw);
    if (g.on_usb && g.cover.empty()) {
        uint32_t colour;
        char mark;
        drive_look(g.usb_id, colour, mark);
        usb_mark(c, kCartW - 22 - 44, 30, 40, colour, mark, g.usb_absent);
    }
    carts.emplace_back(&g, std::move(px));
    return carts.back().second.data();
}

void draw_carts(const ui::Canvas &cv, ui::Font &f, System &s, float pos, int sel) {
    std::vector<int> order(s.items.size());
    for (size_t i = 0; i < order.size(); i++) order[i] = (int)i;
    std::sort(order.begin(), order.end(), [&](int a, int b) { return std::fabs(a - pos) > std::fabs(b - pos); });
    for (int i : order) {
        const float d = i - pos;
        if (std::fabs(d) > 6) continue;
        int w, h;
        const uint32_t *pic = cart_pic(s.items[i], s, f, w, h);
        const Placed p = place(d, (float)w / h);
        draw_turned(cv, pic, w, h, p.x0, p.x1, p.h0, p.h1, p.shade, true);
    }
    draw_name(cv, f, s.items[sel], kFlowY + kFlowH / 2 + 46, 30, 22);
}

int carts_hit(System &s, ui::Font &f, float pos, int x, int y) {
    if (y < kFlowY - kFlowH / 2 || y > kFlowY + kFlowH / 2) return -1;
    int best = -1;
    float best_d = 1e9f;
    for (int i = 0; i < (int)s.items.size(); i++) {
        const float d = i - pos;
        if (std::fabs(d) > 6) continue;
        int w, h;
        cart_pic(s.items[i], s, f, w, h);
        const Placed p = place(d, (float)w / h);
        if (x >= std::min(p.x0, p.x1) && x < std::max(p.x0, p.x1) && std::fabs(d) < best_d) best = i, best_d = std::fabs(d);
    }
    return best;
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

// The menu's theme: « Retro Switch », its own look (theme_dir ""), or one of /retro-switch/themes/<id>/ the PC app translated from
// Recalbox's: its consoles' pictures (consoles/<id>.png), their logos (logos/<id>.png) and backgrounds (backgrounds/<id>.jpg)
std::string theme_dir;
bool theme_changed = false;  // (set by the settings: the pictures and the background looked for again)

struct ThemeInfo {
    std::string id, name;
};
std::vector<ThemeInfo> theme_list(const std::string &root) {
    std::vector<ThemeInfo> out;
    const std::string dir = root + "/retro-switch/themes";
    if (DIR *d = opendir(dir.c_str())) {
        while (dirent *e = readdir(d)) {
            if (e->d_name[0] == '.') continue;
            const std::string id = e->d_name, txt = dir + "/" + id + "/theme.txt";
            FILE *f = fopen(txt.c_str(), "rb");
            if (!f) continue;
            std::string name = id;
            char line[256];
            while (fgets(line, sizeof line, f)) {
                std::string l = line;
                while (!l.empty() && (l.back() == '\n' || l.back() == '\r')) l.pop_back();
                if (!l.compare(0, 5, "name=") && l.size() > 5) name = l.substr(5);
            }
            fclose(f);
            out.push_back({id, name});
        }
        closedir(d);
    }
    std::sort(out.begin(), out.end(), [](const ThemeInfo &a, const ThemeInfo &b) { return lower(a.name) < lower(b.name); });
    return out;
}

// the background of the console shown: the theme's (darkened so that the covers and words stay clear), or with none chosen the menu's
// own (launcher/backgrounds/<id>.jpg, Retro Switch's or the player's, from the PC app: made dark already, only its bottom a little
// darker, under the titles); 1280x720; made once a console
std::string backgrounds_dir;
struct Background {
    std::string of;  // the console's id it was made for ("": none looked for yet)
    std::vector<uint32_t> px;
};
Background shown_bg;
const std::vector<uint32_t> *background(const System &s) {
    if (s.search || (s.collection && !theme_dir.empty())) return nullptr;
    if (shown_bg.of != s.id) {
        shown_bg.of = s.id;
        shown_bg.px.clear();
        int w = 0, h = 0, n = 0;
        const bool own = theme_dir.empty();
        if (unsigned char *d = stbi_load(((own ? backgrounds_dir : theme_dir + "/backgrounds") + "/" + s.id + ".jpg").c_str(), &w, &h, &n, 4)) {
            if (w == layout::OUT_W && h == layout::OUT_H) {
                shown_bg.px.resize((size_t)w * h);
                const uint32_t *src = (const uint32_t *)d;
                for (int y = 0; y < h; y++) {
                    // (darker at the bottom, under the titles: a theme's 100 to 140 of 256 taken away, the menu's own 0 to 50)
                    const int k = own ? 50 * y / h : 100 + 40 * y / h;
                    for (int x = 0; x < w; x++) {
                        const uint32_t c = src[(size_t)y * w + x];
                        const uint32_t rb = ((c & 0x00FF00FFu) * (256 - k) >> 8) & 0x00FF00FFu, g = ((c & 0x0000FF00u) * (256 - k) >> 8) & 0x0000FF00u;
                        shown_bg.px[(size_t)y * w + x] = rb | g | 0xFF000000u;
                    }
                }
            }
            stbi_image_free(d);
        }
    }
    return shown_bg.px.empty() ? nullptr : &shown_bg.px;
}

// ---------------------------------------------------------------- « Réglages » (−): RetroArch's settings, in French (ra_settings.h)
// Two pages: those for every console (retroarch.cfg), and those of the console shown: its emulator (cores.txt) and its core's options.
// A change is written at once; RetroArch reads it at the next game.
struct Row {
    std::string label, help, file, key, def, value;
    std::vector<std::pair<std::string, std::string>> choices;  // (value, what it reads as)
    bool emulator = false;                                       // the console's core: cores.txt
    bool menu_theme = false;                                     // the menu's theme: launcher/theme.txt
    std::string menu_key;  // a choice of the menu's own, written in launcher/<it>.txt: "sort" (the games' order), "ftp" (on or off)
    std::string usb_id;    // a USB drive's row (its name, colour or mark: "usbname", "usbcolor", "usbmark"): its mark shown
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
        Row r{L(st.label), L(st.help), file, st.key, st.def, ra::cfg_get(file, st.key), {}};  // (in the menu's language)
        for (const ra::Choice &c : st.choices) r.choices.emplace_back(c.value, L(c.label));
        rows.push_back(std::move(r));
    };
    if (page == 0) {
        Row th{L("Thème du menu"), L("Le look de ce menu : Retro Switch (le sien), ou un thème de Recalbox que l'app PC a traduit (« Thèmes du menu ») : "
               "les images et les logos des consoles, un fond derrière leurs jeux."),
               root + "/retro-switch/launcher/theme.txt", "", "", read_line(root + "/retro-switch/launcher/theme.txt"), {}};
        th.menu_theme = true;
        th.choices.emplace_back("", L("Retro Switch (de base)"));
        for (const ThemeInfo &t : theme_list(root)) th.choices.emplace_back(t.id, t.name);
        if (!th.value.empty() && std::none_of(th.choices.begin(), th.choices.end(), [&](auto &c) { return c.first == th.value; }))
            th.choices.emplace_back(th.value, th.value + L(" (plus sur la carte)"));
        rows.push_back(std::move(th));
        const std::string launcher = root + "/retro-switch/launcher/";
        Row so{L("Ordre des jeux"), L("Par nom, ou par année de sortie : l'année vient des fiches de Skraper (l'app PC, « Images de Skraper ») ; "
               "les jeux sans fiche viennent après, par nom."), launcher + "sort.txt", "", "name", read_line(launcher + "sort.txt"), {}};
        so.menu_key = "sort";
        so.choices = {{"name", L("Par nom")}, {"year", L("Par année")}};
        rows.push_back(std::move(so));
        Row fp{"FTP (Wi-Fi)", L("Le serveur FTP de la console, par où l'app PC envoie les jeux en Wi-Fi quand l'USB n'est pas branché. "
               "Coupé, il ne garde pas le Wi-Fi occupé."), launcher + "ftp.txt", "", "on", read_line(launcher + "ftp.txt"), {}};
        fp.menu_key = "ftp";
        fp.choices = {{"on", L("Allumé")}, {"off", L("Coupé")}};
        rows.push_back(std::move(fp));
        Row mu{L("Musique du menu"), L("Les musiques que l'app PC a mises (« Musique du menu ») : celles de la console de l'onglet, sinon celles "
               "pour toutes. Coupée, le menu est silencieux."), launcher + "music.txt", "", "on", read_line(launcher + "music.txt"), {}};
        mu.menu_key = "music";
        mu.choices = {{"on", L("Allumée")}, {"off", L("Coupée")}};
        rows.push_back(std::move(mu));
        Row mv{L("Volume de la musique"), L("Le volume de la musique du menu."), launcher + "music_volume.txt", "", "50",
               read_line(launcher + "music_volume.txt"), {}};
        mv.menu_key = "music_volume";
        mv.choices = {{"25", "25 %"}, {"50", "50 %"}, {"75", "75 %"}, {"100", "100 %"}};
        rows.push_back(std::move(mv));
        Row lg{"Langue / Language", L("La langue du menu (au départ, celle de la console). Le menu redémarre pour la prendre."),
               launcher + "lang.txt", "", nxhost::system_language(), read_line(launcher + "lang.txt"), {}};
        lg.menu_key = "lang";
        lg.choices = {{"fr", "Français"}, {"en", "English"}};
        rows.push_back(std::move(lg));
        if (!usbstore::label().empty() || !usb_drives(launcher.substr(0, launcher.size() - 1)).empty()) {  // (a Switch 2: the USB drive's)
            Row vf{L("Copies avec le disque USB"), L("Vérifiées : chaque fichier copié est relu et comparé à l'original avant que celui-ci soit "
                   "enlevé (le plus sûr). Rapides : sans relecture, deux fois plus vite ; l'original est enlevé dès la copie finie."),
                   launcher + "usb_verify.txt", "", "on", read_line(launcher + "usb_verify.txt"), {}};
            vf.menu_key = "usbverify";
            vf.choices = {{"on", L("Vérifiées")}, {"off", L("Rapides")}};
            rows.push_back(std::move(vf));
        }
        for (const UsbDrive &u : usb_drives(launcher.substr(0, launcher.size() - 1))) {  // (the USB drives seen: each its name, colour, mark)
            const std::string f = launcher + "usb/" + u.id;
            const bool here = u.id == usbstore::drive_id();
            Row nm{std::string(L("Disque USB : ")) + u.name, std::string(L("Le nom de ce disque (A : le changer), montré quand un de ses jeux est choisi. ")) +
                   L("Numéro de série du disque : ") + u.id + (here ? L(" (branché)") : L(" (pas branché)")) + ". " +
                   std::to_string(u.games.size()) + L(" jeu(x) dessus la dernière fois qu'il a été vu."), f + ".name", "", u.name, u.name, {}};
            nm.menu_key = "usbname", nm.usb_id = u.id;
            rows.push_back(std::move(nm));
            Row co{"   " + u.name + L(" : couleur"), L("La couleur de sa marque USB, dans le coin des jaquettes de ses jeux."), f + ".color", "", "blue", u.colour, {}};
            co.menu_key = "usbcolor", co.usb_id = u.id;
            for (const UsbColour &c : kUsbColours) co.choices.emplace_back(c.id, L(c.name));
            rows.push_back(std::move(co));
            Row mk{"   " + u.name + L(" : marque"), L("Le chiffre ou la lettre dans sa marque USB, pour le reconnaître d'un coup d'œil."), f + ".mark", "", "", u.mark, {}};
            mk.menu_key = "usbmark", mk.usb_id = u.id;
            mk.choices.emplace_back("", L("Aucune"));
            for (char c : std::string("123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ")) mk.choices.emplace_back(std::string(1, c), std::string(1, c));
            rows.push_back(std::move(mk));
        }
        intro = L("Le menu (thème, ordre des jeux, FTP, musique), puis RetroArch pour toutes les consoles (au prochain lancement d'un jeu).");
        for (const ra::Setting &st : ra::global()) add(st, root + "/retroarch/retroarch.cfg");
        return rows;
    }
    if (s.collection) {
        intro = L("Une collection n'a pas de réglages à elle : ceux de chaque console sont sur l'onglet de la console.");
        return rows;
    }
    if (!s.exts) {
        intro = L("Les jeux 3DS ont leurs réglages dans leur propre menu, en jeu.");
        return rows;
    }
    if (const App *app = app_of(s.id)) {
        intro = std::string(app->name) + L(" n'est pas RetroArch : ses réglages sont dans son propre menu.");
        if (is_switch_dumps(s)) {  // (what opens the dumps: NX2 BreRun, or N Launcher when it's on the card)
            const std::string chosen = core_override(root, s.id);
            const Alt *chosen_alt = alt_of(chosen);
            Row emu{L("Lanceur"), L("Le programme qui ouvre les jeux ") + std::string(s.name) + " : " + app->name + L(", ou N Launcher (l'app PC l'installe ; "
                    "Super Mario Bros. Wonder et Mario Tennis Fever y marchent), ou pour la Switch 2 NX2 BreRun avec les triches (+ et − en jeu → Cheats). "
                    "Le jeu se choisit dedans.") + L(" Avec NX2 BreRun (triches), ou NX2 Flow pour un jeu Switch 64 bits en .nsp ou .xci, A lance le jeu directement ; "
                    "A + X ouvre leur menu (et un fichier <jeu>.menu à côté du jeu l'ouvre toujours pour ce jeu-là)."),
                    root + "/retro-switch/cores.txt", s.id, "", chosen_alt ? std::string("app:") + chosen_alt->id : "", {}};
            emu.emulator = true;
            emu.choices.emplace_back("", app->name);
            for (const Alt &a : alts())
                if (strstr(a.consoles, (" " + std::string(s.id) + " ").c_str()))
                    for (const char *p : a.paths)
                        if (is_file(root + p)) {
                            emu.choices.emplace_back(std::string("app:") + a.id, a.name);
                            break;
                        }
            if (!emu.value.empty() && std::none_of(emu.choices.begin(), emu.choices.end(), [&](auto &c) { return c.first == emu.value; }))
                emu.choices.emplace_back(emu.value, std::string(chosen_alt->name) + L(" (absent)"));
            if (emu.choices.size() > 1 || !emu.value.empty()) rows.push_back(std::move(emu));
            if (const Alt *a = alt_of(s.core)) intro = std::string(a->name) + L(" ouvre ces jeux : ses réglages sont dans son propre menu (Y sur un jeu).");
        }
        return rows;
    }
    // the emulator: automatic (the first of the list on the card), or one of those on the card
    const std::string chosen = core_override(root, s.id);
    const Alt *chosen_alt = alt_of(chosen);
    Row emu{L("Émulateur"), L("Le core de RetroArch qui lance les jeux ") + std::string(s.name) + L(", ou un émulateur à part (melonDS NX2, mGBA NX2, "
            "SW2SNES : l'app PC les installe). Automatique : le premier core présent sur la carte."),
            root + "/retro-switch/cores.txt", s.id, "", chosen_alt ? std::string("app:") + chosen_alt->id : ra::core_of(chosen), {}};
    emu.emulator = true;
    std::string first;
    for (const char *c : s.cores)
        if (is_file(root + "/retroarch/cores/" + c + "_libretro_libnx.nro")) {
            if (first.empty()) first = c;
            emu.choices.emplace_back(c, core_name(c));
        }
    for (const Alt &a : alts())  // (the programs of their own on the card that take this console's games)
        if (strstr(a.consoles, (" " + std::string(s.id) + " ").c_str()))
            for (const char *p : a.paths)
                if (is_file(root + p)) {
                    emu.choices.emplace_back(std::string("app:") + a.id, std::string(a.name) + (a.takes_game ? "" : L(" (le jeu se choisit dedans)")));
                    break;
                }
    emu.choices.insert(emu.choices.begin(), {"", first.empty() ? L("Automatique") : L("Automatique (") + core_name(first) + ")"});
    if (!emu.value.empty() && std::none_of(emu.choices.begin(), emu.choices.end(), [&](auto &c) { return c.first == emu.value; }))
        emu.choices.emplace_back(emu.value, (chosen_alt ? std::string(chosen_alt->name) : core_name(emu.value)) + L(" (absent)"));
    rows.push_back(std::move(emu));
    const std::string core = ra::core_of(s.core);
    const ra::CoreSpec *spec = ra::core_spec(core);
    if (const Alt *a = alt_of(s.core)) {
        intro = std::string(a->name) + L(" n'est pas RetroArch : ses réglages sont dans son propre menu.");
    } else if (core.empty()) {
        intro = L("Aucun émulateur de cette console sur la carte : l'app PC l'installe (« Vérifier les émulateurs »).");
    } else if (!spec) {
        intro = core_name(core) + L(" : pas de réglages préparés ici, ils sont dans le menu RetroArch en jeu.");
    } else {
        intro = std::string(spec->name) + L(". Compte au prochain lancement d'un jeu.");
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
    return v.empty() ? L("Automatique") : v;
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
    if (!r.menu_key.empty()) {
        write_line(r.file, r.value);
    } else if (r.menu_theme) {
        write_line(r.file, r.value);
        theme_dir = r.value.empty() ? "" : root + "/retro-switch/themes/" + r.value;
        theme_changed = true;
    } else if (r.emulator) {
        std::string nro = r.value.empty() ? "" : root + "/retroarch/cores/" + r.value + "_libretro_libnx.nro";
        if (r.value.rfind("app:", 0) == 0)  // (a program of its own: its .nro where it is on the card)
            for (const Alt &a : alts())
                if (r.value == std::string("app:") + a.id)
                    for (const char *p : a.paths)
                        if (is_file(root + p)) {
                            nro = root + p;
                            break;
                        }
        set_core_override(root, s.id, nro);
    } else {
        ra::cfg_set(r.file, r.key, r.value);
    }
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
    f.draw(cv, L("Réglages"), 64, 34, 34, kText);
    // the two pages
    const std::string names[2] = {L("Toutes les consoles"), s.name};
    int x = 64;
    for (int p = 0; p < 2; p++) {
        const int w = f.width(names[p], 22) + 48;
        const bool on = p == sv.page;
        ui::round_rect(cv, x, kTabsY, w, kTabH, kTabH / 2, on ? (p ? s.accent : kAccent) : ui::rgb(56, 58, 66));
        if (on) ui::round_frame(cv, x, kTabsY, w, kTabH, kTabH / 2, 2, kText);
        f.draw_centred(cv, names[p], x + w / 2, kTabsY + 10, 22, on ? kText : kDim);
        x += w + 16;
    }
    f.draw(cv, L("L / R : changer de page"), x + 12, kTabsY + 12, 19, kDim);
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
        const std::string shown = sel && !r.choices.empty() ? "‹  " + v + "  ›" : v;
        const int vw = f.width(shown, 23);
        f.draw(cv, shown, cv.w - 76 - std::min(vw, cv.w / 2 - 40), y + 15, 23, def && r.usb_id.empty() ? kDim : kText, cv.w / 2 - 40);
        if (!r.usb_id.empty() && r.menu_key == "usbname")  // (the drive's mark as its games show it)
            if (const UsbDrive *u = usb_drive(r.usb_id))
                usb_mark(cv, cv.w - 76 - std::min(vw, cv.w / 2 - 40) - 50, y + 5, 40, u->rgb(), u->mark.empty() ? 0 : u->mark[0], u->id != usbstore::drive_id());
    }
    if (sv.rows.empty() && !sv.intro.empty()) f.draw_centred(cv, L("Rien à régler ici."), cv.w / 2, 320, 28, kDim);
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
    hx = hint(cv, f, hx, cv.h - 52, "A", L("Changer"));
    hx = hint(cv, f, hx, cv.h - 52, "Y", L("Par défaut"));
    hint(cv, f, hx, cv.h - 52, "B", L("Retour aux jeux"));
    f.draw(cv, L("Les valeurs en gris sont celles par défaut."), cv.w - 64 - f.width(L("Les valeurs en gris sont celles par défaut."), 19), cv.h - 46, 19, kDim);
}


// ---------------------------------------------------------------- « Collections » (B): make, change and delete the collections
enum class CK { col, add_col, keep_search, name, search, add_search, genre, add_genre, add_pick, take_pick, game, without, remove_col };
struct ColRow {
    CK kind;
    int index;
    std::string label, value, help;
};
struct ColView {
    bool open = false;
    int col = -1;  // -1: the list of the collections; else the one being changed
    int row = 0;
    float scroll = 0;
    std::string note;  // what just happened, or the question before a deletion
    int confirm = -1;  // the row whose deletion was asked once (asked again: done)
    std::vector<Collection> cols;
    // the game chosen when the page was opened ("<console>/<key>"), its name and console's; the collection whose tab it was on
    std::string pick, pick_title, pick_console, from_col;
    std::string last;  // the collection last made or changed: its tab is shown when the page closes
    std::string search;  // the search shown in its tab (the left stick's): it can be kept as a collection
    const std::vector<System> *all = nullptr;  // (the consoles' games: the genres their info has, for « Ajouter un genre »)
};

const Item *find_ref(const std::vector<System> &all, const std::string &ref, const System **in = nullptr) {
    for (const System &s : all) {
        if (s.collection) continue;
        for (const Item &g : s.items)
            if (game_ref(s, g) == ref) {
                if (in) *in = &s;
                return &g;
            }
    }
    return nullptr;
}

std::string ref_title(const std::vector<System> &all, const std::string &ref) {
    const System *s = nullptr;
    if (const Item *g = find_ref(all, ref, &s)) return g->title + " (" + s->name + ")";
    return ref + L(" (plus sur la carte)");
}

const System *collection_tab(const std::vector<System> &all, const std::string &name) {
    for (const System &s : all)
        if (s.collection && name == s.name) return &s;
    return nullptr;
}

std::string games_text(size_t n) { return n == 0 ? L("aucun jeu") : n == 1 ? L("1 jeu") : std::to_string(n) + L(" jeux"); }

std::vector<ColRow> collection_rows(const std::vector<System> &all, const ColView &cv) {
    std::vector<ColRow> rows;
    if (cv.col < 0) {
        for (int i = 0; i < (int)cv.cols.size(); i++) {
            const System *tab = collection_tab(all, cv.cols[i].name);
            rows.push_back({CK::col, i, cv.cols[i].name, games_text(tab ? tab->items.size() : 0),
                            L("A : la modifier (ses recherches, ses jeux) · Y : la renommer · X : la supprimer.")});
        }
        if (!cv.search.empty())
            rows.push_back({CK::keep_search, -1, L("Garder la recherche comme collection"), "« " + cv.search + " »",
                            L("Une collection de ce nom, avec cette recherche : son onglet reste, avec les jeux qu'elle trouve.")});
        rows.push_back({CK::add_col, -1, L("Nouvelle collection…"), "",
                        L("Un nom, puis une recherche (« mario », « zelda »…) : tous les jeux de toutes les consoles dont le nom a ce mot. "
                        "D'autres recherches et des jeux un par un peuvent s'y ajouter ensuite.")});
        return rows;
    }
    const Collection &c = cv.cols[cv.col];
    rows.push_back({CK::name, -1, L("Nom"), c.name, L("A : renommer la collection (le nom de son onglet).")});
    for (int i = 0; i < (int)c.searches.size(); i++) {
        size_t n = 0;
        for (const System &s : all)
            if (!s.collection)
                for (const Item &g : s.items) n += g.key != "~install" && found_by(c.searches[i], g);
        rows.push_back({CK::search, i, L("Recherche"), "« " + c.searches[i] + " »  ·  " + games_text(n),
                        L("Tous les jeux dont le nom a ce mot, sur toutes les consoles, accents et majuscules à part. A : la changer · X : la retirer.")});
    }
    rows.push_back({CK::add_search, -1, L("Ajouter une recherche…"), "",
                    L("Un mot de plus : ses jeux s'ajoutent à ceux de la collection. Plusieurs mots ensemble (« mario kart ») cherchent l'expression.")});
    for (int i = 0; i < (int)c.genres.size(); i++) {
        size_t n = 0;
        for (const System &s : all)
            if (!s.collection)
                for (const Item &g : s.items) n += g.key != "~install" && of_genre(c.genres[i], g);
        rows.push_back({CK::genre, i, L("Genre"), "« " + c.genres[i] + " »  ·  " + games_text(n),
                        L("Les jeux de ce genre d'après leur fiche (Skraper, gamelist.xml), sur toutes les consoles. A : le changer · X : le retirer.")});
    }
    rows.push_back({CK::add_genre, -1, L("Ajouter un genre…"), "",
                    L("Les jeux d'un genre (« Plates-formes », « Course », « RPG »…), d'après les fiches que Skraper a faites : il faut que "
                    "l'app PC les ait envoyées (« Images de Skraper »).")});
    const System *tab = collection_tab(all, c.name);
    const bool has_pick = !cv.pick.empty() && tab &&
                          std::any_of(tab->items.begin(), tab->items.end(), [&](const Item &g) { return g.key == cv.pick; });
    if (!cv.pick.empty() && !has_pick)
        rows.push_back({CK::add_pick, -1, L("Ajouter le jeu choisi"), cv.pick_title + " (" + cv.pick_console + ")",
                        L("Le jeu qui était choisi quand tu as ouvert les collections. A : l'ajouter à celle-ci.")});
    if (has_pick && std::find(c.games.begin(), c.games.end(), cv.pick) == c.games.end())
        rows.push_back({CK::take_pick, -1, L("Retirer le jeu choisi"), cv.pick_title + " (" + cv.pick_console + ")",
                        L("Il ne sera plus dans la collection, même si une recherche le trouve. A : le retirer.")});
    for (int i = 0; i < (int)c.games.size(); i++)
        rows.push_back({CK::game, i, L("Jeu ajouté"), ref_title(all, c.games[i]), L("Ajouté à la main. X : le retirer de la collection.")});
    for (int i = 0; i < (int)c.without.size(); i++)
        rows.push_back({CK::without, i, L("Jeu retiré"), ref_title(all, c.without[i]), L("Retiré de ce que les recherches trouvent. X : le remettre.")});
    rows.push_back({CK::remove_col, -1, L("Supprimer la collection"), "",
                    L("Les jeux restent sur la carte : seule la collection s'en va. A deux fois pour confirmer.")});
    return rows;
}

void draw_collections(const ui::Canvas &cv, ui::Font &f, const std::vector<System> &all, const ColView &v, const std::vector<ColRow> &rows) {
    constexpr uint32_t kGold = ui::rgb(232, 170, 20);
    ui::gradient(cv, 0, 0, cv.w, cv.h, kGround, kGroundLow);
    if (v.col < 0) {
        f.draw(cv, L("Collections"), 64, 34, 34, kText);
        f.draw(cv, v.cols.empty() ? L("Aucune collection pour l'instant : crée la première.") :
                   L("Chaque collection a son onglet, après les consoles. Ses jeux viennent de toutes les consoles."),
               64, kTabsY + 12, 21, kDim, cv.w - 128);
    } else {
        const System *tab = collection_tab(all, v.cols[v.col].name);
        f.draw(cv, L("Collection « ") + v.cols[v.col].name + " »", 64, 34, 34, kText, cv.w - 128);
        f.draw(cv, games_text(tab ? tab->items.size() : 0) + L(" · son onglet est après les consoles"), 64, kTabsY + 12, 21, kDim, cv.w - 128);
    }
    if (!v.note.empty()) f.draw(cv, v.note, 64, kTabsY + 50, 21, kWarn, cv.w - 128);
    const int top = kSetTop, bottom = settings_bottom(cv);
    for (int i = 0; i < (int)rows.size(); i++) {
        const int y = top + i * kSetRowH - (int)v.scroll;
        if (y < top - 4 || y + kSetRowH - 8 > bottom + 4) continue;
        const ColRow &r = rows[i];
        const bool sel = i == v.row;
        if (sel) {
            ui::round_rect(cv, 48, y, cv.w - 96, kSetRowH - 8, 14, ui::rgb(58, 61, 70));
            ui::round_frame(cv, 48, y, cv.w - 96, kSetRowH - 8, 14, 2, kGold);
        }
        const bool action = r.kind == CK::add_col || r.kind == CK::keep_search || r.kind == CK::add_search || r.kind == CK::add_genre ||
                            r.kind == CK::add_pick || r.kind == CK::take_pick;
        f.draw(cv, r.label, 76, y + 14, 24, r.kind == CK::remove_col ? ui::rgb(255, 120, 110) : action ? kGold : kText, cv.w / 2 - 90);
        const int vw = f.width(r.value, 23);
        f.draw(cv, r.value, cv.w - 76 - std::min(vw, cv.w / 2 - 40), y + 15, 23, kText, cv.w / 2 - 40);
    }
    if (v.row < (int)rows.size()) {
        ui::round_rect(cv, 48, bottom + 10, cv.w - 96, 112, 14, ui::rgb(34, 35, 40));
        int y = bottom + 24;
        for (const std::string &l : wrap(f, rows[v.row].help, 21, cv.w - 140)) {
            if (y > bottom + 100) break;
            f.draw(cv, l, 70, y, 21, kDim);
            y += 28;
        }
    }
    ui::fill(cv, 0, cv.h - 72, cv.w, 72, kBar);
    int hx = 64;
    hx = hint(cv, f, hx, cv.h - 52, "A", L("Choisir"));
    if (v.row < (int)rows.size()) {
        const CK k = rows[v.row].kind;
        if (k == CK::col) hx = hint(cv, f, hx, cv.h - 52, "Y", L("Renommer")), hx = hint(cv, f, hx, cv.h - 52, "X", L("Supprimer"));
        if (k == CK::search || k == CK::genre || k == CK::game) hx = hint(cv, f, hx, cv.h - 52, "X", L("Retirer"));
        if (k == CK::without) hx = hint(cv, f, hx, cv.h - 52, "X", L("Remettre"));
    }
    hint(cv, f, hx, cv.h - 52, "B", v.col < 0 ? L("Retour aux jeux") : L("Toutes les collections"));
}

// A Switch 2 dump (.nup) on the USB drive there started by NX2 BreRun from the drive itself: its path given as BreRun's own
// "usb:/<title id>/<the path on the drive>" (its boot.c: the title checked against the file's, so another drive at the same place
// isn't taken for it). The title id is the one in the file's name ([04…] or [01…]); without it, nothing
DirectStart usb_start(const std::string &root, const Item &g) {
    if (g.files.empty() || g.dump.empty() || !(ends_with(g.nro, "/switch/nx2-brerun/nx2-brerun.nro") || ends_with(g.nro, "/switch/nx2-brerun/nx2-brerun-triches.nro")))
        return {};
    const std::string &file = g.files[0];
    if (lower(file.substr(file.rfind('.') == std::string::npos ? file.size() : file.rfind('.'))) != ".nup") return {};
    std::string tid;
    for (size_t o = file.find('['); o != std::string::npos && tid.empty(); o = file.find('[', o + 1))
        if (o + 18 <= file.size() && file[o + 17] == ']' && (file[o + 1] == '0') &&
            std::all_of(file.begin() + o + 1, file.begin() + o + 17, [](char c) { return isxdigit((unsigned char)c); }))
            tid = lower(file.substr(o + 1, 16));
    if (tid.empty() || file.size() > 400) return {};
    for (unsigned char c : file)
        if (c < 32 || c == '"' || c == '\\') return {};
    unsigned room = 384;
    if (FILE *f = fopen((root + "/switch/nx2-brerun/contents/" + upper(tid) + "/loader.cfg").c_str(), "rb")) {
        char buf[256];
        while (fgets(buf, sizeof buf, f))
            if (!strncmp(buf, "room=", 5)) {
                const unsigned v = (unsigned)strtoul(buf + 5, nullptr, 10);
                if (v >= 384 && v <= 4096) room = v;
            }
        fclose(f);
    }
    static const char hex[] = "0123456789abcdef";
    DirectStart d;
    d.nro = g.nro;
    d.args = "\"" + g.nro + "\" --nup=";
    for (unsigned char c : "usb:/" + tid + file) d.args += hex[c >> 4], d.args += hex[c & 15];
    d.args += " room=" + std::to_string(room);
    return d;
}

// a name or a search typed on the console's keyboard: trimmed, without what collections.txt reads apart ([ ] and line ends)
bool ask(const char *hint, const std::string &initial, std::string &out) {
    char buf[256];
    if (!nxhost::keyboard(hint, initial.c_str(), 60, false, buf, sizeof buf)) return false;
    std::string t;
    for (const char *c = buf; *c; c++)
        if (*c != '[' && *c != ']' && *c != '\n' && *c != '\r') t += *c;
    while (!t.empty() && t.back() == ' ') t.pop_back();
    size_t i = 0;
    while (i < t.size() && t[i] == ' ') i++;
    out = t.substr(i);
    return true;
}

bool name_taken(const ColView &v, const std::string &name, int but) {
    for (int i = 0; i < (int)v.cols.size(); i++)
        if (i != but && lower(v.cols[i].name) == lower(name)) return true;
    return false;
}

// a button on the page: true when the collections changed (written, the tabs to make again)
bool collections_step(ColView &v, const std::vector<ColRow> &rows, uint32_t down, uint32_t press) {
    const int n = (int)rows.size();
    if (press & ui::BTN_DOWN) v.row = std::min(v.row + 1, n - 1), v.confirm = -1, v.note.clear();
    if (press & ui::BTN_UP) v.row = std::max(v.row - 1, 0), v.confirm = -1, v.note.clear();
    if (!n || !(down & (ui::BTN_A | ui::BTN_X | ui::BTN_Y))) return false;
    const ColRow &r = rows[v.row];
    const bool a = down & ui::BTN_A, x = down & ui::BTN_X, y = down & ui::BTN_Y;
    std::string t;
    if (v.col < 0) {
        if (r.kind == CK::add_col && a) {
            if (!ask(L("Le nom de la collection (Mario, Zelda, Préférés…)"), "", t) || t.empty()) return false;
            if (name_taken(v, t, -1)) return v.note = L("Une collection « ") + t + L(" » existe déjà."), false;
            Collection c{t, {}, {}, {}};
            std::string q;
            if (ask(L("Une recherche : mario, zelda… (vide : aucune pour l'instant)"), "", q) && !q.empty()) c.searches.push_back(q);
            v.cols.push_back(c);
            v.col = (int)v.cols.size() - 1, v.row = 0, v.last = t;
            v.note = L("Collection « ") + t + L(" » créée.");
            return true;
        }
        if (r.kind == CK::keep_search && a) {
            std::string name = v.search;
            if (!name.empty() && name[0] >= 'a' && name[0] <= 'z') name[0] = (char)(name[0] - 'a' + 'A');
            if (name_taken(v, name, -1)) return v.note = L("Une collection « ") + name + L(" » existe déjà."), false;
            v.cols.push_back({name, {v.search}, {}, {}});
            v.col = (int)v.cols.size() - 1, v.row = 0, v.last = name;
            v.note = L("Collection « ") + name + L(" » créée.");
            return true;
        }
        if (r.kind != CK::col) return false;
        Collection &c = v.cols[r.index];
        if (a) {
            v.col = r.index, v.row = 0, v.confirm = -1, v.note.clear();
            return false;
        }
        if (y && ask(L("Le nouveau nom de la collection"), c.name, t) && !t.empty() && t != c.name) {
            if (name_taken(v, t, r.index)) return v.note = L("Une collection « ") + t + L(" » existe déjà."), false;
            c.name = v.last = t;
            return true;
        }
        if (x) {
            if (v.confirm != v.row) return v.confirm = v.row, v.note = L("X encore pour supprimer « ") + c.name + L(" » (les jeux restent sur la carte)."), false;
            v.note = L("Collection « ") + c.name + L(" » supprimée.");
            v.cols.erase(v.cols.begin() + r.index);
            v.confirm = -1, v.last.clear();
            v.row = std::min(v.row, (int)v.cols.size());
            return true;
        }
        return false;
    }
    Collection &c = v.cols[v.col];
    v.last = c.name;
    switch (r.kind) {
    case CK::name:
        if (a && ask(L("Le nouveau nom de la collection"), c.name, t) && !t.empty() && t != c.name) {
            if (name_taken(v, t, v.col)) return v.note = L("Une collection « ") + t + L(" » existe déjà."), false;
            c.name = v.last = t;
            return true;
        }
        return false;
    case CK::search:
        if (x) return c.searches.erase(c.searches.begin() + r.index), v.note.clear(), true;
        if (a && ask(L("La recherche (vide : la retirer)"), c.searches[r.index], t)) {
            if (t.empty()) c.searches.erase(c.searches.begin() + r.index);
            else c.searches[r.index] = t;
            return true;
        }
        return false;
    case CK::add_search:
        if (a && ask(L("Un mot à chercher dans le nom des jeux : mario, zelda, sonic…"), "", t) && !t.empty()) {
            if (std::find(c.searches.begin(), c.searches.end(), t) == c.searches.end()) c.searches.push_back(t);
            v.note = L("Recherche « ") + t + L(" » ajoutée.");
            return true;
        }
        return false;
    case CK::genre:
        if (x) return c.genres.erase(c.genres.begin() + r.index), v.note.clear(), true;
        if (a && ask(L("Le genre (vide : le retirer)"), c.genres[r.index], t)) {
            if (t.empty()) c.genres.erase(c.genres.begin() + r.index);
            else c.genres[r.index] = t;
            return true;
        }
        return false;
    case CK::add_genre: {
        if (!a) return false;
        // (the genres the fiches have, the most common first, as examples)
        std::vector<std::pair<std::string, int>> seen;
        if (v.all)
            for (const System &s : *v.all)
                if (!s.collection)
                    for (const Item &g : s.items) {
                        read_meta(g);
                        if (g.genre.empty()) continue;
                        auto it = std::find_if(seen.begin(), seen.end(), [&](auto &p) { return p.first == g.genre; });
                        if (it == seen.end()) seen.push_back({g.genre, 1});
                        else it->second++;
                    }
        std::stable_sort(seen.begin(), seen.end(), [](auto &x1, auto &x2) { return x1.second > x2.second; });
        std::string prompt = seen.empty() ? L("Un genre (aucune fiche de Skraper sur la carte pour l'instant)") : L("Un genre :");
        for (size_t k = 0; k < seen.size() && k < 5; k++) prompt += (k ? ", " : " ") + seen[k].first;
        if (!seen.empty()) prompt += "…";
        if (ask(prompt.c_str(), "", t) && !t.empty()) {
            if (std::find(c.genres.begin(), c.genres.end(), t) == c.genres.end()) c.genres.push_back(t);
            v.note = L("Genre « ") + t + L(" » ajouté.");
            return true;
        }
        return false;
    }
    case CK::add_pick:
        if (!a) return false;
        c.without.erase(std::remove(c.without.begin(), c.without.end(), v.pick), c.without.end());
        if (std::find(c.games.begin(), c.games.end(), v.pick) == c.games.end()) c.games.push_back(v.pick);
        v.note = "« " + v.pick_title + L(" » ajouté.");
        return true;
    case CK::take_pick:
        if (!a) return false;
        c.games.erase(std::remove(c.games.begin(), c.games.end(), v.pick), c.games.end());
        if (std::find(c.without.begin(), c.without.end(), v.pick) == c.without.end()) c.without.push_back(v.pick);
        v.note = "« " + v.pick_title + L(" » retiré de la collection.");
        return true;
    case CK::game:
        if (!x) return false;
        c.games.erase(c.games.begin() + r.index);
        return true;
    case CK::without:
        if (!x) return false;
        c.without.erase(c.without.begin() + r.index);
        return true;
    case CK::remove_col:
        if (!a) return false;
        if (v.confirm != v.row) return v.confirm = v.row, v.note = L("A encore pour supprimer « ") + c.name + L(" » (les jeux restent sur la carte)."), false;
        v.note = L("Collection « ") + c.name + L(" » supprimée.");
        v.cols.erase(v.cols.begin() + v.col);
        v.col = -1, v.row = 0, v.confirm = -1, v.last.clear();
        return true;
    default:
        return false;
    }
}

// ---------------------------------------------------------------- the game's page (X): its box (Y turns it over: its back, Skraper's),
// what its info says (year, genre, players, who made it, its summary), two screenshots; X there: its manual, if the PC app sent it
struct GameView {
    bool open = false;
    int sys = -1, index = -1;  // the game shown (made again when it changes)
    Info info;
    Pic front, back, spine;
    std::vector<Pic> shots;
    std::vector<std::string> lines;  // the summary, cut to the panel's width
    int pages = 0;                   // its manual's
    bool turned = false;             // its back shown
    float turn = 0;                  // 0 its front .. 1 its back, as it turns
    int first = 0;                   // the summary's first line shown (up, down)
    int rows = 8;                    // (how many lines of it show: set as it's drawn)
};
constexpr int kGameBox = 440, kPanelX = 590, kDescTop = 214, kDescLine = 29, kShotY = 462, kShotH = 170;

void game_load(GameView &gv, Item &g, const System &s, ui::Font &f) {
    gv.info = read_info(g, true);
    gv.front = {}, gv.back = {}, gv.shots.clear(), gv.lines.clear();
    gv.turned = false, gv.turn = 0, gv.first = 0;
    if (!g.art.empty() && g.art.size() > 5 && g.art.compare(g.art.size() - 5, 5, ".rgba")) gv.front = load_pic(g.art, kGameBox, kGameBox);
    if (gv.front.w && g.on_usb) stamp_usb(gv.front.px.data(), gv.front.w, gv.front.h, g);  // (the others are made from a picture that has it)
    if (!gv.front.w) {
        load_art(g);
        if (!g.cover.empty()) gv.front = fit_pic(g.cover.data(), g.cw, g.ch, kGameBox, kGameBox);
        else {
            int w, h;
            const std::vector<uint32_t> px = plain_box(g, s, f, w, h);
            gv.front = fit_pic(px.data(), w, h, kGameBox, kGameBox);
        }
    }
    gv.back = load_pic(media(g, "backs", ".jpg"), kGameBox, kGameBox);
    load_extras(g);
    gv.spine = g.spine;
    for (const char *k : {"shots", "titles"}) {
        Pic p = load_pic(media(g, k, ".jpg"), 300, kShotH);
        if (p.w) gv.shots.push_back(std::move(p));
    }
    for (std::string para : [&] {
             std::vector<std::string> out;
             size_t a = 0;
             const std::string &d = gv.info.desc;
             while (a <= d.size()) {
                 const size_t b = d.find('\n', a);
                 out.push_back(d.substr(a, b == std::string::npos ? std::string::npos : b - a));
                 if (b == std::string::npos) break;
                 a = b + 1;
             }
             return out;
         }()) {
        while (!para.empty() && (para.back() == '\r' || para.back() == ' ')) para.pop_back();
        if (para.empty()) {
            if (!gv.lines.empty() && !gv.lines.back().empty()) gv.lines.push_back("");
            continue;
        }
        for (const std::string &l : wrap(f, para, 20, layout::OUT_W - kPanelX - 56)) gv.lines.push_back(l);
    }
    while (!gv.lines.empty() && gv.lines.back().empty()) gv.lines.pop_back();
    gv.pages = manual_pages(g);
}

// the box at its turn: its front narrowing, its spine passing, its back widening (Skraper's spine, else the case's plastic)
void draw_box_turning(const ui::Canvas &cv, const GameView &gv, int cx) {
    const float a = gv.turn * 3.14159265f, c = std::cos(a), sn = std::sin(a);
    const Pic &face = c >= 0 || !gv.back.w ? gv.front : gv.back;
    if (!face.w) return;
    const float hw = face.w / 2.0f * std::fabs(c);
    const float thick = gv.spine.w ? std::clamp((float)gv.spine.w * face.h / gv.spine.h, 12.0f, 60.0f) : 26.0f, sw = thick * sn;
    static const uint32_t plastic[2] = {ui::rgb(22, 23, 27), ui::rgb(58, 60, 68)};
    const uint32_t *sp = gv.spine.w ? gv.spine.px.data() : plastic;
    const int spw = gv.spine.w ? gv.spine.w : 2, sph = gv.spine.w ? gv.spine.h : 1;
    const float h = (float)face.h;
    if (c >= 0) {
        if (hw >= 1) draw_turned(cv, face.px.data(), face.w, face.h, cx - hw - sw / 2, cx + hw - sw / 2, h, h * (1 - 0.06f * sn), 256);
        if (sw >= 1) draw_turned(cv, sp, spw, sph, cx + hw - sw / 2, cx + hw + sw / 2, h * (1 - 0.06f * sn), h * (1 - 0.1f * sn), 200);
    } else {
        if (sw >= 1) draw_turned(cv, sp, spw, sph, cx - hw - sw / 2, cx - hw + sw / 2, h * (1 - 0.1f * sn), h * (1 - 0.06f * sn), 200);
        if (hw >= 1) draw_turned(cv, face.px.data(), face.w, face.h, cx - hw + sw / 2, cx + hw + sw / 2, h * (1 - 0.06f * sn), h, 256);
    }
}

// « Envoyer vers l'USB » / « Remettre sur la SD »: the question, then the move's progress, then how it ended, over the game's page
struct UsbAsk {
    bool open = false, to_usb = true;
    std::vector<std::string> files;
    std::string title, said;  // said: a message alone (no drive, a game that can't go)
    uint64_t bytes = 0;
};
void draw_usb_panel(const ui::Canvas &cv, ui::Font &f, const UsbAsk &a, const usbstore::Job &j) {
    const bool fast = read_line(g_sd_root + "/retro-switch/launcher/usb_verify.txt") == "off";  // (Réglages: no reading back)
    ui::darken(cv, 110);
    const int w = 820, h = 300, x = (cv.w - w) / 2, y = (cv.h - h) / 2;
    ui::round_rect(cv, x, y, w, h, 18, kGround);
    ui::round_rect(cv, x, y, w, 10, 5, kUsbBlue);
    usb_mark(cv, x + 34, y + 40, 56);
    const int tx = x + 116, tw = w - 150;
    std::vector<std::pair<const char *, std::string>> hints;
    auto gb = [](uint64_t b) {
        char t[32];
        snprintf(t, sizeof t, b >= 1000000000ull ? "%.1f Go" : "%.0f Mo", b >= 1000000000ull ? b / 1e9 : b / 1e6);
        return std::string(t);
    };
    if (j.running) {
        f.draw(cv, j.to_usb ? L("Envoi vers le disque USB…") : L("Retour sur la carte SD…"), tx, y + 40, 28, kText, tw);
        f.draw(cv, a.title, tx, y + 84, 22, kDim, tw);
        f.draw(cv, j.what, tx, y + 124, 19, kDim, tw);
        const double k = j.total ? (double)j.moved / j.total : 0;
        ui::round_rect(cv, tx, y + 170, tw, 22, 11, kTile);
        ui::round_rect(cv, tx, y + 170, std::max(22, (int)(tw * k)), 22, 11, kUsbBlue);
        char pc[64];
        snprintf(pc, sizeof pc, fast ? L("%d %%  ·  copie rapide, sans relecture") : L("%d %%  ·  copié puis relu"), (int)(k * 100));
        f.draw(cv, pc, tx, y + 202, 19, kDim, tw);
        hints.push_back({"B", L("Arrêter")});
    } else if (j.done) {
        f.draw(cv, j.ok ? (j.to_usb ? L("Sur le disque USB") : L("De retour sur la carte SD")) : L("Pas déplacé"), tx, y + 40, 28, kText, tw);
        f.draw(cv, a.title, tx, y + 84, 22, kDim, tw);
        int yy = y + 124;
        for (const std::string &l : wrap(f, j.ok ? std::string(fast ? L("Copié") : L("Copié, relu et identique")) +
                                                       (j.to_usb ? L(" : il a été enlevé de la carte. R sur sa fiche le remet sur la SD.")
                                                                 : L(" : il a été enlevé du disque USB. Il se lance de nouveau."))
                                                 : std::string(L("Rien n'a changé, le jeu est resté où il était : ")) + j.error,
                                         20, tw))
            f.draw(cv, l, tx, yy, 20, j.ok ? kText : ui::rgb(255, 170, 150)), yy += 28;
        hints.push_back({"A", L("OK")});
    } else if (!a.said.empty()) {
        f.draw(cv, a.title, tx, y + 40, 26, kText, tw);
        int yy = y + 90;
        for (const std::string &l : wrap(f, a.said, 21, tw)) f.draw(cv, l, tx, yy, 21, kDim), yy += 30;
        hints.push_back({"A", L("OK")});
    } else {
        f.draw(cv, a.to_usb ? L("Envoyer vers le disque USB ?") : L("Remettre sur la carte SD ?"), tx, y + 40, 28, kText, tw);
        f.draw(cv, a.title, tx, y + 84, 22, kText, tw);
        const std::string usb = usbstore::root();
        std::string line = gb(a.bytes) + "  ·  " + usbstore::label();
        if (!usb.empty()) line += std::string("  ·  ") + L("libre : ") + gb(usbstore::free_bytes(a.to_usb ? usb : g_sd_root));
        f.draw(cv, line, tx, y + 124, 20, kDim, tw);
        int yy = y + 164;
        for (const std::string &l : wrap(f, std::string(a.to_usb ? (fast ? L("Il est copié, puis enlevé de la carte") : L("Il est copié, relu et comparé, puis enlevé de la carte"))
                                                                 : (fast ? L("Il est copié sur la carte, puis enlevé du disque USB") : L("Il est copié sur la carte, relu et comparé, puis enlevé du disque USB"))) +
                                                (a.to_usb ? L(" : sa jaquette et ses sauvegardes restent. Le menu le montre avec la marque USB.") : "."),
                                         19, tw))
            f.draw(cv, l, tx, yy, 19, kDim), yy += 27;
        hints.push_back({"A", a.to_usb ? L("Envoyer") : L("Remettre")});
        hints.push_back({"B", L("Annuler")});
    }
    draw_hints(cv, f, hints, y + h - 50, tx, x + w - 30);
}

void draw_game(const ui::Canvas &cv, ui::Font &f, const System &s, Item &g, GameView &gv) {
    ui::gradient(cv, 0, 0, cv.w, cv.h, kGround, kGroundLow);
    const uint32_t accent = g.sys_tag ? g.sys_accent : s.accent;
    ui::round_rect(cv, 48, 30, 8, 72, 4, accent);
    const std::string console = g.sys_tag ? g.detail.substr(0, g.detail.find(" · ")) : std::string(s.name);
    f.draw(cv, console, 72, 26, 20, kDim, 600);
    load_extras(g);
    const std::string &name = gv.info.name.empty() ? g.title : gv.info.name;
    if (g.logo.w) draw_pic(cv, g.logo, 72, 52 + (56 - std::min(56, g.logo.h)) / 2);
    else f.draw(cv, name, 72, 52, 34, kText, cv.w - 140);
    draw_box_turning(cv, gv, 300);
    // the panel: what its info says
    const int px = kPanelX, pw = cv.w - kPanelX - 48;
    int y = 124;
    if (g.logo.w) f.draw(cv, name, px, y, 26, kText, pw), y += 40;
    std::string line1;
    for (const std::string &t : {gv.info.year, gv.info.genre,
                                 gv.info.players.empty() ? std::string() : gv.info.players + (gv.info.players == "1" ? L(" joueur") : L(" joueurs"))})
        if (!t.empty()) line1 += (line1.empty() ? "" : "  ·  ") + t;
    if (!line1.empty()) f.draw(cv, line1, px, y, 22, kText, pw), y += 34;
    std::string line2 = gv.info.developer;
    if (!gv.info.publisher.empty() && gv.info.publisher != gv.info.developer) line2 += (line2.empty() ? "" : " / ") + gv.info.publisher;
    if (gv.info.rating >= 0) line2 += (line2.empty() ? "" : "  ·  ") + std::string(L("note ")) + std::to_string((gv.info.rating + 5) / 10) + "/10";
    if (!line2.empty()) f.draw(cv, line2, px, y, 20, kDim, pw), y += 32;
    const int top = std::max(y + 10, kDescTop);
    const int rows = gv.rows = std::max(2, (kShotY - 30 - top) / kDescLine);
    if (!gv.info.any && gv.shots.empty()) {
        int yy = top;
        for (const std::string &l : wrap(f, L("Pas de fiche pour ce jeu. Passe Skraper sur la bibliothèque (jaquettes, dos, tranches, captures, "
                                            "et gamelist.xml pour les infos), puis, dans l'app PC, « Images de Skraper » et « Envoyer les "
                                            "jaquettes »."), 21, pw))
            f.draw(cv, l, px, yy, 21, kDim), yy += 30;
    }
    for (int k = 0; k < rows && gv.first + k < (int)gv.lines.size(); k++) f.draw(cv, gv.lines[gv.first + k], px, top + k * kDescLine, 20, kText);
    if (gv.first + rows < (int)gv.lines.size() || gv.first > 0) {
        char more[48];
        snprintf(more, sizeof more, L("haut / bas : la suite (%d / %d)"), std::min(gv.first + rows, (int)gv.lines.size()), (int)gv.lines.size());
        f.draw(cv, more, px, top + rows * kDescLine + 2, 17, kDim);
    }
    int sx = px;  // the screenshots
    for (const Pic &p : gv.shots) {
        if (sx + p.w > cv.w - 40) break;
        ui::fill(cv, sx - 3, kShotY - 3 + (kShotH - p.h) / 2, p.w + 6, p.h + 6, ui::rgb(12, 12, 15));
        draw_pic(cv, p, sx, kShotY + (kShotH - p.h) / 2);
        sx += p.w + 22;
    }
    ui::fill(cv, 0, cv.h - 72, cv.w, 72, kBar);
    f.draw(cv, L("gauche, droite : un autre jeu"), 40, cv.h - 48, 19, kDim);
    std::vector<std::pair<const char *, std::string>> hints = {{"A", L("Lancer")}};
    if (gv.back.w) hints.push_back({"Y", gv.turned ? L("Devant") : L("Retourner")});
    if (gv.pages) hints.push_back({"X", L("Manuel")});
    if (!g.files.empty() && (g.on_usb || !usbstore::root().empty())) hints.push_back({"R", g.on_usb ? L("Remettre sur la SD") : L("Envoyer vers l'USB")});
    hints.push_back({"B", L("Retour")});
    draw_hints(cv, f, hints, cv.h - 52, 40 + f.width(L("gauche, droite : un autre jeu"), 19) + 30, cv.w - 40);
}

// the manual: its pages (notices/<ROM>/001.jpg…), a whole page on the screen or (Y) at its own size, up and down moving it
struct ManualView {
    bool open = false;
    std::string dir, title;
    int pages = 0, page = 0;
    bool zoom = false;
    float y = 0;                  // (zoomed: how far down the page)
    int shown = -1, shown_zoom = -1;
    Pic img;
};
constexpr int kManualH = 720 - 56;

void manual_load(ManualView &mv) {
    if (mv.shown == mv.page && mv.shown_zoom == (int)mv.zoom) return;
    char name[16];
    snprintf(name, sizeof name, "/%03d.jpg", mv.page + 1);
    int w = 0, h = 0, n = 0;
    mv.img = {};
    if (unsigned char *d = stbi_load((mv.dir + name).c_str(), &w, &h, &n, 4)) {
        if (mv.zoom) {
            mv.img.w = std::min(w, layout::OUT_W), mv.img.h = h;
            mv.img.px.resize((size_t)mv.img.w * h);
            const int ox = (w - mv.img.w) / 2;
            for (int y = 0; y < h; y++) memcpy(&mv.img.px[(size_t)y * mv.img.w], (const uint32_t *)d + (size_t)y * w + ox, (size_t)mv.img.w * 4);
        } else {
            mv.img = fit_pic((const uint32_t *)d, w, h, layout::OUT_W, kManualH);
        }
        stbi_image_free(d);
    }
    if (mv.shown != mv.page) mv.y = 0;
    mv.shown = mv.page, mv.shown_zoom = mv.zoom;
}

void draw_manual(const ui::Canvas &cv, ui::Font &f, ManualView &mv) {
    manual_load(mv);
    ui::fill(cv, 0, 0, cv.w, cv.h, ui::rgb(10, 10, 12));
    const Pic &p = mv.img;
    if (p.w) {
        const int x = (cv.w - p.w) / 2, top = mv.zoom ? -(int)mv.y : (kManualH - p.h) / 2;
        for (int yy = std::max(0, top); yy < std::min(kManualH, top + p.h); yy++)
            memcpy(cv.row(yy) + x, &p.px[(size_t)(yy - top) * p.w], (size_t)p.w * 4);
    } else {
        f.draw_centred(cv, L("Page illisible"), cv.w / 2, kManualH / 2 - 16, 26, kDim);
    }
    ui::fill(cv, 0, kManualH, cv.w, cv.h - kManualH, kBar);
    char pg[48];
    snprintf(pg, sizeof pg, "page %d / %d", mv.page + 1, mv.pages);
    f.draw(cv, mv.title, 28, kManualH + 14, 20, kText, 300);
    f.draw(cv, pg, 344, kManualH + 14, 20, kDim);
    f.draw(cv, mv.zoom ? L("haut, bas : descendre la page") : L("gauche, droite : page"), 474, kManualH + 18, 17, kDim, 280);
    draw_hints(cv, f, {{"L R", L("10 pages")}, {"Y", mv.zoom ? L("Page entière") : L("Zoom")}, {"B", L("Retour")}}, kManualH + 12,
               474 + std::min(280, f.width(mv.zoom ? L("haut, bas : descendre la page") : L("gauche, droite : page"), 17)) + 24, cv.w - 40);
}

enum Style { kShelf, kCovers, kCarts, kGrid, kIcons, kStyles };
const char *style_id[kStyles] = {"shelf", "covers", "carts", "grid", "icons"};
const char *style_name[kStyles] = {"Étagère", "Jaquettes", "Cartouches", "Grille", "Icônes"};

struct View {
    int sys = 0;
    std::vector<int> sel;  // the chosen game, on each console
    float scroll = 0, pos = 0;
    float side = 0;  // the consoles' column, scrolled
    int style = 0;  // kShelf, kCovers, kGrid or kIcons (Y: the next one; launcher/view.txt)
    bool narrow = false;  // the column's pictures alone, no names (the right stick's click)
};

// the consoles' column: the logo, then a row each (its picture, its name, how many games), the one shown lit
constexpr int kListTop = 172, kListBottom = layout::OUT_H - 72 - 40, kSideRowH = 68, kPicW = 64, kPicH = 50;
std::string pictures_dir;  // launcher/consoles/: the consoles' pictures (the PC app puts them there)
constexpr int kLogoWideW = kSideFull - 26 - kPicW - 14 - 22, kLogoWideH = 26, kLogoSmallW = kSideNarrow - 24, kLogoSmallH = 46;

int side_row_y(int i, float side) { return kListTop + i * kSideRowH - (int)std::lround(side); }

void draw_side(const ui::Canvas &cv, ui::Font &f, std::vector<System> &all, const View &v) {
    const uint32_t ground = ui::rgb(30, 31, 36);
    ui::fill(cv, 0, 0, side_w, cv.h - 72, ground);
    for (int i = 0; i < (int)all.size(); i++) {
        const int y = side_row_y(i, v.side);
        if (y + kSideRowH < kListTop - 10 || y > kListBottom + 10) continue;
        System &s = all[i];
        const bool on = i == v.sys;
        if (on) ui::round_rect(cv, v.narrow ? 10 : 12, y + 2, side_w - (v.narrow ? 20 : 24), kSideRowH - 4, 16, s.accent);
        if (!s.pic_tried) {
            s.pic_tried = true;
            s.pic = {}, s.logo_wide = {}, s.logo_small = {};
            if (!s.collection) {
                if (!theme_dir.empty()) {
                    s.pic = load_pic(theme_dir + "/consoles/" + s.id + ".png", kPicW, kPicH);
                    s.logo_wide = load_pic(theme_dir + "/logos/" + s.id + ".png", kLogoWideW, kLogoWideH);
                    s.logo_small = load_pic(theme_dir + "/logos/" + s.id + ".png", kLogoSmallW, kLogoSmallH);
                    s.logo_dark = s.logo_wide.dark();
                }
                if (s.pic.px.empty()) s.pic = load_pic(pictures_dir + "/" + s.id + ".png", kPicW, kPicH);
                if (s.pic.px.empty()) s.pic = load_pic(pictures_dir + "/" + s.id + ".jpg", kPicW, kPicH);
            } else if (!s.search) {  // (a collection: the picture the PC app gave it, launcher/consoles/collection_<name>.png)
                s.pic = load_pic(pictures_dir + "/" + s.id + ".png", kPicW, kPicH);
            }
        }
        const int px = v.narrow ? (side_w - kPicW) / 2 : 26, py = y + (kSideRowH - kPicH) / 2;
        auto plate = [&](const Pic &l, int x, int ly) {  // (a dark logo: a light plate behind it)
            if (s.logo_dark) ui::round_rect(cv, x - 6, ly - 4, l.w + 12, l.h + 8, 8, ui::rgb(225, 226, 232));
        };
        if (v.narrow && s.pic.px.empty() && !s.logo_small.px.empty()) {  // (narrow, no picture: the theme's logo)
            const int lx = (side_w - s.logo_small.w) / 2, ly = y + (kSideRowH - s.logo_small.h) / 2;
            plate(s.logo_small, lx, ly);
            draw_pic(cv, s.logo_small, lx, ly);
        } else if (!s.pic.px.empty()) {
            draw_pic(cv, s.pic, px + (kPicW - s.pic.w) / 2, py + (kPicH - s.pic.h) / 2);
        } else {  // (no picture: its tag on its colour; a collection's and the search's, gold and blue)
            ui::round_rect(cv, px, py + 4, kPicW, kPicH - 8, 10, on ? ui::rgb(255, 255, 255, 60) : s.accent);
            f.draw_centred(cv, s.search ? "?" : s.tag, px + kPicW / 2, py + 14, s.search ? 24 : 17, kText, kPicW - 6);
        }
        if (v.narrow) continue;  // (the pictures alone)
        const int tx = px + kPicW + 14, tw = side_w - tx - 22;
        if (!s.logo_wide.px.empty()) {  // (the theme's logo for its name)
            const int ly = y + 7 + (kLogoWideH - s.logo_wide.h) / 2;
            plate(s.logo_wide, tx, ly);
            draw_pic(cv, s.logo_wide, tx, ly);
        }
        else f.draw(cv, s.name, tx, y + 12, 22, kText, tw);
        char count[32];
        snprintf(count, sizeof count, s.items.size() == 1 ? L("%zu jeu") : L("%zu jeux"), s.items.size());
        f.draw(cv, count, tx, y + (s.logo_wide.px.empty() ? 40 : 43), 16, on ? kText : kDim, tw);
    }
    // over the rows that slid out: the logo above, ZL and ZR
    ui::fill(cv, 0, 0, side_w, kListTop - 4, ground);
    ui::fill(cv, 0, kListBottom, side_w, cv.h - 72 - kListBottom, ground);
    const Pic &lg = logo(v.narrow);
    if (!lg.px.empty()) draw_pic(cv, lg, (side_w - lg.w) / 2, v.narrow ? 30 : 22);
    else f.draw(cv, L("Retro Switch"), 26, 40, 34, kText);
    auto badge = [&](const char *b, const char *what, int y) {
        if (v.narrow) what = "";
        const int w = f.width(b, 17) + 18, tw = *what ? f.width(what, 17) + 8 : 0, x = (side_w - w - tw) / 2;
        ui::round_rect(cv, x, y, w, 26, 13, kBadge);
        f.draw_centred(cv, b, x + w / 2, y + 3, 17, kGround);
        if (*what) f.draw(cv, what, x + w + 8, y + 3, 17, kDim);
    };
    if (all.size() > 1) badge("ZL", L("console précédente"), kListTop - 36);
    if (all.size() > 1) badge("ZR", L("console suivante"), kListBottom + 8);
    ui::fill(cv, side_w - 1, 0, 1, cv.h - 72, ui::rgb(56, 58, 66));
}


void draw(const ui::Canvas &cv, ui::Font &f, std::vector<System> &all, View &v, bool app_mode, const std::string &note, bool ftp_on,
          const ftp::Status &fs, const mtp::Status &us) {
    System &s = all[v.sys];
    if (const std::vector<uint32_t> *bg = background(s)) {  // (the theme's background of the console)
        for (int y = 0; y < cv.h; y++) memcpy(cv.row(y), bg->data() + (size_t)y * layout::OUT_W, layout::OUT_W * 4);
    } else {
        ui::gradient(cv, 0, 0, cv.w, cv.h, kGround, kGroundLow);
    }
    // the time and the battery
    const time_t now = time(nullptr) + switch_utc_offset();
    char clock[16];
    strftime(clock, sizeof clock, "%H:%M", gmtime(&now));
    const int clock_x = cv.w - 48 - f.width(clock, 28);
    f.draw(cv, clock, clock_x, 34, 28, kText);
    int percent = 0;
    bool charging = false;
    int head_end = clock_x - 24;
    if (nxhost::battery(&percent, &charging)) {
        percent = std::clamp(percent, 0, 100);
        const uint32_t c = charging ? kAccent : percent <= 15 ? ui::rgb(255, 80, 70) : kText;
        char figure[16];
        snprintf(figure, sizeof figure, "%d %%", percent);
        const int bw = 46, bh = 24, by = 39, bx = clock_x - 28 - bw - 6;
        ui::round_frame(cv, bx, by, bw, bh, 5, 2, c);
        ui::fill(cv, bx + bw + 1, by + 7, 4, bh - 14, c);
        if (percent > 0) ui::round_rect(cv, bx + 4, by + 4, std::max(3, (bw - 8) * percent / 100), bh - 8, 2, c);
        head_end = bx - 12 - f.width(figure, 22);
        f.draw(cv, figure, head_end, 42, 22, charging ? kAccent : kDim);
        head_end -= 24;
    }
    // under them: USB and FTP, as the PC app reaches the card
    {
        const std::string usb = !us.available ? us.why
                                : !us.activity.empty() ? "USB  " + us.activity
                                : us.connected ? L("USB connecté au PC") : L("USB : câble à brancher au PC");
        const std::string ftp = !ftp_on ? L("FTP coupé (Réglages)")
                                : !fs.activity.empty() ? "FTP  " + fs.activity
                                : !fs.client.empty() ? "FTP " + fs.address + " · " + fs.client
                                : "FTP " + fs.address;
        const int right = cv.w - 48, fw = std::min(f.width(ftp, 17), 300);
        f.draw(cv, ftp, right - fw, 80, 17, ftp_on && fs.listening ? kAccent : kDim, 300);
        const int uw = std::min(f.width(usb, 17), 300);
        f.draw(cv, usb, right - fw - 24 - uw, 80, 17, us.available && us.connected ? kAccent : kDim, 300);
        // and the USB drive (a Switch 2's): which one is there, or why none is
        const std::string drive_text = usbstore::label();
        if (!drive_text.empty()) {
            const std::string id = usbstore::drive_id();
            const UsbDrive *u = id.empty() ? nullptr : usb_drive(id);
            const std::string t = id.empty() ? std::string(L("Disque USB : ")) + drive_text
                                             : std::string(L("Disque USB : ")) + (u ? u->name : id) + "  ·  " + drive_text;
            const int tw = std::min(f.width(t, 16), 520);
            if (u) usb_mark(cv, right - tw - 30, 102, 22, u->rgb(), u->mark.empty() ? 0 : u->mark[0]);
            f.draw(cv, t, right - tw, 103, 16, id.empty() ? kDim : kAccent, 520);
        }
    }
    // the console shown: its name, how many games, how to move among them
    const int head_x = side_w + 40;
    ui::round_rect(cv, head_x, 34, 8, 64, 4, s.accent);
    f.draw(cv, s.search ? L("Recherche ") + std::string(s.name) : std::string(s.name), head_x + 22, 30, 34, kText, head_end - head_x - 22);
    char count[96];
    snprintf(count, sizeof count, s.items.size() == 1 ? L("%zu jeu") : L("%zu jeux"), s.items.size());
    std::string sub = count;
    if (s.items.size() > 10) sub += L("  ·  L R : 10 jeux plus loin");
    f.draw(cv, sub, head_x + 22, 76, 19, kDim, 360);

    if (s.items.empty() && s.search) {
        f.draw_centred(cv, L("Aucun jeu ne s'appelle ") + std::string(s.name), main_cx, 300, 34, kText, main_w - 80);
        f.draw_centred(cv, L("Clic du stick gauche : une autre recherche."), main_cx, 360, 22, kDim, main_w - 80);
    } else if (s.items.empty() && s.collection) {
        f.draw_centred(cv, L("Aucun jeu dans « ") + std::string(s.name) + " »", main_cx, 300, 34, kText, main_w - 80);
        f.draw_centred(cv, L("B : Collections, pour y ajouter une recherche (« mario »…) ou un jeu."), main_cx, 360, 22, kDim, main_w - 80);
    } else if (s.items.empty()) {
        f.draw_centred(cv, L("Aucun jeu ") + std::string(s.name), main_cx, 300, 34, kText, main_w - 80);
        if (!s.exts) {
            f.draw_centred(cv, L("Compilez-en avec l'app Retro Switch sur le PC : elle les envoie par USB ou Wi-Fi."), main_cx, 360, 22, kDim, main_w - 60);
            f.draw_centred(cv, L("/switch/retro-switch/<nom>.nro et /retro-switch/games/<nom>/"), main_cx, 394, 22, kDim, main_w - 60);
        } else {
            f.draw_centred(cv, L("Ajoutez vos ROM avec l'app Retro Switch, ou copiez-les dans :"), main_cx, 360, 22, kDim, main_w - 60);
            f.draw_centred(cv, rom_dir("", s) + "/", main_cx, 394, 22, kDim, main_w - 60);
        }
    } else if (v.style == kShelf) {
        draw_shelf(cv, f, s, v.pos, v.sel[v.sys]);
    } else if (v.style == kCovers) {
        draw_flow(cv, f, s, v.pos, v.sel[v.sys]);
    } else if (v.style == kCarts) {
        draw_carts(cv, f, s, v.pos, v.sel[v.sys]);
    } else if (v.style == kGrid) {
        draw_grid(cv, f, s, v.sel[v.sys]);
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
        draw_name(cv, f, s.items[sel], kRowY + kTileSize + 44, 30, 22);
    }
    int warn_y = cv.h - 72 - 44;
    if (s.exts && !s.core_note.empty() && !s.items.empty()) f.draw_centred(cv, s.core_note, main_cx, warn_y, 20, kWarn, main_w - 60), warn_y -= 28;
    if (!app_mode && !s.exts) f.draw_centred(cv, L("Lancé depuis l'album : un jeu 3DS a besoin du mode application (R en lançant un jeu)."), main_cx, warn_y, 20, kWarn, main_w - 60), warn_y -= 28;
    if (!note.empty()) f.draw_centred(cv, note, main_cx, warn_y, 20, kWarn, main_w - 60);
    draw_side(cv, f, all, v);  // (over the covers that slid out to the left)

    ui::fill(cv, 0, cv.h - 72, cv.w, 72, kBar);
    // the buttons' hints, right-aligned: their width measured
    std::vector<std::pair<const char *, std::string>> hints;
    if (!s.items.empty()) {
        hints.push_back({"X", L("Fiche")});
        hints.push_back({"Y", L(style_name[(v.style + 1) % kStyles])});
        const Item &shown = s.items[std::min<size_t>(v.sel[v.sys], s.items.size() - 1)];
        const bool dump = shown.sys_id ? !strcmp(shown.sys_id, "switch") || !strcmp(shown.sys_id, "switch2") : is_switch_dumps(s);
        hints.push_back({"A", dump && !shown.direct ? "BreRun" : L("Lancer")});
    }
    hints.push_back({"B", L("Collections")});
    hints.push_back({"LS", L("Chercher")});
    hints.push_back({"RS", v.narrow ? L("Noms") : L("Réduire")});
    hints.push_back({"−", L("Réglages")});
    hints.push_back({"+", L("Quitter")});
    draw_hints(cv, f, hints, cv.h - 52, 24, cv.w - 32);
}
}  // namespace

int main(int argc, char **argv) {
    std::set_terminate([] {
        nxhost::shutdown();
        nxhost::error_dialog(L("Retro Switch s'est arrêté sur une erreur interne."), "");
        nxhost::exit_process();
    });
    const std::string self = argc > 0 && argv[0] ? argv[0] : "sdmc:/switch/retro-switch.nro";
    // the card's root: sdmc:, or the folder given (the PC test build)
    const std::string root = argc > 1 && argv[1][0] != '-' ? argv[1] : "sdmc:";
    const std::string state = root + "/retro-switch/launcher";
    mkdir((root + "/retro-switch").c_str(), 0777);
    mkdir(state.c_str(), 0777);
    pictures_dir = state + "/consoles";
    backgrounds_dir = state + "/backgrounds";
    {  // the menu's language (« Réglages »), else the console's own (French, or English)
        const std::string l = read_line(state + "/lang.txt");
        lang::set(l.empty() ? nxhost::system_language() : l);
    }
    {  // the menu's theme (« Réglages »), if it's still on the card
        const std::string t = read_line(state + "/theme.txt");
        if (!t.empty() && is_file(root + "/retro-switch/themes/" + t + "/theme.txt")) theme_dir = root + "/retro-switch/themes/" + t;
    }

    const char *why = nullptr;
    if (!nxhost::init(&why, false)) {
        nxhost::error_dialog(L("La Switch n'a pas pu préparer l'affichage."), why ? why : "");
        return 0;
    }
    ui::Font font;
    const void *ttf;
    size_t ttf_size;
    if (nxhost::system_font(&ttf, &ttf_size)) font.load(ttf, ttf_size);

    sort_by_year = read_line(state + "/sort.txt") == "year";
    {  // the background music (the PC app's tracks on the card): on unless « Réglages » turned it off, at its volume (50 %)
        const std::string vol = read_line(state + "/music_volume.txt");
        music::init(root, read_line(state + "/music.txt") != "off", vol.empty() ? 50 : std::clamp(atoi(vol.c_str()), 0, 100));
    }
    usbstore::start(root);  // (the USB drive, a Switch 2's: watched for, its games in the lists once it's there)
    std::vector<System> all = systems();
    find_all(root, all, state);
    View v;
    v.sel.assign(all.size(), 0);
    const std::string last_sys = read_line(state + "/console.txt");
    for (size_t i = 0; i < all.size(); i++)
        if (last_sys == all[i].id) v.sys = (int)i;
    {  // the layout (Y): the shelf, unless another was chosen
        const std::string st = read_line(state + "/view.txt");
        for (int k = 0; k < kStyles; k++)
            if (st == style_id[k]) v.style = k;
    }
    v.narrow = read_line(state + "/column.txt") == "narrow";
    side_set(v.narrow ? kSideNarrow : kSideFull);
    const bool app_mode = nxhost::is_application();
    std::string note;
    ui::Repeat repeat(60);
    bool touching = false;
    const std::string ftp_file = state + "/ftp.txt";
    bool ftp_on = read_line(ftp_file) != "off";
    if (ftp_on) ftp::start(root);
    uint64_t ftp_seen = 0, usb_seen = 0;
    mtp::start(root + "/");

    std::string search_q;  // the search shown in its tab (the left stick's click), "" none
    auto switch_to = [&](int sys) {
        v.sys = (sys % (int)all.size() + (int)all.size()) % (int)all.size();
        v.pos = (float)v.sel[v.sys];
        v.scroll = 0;
        note.clear();
        write_line(state + "/console.txt", all[v.sys].id);
    };

    ColView cv;
    // the collections changed: written, their tabs made again; the tab shown stays (a collection renamed: its new tab), the
    // consoles' chosen games kept
    auto collections_apply = [&](const std::string &shown) {
        save_collections(state + "/collections.txt", cv.cols);
        const size_t consoles = std::count_if(all.begin(), all.end(), [](const System &s) { return !s.collection; });
        add_collections(all, cv.cols, state);
        add_search(all, search_q);
        v.sel.resize(consoles);
        v.sel.resize(all.size(), 0);
        int at = -1;
        for (size_t i = 0; i < all.size(); i++)
            if (all[i].id == shown) at = (int)i;
        v.sys = at >= 0 ? at : std::min(v.sys, (int)all.size() - 1);
        v.pos = (float)v.sel[v.sys], v.scroll = 0;
    };

    GameView gv;
    ManualView mv;
    SettingsView sv;
    UsbAsk ua;
    g_sd_root = root;
    uint64_t usb_gen = usbstore::generation();
    // the lists made again (the drive came or went, a game moved): the console and the game shown stay
    auto relist = [&] {
        const std::string shown = all[v.sys].id;
        const int at = v.sel[v.sys];
        const std::string key = at < (int)all[v.sys].items.size() ? all[v.sys].items[at].key : "";
        find_all(root, all, state);
        add_search(all, search_q);
        v.sel.assign(all.size(), 0);
        v.sys = 0;
        for (size_t i = 0; i < all.size(); i++)
            if (all[i].id == shown) v.sys = (int)i;
        for (size_t i = 0; i < all[v.sys].items.size(); i++)
            if (all[v.sys].items[i].key == key) v.sel[v.sys] = (int)i;
        v.pos = (float)v.sel[v.sys], v.scroll = 0;
        gv.sys = -1;
    };
    auto settings_load = [&] {
        sv.rows = settings_rows(root, all[v.sys], sv.page, sv.intro);
        sv.row = std::clamp(sv.row, 0, std::max(0, (int)sv.rows.size() - 1));
    };

    while (nxhost::main_loop()) {
        nxhost::Input in{};
        nxhost::read_input(in);
        uint32_t press = repeat.step(in.held, in.down);
        {  // the music: the tab shown's (a collection's, a search's: every console's), the next bit of it queued
            static std::string shown = "\x01";
            const System &cur = all[std::min<size_t>(v.sys, all.size() - 1)];
            const std::string id = cur.collection || cur.search ? "" : cur.id;
            if (id != shown) music::show(id), shown = id;
            music::tick();
        }
        if (mv.open) {  // the manual: left and right the page, L and R ten, Y zoom, up and down move a zoomed page, B back to the game
            if (in.down & (ui::BTN_B | ui::BTN_PLUS)) {
                mv.open = false;
            } else {
                int page = mv.page;
                if (press & ui::BTN_RIGHT) page++;
                if (press & ui::BTN_LEFT) page--;
                if (in.down & ui::BTN_R) page += 10;
                if (in.down & ui::BTN_L) page -= 10;
                if (in.screen_touch && !touching) page += in.sx < layout::OUT_W / 3 ? -1 : in.sx > layout::OUT_W * 2 / 3 ? 1 : 0;
                mv.page = std::clamp(page, 0, std::max(0, mv.pages - 1));
                if (in.down & ui::BTN_Y) mv.zoom = !mv.zoom;
                manual_load(mv);
                if (mv.zoom) {
                    if (in.held & ui::BTN_DOWN) mv.y += 22;
                    if (in.held & ui::BTN_UP) mv.y -= 22;
                    mv.y = std::clamp(mv.y, 0.0f, std::max(0.0f, (float)(mv.img.h - kManualH)));
                }
            }
            touching = in.screen_touch;
            if (mv.open) {
                int stride = 0;
                uint32_t *px = nxhost::frame_begin(stride);
                if (!px) break;
                draw_manual({px, layout::OUT_W, layout::OUT_H, stride}, font, mv);
                nxhost::frame_end();
                continue;
            }
            in.down = 0, press = 0;
        }
        if (usbstore::generation() != usb_gen && !usbstore::job().running) usb_gen = usbstore::generation(), relist();
        if (ua.open) {  // « Envoyer vers l'USB » / « Remettre sur la SD »: A yes, B no; while it moves B stops it; at its end A or B
            const usbstore::Job j = usbstore::job();
            if (j.running) {
                if (in.down & ui::BTN_B) usbstore::cancel();
            } else if (j.done) {
                if (in.down & (ui::BTN_A | ui::BTN_B)) usbstore::forget(), ua = UsbAsk{}, gv.open = false;
            } else if (!ua.said.empty()) {
                if (in.down & (ui::BTN_A | ui::BTN_B)) ua = UsbAsk{};
            } else if (in.down & ui::BTN_A) {
                std::string why;
                if (!usbstore::begin_move(root, ua.files, ua.to_usb, why)) ua.said = why;
            } else if (in.down & ui::BTN_B) {
                ua = UsbAsk{};
            }
            if (ua.open) {
                int stride = 0;
                uint32_t *px = nxhost::frame_begin(stride);
                if (!px) break;
                const ui::Canvas c{px, layout::OUT_W, layout::OUT_H, stride};
                System &s = all[v.sys];
                const int sel = std::min(v.sel[v.sys], std::max(0, (int)s.items.size() - 1));
                if (gv.open && !s.items.empty()) draw_game(c, font, s, s.items[sel], gv);
                else ui::gradient(c, 0, 0, c.w, c.h, kGround, kGroundLow);
                draw_usb_panel(c, font, ua, usbstore::job());
                nxhost::frame_end();
                continue;
            }
            in.down = 0, press = 0;
        }
        if (gv.open) {  // the game's page: left and right another game, up and down its summary, Y turns its box, X its manual, A starts it
            System &s = all[v.sys];
            int &sel = v.sel[v.sys];
            const int n = (int)s.items.size();
            if (!n || (in.down & (ui::BTN_B | ui::BTN_PLUS))) {
                gv.open = false;
                in.down = 0, press = 0;
            } else {
                sel = std::min(sel, n - 1);
                if (press & ui::BTN_RIGHT) sel = std::min(sel + 1, n - 1);
                if (press & ui::BTN_LEFT) sel = std::max(sel - 1, 0);
                if (gv.sys != v.sys || gv.index != sel) game_load(gv, s.items[sel], s, font), gv.sys = v.sys, gv.index = sel;
                v.pos = (float)sel;
                if (press & ui::BTN_DOWN) gv.first = std::min(gv.first + 1, std::max(0, (int)gv.lines.size() - gv.rows));
                if (press & ui::BTN_UP) gv.first = std::max(gv.first - 1, 0);
                const bool tap_box = in.screen_touch && !touching && in.sx < kPanelX - 20 && in.sy > 110 && in.sy < 600;
                if (((in.down & ui::BTN_Y) || tap_box) && gv.back.w) gv.turned = !gv.turned;
                if ((in.down & ui::BTN_R) && !mv.open) {  // (onto the USB drive, or back to the card)
                    const Item &g = s.items[sel];
                    ua = UsbAsk{};
                    ua.open = true, ua.title = g.title, ua.to_usb = !g.on_usb, ua.files = g.files;
                    if (g.files.empty())
                        ua.said = L("Celui-ci ne se range pas sur le disque USB : seuls les jeux Switch, les ROM et les données des portages y vont.");
                    else if (usbstore::root().empty())
                        ua.said = std::string(g.on_usb ? L("Branche le disque USB pour remettre ce jeu sur la carte SD.")
                                                       : L("Branche un disque USB (FAT32 ou exFAT) en bas de la console, puis recommence.")) +
                                  (usbstore::label().empty() ? std::string() : std::string(" (") + usbstore::label() + ")");
                    else ua.bytes = usbstore::size_of(g.on_usb ? usbstore::root() : root, g.files);
                    continue;
                }
                if ((in.down & ui::BTN_X) && gv.pages) {
                    const Item &g = s.items[sel];
                    mv = ManualView{};
                    mv.open = true, mv.dir = g.dir + "/notices/" + g.base, mv.pages = gv.pages, mv.title = g.title;
                }
                if (in.down & ui::BTN_A) {
                    gv.open = false;  // (started below, as from the list)
                    in.down = ui::BTN_A, press = 0;
                } else {
                    touching = in.screen_touch;
                    gv.turn += ((gv.turned ? 1.0f : 0.0f) - gv.turn) * 0.18f;
                    if (std::fabs(gv.turn - (gv.turned ? 1.0f : 0.0f)) < 0.003f) gv.turn = gv.turned ? 1.0f : 0.0f;
                    int stride = 0;
                    uint32_t *px = nxhost::frame_begin(stride);
                    if (!px) break;
                    if (mv.open) draw_manual({px, layout::OUT_W, layout::OUT_H, stride}, font, mv);
                    else draw_game({px, layout::OUT_W, layout::OUT_H, stride}, font, s, s.items[sel], gv);
                    nxhost::frame_end();
                    continue;
                }
            }
        }
        if (sv.open) {  // « Réglages »: up and down choose, left, right and A change, Y back to the default, L and R the page, B out
            if (in.down & (ui::BTN_B | ui::BTN_MINUS | ui::BTN_PLUS)) {
                sv.open = false;
                if (sv.cores_changed) {  // (another emulator: the lists again, the console shown stays)
                    const std::string shown = all[v.sys].id;
                    find_all(root, all, state);
                    add_search(all, search_q);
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
                    if (cur.menu_key == "usbname") {  // (a drive's name: A types it; Y leaves it)
                        std::string t;
                        if ((in.down & ui::BTN_A) && ask(L("Nom du disque USB"), cur.value, t) && !t.empty())
                            write_line(cur.file, t), g_drives = usb_drives(state), sv.cores_changed = true, settings_load();
                        step = 0, in.down &= ~ui::BTN_Y;
                    }
                    if ((in.down & ui::BTN_Y) && !cur.menu_key.empty()) cur.value = cur.def, write_line(cur.file, cur.value), step = 0;
                    if ((step || (in.down & ui::BTN_Y)) && !cur.usb_id.empty()) sv.cores_changed = true;  // (its games' marks made again)
                    if (step) {
                        row_step(root, all[v.sys], cur, step);
                        if (cur.emulator) sv.cores_changed = true, find_all(root, all, state), settings_load();
                    }
                    if ((step || (in.down & ui::BTN_Y)) && !cur.usb_id.empty()) g_drives = usb_drives(state);
                    if ((step || (in.down & ui::BTN_Y)) && cur.menu_key == "sort") {  // (the lists in the new order, once the page closes)
                        sort_by_year = cur.value == "year";
                        sv.cores_changed = true;
                    }
                    if ((step || (in.down & ui::BTN_Y)) && cur.menu_key == "lang") {  // (another language: the menu starts again in it)
                        const std::string want = cur.value.empty() ? nxhost::system_language() : cur.value;
                        if (want != lang::code()) {
                            lang::set(want);
                            music::stop();
                            if (nxhost::set_next_load(self.c_str(), ("\"" + self + "\"").c_str())) break;
                        }
                    }
                    if ((step || (in.down & ui::BTN_Y)) && cur.menu_key == "music") music::set_on(cur.value != "off");
                    if ((step || (in.down & ui::BTN_Y)) && cur.menu_key == "music_volume")
                        music::set_volume(cur.value.empty() ? 50 : atoi(cur.value.c_str()));
                    if ((step || (in.down & ui::BTN_Y)) && cur.menu_key == "ftp" && ftp_on != (cur.value != "off")) {
                        ftp_on = cur.value != "off";
                        if (ftp_on) ftp::start(root);
                        else ftp::stop();
                    }
                    if ((in.down & ui::BTN_Y) && cur.menu_theme) cur.value = "", row_step(root, all[v.sys], cur, 0);
                    if ((in.down & ui::BTN_Y) && !cur.emulator && !cur.menu_theme && cur.menu_key.empty())
                        cur.value.clear(), ra::cfg_set(cur.file, cur.key, "");
                    if ((in.down & ui::BTN_Y) && cur.emulator) set_core_override(root, all[v.sys].id, ""), cur.value.clear(), sv.cores_changed = true;
                }
                if (in.screen_touch && !touching && in.sy >= kTabsY && in.sy < kTabsY + kTabH && in.sx < 700) {
                    const int p = in.sx < 64 + font.width(L("Toutes les consoles"), 22) + 48 ? 0 : 1;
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
        if (cv.open) {  // « Collections »: up and down choose, A does what the row says, X takes away, Y renames, B back
            auto rows = collection_rows(all, cv);
            cv.row = std::clamp(cv.row, 0, std::max(0, (int)rows.size() - 1));
            if (in.down & (ui::BTN_B | ui::BTN_PLUS)) {
                if (cv.col >= 0 && !(in.down & ui::BTN_PLUS)) {
                    cv.row = cv.col, cv.col = -1, cv.confirm = -1, cv.note.clear();
                } else {
                    cv.open = false;
                    if (!cv.last.empty())  // (the collection made or changed: its tab shown)
                        for (size_t i = 0; i < all.size(); i++)
                            if (all[i].collection && cv.last == all[i].name) switch_to((int)i);
                }
                in.down = 0;
            } else if (in.screen_touch && !touching && in.sy >= kSetTop && in.sy < settings_bottom({nullptr, layout::OUT_W, layout::OUT_H, 0})) {
                const int i = (int)((in.sy - kSetTop + cv.scroll) / kSetRowH);
                if (i >= 0 && i < (int)rows.size()) {
                    if (i == cv.row) in.down |= ui::BTN_A;
                    else cv.row = i, cv.confirm = -1, cv.note.clear();
                }
            }
            if (cv.open && collections_step(cv, rows, in.down, press)) {
                std::string shown = all[v.sys].id;
                if (all[v.sys].collection && cv.col >= 0 && !cv.last.empty()) {  // (the collection shown renamed: its tab by its new name)
                    shown = collection_id(cv.last);
                }
                collections_apply(shown);
                rows = collection_rows(all, cv);
                cv.row = std::clamp(cv.row, 0, std::max(0, (int)rows.size() - 1));
            }
            touching = in.screen_touch;
            const int view_h = settings_bottom({nullptr, layout::OUT_W, layout::OUT_H, 0}) - kSetTop;
            const float want = std::clamp((float)(cv.row * kSetRowH) - view_h / 2.0f + kSetRowH / 2.0f, 0.0f,
                                          std::max(0.0f, (float)(rows.size() * kSetRowH) - view_h));
            cv.scroll += (want - cv.scroll) * 0.3f;
            if (cv.open) {
                int stride = 0;
                uint32_t *px = nxhost::frame_begin(stride);
                if (!px) break;
                draw_collections({px, layout::OUT_W, layout::OUT_H, stride}, font, all, cv, rows);
                nxhost::frame_end();
                continue;
            }
        }
        if (in.down & ui::BTN_B && !sv.open) {  // « Collections », on the one shown if it's a collection's tab, the game chosen noted
            const System &s = all[v.sys];
            cv = ColView{};
            cv.open = true;
            cv.cols = load_collections(state + "/collections.txt");
            cv.search = search_q;
            cv.all = &all;
            if (!s.items.empty()) {
                const Item &g = s.items[std::min<size_t>(v.sel[v.sys], s.items.size() - 1)];
                if (g.key != "~install") {
                    cv.pick = g.sys_id ? g.key : game_ref(s, g);
                    cv.pick_title = g.title;
                    cv.pick_console = g.sys_id ? g.detail.substr(0, g.detail.find(" · ")) : s.name;
                }
            }
            if (s.collection && !s.search) {
                cv.from_col = s.name;
                for (int i = 0; i < (int)cv.cols.size(); i++)
                    if (cv.cols[i].name == s.name) cv.col = i;
            }
            in.down = 0;
        }
        if (in.down & ui::BTN_MINUS && !sv.open) {
            sv.open = true;
            sv.page = all[v.sys].exts && (!app_of(all[v.sys].id) || is_switch_dumps(all[v.sys])) && !all[v.sys].collection ? 1 : 0;
            sv.row = 0, sv.scroll = 0;
            settings_load();
            in.down = 0;
        }
        if (in.down & ui::BTN_PLUS) break;
        if (in.down & ui::BTN_ZL) switch_to(v.sys - 1);
        if (in.down & ui::BTN_ZR) switch_to(v.sys + 1);
        if (in.down & ui::BTN_LS) {  // a search: every console's games whose name has the word, in a tab of their own
            std::string t;
            if (ask(L("Chercher un jeu sur toutes les consoles : mario, zelda, sonic…"), search_q, t)) {
                const bool was = all[v.sys].search;
                search_q = t;
                add_search(all, search_q);
                v.sel.resize(all.size(), 0);
                if (!search_q.empty()) {
                    v.sel.back() = 0;
                    switch_to((int)all.size() - 1);
                } else if (was) {
                    switch_to(0);
                } else {
                    v.sys = std::min(v.sys, (int)all.size() - 1);
                }
            }
        }
        bool menu_chord = false;  // (A + X on a dump: its launcher's menu, in place of Direct)
        if ((in.down & ui::BTN_A) && ((in.down | in.held) & ui::BTN_X) && !all[v.sys].items.empty())
            menu_chord = !all[v.sys].items[std::min<size_t>(v.sel[v.sys], all[v.sys].items.size() - 1)].dump.empty();
        if (!menu_chord && (in.down & ui::BTN_X) && !all[v.sys].items.empty()) {  // the game's page
            const System &s = all[v.sys];
            if (s.items[std::min<size_t>(v.sel[v.sys], s.items.size() - 1)].key != "~install") gv = GameView{}, gv.open = true;
        }
        if (in.down & ui::BTN_RS) {  // the column narrow (its pictures, the square logo) or whole again
            v.narrow = !v.narrow;
            side_set(v.narrow ? kSideNarrow : kSideFull);
            write_line(state + "/column.txt", v.narrow ? "narrow" : "full");
        }
        if (in.down & ui::BTN_Y) {
            v.style = (v.style + 1) % kStyles;
            write_line(state + "/view.txt", style_id[v.style]);
        }
        if (theme_changed) {  // (another theme: the column's pictures and the background looked for again)
            theme_changed = false;
            for (System &x : all) x.pic_tried = false;
            shown_bg = {};
        }
        const ftp::Status fs = ftp::status();
        const mtp::Status us = mtp::status();
        {  // awake while a PC is at the card (USB in use in the last two minutes, or the FTP on): asked again every two seconds
            static bool awake = false;
            static int asked = 0;
            const bool want = ftp_on || (us.connected && us.idle_s < 120) || !us.activity.empty();
            if (want != awake || (want && ++asked % 120 == 0)) nxhost::keep_awake(want), awake = want;
        }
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
            add_search(all, search_q);
            v.sel.assign(all.size(), 0);
            v.sys = 0;
            for (size_t i = 0; i < all.size(); i++)
                if (all[i].id == shown) v.sys = (int)i;
            v.pos = v.scroll = 0;
        }
        // a tap on a console in the column
        if (in.screen_touch && !touching && in.sx < side_w && in.sy >= kListTop && in.sy < kListBottom) {
            for (int i = 0; i < (int)all.size(); i++) {
                const int y = side_row_y(i, v.side);
                if (in.sy >= y && in.sy < y + kSideRowH) switch_to(i);
            }
        }
        System &s = all[v.sys];
        int &sel = v.sel[v.sys];
        const int n = (int)s.items.size();
        if (n) {
            sel = std::min(sel, n - 1);
            if (press & ui::BTN_RIGHT) sel = std::min(sel + 1, n - 1);
            if (press & ui::BTN_LEFT) sel = std::max(sel - 1, 0);
            if ((press & ui::BTN_DOWN) || (in.down & ui::BTN_R)) sel = std::min(sel + 10, n - 1);  // (ten games further, or back)
            if ((press & ui::BTN_UP) || (in.down & ui::BTN_L)) sel = std::max(sel - 10, 0);
            bool launch = in.down & ui::BTN_A;
            if (in.screen_touch && !touching) {
                if (v.style != kIcons) {
                    const int i = v.style == kShelf    ? shelf_hit(s, v.pos, in.sx, in.sy)
                                  : v.style == kCovers ? flow_hit(s, v.pos, in.sx, in.sy)
                                  : v.style == kCarts  ? carts_hit(s, font, v.pos, in.sx, in.sy)
                                                       : grid_hit(s, sel, in.sx, in.sy);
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
                const DirectStart from_usb = g.on_usb && !g.usb_absent ? usb_start(root, g) : DirectStart{};
                if (!from_usb.nro.empty()) {  // (a Switch 2 dump on the drive there: BreRun reads it from the drive itself)
                    music::stop();
                    usbstore::stop();  // (the drive let go: BreRun opens it)
                    if (nxhost::set_next_load(from_usb.nro.c_str(), from_usb.args.c_str())) break;
                    note = L("Le chargeur homebrew ne permet pas de lancer un autre .nro : ouvrez Retro Switch depuis le menu homebrew.");
                } else if (g.on_usb && g.usb_absent) {
                    const UsbDrive *u = usb_drive(g.usb_id);
                    note = std::string(L("Ce jeu est sur le disque USB « ")) + (u ? u->name : g.usb_id) + L(" », qui n'est pas branché.");
                } else if (g.on_usb) {
                    note = L("Celui-ci ne se lance pas depuis le disque USB (seuls les jeux Switch 2 en .nup, par BreRun) : sur sa fiche (X), R le remet sur la carte SD.");
                } else if (g.nro.empty()) {
                    note = g.sys_id ? g.sys_note : s.core_note;
                } else {
                    // a 3DS game: the .nro alone (its own start screen); a ROM: the core with the ROM's path, as RetroArch's take it
                    // (a game of a collection: as its own console starts it)
                    const App *app = app_of(g.sys_id ? g.sys_id : s.id);
                    std::string line = g.rom.empty() ? "\"" + g.nro + "\"" : "\"" + g.nro + "\" \"" + g.rom + "\"";
                    if (const Alt *alt = alt_of(g.nro); alt && !alt->takes_game) {  // (SW2SNES: opened alone, on the console's folder)
                        line = "\"" + g.nro + "\"";
                        if (!strcmp(alt->id, "sw2snes")) json_set(root + "/switch/sw2snes/settings.json", "romDir", root + "/retro-switch/roms/snes");
                        if (!strcmp(alt->id, "n-launcher")) {  // (its library on the dumps' folder; no update check: the console stays offline)
                            kv_set(root + "/switch/n-launcher/menu.cfg", "games", "/Games");
                            kv_set(root + "/switch/n-launcher/menu.cfg", "check_updates", "0");
                        }
                    }
                    if (app && app->give == Give::game_flag) line = "\"" + g.nro + "\" --game \"" + g.rom + "\"";  // (Dolphin, as its forwarders)
                    if (app && app->give == Give::vita_id)  // (Vita3K's launcher: -g <title id> starts the game; the install entry, it alone)
                        line = g.key == "~install" ? "\"" + g.nro + "\"" : "\"" + g.nro + "\" -g " + g.rom;
                    if (app && app->give == Give::launch_json) {  // (SW2PS2: the game in its launch.json, the program alone)
                        const size_t slash = g.rom.rfind('/');
                        write_line(root + "/switch/sw2ps2/launch.json",
                                   "{\"dir\":" + json_text(g.rom.substr(0, slash)) + ",\"name\":" + json_text(g.rom.substr(slash + 1)) + "}");
                        line = "\"" + g.nro + "\"";
                    }
                    std::string start = g.nro;
                    if (!g.dump.empty()) {  // (Direct: the dump given to the launcher chosen, its menu skipped)
                        const DirectStart d = direct_start(root, g.sys_id ? g.sys_id : s.id, g.nro, g.dump, self, menu_chord);
                        if (!d.nro.empty()) start = d.nro, line = d.args;
                    }
                    music::stop();  // (silence before the game: its own sound comes)
                    if (nxhost::set_next_load(start.c_str(), line.c_str())) break;
                    note = L("Le chargeur homebrew ne permet pas de lancer un autre .nro : ouvrez Retro Switch depuis le menu homebrew.");
                }
            }
        }
        touching = in.screen_touch;
        const float want = std::max(0.0f, (float)(sel * (kTileSize + kGap)) - (main_w - 80 - kTileSize) / 2.0f);
        v.scroll += (want - v.scroll) * 0.25f;
        {  // the column: the console shown kept in view, near the middle
            const float room = kListBottom - kListTop;
            const float want_side = std::clamp((float)(v.sys * kSideRowH) - room / 2 + kSideRowH / 2.0f, 0.0f,
                                               std::max(0.0f, (float)(all.size() * kSideRowH) - room));
            v.side += (want_side - v.side) * 0.25f;
            if (std::fabs(want_side - v.side) < 0.5f) v.side = want_side;
        }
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
