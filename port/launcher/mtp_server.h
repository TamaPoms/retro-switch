// The launcher's MTP server: while the launcher is on screen and a USB cable joins the Switch to a PC, the SD card shows in the PC's file
// manager (Windows' Explorer: "Retro Launcher", as a phone does), and the Builder sends games and fetches logs through it
// (builder/switch_usb.py). No driver to install: MTP is a class every PC knows.
//
// mtp_server.cpp is the protocol (PTP with Microsoft's MTP extensions, what Windows, macOS's Android File Transfer and libmtp speak);
// the USB side is a Transport: mtp_usb.cpp on the Switch (usb:ds), tools/switch/mtp_usb_pc.cpp on a PC (a socket, for the tests).
#pragma once
#include <atomic>
#include <cstddef>
#include <cstdint>
#include <string>

namespace mtp {

struct Status {
    bool available = false;  // the USB side started (false: why says why)
    bool connected = false;  // a PC has the Switch open
    std::string why;
    std::string activity;    // what the PC is doing now ("Réception : switch/x/x.nro, 40 %"), or ""
    uint64_t changes = 0;    // counts files written, renamed or removed (the launcher looks at the games again when it moves)
    double idle_s = 0;       // seconds since the PC last asked for something
};

// root: what the PC sees ("sdmc:/" on the Switch; a folder on a PC)
void start(const std::string &root);
void stop();
Status status();

// ---- the USB side
// A transfer is what one USB bulk transfer carries: it ends with a packet shorter than the endpoint's largest (or an empty one).
struct Transport {
    virtual ~Transport() = default;
    virtual bool open(std::string *why) = 0;
    // until a PC has configured the device (true), or quit is set (false)
    virtual bool wait_ready(const std::atomic<bool> &quit) = 0;
    // the next bytes the PC sends, at most cap (a multiple of 4096; buf aligned to 4096): fewer than cap when the transfer ended there.
    // -1: the cable went, or quit
    virtual long read(void *buf, size_t cap, const std::atomic<bool> &quit) = 0;
    // n bytes towards the PC (buf aligned to 4096). The transfer goes on with the next write unless last; n is then a multiple of 4096.
    virtual bool write(const void *buf, size_t n, bool last) = 0;
    virtual void close() = 0;
};
Transport *make_transport();

// (tests) serves one PC through t until it goes or quit: the protocol without the thread
void serve(Transport &t, const std::string &root, const std::atomic<bool> &quit);

}  // namespace mtp
