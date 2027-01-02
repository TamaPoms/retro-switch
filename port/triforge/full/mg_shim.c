// What MonoGame (DesktopGL) asks of a Linux system, answered on the Switch 2 (port/triforge/full/host.py links it in):
//   uname: the system's name, "Linux", so MonoGame takes its Linux ways (SDL2 and OpenAL by name, dlopen)
//   dlopen/dlsym: there is no dynamic loader here; SDL2 and OpenAL are linked into the .nro, so "opening" one of them gives a
//     handle and its functions are looked up by name in mg_syms.h (made at build time from the names MonoGame asks for)
// The linker sends every call to these functions here (--wrap), Mono's own included: any other library is not found.
#include <stdio.h>
#include <stdlib.h>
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

// OpenGL as MonoGame wants it: a compatibility profile (it draws without a vertex array object, which a core profile refuses,
// and reads the extensions from one string). SDL on the Switch asks for OpenGL ES unless told otherwise, and MonoGame reads
// "OpenGL ES 3.2" as version 1.1: no framebuffer objects, no device (the first try, 2027-01-02). If the compatibility profile
// is refused, a core one, whose extensions glGetString then gives as one string (mg_glGetString).
extern int SDL_GL_SetAttribute(int attr, int value);
extern void* SDL_GL_CreateContext(void* window);
extern void* SDL_GL_GetProcAddress(const char* proc);
extern const char* SDL_GetError(void);
enum { MG_MAJOR = 17, MG_MINOR = 18, MG_EGL = 19, MG_PROFILE = 21, MG_CORE = 1, MG_COMPAT = 2 };
enum { GL_VENDOR = 0x1F00, GL_RENDERER = 0x1F01, GL_VERSION = 0x1F02, GL_EXTENSIONS = 0x1F03, GL_NUM_EXTENSIONS = 0x821D };
typedef const unsigned char* (*mg_gs_t)(unsigned);
typedef const unsigned char* (*mg_gsi_t)(unsigned, unsigned);
typedef void (*mg_gi_t)(unsigned, int*);
static mg_gs_t mg_gs;

static const unsigned char* mg_glGetString(unsigned name) {
    const unsigned char* s = mg_gs(name);
    if (s || name != GL_EXTENSIONS)
        return s;
    static char* all;
    if (!all) {
        mg_gsi_t gsi = (mg_gsi_t)SDL_GL_GetProcAddress("glGetStringi");
        mg_gi_t gi = (mg_gi_t)SDL_GL_GetProcAddress("glGetIntegerv");
        int n = 0;
        if (gi)
            gi(GL_NUM_EXTENSIONS, &n);
        size_t size = 1;
        for (int i = 0; gsi && i < n; i++)
            size += strlen((const char*)gsi(GL_EXTENSIONS, i)) + 1;
        all = calloc(1, size);
        for (int i = 0; all && gsi && i < n; i++) {
            strcat(all, (const char*)gsi(GL_EXTENSIONS, i));
            strcat(all, " ");
        }
    }
    return (const unsigned char*)all;
}

static void* mg_GetProcAddress(const char* proc) {
    if (proc && strcmp(proc, "glGetString") == 0) {
        mg_gs = (mg_gs_t)SDL_GL_GetProcAddress(proc);
        return mg_gs ? (void*)mg_glGetString : NULL;
    }
    return SDL_GL_GetProcAddress(proc);
}

static void* mg_GL_CreateContext(void* window) {
    SDL_GL_SetAttribute(MG_EGL, 0);
    SDL_GL_SetAttribute(MG_PROFILE, MG_COMPAT);
    SDL_GL_SetAttribute(MG_MAJOR, 3);
    SDL_GL_SetAttribute(MG_MINOR, 0);
    void* c = SDL_GL_CreateContext(window);
    if (!c) {
        printf("mg_shim: no OpenGL compatibility context (%s), a core one\n", SDL_GetError());
        SDL_GL_SetAttribute(MG_PROFILE, MG_CORE);
        SDL_GL_SetAttribute(MG_MAJOR, 4);
        SDL_GL_SetAttribute(MG_MINOR, 3);
        c = SDL_GL_CreateContext(window);
    }
    mg_gs_t gs = (mg_gs_t)SDL_GL_GetProcAddress("glGetString");
    if (c && gs) {
        mg_gs = gs;
        const char* e = (const char*)mg_glGetString(GL_EXTENSIONS);
        printf("mg_shim: OpenGL %s | %s | %s | framebuffer objects: %s\n", gs(GL_VERSION), gs(GL_RENDERER), gs(GL_VENDOR),
               e && strstr(e, "framebuffer_object") ? "yes" : "no");
    } else
        printf("mg_shim: no OpenGL context (%s)\n", SDL_GetError());
    return c;
}

