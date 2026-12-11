// The MTP server's USB side on the Switch (mtp_server.h Transport): usb:ds, the device side of the console's USB port, with one interface of
// the still image class (6/1/1, PTP, which MTP is): a bulk endpoint each way and an interrupt one for events (never sent). A PC knows the
// class: Windows gives it its own MTP driver, nothing to install. As libnx's usb_comms.c does it, for system 5.0.0 and later.
#include <switch.h>

#include <cstring>

#include "mtp_server.h"

namespace mtp {
namespace {

class UsbDs : public Transport {
public:
    bool open(std::string *why) override {
        if (!hosversionAtLeast(5, 0, 0)) return fail(why, "USB : il faut la version 5.0.0 du système ou plus");
        Result rc = usbDsInitialize();
        if (R_FAILED(rc)) return fail(why, "USB occupé (un autre homebrew l'utilise ?)");
        inited_ = true;
        static const u16 langs[1] = {0x0409};
        u8 iManufacturer = 0, iProduct = 0, iSerial = 0;
        rc = usbDsAddUsbLanguageStringDescriptor(nullptr, langs, 1);
        if (R_SUCCEEDED(rc)) rc = usbDsAddUsbStringDescriptor(&iManufacturer, "Nintendo");
        if (R_SUCCEEDED(rc)) rc = usbDsAddUsbStringDescriptor(&iProduct, "Retro Launcher");
        if (R_SUCCEEDED(rc)) rc = usbDsAddUsbStringDescriptor(&iSerial, "RetroLauncher0001");
        usb_device_descriptor dev = {};
        dev.bLength = USB_DT_DEVICE_SIZE;
        dev.bDescriptorType = USB_DT_DEVICE;
        dev.bcdUSB = 0x0110;
        dev.bMaxPacketSize0 = 0x40;
        dev.idVendor = 0x057e;
        dev.idProduct = 0x201d;
        dev.bcdDevice = 0x0100;
        dev.iManufacturer = iManufacturer;
        dev.iProduct = iProduct;
        dev.iSerialNumber = iSerial;
        dev.bNumConfigurations = 1;
        if (R_SUCCEEDED(rc)) rc = usbDsSetUsbDeviceDescriptor(UsbDeviceSpeed_Full, &dev);
        dev.bcdUSB = 0x0200;
        if (R_SUCCEEDED(rc)) rc = usbDsSetUsbDeviceDescriptor(UsbDeviceSpeed_High, &dev);
        dev.bcdUSB = 0x0300;
        dev.bMaxPacketSize0 = 0x09;
        if (R_SUCCEEDED(rc)) rc = usbDsSetUsbDeviceDescriptor(UsbDeviceSpeed_Super, &dev);
        static const u8 bos[0x16] = {0x05, USB_DT_BOS, 0x16, 0x00, 0x02,
                                     0x07, USB_DT_DEVICE_CAPABILITY, 0x02, 0x02, 0x00, 0x00, 0x00,
                                     0x0a, USB_DT_DEVICE_CAPABILITY, 0x03, 0x00, 0x0e, 0x00, 0x03, 0x00, 0x00, 0x00};
        if (R_SUCCEEDED(rc)) rc = usbDsSetBinaryObjectStore(bos, sizeof bos);
        if (R_SUCCEEDED(rc)) rc = usbDsRegisterInterface(&intf_);
        if (R_FAILED(rc)) return fail(why, "USB : la Switch a refusé l'interface MTP");

        usb_interface_descriptor id = {};
        id.bLength = USB_DT_INTERFACE_SIZE;
        id.bDescriptorType = USB_DT_INTERFACE;
        id.bInterfaceNumber = intf_->interface_index;
        id.bNumEndpoints = 3;
        id.bInterfaceClass = USB_CLASS_IMAGE;
        id.bInterfaceSubClass = 1;
        id.bInterfaceProtocol = 1;
        const u8 n = id.bInterfaceNumber;
        usb_endpoint_descriptor in = {USB_DT_ENDPOINT_SIZE, USB_DT_ENDPOINT, (u8)(USB_ENDPOINT_IN | (n + 1)), USB_TRANSFER_TYPE_BULK, 0x40, 0};
        usb_endpoint_descriptor out = {USB_DT_ENDPOINT_SIZE, USB_DT_ENDPOINT, (u8)(USB_ENDPOINT_OUT | (n + 1)), USB_TRANSFER_TYPE_BULK, 0x40, 0};
        usb_endpoint_descriptor ev = {USB_DT_ENDPOINT_SIZE, USB_DT_ENDPOINT, (u8)(USB_ENDPOINT_IN | (n + 2)), USB_TRANSFER_TYPE_INTERRUPT, 0x18, 6};
        usb_ss_endpoint_companion_descriptor comp = {sizeof(usb_ss_endpoint_companion_descriptor), USB_DT_SS_ENDPOINT_COMPANION, 0x0f, 0, 0};
        usb_ss_endpoint_companion_descriptor comp_ev = {sizeof(usb_ss_endpoint_companion_descriptor), USB_DT_SS_ENDPOINT_COMPANION, 0, 0, 0x18};
        auto add = [&](UsbDeviceSpeed sp, const void *d, size_t sz) {
            if (R_SUCCEEDED(rc)) rc = usbDsInterface_AppendConfigurationData(intf_, sp, d, sz);
        };
        add(UsbDeviceSpeed_Full, &id, USB_DT_INTERFACE_SIZE);
        add(UsbDeviceSpeed_Full, &in, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_Full, &out, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_Full, &ev, USB_DT_ENDPOINT_SIZE);
        in.wMaxPacketSize = out.wMaxPacketSize = 0x200;
        add(UsbDeviceSpeed_High, &id, USB_DT_INTERFACE_SIZE);
        add(UsbDeviceSpeed_High, &in, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_High, &out, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_High, &ev, USB_DT_ENDPOINT_SIZE);
        in.wMaxPacketSize = out.wMaxPacketSize = 0x400;
        add(UsbDeviceSpeed_Super, &id, USB_DT_INTERFACE_SIZE);
        add(UsbDeviceSpeed_Super, &in, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_Super, &comp, sizeof comp);
        add(UsbDeviceSpeed_Super, &out, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_Super, &comp, sizeof comp);
        add(UsbDeviceSpeed_Super, &ev, USB_DT_ENDPOINT_SIZE);
        add(UsbDeviceSpeed_Super, &comp_ev, sizeof comp_ev);
        if (R_SUCCEEDED(rc)) rc = usbDsInterface_RegisterEndpoint(intf_, &ep_in_, in.bEndpointAddress);
        if (R_SUCCEEDED(rc)) rc = usbDsInterface_RegisterEndpoint(intf_, &ep_out_, out.bEndpointAddress);
        if (R_SUCCEEDED(rc)) rc = usbDsInterface_RegisterEndpoint(intf_, &ep_ev_, ev.bEndpointAddress);
        if (R_SUCCEEDED(rc)) rc = usbDsInterface_EnableInterface(intf_);
        if (R_SUCCEEDED(rc)) rc = usbDsEnable();
        if (R_FAILED(rc)) return fail(why, "USB : l'interface MTP n'a pas pu être activée");
        return true;
    }
    bool wait_ready(const std::atomic<bool> &quit) override {
        while (!quit)
            if (R_SUCCEEDED(usbDsWaitReady(100000000ull))) {
                zlt_ = -1;
                return true;
            }
        return false;
    }
    long read(void *buf, size_t cap, const std::atomic<bool> &quit) override {
        u32 got = 0;
        return transfer(ep_out_, buf, cap, quit, &got) ? (long)got : -1;
    }
    bool write(const void *buf, size_t n, bool last) override {
        // a transfer of a whole number of packets ends with an empty one: only where it does end
        if (zlt_ != (int)last) {
            usbDsEndpoint_SetZlt(ep_in_, last);
            zlt_ = last;
        }
        static const std::atomic<bool> never{false};
        u32 got = 0;
        // (a PC that no longer reads: given up on after 15 s, so the server goes back to reading its commands)
        return transfer(ep_in_, const_cast<void *>(buf), n, never, &got, 150) && got == n;
    }
    void close() override {
        if (inited_) usbDsExit();
        inited_ = false;
    }
    ~UsbDs() override { close(); }

private:
    bool inited_ = false;
    int zlt_ = -1;
    UsbDsInterface *intf_ = nullptr;
    UsbDsEndpoint *ep_in_ = nullptr, *ep_out_ = nullptr, *ep_ev_ = nullptr;

