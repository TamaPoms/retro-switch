// SPDX-License-Identifier: GPL-2.0-or-later
// The player's USB drive as the device "usb:" (usb_drive.c, Switch 2 only): mounted writable, its files through stdio and dirent.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

#define RS_USB_DEVICE "usb"

#ifdef __cplusplus
extern "C" {
#endif

// Without waiting: 1 a drive came, 2 it went, 0 unchanged, -1 the service can't be watched. The first look (first, or the watch just
// opened): 1 a drive is there, 0 none.
int rs_usb_watch(bool first);
// The drive mounted as usb: (0), or why not (an errno: ENODEV no drive, ENOTSUP no USB service, EIO not FAT32 or exFAT,
// ENOTRECOVERABLE the service needs the program started again).
int rs_usb_mount(void);
void rs_usb_unmount(void);
bool rs_usb_mounted(void);
// Whether it's still there (one sector read).
bool rs_usb_alive(void);
// Everything written on the drive (FatFs's cache and the drive's).
bool rs_usb_sync(void);
// The volume's serial number (what tells one drive from another), and its label ("" when it has none); 0 when not mounted.
uint32_t rs_usb_serial(char *label, size_t size);
// "FAT32" or "exFAT", and the volume's size; NULL when not mounted.
const char *rs_usb_format(uint64_t *bytes);

#ifdef __cplusplus
}
#endif
