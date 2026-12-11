// A small FTP server (RFC 959, with the passive modes, SIZE, MDTM, REST, MLSD and MLST of RFC 3659): enough for builder/switch_ftp.py,
// FileZilla and WinSCP. A thread of its own listens, and serves one client at a time; transfers run in that thread, by blocks of 1 MB.
#include "ftp_server.h"

#include <arpa/inet.h>
#include <dirent.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>

#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <mutex>
#include <thread>
#include <vector>

#if __has_include(<switch.h>)
#include <switch.h>
#define FTP_LIBNX 1
extern "C" long gethostid(void);  // libnx: this console's IPv4 address, as a network-order number (in case unistd.h hides it)
#endif

#ifndef MSG_NOSIGNAL
#define MSG_NOSIGNAL 0
#endif

namespace ftp {
namespace {

std::thread worker;
std::atomic<bool> quit{false};
std::mutex mu;
Status st;  // under mu
std::string root_dir;
int port_no = 5000;
auto last_cmd = std::chrono::steady_clock::now();

void set_activity(const std::string &a) {
    std::lock_guard<std::mutex> l(mu);
    st.activity = a;
}
void changed() {
    std::lock_guard<std::mutex> l(mu);
    st.changes++;
}

// ---------------------------------------------------------------- sockets
bool wait_for(int fd, bool write, int ms) {
    fd_set s;
    FD_ZERO(&s);
    FD_SET(fd, &s);
    timeval tv{ms / 1000, (ms % 1000) * 1000};
    return select(fd + 1, write ? nullptr : &s, write ? &s : nullptr, nullptr, &tv) > 0;
}

bool send_all(int fd, const char *p, size_t n) {
    while (n) {
        if (quit || !wait_for(fd, true, 30000)) return false;
        const ssize_t k = ::send(fd, p, n, MSG_NOSIGNAL);
        if (k <= 0) return false;
        p += k, n -= (size_t)k;
    }
    return true;
}

bool reply(int fd, const std::string &s) { return send_all(fd, (s + "\r\n").c_str(), s.size() + 2); }

void close_fd(int &fd) {
    if (fd >= 0) close(fd);
    fd = -1;
}

int listen_on(uint32_t addr_be, int port) {
    const int fd = socket(AF_INET, SOCK_STREAM, 0);
    if (fd < 0) return -1;
    const int yes = 1;
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &yes, sizeof yes);
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = addr_be;
    a.sin_port = htons((uint16_t)port);
    if (bind(fd, (sockaddr *)&a, sizeof a) < 0 || listen(fd, 2) < 0) {
        close(fd);
        return -1;
    }
    return fd;
}

std::string ip_text(uint32_t be) {
    char b[INET_ADDRSTRLEN] = "";
    in_addr a{};
    a.s_addr = be;
    inet_ntop(AF_INET, &a, b, sizeof b);
    return b;
}

// this console's address on the network (0: none)
uint32_t own_address() {
#ifdef FTP_LIBNX
    const uint32_t a = (uint32_t)gethostid();
    return a == htonl(INADDR_LOOPBACK) ? 0 : a;
#else
    // the address a packet out would leave from (none is sent)
    const int fd = socket(AF_INET, SOCK_DGRAM, 0);
    if (fd < 0) return 0;
    sockaddr_in a{};
    a.sin_family = AF_INET;
    a.sin_port = htons(53);
    inet_pton(AF_INET, "192.168.1.1", &a.sin_addr);
    uint32_t out = 0;
    socklen_t n = sizeof a;
    if (connect(fd, (sockaddr *)&a, sizeof a) == 0 && getsockname(fd, (sockaddr *)&a, &n) == 0) out = a.sin_addr.s_addr;
    close(fd);
    return out ? out : htonl(INADDR_LOOPBACK);
#endif
}

// ---------------------------------------------------------------- paths
// a client's path (absolute, or from the current folder) as an absolute one without . and ..
std::string resolve(const std::string &cwd, const std::string &arg) {
    std::string p = arg.empty() ? cwd : arg[0] == '/' ? arg : cwd + "/" + arg;
    std::vector<std::string> parts;
    size_t i = 0;
    while (i <= p.size()) {
        const size_t j = p.find('/', i);
        const std::string part = p.substr(i, j == std::string::npos ? std::string::npos : j - i);
        if (part == "..") {
            if (!parts.empty()) parts.pop_back();
        } else if (!part.empty() && part != ".") {
            parts.push_back(part);
        }
        if (j == std::string::npos) break;
        i = j + 1;
    }
    std::string out;
    for (auto &x : parts) out += "/" + x;
    return out.empty() ? "/" : out;
}

std::string real(const std::string &vpath) { return root_dir + vpath; }

bool is_dir(const std::string &p) {
    struct stat s;
    return stat(p.c_str(), &s) == 0 && S_ISDIR(s.st_mode);
}

std::string stamp(time_t t, const char *fmt) {
    char b[32];
    tm g{};
    gmtime_r(&t, &g);
    strftime(b, sizeof b, fmt, &g);
    return b;
}

// one line of a listing: LIST's (ls -l) or MLSD's (facts)
std::string entry_line(const std::string &name, const struct stat &s, bool mlsd) {
    const bool dir = S_ISDIR(s.st_mode);
    char b[640];
    if (mlsd)
        snprintf(b, sizeof b, "type=%s;size=%llu;modify=%s; %s", dir ? "dir" : "file", (unsigned long long)(dir ? 0 : s.st_size),
                 stamp(s.st_mtime, "%Y%m%d%H%M%S").c_str(), name.c_str());
    else
        snprintf(b, sizeof b, "%s 1 3ds 3ds %13llu %s %s", dir ? "drwxrwxrwx" : "-rw-rw-rw-", (unsigned long long)(dir ? 0 : s.st_size),
                 stamp(s.st_mtime, "%b %d %H:%M").c_str(), name.c_str());
    return b;
}

// ---------------------------------------------------------------- a client
struct Session {
    int ctrl = -1, pasv = -1;
    std::string cwd = "/", rename_from;
    uint64_t rest = 0;
    std::string peer;