    static bool fail(std::string *why, const char *w) {
        if (why) *why = w;
        return false;
    }
    // one buffer posted and waited for, the cable and quit looked at every tenth of a second
    // (limit: tenths of a second to wait at most, 0 for as long as it takes)
    bool transfer(UsbDsEndpoint *ep, void *buf, size_t n, const std::atomic<bool> &quit, u32 *got, int limit = 0) {
        u32 urb = 0;
        if (R_FAILED(usbDsEndpoint_PostBufferAsync(ep, buf, n, &urb))) return false;
        for (int waited = 0;; waited++) {
            if (R_SUCCEEDED(eventWait(&ep->CompletionEvent, 100000000ull))) break;
            UsbState s = UsbState_Detached;
            if (quit || (limit && waited >= limit) || R_FAILED(usbDsGetState(&s)) || s != UsbState_Configured) {
                usbDsEndpoint_Cancel(ep);
                eventWait(&ep->CompletionEvent, 1000000000ull);
                eventClear(&ep->CompletionEvent);
                return false;
            }
        }
        eventClear(&ep->CompletionEvent);
        UsbDsReportData report;
        if (R_FAILED(usbDsEndpoint_GetReportData(ep, &report))) return false;
        u32 requested = 0;
        if (R_FAILED(usbDsParseReportData(&report, urb, &requested, got))) return false;
        if (*got > n) *got = (u32)n;
        return true;
    }
};

}  // namespace

Transport *make_transport() { return new UsbDs; }

}  // namespace mtp
