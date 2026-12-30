// The USB drive and the moves of games onto it and back (usb_store.h).
#include "usb_store.h"

#include <dirent.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <thread>

#include "lang.h"
#include "spawn.h"

#if defined(__SWITCH2__)
#include <switch.h>

#include "usb/usb_drive.h"
#endif

namespace usbstore {
namespace {

// (never destroyed: the job's thread waits on them for the program's life, and a condition destroyed with a thread waiting hangs)
std::mutex &lock = *new std::mutex;
std::condition_variable &wake = *new std::condition_variable;
std::string drive_root, drive_text, drive_serial, drive_name;
std::atomic<uint64_t> gen{1};
Job state;
bool want_cancel = false;
struct Request {
    std::string sd_root;
    std::vector<std::string> files;
    bool to_usb = true;
    bool pending = false;
} request;

bool is_dir(const std::string &p) {
    struct stat st;
    return stat(p.c_str(), &st) == 0 && S_ISDIR(st.st_mode);
}

// every file under a path from a root (the path itself if it's a file): its path from the root and its size
void walk(const std::string &root, const std::string &rel, std::vector<std::pair<std::string, uint64_t>> &out) {
    struct stat st;
    if (stat((root + rel).c_str(), &st) != 0) return;
    if (!S_ISDIR(st.st_mode)) {
        out.push_back({rel, (uint64_t)st.st_size});
        return;
    }
    if (DIR *d = opendir((root + rel).c_str())) {
        std::vector<std::string> names;
        while (dirent *e = readdir(d))
            if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) names.push_back(e->d_name);
        closedir(d);
        for (const std::string &n : names) walk(root, rel + "/" + n, out);
    }
}

void make_dirs(const std::string &root, const std::string &rel_dir) {
    std::string at = root;
    size_t a = 0;
    while (a < rel_dir.size()) {
        const size_t b = rel_dir.find('/', a + 1);
        at = root + rel_dir.substr(0, b == std::string::npos ? std::string::npos : b);
        if (!at.empty() && at.back() != ':') mkdir(at.c_str(), 0777);
        if (b == std::string::npos) break;
        a = b;
    }
}

void remove_all(const std::string &path) {
    if (is_dir(path)) {
        if (DIR *d = opendir(path.c_str())) {
            std::vector<std::string> names;
            while (dirent *e = readdir(d))
                if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) names.push_back(e->d_name);
            closedir(d);
            for (const std::string &n : names) remove_all(path + "/" + n);
        }
        rmdir(path.c_str());
    } else {
        unlink(path.c_str());
    }
}

uint32_t crc_table[256];
uint32_t crc32(uint32_t crc, const unsigned char *p, size_t n) {
    if (!crc_table[1])
        for (uint32_t i = 0; i < 256; i++) {
            uint32_t c = i;
            for (int k = 0; k < 8; k++) c = c & 1 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
            crc_table[i] = c;
        }
    crc = ~crc;
    while (n--) crc = crc_table[(crc ^ *p++) & 255] ^ (crc >> 8);
    return ~crc;
}

bool cancelled() {
    std::lock_guard<std::mutex> g(lock);
    return want_cancel;
}
void progress(uint64_t add, const std::string &what) {
    std::lock_guard<std::mutex> g(lock);
    state.moved += add;
    if (!what.empty()) state.what = what;
}

bool verify = true;  // (Réglages: the copies read back and compared, or not: twice as fast)

// one file from one root to the other, read back and compared (CRC-32 of what was read and of what is there now); false with why.
// The next piece read from where it is while this one is written (two buffers, a thread for the reading)
bool copy_one(const std::string &from, const std::string &to, uint64_t size, const std::string &shown, std::string &why) {
    static std::vector<unsigned char> buf(2 << 20), next(2 << 20);
    FILE *in = fopen(from.c_str(), "rb");
    if (!in) return why = L("illisible : ") + shown, false;
    const std::string part = to + ".rsmove";
    FILE *out = fopen(part.c_str(), "wb");
    if (!out) {
        fclose(in);
        return why = L("impossible d'écrire ") + shown + L(" (un nom que FAT refuse, ou le disque protégé ?)"), false;
    }
    setvbuf(in, nullptr, _IONBF, 0), setvbuf(out, nullptr, _IONBF, 0);
    uint32_t crc = 0;
    uint64_t done = 0;
    bool good = true;
    size_t n = fread(buf.data(), 1, buf.size(), in);
    while (good && n) {
        if (cancelled()) {
            good = false, why = L("arrêté");
            break;
        }
        size_t got = 0;
        std::thread reader([&] { got = fread(next.data(), 1, next.size(), in); });
        crc = crc32(crc, buf.data(), n);
        if (fwrite(buf.data(), 1, n, out) != n) good = false, why = L("écriture refusée (plein ?) : ") + shown;
        reader.join();
        done += n;
        progress(n * (verify ? 1 : 2), shown);
        std::swap(buf, next);
        n = got;
    }
    if (good && (ferror(in) || done != size)) good = false, why = L("lecture interrompue : ") + shown;
    fclose(in);
    if (fclose(out) != 0 && good) good = false, why = L("écriture interrompue : ") + shown;
    if (good && verify) {  // (read back)
        FILE *back = fopen(part.c_str(), "rb");
        uint32_t again = 0;
        uint64_t got = 0;
        if (back) {
            setvbuf(back, nullptr, _IONBF, 0);
            while (size_t n = fread(buf.data(), 1, buf.size(), back)) {
                again = crc32(again, buf.data(), n), got += n;
                progress(n, "");
                if (cancelled()) break;
            }
            fclose(back);
        }
        if (cancelled()) good = false, why = L("arrêté");
        else if (!back || got != size || again != crc) good = false, why = L("la copie relue diffère de l'original : ") + shown;
    }
    if (good) {
        unlink(to.c_str());
        if (rename(part.c_str(), to.c_str()) != 0) good = false, why = L("impossible de nommer la copie : ") + shown;
    }
    if (!good) unlink(part.c_str());
    return good;
}

