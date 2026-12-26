// The MTP server's protocol (mtp_server.h): PTP's containers and operations with Microsoft's MTP extensions, as the USB Implementers Forum's
// "Media Transfer Protocol v1.1" describes them. One storage, the SD card; every file and folder an object, numbered (a handle) the first
// time the PC lists the folder it is in. Files are read and written by blocks of 1 MB; a PC's copy of a game is a SendObjectInfo (or
// Windows' SendObjectPropList) then a SendObject per file, a MakeFolder being a SendObjectInfo of a folder.
#include "mtp_server.h"
#include "spawn.h"

#include <dirent.h>
#include <fcntl.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

#include <cerrno>
#include <chrono>
#include <condition_variable>
#include <deque>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <ctime>
#include <filesystem>
#include <memory>
#include <mutex>
#include <thread>
#include <unordered_map>
#include <utility>
#include <vector>

namespace mtp {
namespace {

using u8 = uint8_t;
using u16 = uint16_t;
using u32 = uint32_t;
using u64 = uint64_t;

constexpr size_t kBuf = 1 << 20;  // a transfer's block
constexpr u32 kStorage = 0x00010001;

// containers
enum : u16 { kCommand = 1, kData = 2, kResponse = 3 };
// operations
enum : u16 {
    GetDeviceInfo = 0x1001, OpenSession = 0x1002, CloseSession = 0x1003, GetStorageIDs = 0x1004, GetStorageInfo = 0x1005,
    GetNumObjects = 0x1006, GetObjectHandles = 0x1007, GetObjectInfo = 0x1008, GetObject = 0x1009, DeleteObject = 0x100B,
    SendObjectInfo = 0x100C, SendObject = 0x100D, GetDevicePropDesc = 0x1014, GetDevicePropValue = 0x1015, SetDevicePropValue = 0x1016,
    MoveObject = 0x1019, GetPartialObject = 0x101B, GetObjectPropsSupported = 0x9801, GetObjectPropDesc = 0x9802,
    GetObjectPropValue = 0x9803, SetObjectPropValue = 0x9804, GetObjectPropList = 0x9805, SendObjectPropList = 0x9808,
    GetObjectReferences = 0x9810, SetObjectReferences = 0x9811,
};
// responses
enum : u16 {
    OK = 0x2001, GeneralError = 0x2002, SessionNotOpen = 0x2003, OperationNotSupported = 0x2005, InvalidStorageID = 0x2008,
    InvalidObjectHandle = 0x2009, DevicePropNotSupported = 0x200A, StoreFull = 0x200C, AccessDenied = 0x200F, NoValidObjectInfo = 0x2015,
    InvalidParentObject = 0x201A, InvalidParameter = 0x201D, InvalidObjectPropCode = 0xA801, SpecificationByDepthUnsupported = 0xA808,
};
// formats, properties, types
enum : u16 { FormatUndefined = 0x3000, FormatFolder = 0x3001 };
enum : u16 {
    PropStorageID = 0xDC01, PropObjectFormat = 0xDC02, PropProtectionStatus = 0xDC03, PropObjectSize = 0xDC04, PropFileName = 0xDC07,
    PropDateModified = 0xDC09, PropParent = 0xDC0B, PropPersistentUID = 0xDC41, PropName = 0xDC44,
};
enum : u16 { TypeU16 = 0x0004, TypeU32 = 0x0006, TypeU64 = 0x0008, TypeU128 = 0x000A, TypeStr = 0xFFFF };
constexpr u16 DevicePropFriendlyName = 0xD402;
constexpr const char *kFriendlyName = "Retro Launcher";

const u16 kOps[] = {GetDeviceInfo, OpenSession, CloseSession, GetStorageIDs, GetStorageInfo, GetNumObjects, GetObjectHandles,
                    GetObjectInfo, GetObject, DeleteObject, SendObjectInfo, SendObject, GetDevicePropDesc, GetDevicePropValue,
                    MoveObject, GetPartialObject, GetObjectPropsSupported, GetObjectPropDesc, GetObjectPropValue, SetObjectPropValue,
                    GetObjectPropList, SendObjectPropList, GetObjectReferences, SetObjectReferences};
const u16 kProps[] = {PropStorageID, PropObjectFormat, PropProtectionStatus, PropObjectSize, PropFileName,
                      PropDateModified, PropParent, PropPersistentUID, PropName};

// ---- status (the launcher's screen reads it)
std::mutex mu;
Status st;
std::chrono::steady_clock::time_point last_cmd = std::chrono::steady_clock::now();
std::thread worker;
std::atomic<bool> quit{false};

void set_activity(const std::string &a) {
    std::lock_guard<std::mutex> l(mu);
    st.activity = a;
}
void changed() {
    std::lock_guard<std::mutex> l(mu);
    st.changes++;
}

// ---- text: MTP's strings are UTF-16, a count of 16-bit units first (the final 0 counted), at most 255
std::u16string utf16(const std::string &s) {
    std::u16string o;
    for (size_t i = 0; i < s.size();) {
        u32 c = (u8)s[i], n = 0;
        if (c < 0x80) n = 0;
        else if ((c >> 5) == 6) c &= 0x1f, n = 1;
        else if ((c >> 4) == 14) c &= 0x0f, n = 2;
        else if ((c >> 3) == 30) c &= 0x07, n = 3;
        else c = '?';
        i++;
        for (; n && i < s.size(); n--, i++) c = c << 6 | ((u8)s[i] & 0x3f);
        if (c >= 0x10000) {
            c -= 0x10000;
            o += (char16_t)(0xd800 | c >> 10);
            o += (char16_t)(0xdc00 | (c & 0x3ff));
        } else o += (char16_t)c;
    }
    return o;
}
std::string utf8(const std::u16string &s) {
    std::string o;
    for (size_t i = 0; i < s.size(); i++) {
        u32 c = s[i];
        if (c >= 0xd800 && c < 0xdc00 && i + 1 < s.size() && s[i + 1] >= 0xdc00 && s[i + 1] < 0xe000)
            c = 0x10000 + ((c - 0xd800) << 10) + (s[++i] - 0xdc00);
        if (c < 0x80) o += (char)c;
        else if (c < 0x800) o += (char)(0xc0 | c >> 6), o += (char)(0x80 | (c & 0x3f));
        else if (c < 0x10000) o += (char)(0xe0 | c >> 12), o += (char)(0x80 | (c >> 6 & 0x3f)), o += (char)(0x80 | (c & 0x3f));
        else
            o += (char)(0xf0 | c >> 18), o += (char)(0x80 | (c >> 12 & 0x3f)), o += (char)(0x80 | (c >> 6 & 0x3f)),
                o += (char)(0x80 | (c & 0x3f));
    }
    return o;
}

// ---- datasets
struct Out {
    std::vector<u8> b;
    void u8_(u8 v) { b.push_back(v); }
    void u16_(u16 v) { b.push_back((u8)v), b.push_back((u8)(v >> 8)); }
    void u32_(u32 v) { u16_((u16)v), u16_((u16)(v >> 16)); }
    void u64_(u64 v) { u32_((u32)v), u32_((u32)(v >> 32)); }
    void str(const std::string &s) {
        std::u16string w = utf16(s);
        if (w.size() > 254) w.resize(254);
        if (w.empty()) return u8_(0);
        u8_((u8)(w.size() + 1));
        for (char16_t c : w) u16_(c);
        u16_(0);
    }
    void u16s(const u16 *v, size_t n) {
        u32_((u32)n);
        for (size_t i = 0; i < n; i++) u16_(v[i]);
    }
};
struct In {
    const u8 *p;
    size_t n, at = 0;
    bool bad = false;
    bool need(size_t k) {
        if (at + k > n) bad = true;
        return !bad;
    }
    u8 u8_() { return need(1) ? p[at++] : 0; }
    u16 u16_() {
        if (!need(2)) return 0;
        const u16 v = p[at] | p[at + 1] << 8;
        at += 2;
        return v;
    }
    u32 u32_() {
        const u32 lo = u16_();
        return lo | (u32)u16_() << 16;
    }
    u64 u64_() {
        const u64 lo = u32_();
        return lo | (u64)u32_() << 32;
    }
    std::string str() {
        const u8 k = u8_();
        std::u16string w;
        for (u8 i = 0; i < k; i++) {
            const char16_t c = u16_();
            if (c) w += c;
        }
        return utf8(w);
    }
    void skip(u16 type) {  // a value of a property this server doesn't keep
        switch (type) {
        case 0x0001: case 0x0002: need(1), at += bad ? 0 : 1; break;
        case 0x0003: case 0x0004: need(2), at += bad ? 0 : 2; break;
        case 0x0005: case 0x0006: need(4), at += bad ? 0 : 4; break;
        case 0x0007: case 0x0008: need(8), at += bad ? 0 : 8; break;
        case 0x0009: case 0x000A: need(16), at += bad ? 0 : 16; break;
        case TypeStr: str(); break;
        default: bad = true;
        }
    }
};

std::string mtp_date(time_t t) {
    struct tm tm{};
    gmtime_r(&t, &tm);
    char b[32];
    snprintf(b, sizeof b, "%04d%02d%02dT%02d%02d%02d", tm.tm_year + 1900, tm.tm_mon + 1, tm.tm_mday, tm.tm_hour, tm.tm_min, tm.tm_sec);
    return b;
}

std::string join(const std::string &dir, const std::string &name) {
    return !dir.empty() && dir.back() == '/' ? dir + name : dir + "/" + name;
}

// a file the card wouldn't make or remove: why, in /retro-switch/launcher/usb-errors.txt (the PC app tells the player to look there)
std::mutex note_mu;
void note_error(const std::string &root, const std::string &path, int err) {
    std::lock_guard<std::mutex> l(note_mu);
    if (FILE *f = fopen(join(root, "retro-switch/launcher/usb-errors.txt").c_str(), "a")) {
        fprintf(f, "%s : %s (%d)\n", path.c_str(), strerror(err), err);
        fclose(f);
    }
}
// a file, or a folder and all it holds, off the card: by hand (unlink, rmdir), its names read first and the folder closed before
// anything in it goes, with only what the console's card surely has (std::filesystem::remove_all leans on more)
bool remove_tree(const std::string &root, const std::string &path) {
    struct stat st{};
    if (stat(path.c_str(), &st) != 0) return errno == ENOENT;  // (already gone)
    if (S_ISDIR(st.st_mode)) {
        std::vector<std::string> names;
        if (DIR *d = opendir(path.c_str())) {
            while (dirent *e = readdir(d))
                if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) names.emplace_back(e->d_name);
            closedir(d);
        }
        bool ok = true;
        for (const std::string &n : names) ok = remove_tree(root, path + "/" + n) && ok;
        if (ok && rmdir(path.c_str()) == 0) return true;
        if (ok) note_error(root, path, errno);
        return false;
    }
    if (unlink(path.c_str()) == 0) return true;
    note_error(root, path, errno);
    return false;
}
// The card's bin: a folder the PC deletes is moved there (a rename: at once) and emptied in the background, so the answer goes
// back at once. Removing a mod's hundreds of files took longer than Windows waits: it gave up on the console. The bin isn't shown
// over USB, and what a launcher quit before removing goes at the next start.
const char *const kBin = "retro-switch/.usb-bin";
// One thread for it, started at the first need and kept for the program's life: libnx can't detach a thread (spawn.h), and one per
// folder would each keep its stack. Its lock and signal are never destroyed either (at the program's end, a signal still waited on
// would hold the exit up).
std::mutex &bin_mu = *new std::mutex;
std::condition_variable &bin_cv = *new std::condition_variable;
std::string bin_root;
bool bin_want = false, bin_started = false;
void empty_bin(const std::string &root) {
    const std::string bin = join(root, kBin);
    std::vector<std::string> names;
    if (DIR *d = opendir(bin.c_str())) {
        while (dirent *e = readdir(d))
            if (strcmp(e->d_name, ".") && strcmp(e->d_name, "..")) names.emplace_back(e->d_name);
        closedir(d);
    }
    for (const std::string &n : names) remove_tree(root, bin + "/" + n);
}
void bin_loop() {
    std::unique_lock<std::mutex> l(bin_mu);
    for (;;) {
        bin_cv.wait(l, [] { return bin_want; });
        bin_want = false;
        const std::string root = bin_root;
        l.unlock();
        empty_bin(root);
        l.lock();
    }
}
void kick_bin(const std::string &root) {
    std::lock_guard<std::mutex> l(bin_mu);
    bin_root = root;
    bin_want = true;
    if (!bin_started) {
        bin_started = true;
        spawn(bin_loop);
    }
    bin_cv.notify_one();
}
// a folder into the bin (false: it couldn't be moved there)
bool to_bin(const std::string &root, const std::string &path) {
    static unsigned n = 0;
    mkdir(join(root, "retro-switch").c_str(), 0777);
    const std::string bin = join(root, kBin);
    mkdir(bin.c_str(), 0777);
    const std::string to = bin + "/" + std::to_string((long long)time(nullptr)) + "-" + std::to_string(++n);
    if (rename(path.c_str(), to.c_str()) != 0) return false;
    kick_bin(root);
    return true;
}
std::string base_name(const std::string &p) {
    const size_t s = p.rfind('/');
    return s == std::string::npos ? p : p.substr(s + 1);
}
bool good_name(const std::string &n) {
    return !n.empty() && n != "." && n != ".." && n.find('/') == std::string::npos && n.find('\\') == std::string::npos &&
           n.find(':') == std::string::npos;
}

// a command container (a PC that gave up on a transfer, which sends its next command where the rest of the data should have come)
bool is_command(const u8 *b, long n) {
    if (n < 12 || n > 32) return false;
    u32 len;
    u16 type, code;
    memcpy(&len, b, 4), memcpy(&type, b + 4, 2), memcpy(&code, b + 6, 2);
    return len == (u32)n && type == 1 && ((code >= 0x1001 && code <= 0x1025) || (code >= 0x9801 && code <= 0x9811));
}

// a file's bytes written to the card by a thread of their own while the next ones come over USB: the card stalling a moment (a
// card's writes slow down after some gigabytes) no longer stops the USB transfer for that long, which Windows gives up on
class FileWriter {
public:
    static constexpr int kSlots = 6;
    explicit FileWriter(int fd) : fd_(fd) {
        for (int i = 0; i < kSlots; i++) free_.push_back((u8 *)aligned_alloc(4096, kBufW));
        th_ = std::thread([this] { loop(); });
    }
    ~FileWriter() {
        finish();
        for (u8 *b : free_) ::free(b);
    }
    static constexpr size_t kBufW = 1 << 20;
    // an empty block to read into (waits while the card catches up)
    u8 *take() {
        std::unique_lock<std::mutex> l(m_);
        cv_.wait(l, [this] { return !free_.empty(); });
        u8 *b = free_.back();
        free_.pop_back();
        return b;
    }
    void give_back(u8 *b) {
        std::lock_guard<std::mutex> l(m_);
        free_.push_back(b);
        cv_.notify_all();
    }
    void write(u8 *b, size_t n) {
        std::lock_guard<std::mutex> l(m_);
        full_.push_back({b, n});
        cv_.notify_all();
    }
    // every block written: false if one wasn't (err: its errno)
    bool finish() {
        if (th_.joinable()) {
            {
                std::lock_guard<std::mutex> l(m_);
                done_ = true;
                cv_.notify_all();
            }
            th_.join();
        }
        return !failed_;
    }
    int err() const { return err_; }

private:
    int fd_;
    std::thread th_;
    std::mutex m_;
    std::condition_variable cv_;
    std::vector<u8 *> free_;
    std::deque<std::pair<u8 *, size_t>> full_;
    bool done_ = false, failed_ = false;
    int err_ = 0;
    void loop() {
        for (;;) {
            std::pair<u8 *, size_t> w;
            {
                std::unique_lock<std::mutex> l(m_);
                cv_.wait(l, [this] { return done_ || !full_.empty(); });
                if (full_.empty()) return;
                w = full_.front();
                full_.pop_front();
            }
            if (!failed_ && fd_ >= 0 && ::write(fd_, w.first, w.second) != (ssize_t)w.second) failed_ = true, err_ = errno;
            give_back(w.first);
        }
    }
};

struct Obj {
    std::string path;
    u32 parent = 0;  // 0: the storage's root
    bool dir = false;
    bool gone = false;
};

class Server {
public:
    Server(Transport &t, const std::string &root) : t_(t), root_(root) {
        buf_ = (u8 *)aligned_alloc(4096, kBuf);
        kick_bin(root_);  // (what an earlier launcher left in the bin)
    }
    ~Server() { free(buf_); }
    void run(const std::atomic<bool> &q);

private:
    Transport &t_;
    std::string root_;
    u8 *buf_;
    bool session_ = false;
    std::vector<Obj> objs_;                    // handle h is objs_[h - 1]
    std::unordered_map<std::string, u32> by_path_;
    // the file a SendObjectInfo or SendObjectPropList announced, written by the SendObject after it
    u32 pending_ = 0;
    long stashed_ = 0;  // a command already read (in buf_), for run()
    u64 pending_size_ = 0;
    u32 tid_ = 0;

