// What MonoGame (DesktopGL) asks of a Linux system, answered on the Switch 2 (port/triforge/full/host.py links it in):
//   uname: the system's name, "Linux", so MonoGame takes its Linux ways (SDL2 and OpenAL by name, dlopen)
//   dlopen/dlsym: there is no dynamic loader here; SDL2 and OpenAL are linked into the .nro, so "opening" one of them gives a
//     handle and its functions are looked up by name in mg_syms.h (made at build time from the names MonoGame asks for)
// The linker sends every call to these functions here (--wrap), Mono's own included: any other library is not found.
#include <stdio.h>
#include <string.h>

struct mg_sym { const char* name; void* address; };
#include "mg_syms.h"   // mg_sdl[], mg_al[]: { "SDL_Init", SDL_Init }, ...

#define MG_SDL ((void*)0x5D120001)
#define MG_AL ((void*)0x5D120002)
static const char* mg_error;

// (Linux's struct utsname: six fields of 65 bytes; MonoGame reads the first from a buffer of 8 KiB)
int __wrap_uname(char* u) {
    static const char* fields[6] = { "Linux", "switch2", "5.0", "Horizon", "aarch64", "" };
    memset(u, 0, 6 * 65);
    for (int i = 0; i < 6; i++)
        strcpy(u + 65 * i, fields[i]);
    return 0;
}

void* __wrap_dlopen(const char* file, int mode) {
    (void)mode;
    if (file && strstr(file, "SDL2"))
        return MG_SDL;
    if (file && (strstr(file, "openal") || strstr(file, "OpenAL") || strstr(file, "soft_oal")))
        return MG_AL;
    printf("mg_shim: dlopen(%s): not in this .nro\n", file ? file : "(self)");
    mg_error = "not in this .nro";
    return NULL;
}

static void* mg_find(const struct mg_sym* t, const char* name) {
    for (; t->name; t++)
        if (strcmp(t->name, name) == 0)
            return t->address;
    return NULL;
}

void* __wrap_dlsym(void* handle, const char* name) {
    void* f = NULL;
    if (name && handle == MG_SDL)
        f = mg_find(mg_sdl, name);
    else if (name && handle == MG_AL)
        f = mg_find(mg_al, name);
    if (!f) {
        printf("mg_shim: dlsym(%s): missing\n", name ? name : "");
        mg_error = "symbol missing";
    }
    return f;
}

char* __wrap_dlerror(void) {
    const char* e = mg_error;
    mg_error = NULL;
    return (char*)e;
}

int __wrap_dlclose(void* handle) {
    (void)handle;
    return 0;
}
