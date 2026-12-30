# The USB drive of the Switch 2 menu

`usbms.c`, `usbms_hs.c`, their headers and `ffconf.h` come from NX2 BreRun v1.3 (byizmysh, github.com/byizmysh/nx2-brerun,
commit 6c7880a, `src/usb/`), whose USB mass-storage reader is adapted from Olmectron's nx2-flow v0.7.3 (`menu/source/usb`). They
are under the GNU GPL, version 2 or later (`LICENSE-GPL-2.0.txt`). Retro Switch adds `usbms_probe()` (TEST UNIT READY: is the drive
still there).

`usb_drive.c` is adapted from BreRun's `usb_source.c` and `usb_prepared_device.inc` (GPL-2.0-or-later): the drive mounted
writable as the device `usb:`, anywhere on it.

`fatfs/` is FatFs R0.16 by ChaN, under its own licence (`fatfs/LICENSE.txt`).

Because the Switch 2 build of the menu links these files, that `retro-switch.nro` is distributed under the GNU GPL, version 2 or
later (the EUPL-1.2 of the rest of Retro Switch allows it: GPL-2.0 is in its list of compatible licences). The Switch 1 build and
the PC test build don't use them.