    // ---- objects
    Obj *obj(u32 h) { return h >= 1 && h <= objs_.size() && !objs_[h - 1].gone ? &objs_[h - 1] : nullptr; }
    std::string dir_of(u32 parent) {
        if (parent == 0 || parent == 0xffffffff) return root_;
        Obj *o = obj(parent);
        return o && o->dir ? o->path : "";
    }
    u32 handle_for(const std::string &path, u32 parent, bool dir) {
        auto it = by_path_.find(path);
        if (it != by_path_.end() && !objs_[it->second - 1].gone) {
            objs_[it->second - 1].dir = dir;
            objs_[it->second - 1].parent = parent;
            return it->second;
        }
        objs_.push_back(Obj{path, parent, dir, false});
        const u32 h = (u32)objs_.size();
        by_path_[path] = h;
        return h;
    }
    // the objects in a folder, numbered (format: 0 any, else only that one's)
    std::vector<u32> list(u32 parent, u16 format) {
        std::vector<u32> hs;
        const std::string d = dir_of(parent);
        if (d.empty()) return hs;
        const u32 p = parent == 0xffffffff ? 0 : parent;
        if (DIR *dp = opendir(d.c_str())) {
            while (dirent *e = readdir(dp)) {
                const std::string n = e->d_name;
                if (n == "." || n == "..") continue;
                const std::string path = join(d, n);
                if (path == join(root_, kBin)) continue;  // (the bin isn't shown)
                bool dir;
#ifdef DT_DIR
                if (e->d_type == DT_DIR) dir = true;
                else if (e->d_type == DT_REG) dir = false;
                else
#endif
                {
                    struct stat s;
                    if (stat(path.c_str(), &s)) continue;
                    dir = S_ISDIR(s.st_mode);
                }
                if (format && format != (dir ? FormatFolder : FormatUndefined)) continue;
                hs.push_back(handle_for(path, p, dir));
            }
            closedir(dp);
        }
        return hs;
    }
    // an object's path changed (renamed, moved): what is under it follows
    void moved(u32 h, const std::string &to) {
        const std::string from = objs_[h - 1].path;
        for (size_t i = 0; i < objs_.size(); i++) {
            Obj &o = objs_[i];
            if (o.gone) continue;
            if (o.path == from || (o.path.size() > from.size() && o.path.compare(0, from.size(), from) == 0 && o.path[from.size()] == '/')) {
                by_path_.erase(o.path);
                o.path = to + o.path.substr(from.size());
                by_path_[o.path] = (u32)i + 1;
            }
        }
    }
    void forget(const std::string &path) {  // what was at path and under it
        for (Obj &o : objs_)
            if (!o.gone && (o.path == path || (o.path.size() > path.size() && o.path.compare(0, path.size(), path) == 0 &&
                                                  o.path[path.size()] == '/'))) {
                by_path_.erase(o.path);
                o.gone = true;
            }
    }
    u64 size_of(const Obj &o) {
        struct stat s;
        return !o.dir && !stat(o.path.c_str(), &s) ? (u64)s.st_size : 0;
    }
    time_t mtime_of(const Obj &o) {
        struct stat s;
        return !stat(o.path.c_str(), &s) ? s.st_mtime : 0;
    }
    std::string shown(const std::string &path) {  // the path as the screen says it ("switch/x/x.nro")
        return path.size() > root_.size() ? path.substr(root_.size() + (root_.back() == '/' ? 0 : 1)) : path;
    }

