// SPDX-License-Identifier: GPL-2.0-only
// The in-game menu's « Cheats » (Retro Switch, br_cheats.h): the game's codes, each turned on or off; a search of its memory for a
// value, filtered as the game goes on; a result made into a code. Included after direct_hud_draw.inc (port/brerun/apply.py).
// Its pages draw with the overlay's own design (overlay_design.h) and take the D-pad, A and B; text is ASCII, as the overlay's font.
#include "br_cheats.h"

enum { BC_LIST, BC_SEARCH, BC_RESULTS };
enum { BC_ROWS = 9, BC_CODES_PAGE = 6, BC_RESULTS_PAGE = 7 };
enum { BC_TYPE, BC_VALUE, BC_NEW, BC_KEEP, BC_SHOW, BC_SEARCH_BACK, BC_SEARCH_ROWS };
static struct {
    unsigned page, row, offset, digit;
    BrSearchType type;
    BrSearchFilter filter;
    uint64_t value, code;
    bool editing, coding;
} bc = {.type = BR_T_U32};

static void bc_enter(void) {
    bc.page = BC_LIST;
    bc.row = bc.offset = 0;
    bc.editing = bc.coding = false;
}

// (the list: the codes of this page, a next page when there are more, the search, back)
static unsigned bc_codes_here(void) {
    const unsigned n = br_cheats_count();
    if (bc.offset >= n) return 0;
    return n - bc.offset > BC_CODES_PAGE ? BC_CODES_PAGE : n - bc.offset;
}
static bool bc_codes_more(void) { return br_cheats_count() > BC_CODES_PAGE; }
static unsigned bc_list_rows(void) { return bc_codes_here() + bc_codes_more() + 2; }
static unsigned bc_results_here(void) {
    const unsigned n = br_search_count();
    if (bc.offset >= n) return 0;
    return n - bc.offset > BC_RESULTS_PAGE ? BC_RESULTS_PAGE : n - bc.offset;
}
static bool bc_results_more(void) { return br_search_count() > BC_RESULTS_PAGE; }
static unsigned bc_rows(void) {
    return bc.page == BC_LIST ? bc_list_rows() : bc.page == BC_SEARCH ? BC_SEARCH_ROWS : bc_results_here() + bc_results_more() + 1;
}

// The value typed with the D-pad: Up and Down change a digit, Left and Right choose it (10 digits, the rightmost the units)
static uint64_t bc_pow10(unsigned d) {
    uint64_t p = 1;
    while (d--) p *= 10;
    return p;
}
static void bc_edit(uint64_t *v, uint64_t down) {
    const uint64_t p = bc_pow10(bc.digit), digit = *v / p % 10;
    if (down & BR_U) *v += digit == 9 ? -(9 * p) : p;
    else if (down & BR_D) *v -= digit == 0 ? -(9 * p) : p;
    else if (down & BR_L) bc.digit = bc.digit < 9 ? bc.digit + 1 : 9;
    else if (down & BR_R) bc.digit = bc.digit ? bc.digit - 1 : 0;
}