void run(const Request &r) {
    const std::string usb = root();
    {
        FILE *f = fopen((r.sd_root + "/retro-switch/launcher/usb_verify.txt").c_str(), "rb");
        char v[8] = {0};
        if (f) fgets(v, sizeof v, f), fclose(f);
        verify = strncmp(v, "off", 3) != 0;
    }
    const std::string from_root = r.to_usb ? r.sd_root : usb, to_root = r.to_usb ? usb : r.sd_root;
    std::vector<std::pair<std::string, uint64_t>> files;
    for (const std::string &f : r.files) walk(from_root, f, files);
    std::vector<std::string> made;
    std::string why;
    bool ok = !usb.empty();
    if (!ok) why = L("le disque USB n'est plus là");
    for (const auto &[rel, size] : files) {
        if (!ok) break;
        const size_t slash = rel.rfind('/');
        if (slash != std::string::npos && slash > 0) make_dirs(to_root, rel.substr(0, slash));
        const std::string shown = rel.substr(slash == std::string::npos ? 0 : slash + 1);
        ok = copy_one(from_root + rel, to_root + rel, size, shown, why);
        if (ok) made.push_back(to_root + rel);
    }
    if (ok) {  // (all of it there and the same: taken off where it was)
#if defined(__SWITCH2__)
        rs_usb_sync();
#endif
        for (const std::string &f : r.files) remove_all(from_root + f);
#if defined(__SWITCH2__)
        rs_usb_sync();
#endif
    } else {  // (what was copied taken away: the game stays whole where it was)
        for (const std::string &m : made) unlink(m.c_str());
    }
    {
        std::lock_guard<std::mutex> g(lock);
        state.running = false, state.done = true, state.ok = ok, state.error = why;
    }
    gen++;
}

void job_thread() {
    for (;;) {
        Request r;
        {
            std::unique_lock<std::mutex> g(lock);
            wake.wait(g, [] { return request.pending; });
            r = request;
            request.pending = false;
        }
        run(r);
    }
}

#if defined(__SWITCH2__)
void watch_thread() {
    bool started = false, broken = false, unusable = false;  // (unusable: a drive there that can't be mounted, left until it goes)
    for (;;) {
        std::this_thread::sleep_for(std::chrono::milliseconds(started ? 1000 : 300));
        started = true;
        {
            std::lock_guard<std::mutex> g(lock);
            if (state.running) continue;  // (not while a move uses it)
        }
        if (broken) continue;
        if (rs_usb_mounted()) {  // (still there? TEST UNIT READY)
            if (rs_usb_alive()) continue;
            rs_usb_unmount();
            {
                std::lock_guard<std::mutex> g(lock);
                drive_root.clear(), drive_text = L("disque USB débranché");
            }
            gen++;
            continue;
        }
        const int w = rs_usb_watch(false);  // (a session kept open: cheap)
        if (w == 2) unusable = false;
        if (w < 0) {
            {
                std::lock_guard<std::mutex> g(lock);
                drive_text = L("pas d'accès à l'USB");
            }
            std::this_thread::sleep_for(std::chrono::seconds(5));
            continue;
        }
        if (w != 1 || unusable) {
            std::lock_guard<std::mutex> g(lock);
            if (w == 2 || (w == 0 && drive_text.empty())) drive_text = L("pas de disque USB");
            continue;
        }
        const int rc = rs_usb_mount();
        std::lock_guard<std::mutex> g(lock);
        if (!rc) {
            uint64_t bytes = 0;
            const char *f = rs_usb_format(&bytes);
            char t[64];
            snprintf(t, sizeof t, "%s · %.0f Go", f ? f : "FAT", bytes / 1e9);
            char name[40];
            char id[12];
            snprintf(id, sizeof id, "%08X", (unsigned)rs_usb_serial(name, sizeof name));
            drive_root = RS_USB_DEVICE ":", drive_text = t, drive_serial = id, drive_name = name;
            gen++;
        } else {
            drive_text = rc == ENODEV ? L("pas de disque USB") : rc == EIO ? L("disque USB illisible : il le faut en FAT32 ou exFAT")
                          : rc == ENOTRECOVERABLE ? L("le service USB demande de relancer le menu")
                                                  : L("pas d'accès à l'USB");
            if (rc == ENOTRECOVERABLE) broken = true;
            else if (rc != ENODEV) unusable = true;  // (not FAT32 or exFAT, or not a drive: not tried again before it's taken out)
        }
    }
}
#endif

}  // namespace