    // ---- containers
    bool send_container(u16 type, u16 code, const u8 *payload, size_t n) {
        const u32 len = (u32)(12 + n);
        u8 head[12];
        memcpy(head, &len, 4), memcpy(head + 4, &type, 2), memcpy(head + 6, &code, 2), memcpy(head + 8, &tid_, 4);
        // by blocks of kBuf (all but the last full: a transfer goes on through them)
        for (size_t pos = 0; pos < len;) {
            const size_t k = std::min<size_t>(kBuf, len - pos);
            size_t i = 0;
            if (pos < 12) {
                i = std::min<size_t>(12 - pos, k);
                memcpy(buf_, head + pos, i);
            }
            if (i < k) memcpy(buf_ + i, payload + (pos + i - 12), k - i);
            pos += k;
            if (!t_.write(buf_, k, pos >= len)) return false;
        }
        return true;
    }
    bool respond(u16 code, std::initializer_list<u32> params = {}) {
        u8 p[20];
        size_t n = 0;
        for (u32 v : params) memcpy(p + n, &v, 4), n += 4;
        return send_container(kResponse, code, p, n);
    }
    bool send_data(const Out &o) { return send_container(kData, op_, o.b.data(), o.b.size()); }
    u16 op_ = 0;

    // the data a command brings: its whole payload (small datasets). false: the link went
    bool read_data(std::vector<u8> &out, const std::atomic<bool> &q) {
        out.clear();
        long n;
        do n = t_.read(buf_, kBuf, q);
        while (n == 0);  // (a transfer's zero-length end, left over)
        if (n < 12) return n >= 0;
        u32 len;
        memcpy(&len, buf_, 4);
        out.assign(buf_ + 12, buf_ + n);
        size_t got = (size_t)n;
        bool ended = len != 0xffffffff ? got >= len : n < (long)kBuf && n > 12;
        while (!ended && out.size() < (64u << 20)) {
            n = t_.read(buf_, kBuf, q);
            if (n < 0) return false;
            out.insert(out.end(), buf_, buf_ + n);
            got += (size_t)n;
            ended = len != 0xffffffff ? got >= len : n < (long)kBuf;
        }
        if (len != 0xffffffff && out.size() > len - 12) out.resize(len - 12);
        return true;
    }

