// The MTP server's USB side on a PC (mtp_server.h Transport), for the launcher's PC build and tools/switch/test_mtp.py: a Unix socket
// ($MTP_SOCKET, /tmp/retro-launcher-mtp.sock by default) carries what USB would, one transfer at a time.
//   the PC (the test) towards the server: a u32 length, then that many bytes: one transfer
//   the server towards the PC: a u32 length (bit 31: the transfer ends here), then the bytes
// As on USB, a transfer of a whole number of 512-byte packets that fills a read exactly is followed by an empty read.
// With -DMTP_TEST_MAIN: a program serving the folder it is given until its standard input closes.
#include <sys/socket.h>
#include <sys/un.h>
#include <poll.h>
#include <unistd.h>

#include <cstdlib>
#include <cstring>
#include <vector>

#include "mtp_server.h"

namespace mtp {
namespace {

class Socket : public Transport {
public:
    bool open(std::string *why) override {
        const char *p = getenv("MTP_SOCKET");
        path_ = p ? p : "/tmp/retro-launcher-mtp.sock";
        unlink(path_.c_str());
        lfd_ = socket(AF_UNIX, SOCK_STREAM, 0);
        sockaddr_un a{};
        a.sun_family = AF_UNIX;
        strncpy(a.sun_path, path_.c_str(), sizeof a.sun_path - 1);
        if (lfd_ < 0 || bind(lfd_, (sockaddr *)&a, sizeof a) || listen(lfd_, 1)) {
            if (why) *why = "USB (PC) : pas de socket " + path_;
            return false;
        }
        return true;
    }
    bool wait_ready(const std::atomic<bool> &quit) override {
        if (fd_ >= 0) ::close(fd_), fd_ = -1;
        left_ = 0, zlp_ = false;
        while (!quit) {
            pollfd pf{lfd_, POLLIN, 0};
            if (poll(&pf, 1, 100) > 0) {
                fd_ = accept(lfd_, nullptr, nullptr);
                if (fd_ >= 0) return true;
            }
        }
        return false;
    }
    long read(void *buf, size_t cap, const std::atomic<bool> &quit) override {
        if (zlp_) {
            zlp_ = false;
            return 0;
        }
        if (!left_) {
            uint32_t n;
            if (!full(&n, 4, quit)) return -1;
            if (!n) return 0;
            left_ = len_ = n;
        }
        const size_t k = left_ < cap ? left_ : cap;
        if (!full(buf, k, quit)) return -1;
        left_ -= k;
        if (!left_ && k == cap && len_ % 512 == 0) zlp_ = true;  // (the empty packet that ends it comes on its own)
        return (long)k;
    }
    bool write(const void *buf, size_t n, bool last) override {
        const uint32_t h = (uint32_t)n | (last ? 0x80000000u : 0);
        return send_all(&h, 4) && send_all(buf, n);
    }
    void close() override {
        if (fd_ >= 0) ::close(fd_), fd_ = -1;
        if (lfd_ >= 0) ::close(lfd_), unlink(path_.c_str()), lfd_ = -1;
    }
    ~Socket() override { close(); }

private:
    std::string path_;
    int lfd_ = -1, fd_ = -1;
    size_t left_ = 0, len_ = 0;
    bool zlp_ = false;
    bool full(void *p, size_t n, const std::atomic<bool> &quit) {
        for (size_t at = 0; at < n;) {
            pollfd pf{fd_, POLLIN, 0};
            if (quit) return false;
            if (poll(&pf, 1, 100) <= 0) continue;
            const ssize_t r = ::recv(fd_, (char *)p + at, n - at, 0);
            if (r <= 0) return false;
            at += (size_t)r;
        }
        return true;
    }
    bool send_all(const void *p, size_t n) {
        for (size_t at = 0; at < n;) {
            const ssize_t r = ::send(fd_, (const char *)p + at, n - at, MSG_NOSIGNAL);
            if (r <= 0) return false;
            at += (size_t)r;
        }
        return true;
    }
};

}  // namespace

Transport *make_transport() { return new Socket; }

}  // namespace mtp

#ifdef MTP_TEST_MAIN
#include <cstdio>
#include <thread>
int main(int argc, char **argv) {
    if (argc < 2) {
        fprintf(stderr, "usage: %s <folder>\n", argv[0]);
        return 2;
    }
    mtp::start(argv[1]);
    char c;
    while (::read(0, &c, 1) > 0) {
        const mtp::Status s = mtp::status();  // a line on stdin: the status on stdout
        printf("%d %d %llu %s|%s\n", s.available, s.connected, (unsigned long long)s.changes, s.why.c_str(), s.activity.c_str());
        fflush(stdout);
    }
    mtp::stop();
    return 0;
}
#endif