void start(const std::string &sd_root) {
    (void)sd_root;
    static bool started = false;
    if (started) return;
    started = true;
#if defined(__SWITCH2__)
    // (on a core of their own, below the menu's priority: the watching and the copying never take a frame from the menu)
    static Thread watch, jobs;
    auto own = [](Thread *t, void (*fn)()) {
        const s32 core = svcGetCurrentProcessorNumber() == 1 ? 2 : 1;
        if (R_FAILED(threadCreate(t, [](void *f) { ((void (*)())f)(); }, (void *)fn, nullptr, 0x20000, 0x30, core)) || R_FAILED(threadStart(t)))
            spawn(fn);
    };
    own(&watch, watch_thread);
    own(&jobs, job_thread);
#elif !defined(__aarch64__)  // (the PC test build: a folder as the drive)
    if (const char *d = getenv("RS_USB_DIR"); d && is_dir(d)) {
        drive_root = d, drive_text = "test";
        drive_serial = getenv("RS_USB_ID") ? getenv("RS_USB_ID") : "TEST0001";
        drive_name = getenv("RS_USB_LABEL") ? getenv("RS_USB_LABEL") : "";
        spawn(job_thread);
    }
#endif
}

void stop() {
#if defined(__SWITCH2__)
    rs_usb_unmount();
#endif
    std::lock_guard<std::mutex> g(lock);
    drive_root.clear();
}

std::string root() {
    std::lock_guard<std::mutex> g(lock);
    return drive_root;
}
uint64_t generation() { return gen.load(); }
std::string label() {
    std::lock_guard<std::mutex> g(lock);
    return drive_text;
}
std::string drive_id() {
    std::lock_guard<std::mutex> g(lock);
    return drive_root.empty() ? "" : drive_serial;
}
std::string drive_label() {
    std::lock_guard<std::mutex> g(lock);
    return drive_root.empty() ? "" : drive_name;
}

uint64_t size_of(const std::string &root_, const std::vector<std::string> &files) {
    std::vector<std::pair<std::string, uint64_t>> all;
    for (const std::string &f : files) walk(root_, f, all);
    uint64_t n = 0;
    for (const auto &a : all) n += a.second;
    return n;
}

uint64_t free_bytes(const std::string &root_) {
    struct statvfs st;
    if (statvfs((root_ + "/").c_str(), &st) != 0) return 0;
    return (uint64_t)st.f_bavail * st.f_frsize;
}

bool begin_move(const std::string &sd_root, const std::vector<std::string> &files, bool to_usb, std::string &why) {
    const std::string usb = root();
    if (usb.empty()) return why = L("pas de disque USB branché"), false;
    {
        std::lock_guard<std::mutex> g(lock);
        if (state.running) return why = L("un déplacement est déjà en cours"), false;
    }
    const std::string from = to_usb ? sd_root : usb, to = to_usb ? usb : sd_root;
    std::vector<std::pair<std::string, uint64_t>> all;
    for (const std::string &f : files) walk(from, f, all);
    if (all.empty()) return why = L("ses fichiers ne sont pas là"), false;
    uint64_t total = 0, biggest = 0;
    for (const auto &a : all) total += a.second, biggest = std::max(biggest, a.second);
#if defined(__SWITCH2__)
    if (to_usb && biggest >= (4ull << 30)) {
        const char *f = rs_usb_format(nullptr);
        if (f && !strcmp(f, "FAT32")) return why = L("un fichier de plus de 4 Go ne tient pas sur un disque en FAT32 : il le faut en exFAT"), false;
    }
#endif
    const uint64_t room = free_bytes(to);
    if (room && room < total + (32ull << 20)) {
        char t[160];
        snprintf(t, sizeof t, L("pas assez de place : %.1f Go à mettre, %.1f Go de libre"), total / 1e9, room / 1e9);
        return why = t, false;
    }
    std::lock_guard<std::mutex> g(lock);
    state = Job{};
    state.running = true, state.to_usb = to_usb, state.total = total * 2;
    want_cancel = false;
    request.sd_root = sd_root, request.files = files, request.to_usb = to_usb, request.pending = true;
    wake.notify_all();
    return true;
}

Job job() {
    std::lock_guard<std::mutex> g(lock);
    return state;
}
void cancel() {
    std::lock_guard<std::mutex> g(lock);
    want_cancel = true;
}
void forget() {
    std::lock_guard<std::mutex> g(lock);
    if (!state.running) state = Job{};
}

}  // namespace usbstore