    // ---- operations
    void device_info() {
        Out o;
        o.u16_(100);  // PTP 1.00
        o.u32_(6);    // Microsoft's extensions
        o.u16_(100);
        o.str("microsoft.com: 1.0;");
        o.u16_(0);
        o.u16s(kOps, sizeof kOps / sizeof *kOps);
        o.u16s(nullptr, 0);  // events
        const u16 dp[] = {DevicePropFriendlyName};
        o.u16s(dp, 1);
        o.u16s(nullptr, 0);  // capture formats
        const u16 fm[] = {FormatUndefined, FormatFolder};
        o.u16s(fm, 2);
        o.str("3Dii U");
        o.str(kFriendlyName);
        o.str("1.0");
        o.str("RetroLauncher0001");
        send_data(o) && respond(OK);
    }
    void storage_info() {
        Out o;
        struct statvfs v{};
        const bool ok = !statvfs(root_.c_str(), &v);
        o.u16_(0x0004);  // removable
        o.u16_(0x0002);  // folders and files
        o.u16_(0x0000);  // read and write
        o.u64_(ok ? (u64)v.f_blocks * v.f_frsize : 0);
        o.u64_(ok ? (u64)v.f_bavail * v.f_frsize : 0);
        o.u32_(0xffffffff);
        o.str("Carte SD");
        o.str("SD");
        send_data(o) && respond(OK);
    }
    void object_info(u32 h) {
        Obj *ob = obj(h);
        if (!ob) return void(respond(InvalidObjectHandle));
        const u64 size = size_of(*ob);
        Out o;
        o.u32_(kStorage);
        o.u16_(ob->dir ? FormatFolder : FormatUndefined);
        o.u16_(0);
        o.u32_(size >= 0xffffffffu ? 0xffffffffu : (u32)size);
        o.u16_(0), o.u32_(0), o.u32_(0), o.u32_(0), o.u32_(0), o.u32_(0), o.u32_(0);  // no thumbnail, not a picture
        o.u32_(ob->parent);
        o.u16_(ob->dir ? 1 : 0);  // a folder: a generic association
        o.u32_(0), o.u32_(0);
        o.str(base_name(ob->path));
        const std::string d = mtp_date(mtime_of(*ob));
        o.str(d), o.str(d);
        o.str("");
        send_data(o) && respond(OK);
    }
    // a file towards the PC: from offset, at most max bytes
    void send_file(u32 h, u64 offset, u64 max, bool partial) {
        Obj *ob = obj(h);
        if (!ob || ob->dir) return void(respond(InvalidObjectHandle));
        const int fd = ::open(ob->path.c_str(), O_RDONLY);
        if (fd < 0) return void(respond(AccessDenied));
        const u64 size = size_of(*ob), n = offset >= size ? 0 : std::min(max, size - offset);
        if (offset) lseek(fd, (off_t)offset, SEEK_SET);
        const u32 len = n + 12 > 0xffffffffull ? 0xffffffffu : (u32)(n + 12);
        const u16 type = kData;
        memcpy(buf_, &len, 4), memcpy(buf_ + 4, &type, 2), memcpy(buf_ + 6, &op_, 2), memcpy(buf_ + 8, &tid_, 4);
        size_t k = 12;
        u64 left = n, sent = 0;
        const std::string what = "Envoi : " + shown(ob->path);
        bool ok = true;
        do {
            const size_t take = (size_t)std::min<u64>(kBuf - k, left);
            if (take && ::read(fd, buf_ + k, take) != (ssize_t)take) memset(buf_ + k, 0, take);  // (a short read: the length is promised)
            k += take, left -= take, sent += take;
            if (!t_.write(buf_, k, left == 0)) {
                ok = false;
                break;
            }
            if (n > (8u << 20)) set_activity(what + ", " + std::to_string((int)(sent * 100 / n)) + " %");
            k = 0;
        } while (left);
        ::close(fd);
        set_activity("");
        if (ok) partial ? respond(OK, {(u32)n}) : respond(OK);
    }
    // a new object, from SendObjectInfo's dataset or SendObjectPropList's list: a folder is made now, a file by the SendObject that follows
    void new_object(u32 parent, const std::string &name, bool dir, u64 size, bool props) {
        const std::string d = dir_of(parent);
        if (d.empty()) return void(respond(InvalidParentObject));
        if (!good_name(name)) return void(respond(InvalidParameter));
        const std::string path = join(d, name);
        const u32 p = parent == 0xffffffff ? 0 : parent;
        if (dir) {
            struct stat s;
            if (mkdir(path.c_str(), 0777) && !(stat(path.c_str(), &s) == 0 && S_ISDIR(s.st_mode))) return void(respond(AccessDenied));
            changed();
        } else {
            struct statvfs v{};
            if (!statvfs(d.c_str(), &v) && (u64)v.f_bavail * v.f_frsize < size) return void(respond(StoreFull));
        }
        const u32 h = handle_for(path, p, dir);
        pending_ = dir ? 0 : h;
        pending_size_ = size;
        if (props) respond(OK, {kStorage, p, h, 0});
        else respond(OK, {kStorage, p, h});
    }
    // SendObject: the announced file's bytes. A command where the data should go on is a PC that gave up on the file (Windows does
    // after a while without progress): the file is dropped, and that command answered.
    void receive_file(const std::atomic<bool> &q) {
        long n;
        do n = t_.read(buf_, kBuf, q);
        while (n == 0);
        if (n < 0) return;
        if (is_command(buf_, n)) return abandon(n, -1, nullptr);
        if (n < 12) return;
        u32 len;
        memcpy(&len, buf_, 4);
        Obj *ob = obj(pending_);
        const int fd = ob ? ::open(ob->path.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0666) : -1;
        if (ob && fd < 0) note_error(root_, ob->path, errno);
        // the length the header gives, or (4 GB and more) the one announced
        const u64 total = len != 0xffffffff ? (u64)len - 12 : pending_size_;
        u64 got = 0;
        const std::string what = ob ? "Réception : " + shown(ob->path) : "";
        FileWriter w(fd);
        int shown_pc = -1;
        auto count = [&](size_t k) {
            got += k;
            const int pc = total ? (int)(std::min(got, total) * 100 / total) : 100;
            if (total > (8u << 20) && pc != shown_pc) set_activity(what + ", " + std::to_string(pc) + " %"), shown_pc = pc;
        };
        // The data's end: the length the header gives; without one, a transfer shorter than a block. Windows sends the header
        // alone first (a short transfer of 12 bytes), then the bytes: a short transfer ends the data only once they have come.
        if (n > 12) {
            u8 *b = w.take();
            memcpy(b, buf_ + 12, (size_t)n - 12);
            w.write(b, (size_t)n - 12);
            count((size_t)n - 12);
        }
        const bool known = len != 0xffffffff;
        bool ended = known ? got >= total : n < (long)kBuf && n > 12;
        while (!ended) {
            u8 *b = w.take();
            n = t_.read(b, kBuf, q);
            if (n < 0) {
                w.give_back(b);
                break;
            }
            if (is_command(b, n)) {  // (the PC gave up on this file)
                memcpy(buf_, b, (size_t)n);
                w.give_back(b);
                w.finish();
                return abandon(n, fd, ob);
            }
            const size_t k = (size_t)std::min<u64>((u64)n, known ? total - got : (u64)n);
            if (k) w.write(b, k);
            else w.give_back(b);
            count(k);
            ended = known ? got >= total : n < (long)kBuf;
        }
        const bool ok = w.finish();
        if (fd >= 0) ::close(fd);
        set_activity("");
        pending_ = 0;
        if (n < 0) return;  // (the link went: nothing to answer)
        if (ob) changed();
        respond(!ob ? NoValidObjectInfo : !ok || fd < 0 ? (w.err() == ENOSPC ? StoreFull : GeneralError) : OK);
    }
    // a file the PC stopped sending: removed (a part of it would pass for the file), and the command it sent instead kept for run()
    void abandon(long n, int fd, Obj *ob) {
        if (fd >= 0) ::close(fd);
        if (ob) {
            ::unlink(ob->path.c_str());
            by_path_.erase(ob->path);
            ob->gone = true;
            changed();
        }
        set_activity("");
        pending_ = 0;
        stashed_ = n;
    }

