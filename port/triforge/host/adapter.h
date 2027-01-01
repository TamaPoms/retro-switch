#include <stdio.h>
static char *tama_read(const char *path) {
    static char buf[4 + 2 * 65536 + 1] = "hex:";
    const char digits[] = "0123456789ABCDEF";
    FILE *f = fopen(path, "rb");
    if (!f) return "error:TamaTest.dll inaccessible";
    size_t i = 4;
    int c;
    while ((c = fgetc(f)) != EOF) {
        if (i + 2 >= sizeof(buf)) { fclose(f); return "error:DLL > 64 KiB"; }
        buf[i++] = digits[c >> 4];
        buf[i++] = digits[c & 15];
    }
    int failed = ferror(f);
    fclose(f);
    buf[i] = 0;
    return failed ? "error:lecture" : buf;
}
