// The player's USB drive beside the card (Switch 2): games moved onto it and back, at the same place as on the card (SD:/Games/x.nup
// is usb:/Games/x.nup, SD:/retro-switch/roms/gc/x.iso is usb:/retro-switch/roms/gc/x.iso). The menu lists them with a USB mark; on
// the game's page R moves it (copied, read back and compared, then taken off where it was). On a Switch 2 the drive is usb:
// (usb/usb_drive.c, NX2 BreRun's and nx2-flow's reader, GPL); on the PC test build a folder (RS_USB_DIR).
#pragma once
#include <cstdint>
#include <string>
#include <vector>

namespace usbstore {

// A thread that watches for the drive and mounts it (the card's root: where the state goes).
void start(const std::string &sd_root);
// The drive let go (the console's USB service closed: before another program, BreRun, opens it).
void stop();
// The drive's root ("usb:", or the test folder) while it's there, else "".
std::string root();
// Bumped when the drive comes or goes, and after a move: the lists are made again.
uint64_t generation();
// What the drive is ("exFAT · 931 Go"), or why there is none.
std::string label();
// The drive there: its id (its volume's serial number, 8 hex digits) and its own label (the volume's name, "" when none); "" without one.
std::string drive_id();
std::string drive_label();

// A move of a game's files (paths from the root, "/Games/x.nup"; a folder with all it holds) onto the drive or back to the card.
struct Job {
    bool running = false, done = false, ok = false;
    bool to_usb = true;
    uint64_t total = 0, moved = 0;  // bytes (each one twice: copied, then read back)
    std::string what;               // the file being moved
    std::string error;              // why it stopped (done && !ok)
};
// false (with the reason in why) when it can't start: no drive, not enough room, a file too big for FAT32
bool begin_move(const std::string &sd_root, const std::vector<std::string> &files, bool to_usb, std::string &why);
Job job();
void cancel();
// once its end has been shown: the next one may start
void forget();

// The total size of files (as paths from a root), folders with all they hold.
uint64_t size_of(const std::string &root, const std::vector<std::string> &files);
// Free bytes where a root is (statvfs), 0 when not known.
uint64_t free_bytes(const std::string &root);

}  // namespace usbstore
