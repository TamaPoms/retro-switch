// SPDX-License-Identifier: GPL-2.0-or-later
// The player's USB drive as the device "usb:" (usb:/Games/..., as on the card), read and written, for Retro Switch's menu on a
// Switch 2. Adapted from NX2 BreRun v1.3's usb_source.c and usb_prepared_device.inc (github.com/byizmysh/nx2-brerun, GPL-2.0-or-later),
// whose USB reader comes from Olmectron's nx2-flow v0.7.3: the volume opened writable through usbms (usb:hs, SCSI bulk-only, FatFs),
// its files and folders through newlib's devoptab, every FatFs call under one lock. Paths anywhere on the drive.
#include "usb_drive.h"
#include "usbms.h"
#include "usbms_hs.h"
#include "fatfs/ff.h"
#include "fatfs/diskio.h"

#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/iosupport.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <time.h>

static Mutex volume_lock;
static bool mounted, device_added, watching;
static const char *volume_format;
static u64 volume_bytes;
static uint32_t volume_serial;
static char volume_label[40];

static int fat_error(FRESULT result) {
    switch (result) {
    case FR_OK: return 0;
    case FR_NO_FILE: case FR_NO_PATH: return ENOENT;
    case FR_INVALID_NAME: case FR_INVALID_PARAMETER: return EINVAL;
    case FR_INVALID_OBJECT: case FR_NOT_READY: return ENODEV;
    case FR_NO_FILESYSTEM: return ENOTSUP;
    case FR_TIMEOUT: return ETIMEDOUT;
    case FR_DENIED: return EACCES;
    case FR_EXIST: return EEXIST;
    case FR_WRITE_PROTECTED: return EROFS;
    case FR_NOT_ENOUGH_CORE: return ENOMEM;
    default: return EIO;
    }
}

// "usb:/a/b" -> "/a/b"; a path with a part FAT can't hold (\ : " < > | * ? or control characters, a part ending in . or space): NULL
static const char *device_path(const char *path) {
    if (!path) return NULL;
    if (!strncmp(path, RS_USB_DEVICE ":", sizeof(RS_USB_DEVICE))) path += sizeof(RS_USB_DEVICE);
    if (path[0] != '/' || strlen(path) >= 1024) return NULL;
    for (const char *p = path + 1; *p;) {
        const size_t n = strcspn(p, "/");
        if (!n) {
            if (!p[n]) break;  // (a trailing /)
            return NULL;
        }
        if (p[n - 1] == ' ' || (p[n - 1] == '.' && !(n == 1 || (n == 2 && p[0] == '.')))) return NULL;
        for (size_t i = 0; i < n; i++) {
            const unsigned char c = (unsigned char)p[i];
            if (c < 32 || c == 127 || strchr("\\:\"<>|*?", c)) return NULL;
        }
        p += n;
        if (*p) p++;
    }
    return path;
}

static int device_errno(struct _reent *reent, int error) {
    reent->_errno = error;
    return -1;
}

typedef struct {
    FIL file;
    WORD date, time;
} UsbDevFile;

