// SPDX-License-Identifier: GPL-2.0-only
// The in-game menu's « Cheats » (Retro Switch, br_cheats.h): the game's codes, each turned on or off; a search of its memory for a
// value, filtered as the game goes on; a result made into a code. Included after direct_hud_draw.inc (port/brerun/apply.py).
// Its pages draw with the overlay's own design (overlay_design.h) and take the D-pad, A and B; text is ASCII, as the overlay's font.
#include "br_cheats.h"

enum { BC_LIST, BC_SEARCH, BC_RESULTS, BC_CODE };
enum { BC_ROWS = 9, BC_CODES_PAGE = 6, BC_RESULTS_PAGE = 7 };
enum { BC_TYPE, BC_VALUE, BC_NEW, BC_KEEP, BC_SHOW, BC_SEARCH_BACK, BC_SEARCH_ROWS };
enum { BC_NAME, BC_CODE_VALUE, BC_DELETE, BC_CODE_BACK, BC_CODE_ROWS };  // (a code's page: Y on it in the list)
enum { BC_NAME_MAX = 30 };
static struct {
    unsigned page, row, offset, digit;
    BrSearchType type;
    BrSearchFilter filter;
    uint64_t value, code;
    bool editing, coding;
    unsigned which;                 // (the code whose page this is)
    bool naming, valuing, deleting;  // (its name or its value being typed; Delete asked once)
    unsigned name[BC_NAME_MAX], letters, cursor;
} bc = {.type = BR_T_U32};

