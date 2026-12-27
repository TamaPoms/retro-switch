// SPDX-License-Identifier: GPL-2.0-only
// The cheats' platform on the console (br_cheat_host.h): the game's memory as NX2 BreRun's Direct loader has it in this process (its
// main module where the loader mapped it, its data after its code or apart; its heap after the host's part, nx2-relink's svc.c), the
// card through the file system service (the game's threads can't use the C library: nx2.h), the log through nx2_log.
#include <switch.h>
#include <string.h>
#include "nx2.h"
#include "br_cheat_host.h"
#include "br_cheats.h"

extern char iz_dir[];  // (boot.c: the game's data folder, sdmc:/switch/nx2-brerun/contents/<title id>)
void br_heap_extent(u64 *base, u64 *most);  // (svc.c, as port/brerun/apply.py adds it)

static uint8_t build_id[32];
static bool have_build;
static FsFileSystem *sd;

// (nso.c, as the main module is read: its module id, the cheats' build id)
void br_cheats_note_build(const unsigned char *id) {
    memcpy(build_id, id, sizeof build_id);
    have_build = true;
}

static const Nx2Module *main_module(void) {
    for (unsigned i = 0; i < nx2_module_count; i++)
        if (nx2_modules[i].name && !strcmp(nx2_modules[i].name, "main")) return &nx2_modules[i];
    return NULL;
}

// The menu in French when the console is (its system language, as the settings service says it; the language BreRun gives the game
// when the service can't be asked)
static void choose_language(void) {
    u64 code = 0;
    bool asked = false;
    if (R_SUCCEEDED(setInitialize())) {
        asked = R_SUCCEEDED(setGetSystemLanguage(&code));
        setExit();
    }
    if (!asked) {
        extern uint64_t iz_game_language_override;  // (boot.c: "fr", "en-US"... as text, or 0)
        code = iz_game_language_override;
    }
    const char *tag = (const char *)&code;
    br_lang_fr = tag[0] == 'f' && tag[1] == 'r';
    nx2_log("[cheats] the menu's language: %s (%s)\n", br_lang_fr ? "French" : "English", asked ? "the console's" : "the game's");
}

// (main.c, before the game starts: the host's thread, its C library)
void br_cheats_start(void) {
    choose_language();
    if (!have_build || !main_module()) {
        nx2_log("[cheats] no main module: no codes\n");
        return;
    }
    sd = fsdevGetDeviceFileSystem("sdmc");
    u64 title = 0;
    const char *slash = strrchr(iz_dir, '/');
    for (const char *p = slash ? slash + 1 : ""; *p; p++) {
        const char c = *p;
        const int d = c >= '0' && c <= '9' ? c - '0' : c >= 'a' && c <= 'f' ? c - 'a' + 10 : c >= 'A' && c <= 'F' ? c - 'A' + 10 : -1;
        if (d < 0) {
            title = 0;
            break;
        }
        title = title << 4 | (u64)d;
    }
    br_cheats_open(iz_dir, title, build_id);
}

// (direct_hud.inc, each frame the game shows)
void br_cheats_tick(void) {
    br_cheats_frame(armTicksToNs(armGetSystemTick()));
}

void br_plat_regions(BrRegions *out) {
    memset(out, 0, sizeof *out);
    const Nx2Module *m = main_module();
    if (m) out->main = (BrRange){(u64)(uintptr_t)m->text, m->end};
    u64 base = 0, most = 0;
    br_heap_extent(&base, &most);
    out->heap = (BrRange){base, most};
    svcGetInfo(&out->alias.base, InfoType_AliasRegionAddress, CUR_PROCESS_HANDLE, 0);
    svcGetInfo(&out->alias.size, InfoType_AliasRegionSize, CUR_PROCESS_HANDLE, 0);
    svcGetInfo(&out->aslr.base, InfoType_AslrRegionAddress, CUR_PROCESS_HANDLE, 0);
    svcGetInfo(&out->aslr.size, InfoType_AslrRegionSize, CUR_PROCESS_HANDLE, 0);
}

uint64_t br_plat_translate(uint64_t a) {
    const Nx2Module *m = main_module();
    if (!m) return a;
    const u64 text = (u64)(uintptr_t)m->text, data = (u64)(uintptr_t)m->data;
    if (a >= text + m->data_off && a < text + m->end && data != text + m->data_off) return data + (a - text - m->data_off);
    return a;
}

// Mapped, readable (and writable): each region the kernel has there, as it says (a code reaching a wrong address is skipped, not a
// fault that ends the game). The last region asked of is kept: a code reaches the same places each time.
static MemoryInfo last;
static bool region_at(u64 a, MemoryInfo *out) {
    if (last.size && a >= last.addr && a - last.addr < last.size) {
        *out = last;
        return true;
    }
    u32 page = 0;
    if (R_FAILED(svcQueryMemory(&last, &page, a))) {
        last.size = 0;
        return false;
    }
    *out = last;
    return true;
}

