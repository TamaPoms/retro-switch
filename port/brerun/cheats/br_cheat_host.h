// SPDX-License-Identifier: GPL-2.0-only
// The game's memory and keys as the cheat VM (br_cheat_vm.cpp) and the search (br_cheats.cpp) reach them in this process.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
// (the VM's: false when the address isn't mapped, or isn't writable, for a write; nothing is touched then)
bool br_cheat_read(uint64_t address, void *out, size_t size);
bool br_cheat_write(uint64_t address, const void *in, size_t size);
uint64_t br_cheat_keys_held(void);
void br_cheat_debug_log(uint32_t id, uint64_t value);

// The platform's (br_cheat_nx.c on the console, a stand-in for the tests)
typedef struct {
    uint64_t base, size;
} BrRange;
typedef struct {
    BrRange main, heap, alias, aslr;
} BrRegions;
void br_plat_regions(BrRegions *out);                         // where the main module, the heap, the alias and ASLR regions are
uint64_t br_plat_translate(uint64_t address);                 // an address of the main module as the game counts it, in this process
bool br_plat_access(uint64_t address, size_t size, bool write);  // mapped (and writable)
unsigned br_plat_ranges(BrRange *out, unsigned room);         // the game's writable memory to search: the main module's data, the heap, the alias region's
bool br_plat_load(const char *path, char *buf, size_t room, size_t *got);  // a text file of the card ("sdmc:/...")
bool br_plat_save(const char *path, const char *data, size_t size);       // written whole (made if missing)
void br_plat_log(const char *line);  // a line of the log ([cheats] before it)
#ifdef __cplusplus
}
#endif