static int device_open(struct _reent *reent, void *handle, const char *path, int flags, int mode) {
    (void)mode;
    path = device_path(path);
    if (!path) return device_errno(reent, EINVAL);
    BYTE access = (flags & O_ACCMODE) != O_WRONLY ? FA_READ : 0;
    if ((flags & O_ACCMODE) != O_RDONLY) access |= FA_WRITE;
    if ((flags & (O_CREAT | O_EXCL)) == (O_CREAT | O_EXCL)) access |= FA_CREATE_NEW;
    else if (flags & O_TRUNC) access |= FA_CREATE_ALWAYS;
    else if (flags & O_CREAT) access |= FA_OPEN_ALWAYS;
    UsbDevFile *file = handle;
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_open(&file->file, path, access) : FR_NOT_READY;
    if (result == FR_OK) {
        FILINFO info;
        file->date = file->time = 0;
        if (f_stat(path, &info) == FR_OK) file->date = info.fdate, file->time = info.ftime;
        if (flags & O_APPEND) result = f_lseek(&file->file, f_size(&file->file));
        if (result != FR_OK) f_close(&file->file);
    }
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static int device_close(struct _reent *reent, void *handle) {
    UsbDevFile *file = handle;
    mutexLock(&volume_lock);
    FRESULT result = f_close(&file->file);
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static ssize_t device_read(struct _reent *reent, void *handle, char *out, size_t count) {
    UsbDevFile *file = handle;
    const UINT ask = count > INT_MAX ? INT_MAX : (UINT)count;
    UINT bytes = 0;
    mutexLock(&volume_lock);
    FRESULT result = f_read(&file->file, out, ask, &bytes);
    mutexUnlock(&volume_lock);
    return result == FR_OK ? (ssize_t)bytes : device_errno(reent, fat_error(result));
}

static ssize_t device_write(struct _reent *reent, void *handle, const char *data, size_t count) {
    UsbDevFile *file = handle;
    const UINT ask = count > INT_MAX ? INT_MAX : (UINT)count;
    UINT bytes = 0;
    mutexLock(&volume_lock);
    FRESULT result = f_write(&file->file, data, ask, &bytes);
    mutexUnlock(&volume_lock);
    if (result != FR_OK) return device_errno(reent, fat_error(result));
    return bytes || !ask ? (ssize_t)bytes : device_errno(reent, ENOSPC);
}

static off_t device_seek(struct _reent *reent, void *handle, off_t offset, int mode) {
    UsbDevFile *opened = handle;
    FIL *file = &opened->file;
    mutexLock(&volume_lock);
    const uint64_t base = mode == SEEK_CUR ? f_tell(file) : mode == SEEK_END ? f_size(file) : 0;
    int error = EINVAL;
    uint64_t next = 0;
    if ((mode == SEEK_SET || mode == SEEK_CUR || mode == SEEK_END) && base <= INT64_MAX && offset >= -(int64_t)base &&
        offset <= INT64_MAX - (int64_t)base) {
        next = (uint64_t)((int64_t)base + offset);
        FRESULT result = f_lseek(file, (FSIZE_t)next);
        error = result != FR_OK ? fat_error(result) : f_tell(file) != next ? EINVAL : 0;
    }
    mutexUnlock(&volume_lock);
    return error ? device_errno(reent, error) : (off_t)next;
}

static void device_fill_stat(struct stat *st, bool directory, uint64_t bytes, WORD date, WORD time) {
    memset(st, 0, sizeof *st);
    st->st_mode = directory ? S_IFDIR | 0755 : S_IFREG | 0644;
    st->st_nlink = 1;
    st->st_size = directory ? 0 : (off_t)bytes;
    if (date) {
        struct tm stamp = {.tm_year = (date >> 9) + 80, .tm_mon = ((date >> 5) & 15) - 1, .tm_mday = date & 31,
                           .tm_hour = time >> 11, .tm_min = (time >> 5) & 63, .tm_sec = 2 * (time & 31)};
        st->st_mtime = mktime(&stamp);
    }
}

static int device_fstat(struct _reent *reent, void *handle, struct stat *st) {
    (void)reent;
    UsbDevFile *file = handle;
    mutexLock(&volume_lock);
    const uint64_t size = f_size(&file->file);
    mutexUnlock(&volume_lock);
    device_fill_stat(st, false, size, file->date, file->time);
    return 0;
}

static int device_stat(struct _reent *reent, const char *path, struct stat *st) {
    path = device_path(path);
    if (!path) return device_errno(reent, EINVAL);
    if (!strcmp(path, "/")) {
        device_fill_stat(st, true, 0, 0, 0);
        return mounted ? 0 : device_errno(reent, ENODEV);
    }
    char clean[1024];  // (FatFs wants no trailing /)
    snprintf(clean, sizeof clean, "%s", path);
    for (size_t n = strlen(clean); n > 1 && clean[n - 1] == '/'; n--) clean[n - 1] = 0;
    FILINFO info;
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_stat(clean, &info) : FR_NOT_READY;
    mutexUnlock(&volume_lock);
    if (result != FR_OK) return device_errno(reent, fat_error(result));
    device_fill_stat(st, (info.fattrib & AM_DIR) != 0, info.fsize, info.fdate, info.ftime);
    return 0;
}

static int device_sync(struct _reent *reent, void *handle) {
    UsbDevFile *file = handle;
    mutexLock(&volume_lock);
    FRESULT result = f_sync(&file->file);
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static int device_mkdir(struct _reent *reent, const char *path, int mode) {
    (void)mode;
    path = device_path(path);
    if (!path) return device_errno(reent, EINVAL);
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_mkdir(path) : FR_NOT_READY;
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static int device_unlink(struct _reent *reent, const char *path) {
    path = device_path(path);
    if (!path || !strcmp(path, "/")) return device_errno(reent, EINVAL);
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_unlink(path) : FR_NOT_READY;
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static int device_rename(struct _reent *reent, const char *old_path, const char *new_path) {
    old_path = device_path(old_path);
    new_path = device_path(new_path);
    if (!old_path || !new_path) return device_errno(reent, EINVAL);
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_rename(old_path, new_path) : FR_NOT_READY;
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

typedef struct { DIR directory; } UsbDevDirectory;

static DIR_ITER *device_diropen(struct _reent *reent, DIR_ITER *iter, const char *path) {
    path = device_path(path);
    if (!path) {
        device_errno(reent, EINVAL);
        return NULL;
    }
    char clean[1024];
    snprintf(clean, sizeof clean, "%s", path);
    for (size_t n = strlen(clean); n > 1 && clean[n - 1] == '/'; n--) clean[n - 1] = 0;
    UsbDevDirectory *dir = iter->dirStruct;
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_opendir(&dir->directory, clean) : FR_NOT_READY;
    mutexUnlock(&volume_lock);
    if (result == FR_OK) return iter;
    device_errno(reent, fat_error(result));
    return NULL;
}

static int device_dirnext(struct _reent *reent, DIR_ITER *iter, char *name, struct stat *st) {
    UsbDevDirectory *dir = iter->dirStruct;
    FILINFO info;
    FRESULT result;
    mutexLock(&volume_lock);
    do result = f_readdir(&dir->directory, &info);
    while (result == FR_OK && info.fname[0] && strlen(info.fname) > NAME_MAX);
    mutexUnlock(&volume_lock);
    if (result != FR_OK) return device_errno(reent, fat_error(result));
    if (!info.fname[0]) return device_errno(reent, ENOENT);
    strcpy(name, info.fname);
    device_fill_stat(st, (info.fattrib & AM_DIR) != 0, info.fsize, info.fdate, info.ftime);
    return 0;
}

static int device_dirclose(struct _reent *reent, DIR_ITER *iter) {
    UsbDevDirectory *dir = iter->dirStruct;
    mutexLock(&volume_lock);
    FRESULT result = f_closedir(&dir->directory);
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static int device_statvfs(struct _reent *reent, const char *path, struct statvfs *st) {
    if (!device_path(path)) return device_errno(reent, EINVAL);
    FATFS *fs = NULL;
    DWORD clusters = 0;
    mutexLock(&volume_lock);
    FRESULT result = mounted ? f_getfree("/", &clusters, &fs) : FR_NOT_READY;
    if (result == FR_OK) {
        memset(st, 0, sizeof *st);
        st->f_bsize = st->f_frsize = (unsigned long)fs->csize * fs->ssize;
        st->f_blocks = fs->n_fatent - 2;
        st->f_bfree = st->f_bavail = clusters;
        st->f_namemax = NAME_MAX;
    }
    mutexUnlock(&volume_lock);
    return result == FR_OK ? 0 : device_errno(reent, fat_error(result));
}

static const devoptab_t usb_device = {
    .name = RS_USB_DEVICE, .structSize = sizeof(UsbDevFile), .dirStateSize = sizeof(UsbDevDirectory),
    .open_r = device_open, .close_r = device_close, .read_r = device_read, .write_r = device_write,
    .seek_r = device_seek, .fstat_r = device_fstat, .stat_r = device_stat, .lstat_r = device_stat,
    .unlink_r = device_unlink, .rmdir_r = device_unlink, .mkdir_r = device_mkdir, .rename_r = device_rename,
    .diropen_r = device_diropen, .dirnext_r = device_dirnext, .dirclose_r = device_dirclose,
    .statvfs_r = device_statvfs, .fsync_r = device_sync,
};

static Result open_service(Service *out) { return smGetService(out, "usb:hs"); }

static void stop_watching(void) {
    if (watching) usbms_close();
    watching = false;
}

// (one session kept open while no drive is mounted, looked at cheaply: never opened and closed again and again, which upsets the
// console's USB, and the PC's cable on it)
int rs_usb_watch(bool first) {
    mutexLock(&volume_lock);
    int rc = -1;
    if (!mounted && !watching) {
        if (!usbms_open(open_service, NULL, 0)) watching = true, first = true;
        else usbms_close();
    }
    if (watching) {
        rc = hs_watch_drive(first);
        if (rc < 0) stop_watching();
    }
    mutexUnlock(&volume_lock);
    return rc;
}

int rs_usb_mount(void) {
    mutexLock(&volume_lock);
    int rc = 0;
    if (mounted) rc = 0;
    else {
        stop_watching();
        volume_format = NULL;
        if (hs_needs_restart()) rc = ENOTRECOVERABLE;
        else if (usbms_open(open_service, NULL, 2000)) rc = ENOTSUP;
        else {
            const int attach = usbms_attach(0x8000, 4);  // (reads of 128 KiB a command: BreRun's writable mount reads 64)
            if (attach) rc = attach == USBMS_NO_DRIVE ? ENODEV : EIO;
            else if (usbms_mount_mode(true)) rc = EIO;
        }
        if (rc) {
            usbms_close();
            if (hs_needs_restart()) rc = ENOTRECOVERABLE;
        } else {
            volume_format = usbms_volume_info(&volume_bytes);
            mounted = true;
            DWORD vsn = 0;
            volume_label[0] = 0;
            if (f_getlabel("", volume_label, &vsn) != FR_OK) volume_label[0] = 0, vsn = 0;
            volume_serial = vsn;
        }
    }
    mutexUnlock(&volume_lock);
    if (!rc && !device_added) {
        if (AddDevice(&usb_device) >= 0) device_added = true;
        else rs_usb_unmount(), rc = EIO;
    }
    return rc;
}

void rs_usb_unmount(void) {
    if (device_added) RemoveDevice(RS_USB_DEVICE ":"), device_added = false;
    mutexLock(&volume_lock);
    if (mounted) {
        disk_ioctl(0, CTRL_SYNC, NULL);
        usbms_close();
        mounted = false;
    }
    stop_watching();
    mutexUnlock(&volume_lock);
}

bool rs_usb_mounted(void) {
    mutexLock(&volume_lock);
    const bool m = mounted;
    mutexUnlock(&volume_lock);
    return m;
}

bool rs_usb_alive(void) {
    mutexLock(&volume_lock);
    const bool ok = mounted && usbms_probe() == 0;
    mutexUnlock(&volume_lock);
    return ok;
}

bool rs_usb_sync(void) {
    mutexLock(&volume_lock);
    const bool ok = mounted && disk_ioctl(0, CTRL_SYNC, NULL) == RES_OK;
    mutexUnlock(&volume_lock);
    return ok;
}

uint32_t rs_usb_serial(char *label, size_t size) {
    mutexLock(&volume_lock);
    const uint32_t v = mounted ? volume_serial : 0;
    if (label && size) snprintf(label, size, "%s", mounted ? volume_label : "");
    mutexUnlock(&volume_lock);
    return v;
}

const char *rs_usb_format(uint64_t *bytes) {
    mutexLock(&volume_lock);
    const char *f = mounted ? volume_format : NULL;
    if (bytes) *bytes = mounted ? volume_bytes : 0;
    mutexUnlock(&volume_lock);
    return f;
}