bool br_plat_access(uint64_t a, size_t n, bool write) {
    const u32 want = write ? (Perm_R | Perm_W) : Perm_R;
    while (n) {
        MemoryInfo info;
        if (!region_at(a, &info) || info.type == MemType_Unmapped || (info.perm & want) != want || (info.attr & MemAttr_IsBorrowed))
            return false;
        const u64 left = info.addr + info.size - a;
        if (left >= n) return true;
        a += left, n -= (size_t)left;
    }
    return true;
}

// The pages of [base, base + size) that are there and writable, of the kinds a game keeps its state in, added to out (adjacent ones
// joined). `normal_only`: in the alias region, only what the game mapped there itself with MapPhysicalMemory (its stacks, transfer
// and shared memory, I/O are left alone)
static unsigned add_pages(BrRange *out, unsigned n, unsigned room, u64 base, u64 size, bool normal_only) {
    for (u64 a = base; base && a < base + size && n < room;) {
        MemoryInfo info;
        u32 page = 0;
        if (R_FAILED(svcQueryMemory(&info, &page, a)) || !info.size) break;
        const u64 end = info.addr + info.size;
        const bool kind = normal_only ? info.type == MemType_Normal : info.type != MemType_Unmapped && info.type != MemType_Io;
        if (kind && (info.perm & (Perm_R | Perm_W)) == (Perm_R | Perm_W) && !(info.attr & MemAttr_IsBorrowed)) {
            const u64 from = info.addr < a ? a : info.addr, to = end > base + size ? base + size : end;
            if (n && out[n - 1].base + out[n - 1].size == from) out[n - 1].size += to - from;
            else out[n++] = (BrRange){from, to - from};
        }
        if (end <= a) break;
        a = end;
    }
    return n;
}

// The game's memory to search: the main module's data and bss, the heap's pages that are there and writable, and the memory the
// game mapped in the alias region (a Switch 2 game's allocator takes most of its memory so: 860 MB of Zelda's, 2026-12-27)
unsigned br_plat_ranges(BrRange *out, unsigned room) {
    unsigned n = 0;
    const Nx2Module *m = main_module();
    if (m && room) {
        const u64 data = (u64)(uintptr_t)m->data;
        if (data && m->end > m->data_off && br_plat_access(data, 1, true)) out[n++] = (BrRange){data, m->end - m->data_off};
    }
    u64 base = 0, most = 0;
    br_heap_extent(&base, &most);
    n = add_pages(out, n, room, base, most, false);
    u64 alias = 0, alias_size = 0;
    svcGetInfo(&alias, InfoType_AliasRegionAddress, CUR_PROCESS_HANDLE, 0);
    svcGetInfo(&alias_size, InfoType_AliasRegionSize, CUR_PROCESS_HANDLE, 0);
    return add_pages(out, n, room, alias, alias_size, true);
}

static const char *fs_path(const char *path) {
    return !strncmp(path, "sdmc:", 5) ? path + 5 : path;
}

bool br_plat_load(const char *path, char *buf, size_t room, size_t *got) {
    if (!sd) return false;
    FsFile f;
    char p[FS_MAX_PATH] = {0};
    strncpy(p, fs_path(path), sizeof p - 1);
    if (R_FAILED(fsFsOpenFile(sd, p, FsOpenMode_Read, &f))) return false;
    u64 n = 0;
    const bool ok = R_SUCCEEDED(fsFileRead(&f, 0, buf, room, FsReadOption_None, &n));
    fsFileClose(&f);
    *got = ok ? (size_t)n : 0;
    if (ok) buf[n < room ? n : room - 1] = 0;
    return ok;
}

bool br_plat_save(const char *path, const char *data, size_t size) {
    if (!sd) return false;
    char p[FS_MAX_PATH] = {0};
    strncpy(p, fs_path(path), sizeof p - 1);
    char *slash = strrchr(p, '/');
    if (slash && slash != p) {  // (its folder: cheats/ the first time)
        *slash = 0;
        fsFsCreateDirectory(sd, p);
        *slash = '/';
    }
    fsFsDeleteFile(sd, p);
    if (R_FAILED(fsFsCreateFile(sd, p, size, 0))) return false;
    FsFile f;
    if (R_FAILED(fsFsOpenFile(sd, p, FsOpenMode_Write, &f))) return false;
    const bool ok = !size || R_SUCCEEDED(fsFileWrite(&f, 0, data, size, FsWriteOption_Flush));
    fsFileClose(&f);
    return ok;
}

void br_plat_log(const char *line) {
    nx2_log("[cheats] %s\n", line);
}