// The letters a name is typed with (Up and Down go through them): what a code's name usually has, French included
static const char *const bc_chars[] = {
    " ", "A", "B", "C", "D", "E", "F", "G", "H", "I", "J", "K", "L", "M", "N", "O", "P", "Q", "R", "S", "T", "U", "V", "W", "X",
    "Y", "Z", "a", "b", "c", "d", "e", "f", "g", "h", "i", "j", "k", "l", "m", "n", "o", "p", "q", "r", "s", "t", "u", "v", "w", "x",
    "y", "z", "0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "é", "è", "ê", "à", "â", "ç", "ù", "û", "ô", "î", "ï", "É", "'",
    "-", "+", ":", "!", "?", ".", ",", "(", ")", "/", "%", "x",
};
enum { BC_CHARS = sizeof bc_chars / sizeof *bc_chars };
// (a name into letters: one not in the list is left as « ? »)
static void bc_name_from(const char *s) {
    bc.letters = bc.cursor = 0;
    while (*s && bc.letters < BC_NAME_MAX) {
        unsigned n = 1;
        const unsigned char c = (unsigned char)*s;
        if (c >= 0xF0) n = 4;
        else if (c >= 0xE0) n = 3;
        else if (c >= 0xC0) n = 2;
        unsigned found = 81;  // ("?")
        for (unsigned k = 0; k < BC_CHARS; k++) {
            unsigned m = 0;
            while (bc_chars[k][m] && m < n && bc_chars[k][m] == s[m]) m++;
            if (m == n && !bc_chars[k][m]) {
                found = k;
                break;
            }
        }
        bc.name[bc.letters++] = found;
        for (unsigned m = 0; m < n && *s; m++) s++;
    }
    if (!bc.letters) bc.name[bc.letters++] = 1;  // ("A")
}
// (the name as text; with the letter being typed marked: Co[e]urs)
static void bc_name_text(char *out, unsigned room, bool mark) {
    unsigned k = 0;
    for (unsigned i = 0; i < bc.letters; i++) {
        if (mark && i == bc.cursor && k + 1 < room) out[k++] = '[';
        for (const char *t = bc_chars[bc.name[i]]; *t && k + 1 < room; t++) out[k++] = *t;
        if (mark && i == bc.cursor && k + 1 < room) out[k++] = ']';
    }
    while (!mark && k && out[k - 1] == ' ') k--;  // (spaces at the end left out)
    out[k] = 0;
}
static void bc_name_key(uint64_t down) {
    unsigned *c = &bc.name[bc.cursor];
    if (down & BR_U) *c = (*c + 1) % BC_CHARS;
    else if (down & BR_D) *c = (*c + BC_CHARS - 1) % BC_CHARS;
    else if (down & BR_L) {
        if (bc.cursor) bc.cursor--;
    } else if (down & BR_R) {
        if (bc.cursor + 1 < bc.letters) bc.cursor++;
        else if (bc.letters < BC_NAME_MAX) {  // (a letter more: the same as the one before, to go on from)
            bc.name[bc.letters] = bc.name[bc.letters - 1];
            bc.cursor = bc.letters++;
        }
    } else if (down & BR_Y) {  // (the letter taken away)
        if (bc.letters > 1) {
            for (unsigned i = bc.cursor; i + 1 < bc.letters; i++) bc.name[i] = bc.name[i + 1];
            bc.letters--;
            if (bc.cursor >= bc.letters) bc.cursor = bc.letters - 1;
        }
    }
}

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
    if (br_search_busy() || br_cheats_editing()) return false;  // (a search, or a change of a code, is done at the next frame: keys wait)
    if (bc.naming) {
        if (down & BR_B) bc.naming = false;
        else if (down & BR_A) {
            char name[96];
            bc_name_text(name, sizeof name, false);
            if (name[0]) br_cheats_rename(bc.which, name);
            bc.naming = false;
        } else bc_name_key(down);
        return false;
    }
    if (bc.valuing) {
        if (down & BR_B) bc.valuing = false;
        else if (down & BR_A) {
            br_cheats_set_value(bc.which, bc.code);
            bc.valuing = false;
        } else bc_edit(&bc.code, down);
        return false;
    }
    if (bc.page == BC_CODE) {
        if (down & BR_U) bc.row = (bc.row + BC_CODE_ROWS - 1) % BC_CODE_ROWS, bc.deleting = false;
        else if (down & BR_D) bc.row = (bc.row + 1) % BC_CODE_ROWS, bc.deleting = false;
        else if ((down & BR_B) || ((down & BR_A) && bc.row == BC_CODE_BACK)) {
            bc.page = BC_LIST, bc.deleting = false;
            bc.row = bc.which >= bc.offset && bc.which - bc.offset < BC_CODES_PAGE ? bc.which - bc.offset : 0;
        } else if (down & BR_A) {
            if (bc.row == BC_NAME) {
                bc_name_from(br_cheats_name(bc.which));
                bc.cursor = bc.letters - 1;
                bc.naming = true;
            } else if (bc.row == BC_CODE_VALUE) {
                if (br_cheats_value(bc.which, &bc.code)) bc.valuing = true, bc.digit = 0;
            } else if (bc.row == BC_DELETE) {
                if (!bc.deleting) bc.deleting = true;
                else {
                    br_cheats_delete(bc.which);
                    bc.deleting = false;
                    bc.page = BC_LIST, bc.row = bc.offset = 0;
                }
            }
        }
        return false;
    }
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
    if ((down & BR_Y) && bc.page == BC_LIST && bc.row < bc_codes_here() && !br_cheats_master(bc.offset + bc.row)) {
        bc.which = bc.offset + bc.row;
        bc.page = BC_CODE, bc.row = BC_NAME, bc.deleting = false;
        return false;
    }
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
            static char none[96];
            const char *b = br_cheats_build();
            int k = 0;
            for (const char *t = br_lang_fr ? "Pas encore de codes : cheats/" : "No codes yet: cheats/"; *t;) none[k++] = *t++;
            while (*b && k < 80) none[k++] = *b++;
            for (const char *t = ".txt"; *t;) none[k++] = *t++;
            none[k] = 0;
            hint = none;
        }
        bv_y_label = "Edit";
        bv_footer(paint, side, hint && *hint ? hint : "A: on or off. Y: name, value, delete.", 0);
        bv_y_label = 0;
        return;
    }
    if (bc.page == BC_CODE) {
        static char name[96];
        bv_header(paint, s, "Code", side, 0);
        if (bc.naming) bc_name_text(name, sizeof name, true);
        bv_row(paint, side, BC_NAME, bc.naming ? name : br_cheats_name(bc.which), "", -1, bc.row == BC_NAME, false, false);
        uint64_t kept = 0;
        const bool one = br_cheats_value(bc.which, &kept);
        bc_digits(value, bc.valuing ? bc.code : kept, bc.valuing ? (int)bc.digit : -1);
        bv_row(paint, side, BC_CODE_VALUE, "Value", one ? value : "-", -1, bc.row == BC_CODE_VALUE, false, !one);
        bv_row(paint, side, BC_DELETE, bc.deleting ? "Delete: A again to confirm" : "Delete", "", -1, bc.row == BC_DELETE, bc.deleting, false);
        bv_row(paint, side, BC_CODE_BACK, "Back", "", -1, bc.row == BC_CODE_BACK, false, false);
        const char *help = bc.naming ? "Up/Down: letter. Left/Right: move. Y: erase. A: done." :
                           bc.valuing ? "Up/Down: digit. Left/Right: move. A: done." :
                           bc.row == BC_NAME ? "A: rename the code." :
                           bc.row == BC_CODE_VALUE ? (one ? "A: change the value it keeps." : "This code doesn't keep a single value.") :
                           bc.row == BC_DELETE ? "Taken out of the game's codes file." : hint && *hint ? hint : "";
        bv_y_label = bc.naming ? "Erase" : "";
        bv_footer(paint, side, help, bc.deleting);
        bv_y_label = 0;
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
