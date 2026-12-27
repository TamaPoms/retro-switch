extern int br_lang_fr;  // (br_cheats.cpp: the in-game menu's language too)
#ifndef IZ_PREVIEW
// (the console's language, asked once of the settings service, as the launcher has it)
static int br_ui_language(void) {
    static int known = -1;
    if (known < 0) {
        u64 code = 0;
        known = 0;
        if (R_SUCCEEDED(setInitialize())) {
            if (R_SUCCEEDED(setGetSystemLanguage(&code))) known = ((const char *)&code)[0] == 'f' && ((const char *)&code)[1] == 'r';
            setExit();
        }
        br_lang_fr = known;
    }
    return known;
}
#else
static int br_ui_language(void) { return 0; }
#endif
// A text as the screen shows it: its French when the console is in French and lang/fr.txt has it
static const char *br_ui_tr(const char *s) {
    if (!s || !*s || !br_ui_language()) return s;
    unsigned lo = 0, hi = sizeof br_ui_fr / sizeof *br_ui_fr;
    while (lo < hi) {
        const unsigned mid = (lo + hi) / 2;
        const int c = strcmp(br_ui_fr[mid][0], s);
        if (!c) return br_ui_fr[mid][1];
        if (c < 0) lo = mid + 1;
        else hi = mid;
    }
    return s;
}
