// (Retro Switch's build of NX2 BreRun runs Switch 2 games only: the others are left out of the library, unless
// sdmc:/switch/nx2-brerun/show-switch1 is there. A folder, and a game whose title isn't known, stay)
#include <sys/stat.h>
static bool br_hide_switch1(const IzLibraryEntry *e) {
    static int show = -1;
    if (show < 0) {
        struct stat st;
        show = !stat("sdmc:/switch/nx2-brerun/show-switch1", &st);
    }
    const bool switch2 = e->nup || e->switch2_edition || (e->title_id >> 56) == 4;
    return !show && !e->directory && !switch2 && (e->switch1 || e->title_id);
}