    // the data connection the client opens to the passive port
    int data_conn() {
        if (pasv < 0) return -1;
        int fd = -1;
        if (wait_for(pasv, false, 15000)) fd = accept(pasv, nullptr, nullptr);
        close_fd(pasv);
        return fd;
    }

    bool passive(bool extended) {
        close_fd(pasv);
        sockaddr_in me{};
        socklen_t n = sizeof me;
        getsockname(ctrl, (sockaddr *)&me, &n);  // the address the client reached: it's reachable there
        pasv = listen_on(me.sin_addr.s_addr, 0);
        if (pasv < 0) return reply(ctrl, "425 Can't open a data port");
        sockaddr_in a{};
        n = sizeof a;
        getsockname(pasv, (sockaddr *)&a, &n);
        const unsigned port = ntohs(a.sin_port);
        char b[96];
        if (extended) {
            snprintf(b, sizeof b, "229 Entering Extended Passive Mode (|||%u|)", port);
        } else {
            const uint32_t ip = ntohl(me.sin_addr.s_addr);
            snprintf(b, sizeof b, "227 Entering Passive Mode (%u,%u,%u,%u,%u,%u)", ip >> 24, (ip >> 16) & 255, (ip >> 8) & 255, ip & 255,
                     port >> 8, port & 255);
        }
        return reply(ctrl, b);
    }

    void list(const std::string &arg, bool mlsd, bool names_only) {
        std::string a = arg;
        while (!a.empty() && a[0] == '-') {  // ls options some clients send ("LIST -la")
            const size_t sp = a.find(' ');
            a = sp == std::string::npos ? "" : a.substr(sp + 1);
        }
        const std::string vp = resolve(cwd, a), rp = real(vp);
        struct stat s;
        if (stat(rp.c_str(), &s) != 0) {
            close_fd(pasv);
            reply(ctrl, "550 No such file or folder");
            return;
        }
        std::string out;
        if (S_ISDIR(s.st_mode)) {
            if (DIR *d = opendir(rp.c_str())) {
                while (dirent *e = readdir(d)) {
                    const std::string name = e->d_name;
                    if (name == "." || name == "..") continue;
                    struct stat es;
                    if (stat((rp + "/" + name).c_str(), &es) != 0) continue;
                    out += (names_only ? name : entry_line(name, es, mlsd)) + "\r\n";
                }
                closedir(d);
            }
        } else if (mlsd) {
            close_fd(pasv);
            reply(ctrl, "501 Not a folder");
            return;
        } else {
            out = (names_only ? vp.substr(vp.rfind('/') + 1) : entry_line(vp.substr(vp.rfind('/') + 1), s, false)) + "\r\n";
        }
        reply(ctrl, "150 Here it comes");
        int d = data_conn();
        if (d < 0) {
            reply(ctrl, "425 No data connection");
            return;
        }
        const bool ok = send_all(d, out.data(), out.size());
        close_fd(d);
        reply(ctrl, ok ? "226 Done" : "426 Cut short");
    }