// SDL's start, logged with the controllers it found (the second try: the picture was there, the buttons not).
extern int SDL_Init(unsigned flags);
extern int SDL_NumJoysticks(void);
extern const char* SDL_JoystickNameForIndex(int index);
extern int SDL_IsGameController(int index);

extern void SDL_PumpEvents(void);
extern int SDL_PeepEvents(void* events, int numevents, int action, unsigned min, unsigned max);
extern int SDL_PushEvent(void* event);
enum { MG_PEEK = 1, MG_JOYDEVICEADDED = 0x605, MG_CONTROLLERDEVICEADDED = 0x653, MG_INIT_GAMECONTROLLER = 0x2000 };

// MonoGame opens a controller when SDL says it was plugged in (SDL_JOYDEVICEADDED, SDL_CONTROLLERDEVICEADDED). The Switch's
// SDL driver never says it for the pads there from the start (its Detect does nothing): no pad for MonoGame (the third try).
// If that news is not waiting, it is given for the first pad (player 1 and the console's own controls).
static void mg_pads_added(void) {
    SDL_PumpEvents();
    int joy = SDL_PeepEvents(NULL, 0, MG_PEEK, MG_JOYDEVICEADDED, MG_JOYDEVICEADDED);
    int pad = SDL_PeepEvents(NULL, 0, MG_PEEK, MG_CONTROLLERDEVICEADDED, MG_CONTROLLERDEVICEADDED);
    printf("mg_shim: waiting: %d joystick added, %d controller added\n", joy, pad);
    unsigned event[14] = { 0 };  // (SDL_Event: 56 bytes; type, timestamp, which)
    if (joy <= 0) {
        event[0] = MG_JOYDEVICEADDED;
        SDL_PushEvent(event);
    }
    if (pad <= 0) {
        event[0] = MG_CONTROLLERDEVICEADDED;
        SDL_PushEvent(event);
    }
}

static int mg_Init(unsigned flags) {
    // SDL drops a controller's input while no window of its has the focus, and on the Switch the window may never get it
    setenv("SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS", "1", 1);
    int r = SDL_Init(flags);
    int n = SDL_NumJoysticks();
    printf("mg_shim: SDL_Init(0x%x) = %d, %d controller(s)\n", flags, r, n);
    for (int i = 0; i < n; i++)
        printf("mg_shim:   %d: %s, game controller: %d\n", i, SDL_JoystickNameForIndex(i), SDL_IsGameController(i));
    if (r == 0 && n > 0 && (flags & MG_INIT_GAMECONTROLLER))
        mg_pads_added();
    return r;
}

void* __wrap_dlsym(void* handle, const char* name) {
    void* f = NULL;
    if (name && handle == MG_SDL && strcmp(name, "SDL_Init") == 0)
        return (void*)mg_Init;
    if (name && handle == MG_SDL && strcmp(name, "SDL_GL_CreateContext") == 0)
        return (void*)mg_GL_CreateContext;
    if (name && handle == MG_SDL && strcmp(name, "SDL_GL_GetProcAddress") == 0)
        return (void*)mg_GetProcAddress;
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

// Who the player is: .NET asks the system's accounts (getpwuid_r), which the Switch does not have, and Environment.UserName
// threw (Triforge's bug log reads it first thing: the third try). libSystem.Native's call for it is sent here (--wrap).
struct mg_passwd { char* name; char* password; unsigned uid; unsigned gid; char* info; char* home; char* shell; };

int __wrap_SystemNative_GetPwUidR(unsigned uid, struct mg_passwd* pwd, char* buf, int buflen) {
    (void)buf;
    (void)buflen;
    static char name[] = "player", none[] = "", home[] = "sdmc:/switch/Triforge/home", shell[] = "/bin/sh";
    pwd->name = name;
    pwd->password = none;
    pwd->uid = uid;
    pwd->gid = 0;
    pwd->info = none;
    pwd->home = home;
    pwd->shell = shell;
    return 0;
}

// The machine's name (Environment.MachineName): gethostname fails here, and Triforge's LAN play reads it at start (the fourth try).
int __wrap_SystemNative_GetHostName(char* name, int length) {
    if (!name || length < 8)
        return -1;
    strcpy(name, "switch2");
    return 0;
}