    // ---- properties
    void prop_value(Out &o, const Obj &ob, u32 h, u16 prop) {
        switch (prop) {
        case PropStorageID: o.u32_(kStorage); break;
        case PropObjectFormat: o.u16_(ob.dir ? FormatFolder : FormatUndefined); break;
        case PropProtectionStatus: o.u16_(0); break;
        case PropObjectSize: o.u64_(size_of(ob)); break;
        case PropFileName: case PropName: o.str(base_name(ob.path)); break;
        case PropDateModified: o.str(mtp_date(mtime_of(ob))); break;
        case PropParent: o.u32_(ob.parent); break;
        case PropPersistentUID: {
            u64 hash = 1469598103934665603ull;
            for (char c : ob.path) hash = (hash ^ (u8)c) * 1099511628211ull;
            o.u64_(hash), o.u32_(h), o.u32_(0);
            break;
        }
        }
    }
    static u16 prop_type(u16 prop) {
        switch (prop) {
        case PropStorageID: case PropParent: return TypeU32;
        case PropObjectFormat: case PropProtectionStatus: return TypeU16;
        case PropObjectSize: return TypeU64;
        case PropPersistentUID: return TypeU128;
        case PropFileName: case PropName: case PropDateModified: return TypeStr;
        }
        return 0;
    }
    void prop_desc(u16 prop) {
        const u16 type = prop_type(prop);
        if (!type) return void(respond(InvalidObjectPropCode));
        Out o;
        o.u16_(prop);
        o.u16_(type);
        o.u8_(prop == PropFileName || prop == PropName ? 1 : 0);  // the name can be changed
        switch (type) {                                            // the default value
        case TypeU16: o.u16_(0); break;
        case TypeU32: o.u32_(0); break;
        case TypeU64: o.u64_(0); break;
        case TypeU128: o.u64_(0), o.u64_(0); break;
        default: o.u8_(0);
        }
        o.u32_(0);  // group
        o.u8_(prop == PropDateModified ? 3 : 0);  // form: a date, or none
        send_data(o) && respond(OK);
    }
    void prop_list(u32 h, u16 prop, u32 depth) {
        std::vector<u32> hs;
        if (depth == 0) {
            if (!obj(h)) return void(respond(InvalidObjectHandle));
            hs.push_back(h);
        } else if (depth == 1) {
            if (h != 0 && h != 0xffffffff && !(obj(h) && obj(h)->dir)) return void(respond(InvalidObjectHandle));
            hs = list(h == 0 ? 0xffffffff : h, 0);
        } else return void(respond(SpecificationByDepthUnsupported));
        if (prop != 0xffff && !prop_type(prop)) return void(respond(InvalidObjectPropCode));
        Out o;
        o.u32_(0);
        u32 count = 0;
        for (u32 x : hs) {
            const Obj &ob = objs_[x - 1];
            for (u16 p : kProps) {
                if (prop != 0xffff && p != prop) continue;
                o.u32_(x), o.u16_(p), o.u16_(prop_type(p));
                prop_value(o, ob, x, p);
                count++;
            }
        }
        memcpy(o.b.data(), &count, 4);
        send_data(o) && respond(OK);
    }
    bool rename_to(u32 h, const std::string &to) {
        Obj *ob = obj(h);
        if (!ob || rename(ob->path.c_str(), to.c_str())) return false;
        moved(h, to);
        changed();
        return true;
    }