    void retr(const std::string &arg) {
        const std::string vp = resolve(cwd, arg);
        FILE *f = fopen(real(vp).c_str(), "rb");
        const uint64_t from = rest;
        rest = 0;
        if (!f || is_dir(real(vp))) {
            if (f) fclose(f);
            close_fd(pasv);
            reply(ctrl, "550 Can't open it");
            return;
        }
        if (from) fseeko(f, (off_t)from, SEEK_SET);
        reply(ctrl, "150 Sending");
        int d = data_conn();
        if (d < 0) {
            fclose(f);
            reply(ctrl, "425 No data connection");
            return;
        }
        std::vector<char> buf(1 << 20);
        bool ok = true;
        uint64_t total = 0;
        const std::string name = vp.substr(vp.rfind('/') + 1);
        for (size_t n; ok && (n = fread(buf.data(), 1, buf.size(), f)) > 0;) {
            ok = send_all(d, buf.data(), n);
            total += n;
            set_activity("Envoi : " + name + " (" + std::to_string(total >> 20) + " Mo)");
        }
        if (ferror(f)) ok = false;
        fclose(f);
        close_fd(d);
        set_activity("");
        reply(ctrl, ok ? "226 Sent" : "426 Cut short");
    }

    void stor(const std::string &arg, bool append) {
        const std::string vp = resolve(cwd, arg);
        const uint64_t from = rest;
        rest = 0;
        FILE *f = fopen(real(vp).c_str(), append ? "ab" : from ? "r+b" : "wb");
        if (!f) {
            close_fd(pasv);
            reply(ctrl, "550 Can't write there");
            return;
        }
        if (from) fseeko(f, (off_t)from, SEEK_SET);
        reply(ctrl, "150 Receiving");
        int d = data_conn();
        if (d < 0) {
            fclose(f);
            reply(ctrl, "425 No data connection");
            return;
        }
        std::vector<char> buf(1 << 20);
        bool ok = true;
        uint64_t total = 0;
        const std::string name = vp.substr(vp.rfind('/') + 1);
        size_t have = 0;
        while (ok) {
            if (quit || !wait_for(d, false, 60000)) {
                ok = false;
                break;
            }
            const ssize_t k = recv(d, buf.data() + have, buf.size() - have, 0);
            if (k < 0) ok = false;
            if (k <= 0) break;
            have += (size_t)k;
            total += (uint64_t)k;
            if (have == buf.size()) {  // the SD card is written by whole blocks of 1 MB
                ok = fwrite(buf.data(), 1, have, f) == have;
                have = 0;
                set_activity("Réception : " + name + " (" + std::to_string(total >> 20) + " Mo)");
            }
        }
        if (ok && have) ok = fwrite(buf.data(), 1, have, f) == have;
        if (fclose(f) != 0) ok = false;
        close_fd(d);
        set_activity("");
        changed();
        reply(ctrl, ok ? "226 Received" : "426 Cut short");
    }