// A key on the « Cheats » pages. Returns true to go back to the menu's first page.
static bool br_cheat_key(uint64_t down) {
    if (!down) return false;
    if (br_search_busy()) return false;  // (a search runs at the next frame: its keys wait)
    if (bc.editing || bc.coding) {
        uint64_t *v = bc.editing ? &bc.value : &bc.code;
        if (down & BR_B) bc.editing = bc.coding = false;
        else if (down & BR_A) {
            if (bc.coding) br_search_make_code(bc.offset + bc.row, bc.code);
            bc.editing = bc.coding = false;
        } else bc_edit(v, down);
        return false;
    }
    const unsigned rows = bc_rows();
    if (down & BR_U) bc.row = (bc.row + rows - 1) % rows;
    else if (down & BR_D) bc.row = (bc.row + 1) % rows;
    else if (down & BR_B) {
        if (bc.page == BC_LIST) return true;
        bc.row = bc.page == BC_RESULTS ? BC_SHOW : bc_list_rows() - 2;
        bc.offset = 0;
        bc.page = bc.page == BC_RESULTS ? BC_SEARCH : BC_LIST;
    } else if (down & (BR_A | BR_L | BR_R)) {
        const bool back = (down & BR_L) != 0, a = (down & BR_A) != 0;
        if (bc.page == BC_LIST) {
            const unsigned here = bc_codes_here(), n = br_cheats_count();
            if (bc.row < here) {
                if (a) br_cheats_toggle(bc.offset + bc.row);
            } else if (bc_codes_more() && bc.row == here) {
                bc.offset = (bc.offset + (back ? n - BC_CODES_PAGE : BC_CODES_PAGE)) % ((n + BC_CODES_PAGE - 1) / BC_CODES_PAGE * BC_CODES_PAGE);
                bc.row = 0;
            } else if (bc.row == rows - 2) {
                if (a) bc.page = BC_SEARCH, bc.row = BC_TYPE;
            } else if (a) return true;
        } else if (bc.page == BC_SEARCH) {
            switch (bc.row) {
            case BC_TYPE:
                bc.type = (BrSearchType)((bc.type + (back ? BR_T_COUNT - 1 : 1)) % BR_T_COUNT);
                br_search_clear();
                break;
            case BC_VALUE:
                if (a) bc.editing = true, bc.digit = 0;
                else bc_edit(&bc.value, back ? BR_D : BR_U);
                break;
            case BC_NEW:
                if (a) br_search_request_new(bc.type, bc.value);
                break;
            case BC_KEEP:
                if (a) br_search_request_filter(bc.filter, bc.value);
                else bc.filter = (BrSearchFilter)((bc.filter + (back ? BR_F_COUNT - 1 : 1)) % BR_F_COUNT);
                break;
            case BC_SHOW:
                if (a && br_search_count()) bc.page = BC_RESULTS, bc.row = bc.offset = 0;
                break;
            default:
                if (a) bc.page = BC_LIST, bc.row = bc_list_rows() - 2, bc.offset = 0;
                break;
            }
        } else {
            const unsigned here = bc_results_here(), n = br_search_count();
            if (bc.row < here) {
                if (a) {
                    bc.coding = true, bc.digit = 0;
                    if (!br_search_now(bc.offset + bc.row, &bc.code)) bc.code = bc.value;
                    if (br_search_type() == BR_T_F32) {
                        float f;
                        uint32_t bits = (uint32_t)bc.code;
                        memcpy(&f, &bits, 4);
                        bc.code = f > 0 && f < 1e10f ? (uint64_t)(f + 0.5f) : 0;
                    }
                }
            } else if (bc_results_more() && bc.row == here) {
                const unsigned pages = (n + BC_RESULTS_PAGE - 1) / BC_RESULTS_PAGE;
                bc.offset = (bc.offset / BC_RESULTS_PAGE + (back ? pages - 1 : 1)) % pages * BC_RESULTS_PAGE;
                bc.row = 0;
            } else if (a) bc.page = BC_SEARCH, bc.row = BC_SHOW, bc.offset = 0;
        }
    }
    return false;
}

// (a number into text, and the value being typed with its digit marked: 0000[1]23)
static void bc_digits(char *out, uint64_t v, int mark) {
    char d[11];
    for (int i = 9; i >= 0; i--) d[i] = (char)('0' + v % 10), v /= 10;
    int k = 0, first = 0;
    while (first < 9 - (mark > 0 ? mark : 0) && d[first] == '0') first++;  // (leading zeros left out, up to the marked digit)
    for (int i = first; i < 10; i++) {
        const bool here = mark >= 0 && 9 - i == mark;
        if (here) out[k++] = '[';
        out[k++] = d[i];
        if (here) out[k++] = ']';
    }
    out[k] = 0;
}
static void bc_hex(char *out, const char *head, uint64_t v) {
    int k = 0;
    while (*head) out[k++] = *head++;
    out[k++] = '+';
    char d[16];
    int n = 0;
    do d[n++] = "0123456789ABCDEF"[v & 15], v >>= 4;
    while (v);
    while (n) out[k++] = d[--n];
    out[k] = 0;
}

