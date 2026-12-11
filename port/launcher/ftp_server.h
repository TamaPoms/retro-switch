// The launcher's FTP server: while the game list is on screen, the Builder (builder/switch_ftp.py) or any FTP client on the same Wi-Fi
// reaches the SD card through it, to send games and fetch their log.txt. One client at a time, passive mode, no password: what ftpd does.
#pragma once
#include <cstdint>
#include <string>

namespace ftp {

struct Status {
    bool listening = false;
    std::string address;   // "192.168.1.20:5000", or why there is none ("pas de Wi-Fi")
    std::string client;    // the connected client's address, or ""
    std::string activity;  // what it is doing now, or ""
    uint64_t changes = 0;  // counts files written, renamed or removed (the launcher looks at /switch/ again when it moves)
    double idle_s = 0;     // seconds since the last command
};

// root: what "/" is ("sdmc:" on the Switch: "/switch/x" is sdmc:/switch/x; a folder on a PC)
void start(const std::string &root, int port = 5000);
void stop();
Status status();

}  // namespace ftp