    // one command; false: the client is gone
    bool command(const std::string &line) {
        const size_t sp = line.find(' ');
        std::string cmd = line.substr(0, sp), arg = sp == std::string::npos ? "" : line.substr(sp + 1);
        for (auto &c : cmd) c = (char)toupper((unsigned char)c);
        const std::string vp = resolve(cwd, arg), rp = real(vp);
        struct stat s;
        if (cmd == "USER" || cmd == "PASS") return reply(ctrl, "230 Welcome");
        if (cmd == "SYST") return reply(ctrl, "215 UNIX Type: L8");
        if (cmd == "FEAT")
            return reply(ctrl, "211-Features:\r\n MLST type*;size*;modify*;\r\n MLSD\r\n SIZE\r\n MDTM\r\n REST STREAM\r\n UTF8\r\n EPSV\r\n"
                               " PASV\r\n211 End");
        if (cmd == "OPTS" || cmd == "TYPE" || cmd == "MODE" || cmd == "STRU" || cmd == "NOOP") return reply(ctrl, "200 OK");
        if (cmd == "ALLO") return reply(ctrl, "202 No need");
        if (cmd == "PWD" || cmd == "XPWD") return reply(ctrl, "257 \"" + cwd + "\" is the current folder");
        if (cmd == "CWD" || cmd == "XCWD" || cmd == "CDUP" || cmd == "XCUP") {
            const std::string to = cmd == "CDUP" || cmd == "XCUP" ? resolve(cwd, "..") : vp;
            if (!is_dir(real(to))) return reply(ctrl, "550 No such folder");
            cwd = to;
            return reply(ctrl, "250 OK");
        }
        if (cmd == "PASV") return passive(false);
        if (cmd == "EPSV") return passive(true);
        if (cmd == "PORT" || cmd == "EPRT") return reply(ctrl, "502 Passive mode only");
        if (cmd == "LIST" || cmd == "NLST" || cmd == "MLSD") {
            list(arg, cmd == "MLSD", cmd == "NLST");
            return true;
        }
        if (cmd == "MLST") {
            if (stat(rp.c_str(), &s) != 0) return reply(ctrl, "550 No such file or folder");
            return reply(ctrl, "250-Listing\r\n " + entry_line(vp, s, true) + "\r\n250 End");
        }
        if (cmd == "SIZE") {
            if (stat(rp.c_str(), &s) != 0 || S_ISDIR(s.st_mode)) return reply(ctrl, "550 No such file");
            return reply(ctrl, "213 " + std::to_string((unsigned long long)s.st_size));
        }
        if (cmd == "MDTM") {
            if (stat(rp.c_str(), &s) != 0) return reply(ctrl, "550 No such file");
            return reply(ctrl, "213 " + stamp(s.st_mtime, "%Y%m%d%H%M%S"));
        }
        if (cmd == "REST") {
            rest = strtoull(arg.c_str(), nullptr, 10);
            return reply(ctrl, "350 From " + std::to_string((unsigned long long)rest));
        }
        if (cmd == "RETR") {
            retr(arg);
            return true;
        }
        if (cmd == "STOR" || cmd == "APPE") {
            stor(arg, cmd == "APPE");
            return true;
        }
        if (cmd == "DELE") {
            if (is_dir(rp) || remove(rp.c_str()) != 0) return reply(ctrl, "550 Can't remove it");
            changed();
            return reply(ctrl, "250 Removed");
        }
        if (cmd == "MKD" || cmd == "XMKD") {
            if (mkdir(rp.c_str(), 0777) != 0) return reply(ctrl, "550 Can't make it (there already?)");
            changed();
            return reply(ctrl, "257 \"" + vp + "\" made");
        }
        if (cmd == "RMD" || cmd == "XRMD") {
            if (rmdir(rp.c_str()) != 0) return reply(ctrl, "550 Can't remove it (empty?)");
            changed();
            return reply(ctrl, "250 Removed");
        }
        if (cmd == "RNFR") {
            if (stat(rp.c_str(), &s) != 0) return reply(ctrl, "550 No such file or folder");
            rename_from = rp;
            return reply(ctrl, "350 To where?");
        }
        if (cmd == "RNTO") {
            if (rename_from.empty()) return reply(ctrl, "503 RNFR first");
            bool ok = rename(rename_from.c_str(), rp.c_str()) == 0;
            if (!ok && stat(rp.c_str(), &s) == 0 && !S_ISDIR(s.st_mode))  // (the SD card doesn't rename over a file)
                ok = remove(rp.c_str()) == 0 && rename(rename_from.c_str(), rp.c_str()) == 0;
            rename_from.clear();
            if (!ok) return reply(ctrl, "550 Can't rename it");
            changed();
            return reply(ctrl, "250 Renamed");
        }
        if (cmd == "ABOR") return reply(ctrl, "226 Nothing to abort");
        if (cmd == "QUIT") {
            reply(ctrl, "221 Bye");
            return false;
        }
        return reply(ctrl, "502 Not done here");
    }