static void br_cheat_screen(BrPaint *paint, const BrStats *s, int side) {
    char value[40], label[48];
    const char *hint = br_cheats_message();
    if (bc.page == BC_LIST) {
        bv_header(paint, s, "Cheats", side, 0);
        const unsigned here = bc_codes_here();
        for (unsigned j = 0; j < here; j++) {
            const unsigned i = bc.offset + j;
            bv_row(paint, side, j, br_cheats_name(i), br_cheats_master(i) ? "Master" : "", br_cheats_master(i) ? -1 : br_cheats_on(i),
                   bc.row == j, false, false);
        }
        unsigned pos = here;
        if (bc_codes_more()) bv_row(paint, side, pos++, "Next page", "", -1, bc.row == here, false, false);
        bv_row(paint, side, pos, "Search memory", ">", -1, bc.row == pos, false, false);
        pos++;
        bv_row(paint, side, pos, "Back", "", -1, bc.row == pos, false, false);
        if (!br_cheats_count() && bc.row >= here) {
            static char none[64];
            const char *b = br_cheats_build();
            int k = 0;
            for (const char *t = "No codes yet: cheats/"; *t;) none[k++] = *t++;
            while (*b && k < 50) none[k++] = *b++;
            for (const char *t = ".txt"; *t;) none[k++] = *t++;
            none[k] = 0;
            hint = none;
        }
        bv_footer(paint, side, hint && *hint ? hint : "A turns a code on or off. They run 12 times a second.", 0);
        return;
    }
    if (bc.page == BC_SEARCH) {
        bv_header(paint, s, "Search memory", side, 0);
        bv_row(paint, side, BC_TYPE, "Type", br_search_type_name(bc.type), -1, bc.row == BC_TYPE, false, false);
        bc_digits(value, bc.value, bc.editing ? (int)bc.digit : -1);
        bv_row(paint, side, BC_VALUE, bc.editing ? "Value (Up/Down, Left/Right, A)" : "Value", value, -1, bc.row == BC_VALUE, false, false);
        bv_row(paint, side, BC_NEW, "New search: equal to the value", "", -1, bc.row == BC_NEW, false, false);
        bv_row(paint, side, BC_KEEP, "Keep", br_search_filter_name(bc.filter), -1, bc.row == BC_KEEP, false, !br_search_started());
        bc_digits(value, br_search_count(), -1);
        if (br_search_more()) {
            int k = 0;
            while (value[k]) k++;
            value[k] = '+', value[k + 1] = 0;
        }
        bv_row(paint, side, BC_SHOW, "Results", br_search_started() ? value : "-", -1, bc.row == BC_SHOW, false, !br_search_count());
        bv_row(paint, side, BC_SEARCH_BACK, "Back", "", -1, bc.row == BC_SEARCH_BACK, false, false);
        bv_footer(paint, side, br_search_busy() ? "Searching..." : hint && *hint ? hint :
                  "Search the number the game shows, play, then keep what changed.", 0);
        return;
    }
    bv_header(paint, s, "Results", side, 0);
    const unsigned here = bc_results_here();
    for (unsigned j = 0; j < here; j++) {
        const unsigned i = bc.offset + j;
        uint64_t off = 0, now = 0;
        bc_hex(label, br_search_where(i, &off), off);
        if (bc.coding && bc.row == j) bc_digits(value, bc.code, (int)bc.digit);
        else if (br_search_now(i, &now)) br_search_format(br_search_type(), now, value, sizeof value);
        else value[0] = '?', value[1] = 0;
        bv_row(paint, side, j, label, value, -1, bc.row == j, false, false);
    }
    unsigned pos = here;
    if (bc_results_more()) bv_row(paint, side, pos++, "Next page", "", -1, bc.row == here, false, false);
    bv_row(paint, side, pos, "Back", "", -1, bc.row == pos, false, false);
    bv_footer(paint, side, bc.coding ? "The value to keep it at, then A: a code is made and saved." :
              hint && *hint ? hint : "A: make a code that keeps this value.", 0);
}
