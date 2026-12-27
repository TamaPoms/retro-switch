// SPDX-License-Identifier: GPL-2.0-only
// Retro Switch's cheats for NX2 BreRun's Direct loader: Atmosphère's cheat codes (its file format, its VM, run 12 times a second as
// dmnt does) and a search of the game's memory for a value, which becomes a code. The in-game menu (br_cheats_menu.inc) drives them.
//
// Files, in the game's data folder (sdmc:/switch/nx2-brerun/contents/<title id>/):
//   cheats/<build id>.txt   the codes, as Atmosphère has them ([Name] then lines of 8 hex digits; {Name} the master code). The
//                           same file in sdmc:/atmosphere/contents/<title id>/cheats/ is read when this one isn't there
//   cheats/toggles.txt      which are on ([Name] then true or false), as Atmosphère writes it
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
enum { BR_CHEATS_MAX = 0x80 };

// The game's codes read (before the game starts): its data folder, its title id, the main module's build id (the NSO's module id)
void br_cheats_open(const char *data_dir, uint64_t title_id, const uint8_t build_id[32]);
// Each frame the game shows: the codes that are on, 12 times a second; a search asked for, done here
void br_cheats_frame(uint64_t now_ns);
// The buttons the game reads (the cheats' key conditions), as the SDK gives them (A = bit 0... as Atmosphère's codes count them)
void br_cheats_keys(uint64_t buttons);

unsigned br_cheats_count(void);
const char *br_cheats_name(unsigned i);
bool br_cheats_on(unsigned i);
bool br_cheats_master(unsigned i);  // (the master code: always on)
void br_cheats_toggle(unsigned i);  // (and toggles.txt written)
// A code changed from the menu (done at the next frame; its file and toggles.txt written again). The master code isn't changed.
bool br_cheats_value(unsigned i, uint64_t *value);  // the value a code keeps, when it keeps one (a type 0 code alone)
void br_cheats_rename(unsigned i, const char *name);
void br_cheats_set_value(unsigned i, uint64_t value);
void br_cheats_delete(unsigned i);
bool br_cheats_editing(void);  // (asked, not done yet)
extern int br_lang_fr;  // (1: the menu and its messages in French)
const char *br_cheats_build(void);  // the build id as the file is named (16 hex digits)
const char *br_cheats_message(void);  // what happened last: the file read, a code made, an error

// The search: a known value, then filters as the game goes on. The candidates kept are at most BR_SEARCH_MAX.
enum { BR_SEARCH_MAX = 1u << 20 };
typedef enum { BR_T_U8, BR_T_U16, BR_T_U32, BR_T_U64, BR_T_F32, BR_T_COUNT } BrSearchType;
typedef enum { BR_F_EQUAL, BR_F_CHANGED, BR_F_UNCHANGED, BR_F_INCREASED, BR_F_DECREASED, BR_F_COUNT } BrSearchFilter;
const char *br_search_type_name(BrSearchType t);
const char *br_search_filter_name(BrSearchFilter f);
void br_search_request_new(BrSearchType t, uint64_t value);  // (done at the next frame: the game waits while it searches)
void br_search_request_filter(BrSearchFilter f, uint64_t value);
bool br_search_busy(void);
bool br_search_started(void);
unsigned br_search_count(void);
bool br_search_more(void);  // (more matched than were kept: narrow it down first)
BrSearchType br_search_type(void);
uint64_t br_search_address(unsigned i);
bool br_search_now(unsigned i, uint64_t *value);  // its value now
const char *br_search_where(unsigned i, uint64_t *offset);  // "main" or "heap", and the offset there
void br_search_clear(void);
// A code that keeps the candidate at `value` (on, and saved in the game's cheats file); false: it couldn't be saved
bool br_search_make_code(unsigned i, uint64_t value);
// A value as the search shows it (a float in decimals)
void br_search_format(BrSearchType t, uint64_t value, char *out, size_t room);

#ifdef __cplusplus
}
#endif