    void command(const u32 *p, int np, const std::atomic<bool> &q);
};

void Server::command(const u32 *p, int np, const std::atomic<bool> &q) {
    const u32 a = np > 0 ? p[0] : 0, b = np > 1 ? p[1] : 0, c = np > 2 ? p[2] : 0;
    // the operations that bring data take it first, whatever the answer is
    std::vector<u8> data;
    const bool brings = op_ == SendObjectInfo || op_ == SetDevicePropValue || op_ == SetObjectPropValue || op_ == SendObjectPropList ||
                        op_ == SetObjectReferences;
    if (brings && !read_data(data, q)) return;
    if (op_ == SendObject) {
        if (!session_ || !pending_) {
            std::vector<u8> drop;
            read_data(drop, q);
            respond(session_ ? NoValidObjectInfo : SessionNotOpen);
        } else receive_file(q);
        return;
    }
    if (op_ == GetDeviceInfo) return device_info();
    if (op_ == OpenSession) {
        session_ = true;
        objs_.clear(), by_path_.clear(), pending_ = 0;
        return void(respond(OK));
    }
    if (!session_) return void(respond(SessionNotOpen));
    In in{data.data(), data.size()};
    switch (op_) {
    case CloseSession: session_ = false; respond(OK); break;
    case GetStorageIDs: {
        Out o;
        o.u32_(1), o.u32_(kStorage);
        send_data(o) && respond(OK);
        break;
    }
    case GetStorageInfo:
        if (a != kStorage) respond(InvalidStorageID);
        else storage_info();
        break;
    case GetNumObjects: case GetObjectHandles: {
        if (a != kStorage && a != 0xffffffff) return void(respond(InvalidStorageID));
        const u32 parent = c == 0 ? 0xffffffff : c;  // (0, every object of the storage: its first level, as most devices answer)
        if (parent != 0xffffffff && !(obj(parent) && obj(parent)->dir)) return void(respond(InvalidParentObject));
        const std::vector<u32> hs = list(parent, (u16)b);
        if (op_ == GetNumObjects) return void(respond(OK, {(u32)hs.size()}));
        Out o;
        o.u32_((u32)hs.size());
        for (u32 h : hs) o.u32_(h);
        send_data(o) && respond(OK);
        break;
    }
    case GetObjectInfo: object_info(a); break;
    case GetObject: send_file(a, 0, ~0ull, false); break;
    case GetPartialObject: send_file(a, b, c, true); break;
    case DeleteObject: {
        Obj *ob = obj(a);
        if (!ob) return void(respond(InvalidObjectHandle));
        const std::string path = ob->path;
        const bool ok = (ob->dir && to_bin(root_, path)) || remove_tree(root_, path);
        forget(path);
        changed();
        respond(ok ? OK : AccessDenied);
        break;
    }
    case SendObjectInfo: {
        if (a != kStorage && a != 0) return void(respond(InvalidStorageID));
        in.u32_();
        const u16 format = in.u16_();
        in.u16_();
        const u32 size = in.u32_();
        for (int i = 0; i < 7; i++) i == 0 ? (void)in.u16_() : (void)in.u32_();  // thumbnail and picture fields
        in.u32_();                                                               // (the parent: the command's)
        const u16 assoc = in.u16_();
        in.u32_(), in.u32_();
        const std::string name = in.str();
        if (in.bad) return void(respond(InvalidParameter));
        new_object(b, name, format == FormatFolder || assoc == 1, size, false);
        break;
    }
    case SendObjectPropList: {
        if (a != kStorage && a != 0) return void(respond(InvalidStorageID));
        const u64 size = (u64)(np > 3 ? p[3] : 0) << 32 | (np > 4 ? p[4] : 0);
        std::string name;
        const u32 n = in.u32_();
        for (u32 i = 0; i < n && !in.bad; i++) {
            in.u32_();
            const u16 prop = in.u16_(), type = in.u16_();
            if (prop == PropFileName && type == TypeStr) name = in.str();
            else in.skip(type);
        }
        if (in.bad) return void(respond(InvalidParameter));
        new_object(b, name, c == FormatFolder, size, true);
        break;
    }
    case GetDevicePropDesc: case GetDevicePropValue: {
        if (a != DevicePropFriendlyName) return void(respond(DevicePropNotSupported));
        Out o;
        if (op_ == GetDevicePropDesc) {
            o.u16_(DevicePropFriendlyName), o.u16_(TypeStr), o.u8_(0);
            o.str(kFriendlyName), o.str(kFriendlyName), o.u8_(0);
        } else o.str(kFriendlyName);
        send_data(o) && respond(OK);
        break;
    }
    case SetDevicePropValue: respond(AccessDenied); break;
    case MoveObject: {
        Obj *ob = obj(a);
        const std::string d = dir_of(c);
        if (!ob) return void(respond(InvalidObjectHandle));
        if (d.empty()) return void(respond(InvalidParentObject));
        const u32 h = a;
        const std::string to = join(d, base_name(ob->path));
        if (!rename_to(h, to)) return void(respond(AccessDenied));
        objs_[h - 1].parent = c == 0xffffffff ? 0 : c;
        respond(OK);
        break;
    }
    case GetObjectPropsSupported: {
        Out o;
        o.u16s(kProps, sizeof kProps / sizeof *kProps);
        send_data(o) && respond(OK);
        break;
    }
    case GetObjectPropDesc: prop_desc((u16)a); break;
    case GetObjectPropValue: {
        Obj *ob = obj(a);
        if (!ob) return void(respond(InvalidObjectHandle));
        if (!prop_type((u16)b)) return void(respond(InvalidObjectPropCode));
        Out o;
        prop_value(o, *ob, a, (u16)b);
        send_data(o) && respond(OK);
        break;
    }
    case SetObjectPropValue: {
        Obj *ob = obj(a);
        if (!ob) return void(respond(InvalidObjectHandle));
        if (b != PropFileName && b != PropName) return void(respond(AccessDenied));
        const std::string name = in.str();
        if (in.bad || !good_name(name)) return void(respond(InvalidParameter));
        const std::string path = ob->path, to = join(path.substr(0, path.rfind('/')), name);
        respond(to == path || rename_to(a, to) ? OK : AccessDenied);
        break;
    }
    case GetObjectPropList: prop_list(a, c == 0 || c == 0xffffffff ? 0xffff : (u16)c, np > 4 ? p[4] : 0); break;
    case GetObjectReferences: {
        if (!obj(a)) return void(respond(InvalidObjectHandle));
        Out o;
        o.u32_(0);
        send_data(o) && respond(OK);
        break;
    }
    case SetObjectReferences: respond(OK); break;
    default: respond(OperationNotSupported);
    }
}

void Server::run(const std::atomic<bool> &q) {
    while (!q) {
        const long n = stashed_ ? std::exchange(stashed_, 0) : t_.read(buf_, kBuf, q);
        if (n < 0) return;
        if (n < 12) continue;  // (a zero-length end, or noise)
        u32 len, params[5] = {};
        u16 type;
        memcpy(&len, buf_, 4), memcpy(&type, buf_ + 4, 2), memcpy(&op_, buf_ + 6, 2), memcpy(&tid_, buf_ + 8, 4);
        if (type != kCommand) continue;
        const int np = (int)std::min<long>(5, (std::min<long>(n, len) - 12) / 4);
        if (np > 0) memcpy(params, buf_ + 12, np * 4);
        {
            std::lock_guard<std::mutex> l(mu);
            last_cmd = std::chrono::steady_clock::now();
            st.connected = true;
        }
        command(params, np, q);
    }
}

void serve_thread(std::string root) {
    std::unique_ptr<Transport> t(make_transport());
    std::string why;
    if (!t || !t->open(&why)) {
        std::lock_guard<std::mutex> l(mu);
        st.available = false;
        st.why = why.empty() ? "USB indisponible" : why;
        return;
    }
    {
        std::lock_guard<std::mutex> l(mu);
        st.available = true;
    }
    while (!quit) {
        if (!t->wait_ready(quit)) break;
        Server s(*t, root);
        s.run(quit);
        std::lock_guard<std::mutex> l(mu);
        st.connected = false;
        st.activity.clear();
    }
    t->close();
}

}  // namespace

void start(const std::string &root) {
    if (worker.joinable()) return;
    quit = false;
    {
        std::lock_guard<std::mutex> l(mu);
        st = Status{};
        st.available = true;
    }
    worker = std::thread(serve_thread, root);
}

void stop() {
    if (!worker.joinable()) return;
    quit = true;
    worker.join();
}

Status status() {
    std::lock_guard<std::mutex> l(mu);
    Status s = st;
    s.idle_s = std::chrono::duration<double>(std::chrono::steady_clock::now() - last_cmd).count();
    return s;
}

void serve(Transport &t, const std::string &root, const std::atomic<bool> &q) {
    Server s(t, root);
    s.run(q);
}

}  // namespace mtp