    void run() {
        reply(ctrl, "220 3DSwitch");
        std::string buf;
        char b[1024];
        while (!quit) {
            if (!wait_for(ctrl, false, 250)) continue;
            const ssize_t k = recv(ctrl, b, sizeof b, 0);
            if (k <= 0) break;
            buf.append(b, (size_t)k);
            if (buf.size() > 8192) break;
            size_t nl;
            bool going = true;
            while (going && (nl = buf.find('\n')) != std::string::npos) {
                std::string line = buf.substr(0, nl);
                buf.erase(0, nl + 1);
                if (!line.empty() && line.back() == '\r') line.pop_back();
                last_cmd = std::chrono::steady_clock::now();
                going = command(line);
            }
            if (!going) break;
        }
        close_fd(pasv);
        close_fd(ctrl);
    }
};

void serve() {
#ifdef FTP_LIBNX
    // larger socket buffers than libnx's own: the SD card is written by megabytes
    SocketInitConfig cfg = *socketGetDefaultInitConfig();
    cfg.tcp_tx_buf_size = 0x40000;
    cfg.tcp_rx_buf_size = 0x40000;
    cfg.tcp_tx_buf_max_size = 0x100000;
    cfg.tcp_rx_buf_max_size = 0x100000;
    const bool net = R_SUCCEEDED(socketInitialize(&cfg));
#else
    const bool net = true;
#endif
    int lfd = -1;
    while (!quit) {
        // listening while there's a network; looked at again every few seconds (Wi-Fi off, or the console asleep)
        const uint32_t me = net ? own_address() : 0;
        if (lfd < 0 && me) lfd = listen_on(htonl(INADDR_ANY), port_no);
        {
            std::lock_guard<std::mutex> l(mu);
            st.listening = lfd >= 0;
            st.address = lfd >= 0 ? ip_text(me) + ":" + std::to_string(port_no) : me ? "port " + std::to_string(port_no) + " occupé" : "pas de Wi-Fi";
        }
        if (lfd < 0) {
            for (int i = 0; i < 12 && !quit; i++) std::this_thread::sleep_for(std::chrono::milliseconds(250));
            continue;
        }
        if (!wait_for(lfd, false, 250)) continue;
        sockaddr_in peer{};
        socklen_t n = sizeof peer;
        const int c = accept(lfd, (sockaddr *)&peer, &n);
        if (c < 0) {
            close_fd(lfd);  // (the network went away: listened on again when it's back)
            continue;
        }
        Session s;
        s.ctrl = c;
        s.peer = ip_text(peer.sin_addr.s_addr);
        {
            std::lock_guard<std::mutex> l(mu);
            st.client = s.peer;
        }
        s.run();
        std::lock_guard<std::mutex> l(mu);
        st.client.clear();
        st.activity.clear();
    }
    close_fd(lfd);
#ifdef FTP_LIBNX
    if (net) socketExit();
#endif
}

}  // namespace

void start(const std::string &root, int port) {
    if (worker.joinable()) return;
    root_dir = root;
    while (!root_dir.empty() && root_dir.back() == '/') root_dir.pop_back();
    port_no = port;
    quit = false;
#ifdef FTP_LIBNX
    // the console stays awake while games come in (asleep, Wi-Fi goes and a transfer stops)
    appletSetAutoSleepDisabled(true);
    appletSetMediaPlaybackState(true);
#endif
    worker = std::thread(serve);
}

void stop() {
    if (!worker.joinable()) return;
    quit = true;
    worker.join();
#ifdef FTP_LIBNX
    appletSetMediaPlaybackState(false);
    appletSetAutoSleepDisabled(false);
#endif
    std::lock_guard<std::mutex> l(mu);
    st = Status{};
}

Status status() {
    std::lock_guard<std::mutex> l(mu);
    Status s = st;
    s.idle_s = std::chrono::duration<double>(std::chrono::steady_clock::now() - last_cmd).count();
    return s;
}

}  // namespace ftp
