"""The Switch over USB: while the Retro Launcher is open on the Switch and a USB cable joins it to this PC, the SD card is an MTP device
(port/switch/launcher/mtp_server.cpp) — in Windows' Explorer as "Retro Launcher", as a phone is. Games go to it and logs come back the
way they do over Wi-Fi (switch_ftp.send_games and fetch_logs: the same choice of what to send, the same SENT file), through UsbSwitch,
which has switch_ftp.Switch's methods over one of two backends:
  - WpdBackend: Windows Portable Devices, Windows' own MTP client (through comtypes: pip install comtypes). Nothing to install.
  - PtpBackend: MTP spoken here, over a transport carrying USB's transfers (tools/switch/test_usb.py gives it the launcher's server, built
    for the PC, through a socket).

    python switch_usb.py list                 the Switch, if it is there, and its card's top folders
    python switch_usb.py send <folder>        the games of <folder>/switch
    python switch_usb.py logs <folder>        the logs into <folder>
"""
import io
import os
import posixpath
import struct

import switch_ftp
from switch_ftp import Refused, Stopped

DEVICE_NAME = 'Retro Launcher'  # the device's name (the launcher's MTP server gives it)
# how Windows names the launcher's device (mtp_usb.cpp: Nintendo's vendor id, product 0x201d, serial number RetroLauncher0001). On a
# Switch 2, NS2xUSBDirect (github.com/blueshockz47/NS2xUSBDirect, in kaiHEN) has the same ids, as "Nintendo Switch 2": its card the same
PNP_MARKS = ('vid_057e&pid_201d', 'retrolauncher')
BLOCK = 1 << 20


class NotFound(Exception):
    """no Switch on USB with the Retro Launcher open"""


def _comtypes():
    """comtypes, Windows' COM for Python (its portable devices: MTP), installed with pip the first time it's needed: a Python freshly
    installed hasn't it. pip's own window stays hidden; a user install where the Python's folder is read-only"""
    try:
        import comtypes
        return comtypes
    except ImportError:
        pass
    import importlib
    import site
    import subprocess
    import sys
    py = sys.executable
    if py.lower().endswith('pythonw.exe') and os.path.isfile(py[:-len('pythonw.exe')] + 'python.exe'):
        py = py[:-len('pythonw.exe')] + 'python.exe'
    hide = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    out = ''
    for extra in ([], ['--user']):
        r = subprocess.run([py, '-m', 'pip', 'install', '--disable-pip-version-check', *extra, 'comtypes'], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors='replace', creationflags=hide)
        out = r.stdout
        if r.returncode == 0:
            break
    try:
        site.addsitedir(site.getusersitepackages())  # (a user install's folder, which may not have existed when Python started)
    except Exception:
        pass
    importlib.invalidate_caches()
    try:
        import comtypes
        return comtypes
    except ImportError:
        tail = ' | '.join(out.strip().splitlines()[-3:])
        raise NotFound("USB needs Python's comtypes module, and pip couldn't install it (" + tail + "): in a terminal, "
                       f'"{py}" -m pip install comtypes') from None


class Entry:
    __slots__ = ('name', 'id', 'is_dir', 'size')

    def __init__(self, name, oid, is_dir, size):
        self.name, self.id, self.is_dir, self.size = name, oid, is_dir, size


# ---------------------------------------------------------------- MTP spoken here
def _str(s):
    if not s:
        return b'\0'
    w = s[:254].encode('utf-16-le') + b'\0\0'
    return bytes([len(w) // 2]) + w


def _read_str(b, at):
    n = b[at]
    at += 1
    return b[at:at + n * 2].decode('utf-16-le', 'replace').rstrip('\0'), at + n * 2


class PtpBackend:
    """MTP's operations over transport: send(bytes, end) puts bytes towards the Switch (end: the transfer ends there), recv() gives the
    next transfer the Switch sent, whole."""
    STORAGE = 0x00010001
    ROOT = 0xffffffff

    def __init__(self, transport):
        self.t, self.tid, self.name = transport, 0, DEVICE_NAME
        code, _, _ = self.command(0x1002, 1)  # OpenSession
        if code not in (0x2001, 0x201E):
            raise OSError(f'the Switch refused a session (MTP {code:04x})')

    def command(self, op, *params, data=None, stream=None, size=0, on_block=None, sink=None):
        """one operation: data (bytes) or stream (a file of size bytes) sent after it; returns (code, params, data received)"""
        self.tid += 1
        self.t.send(struct.pack('<IHHI', 12 + 4 * len(params), 1, op, self.tid) + b''.join(struct.pack('<I', p) for p in params), True)
        if data is not None:
            self.t.send(struct.pack('<IHHI', 12 + len(data), 2, op, self.tid) + data, True)
        elif stream is not None:
            # the header alone, then the bytes in a transfer of their own: as Windows sends them
            n = 12 + size
            self.t.send(struct.pack('<IHHI', n if n <= 0xffffffff else 0xffffffff, 2, op, self.tid), True)
            left = size
            while left:
                block = stream.read(min(BLOCK, left))
                if not block:
                    raise OSError('the file got shorter while it was sent')
                first = left == size
                left -= len(block)
                self.t.send(block, left == 0, total=size if first else None)
                if on_block:
                    on_block(len(block))
        got = None
        while True:
            c = self.t.recv()
            _, kind, code, tid = struct.unpack('<IHHI', c[:12])
            if kind == 2:
                got = c[12:]
                if sink:
                    sink(got)
                continue
            if kind == 3 and tid == self.tid:
                return code, [struct.unpack('<I', c[i:i + 4])[0] for i in range(12, len(c), 4)], got

    def root(self):
        return self.ROOT

    def children(self, oid):
        code, _, d = self.command(0x9805, 0 if oid == self.ROOT else oid, 0, 0xffffffff, 0, 1)  # GetObjectPropList, depth 1
        if code != 0x2001:
            return []
        n, = struct.unpack('<I', d[:4])
        at, objs = 4, {}
        for _ in range(n):
            h, prop, typ = struct.unpack('<IHH', d[at:at + 8])
            at += 8
            o = objs.setdefault(h, ['', False, 0])
            if typ == 0xffff:
                v, at = _read_str(d, at)
                if prop == 0xDC07:
                    o[0] = v
            else:
                k = {1: 1, 2: 1, 3: 2, 4: 2, 5: 4, 6: 4, 7: 8, 8: 8, 9: 16, 10: 16}[typ]
                v = int.from_bytes(d[at:at + k], 'little')
                at += k
                if prop == 0xDC02:
                    o[1] = v == 0x3001
                elif prop == 0xDC04:
                    o[2] = v
        return [Entry(name, h, is_dir, size) for h, (name, is_dir, size) in objs.items()]

    def mkdir(self, parent, name):
        code, p, _ = self.command(0x9808, self.STORAGE, parent, 0x3001, 0, 0, data=self._name_list(name))
        if code != 0x2001:
            raise Refused(f'the folder {name} was refused (MTP {code:04x})')
        return p[2]

    def upload(self, parent, name, f, size, on_block=None):
        code, p, _ = self.command(0x9808, self.STORAGE, parent, 0x3000, size >> 32, size & 0xffffffff, data=self._name_list(name))
        if code != 0x2001:
            raise Refused(f'{name} was refused (MTP {code:04x}{": the SD card is full" if code == 0x200C else ""})')
        code, _, _ = self.command(0x100D, stream=f, size=size, on_block=on_block)
        if code != 0x2001:
            raise Refused(f'{name} was not written (MTP {code:04x}{": the SD card is full" if code == 0x200C else ""})')
        return p[2]

    def download(self, oid, limit):
        code, _, d = self.command(0x1009, oid)
        if code != 0x2001 or d is None or len(d) > limit:
            return None
        return d

    def delete(self, oid):
        code, _, _ = self.command(0x100B, oid, 0)
        if code != 0x2001:
            raise Refused(f'a file could not be removed (MTP {code:04x})')

    def close(self):
        try:
            self.command(0x1003)
        except OSError:
            pass
        self.t.close()

    @staticmethod
    def _name_list(name):
        return struct.pack('<I', 1) + struct.pack('<IHH', 0, 0xDC07, 0xFFFF) + _str(name)


class SocketTransport:
    """USB's transfers through the socket tools/switch/mtp_usb_pc.cpp listens on (the tests)"""

    def __init__(self, path):
        import socket
        self.s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.s.connect(path)
        self.pending = 0  # bytes of a transfer announced and not yet sent

    def send(self, data, end, total=None):
        if not self.pending:
            self.pending = total if total is not None else len(data)
            self.s.sendall(struct.pack('<I', self.pending))
        self.s.sendall(data)
        self.pending -= len(data)
        assert self.pending >= 0 and (self.pending == 0) == end

    def _n(self, n):
        out = bytearray()
        while len(out) < n:
            k = self.s.recv(n - len(out))
            if not k:
                raise OSError('the Switch went (USB)')
            out += k
        return bytes(out)

    def recv(self):
        out = bytearray()
        while True:
            h, = struct.unpack('<I', self._n(4))
            out += self._n(h & 0x7fffffff)
            if h & 0x80000000:
                return bytes(out)

    def close(self):
        self.s.close()


# ---------------------------------------------------------------- Windows Portable Devices
def _what(e):
    """an exception, as the window shows it: its kind and its words (COM's errors carry their HRESULT)"""
    return f'{type(e).__name__}: {e}'


def _raw(stream, *names):
    """an IStream's method as COM has it, its arguments untouched (comtypes' wrappers would turn the buffer into a return value)"""
    for n in names:
        for owner in ('ISequentialStream', 'IStream'):
            f = getattr(stream, f'_{owner}__com_{n}', None)
            if f is not None:
                return f
    raise AttributeError(f'IStream without {names[0]}')


class WpdBackend:
    """the Switch through Windows' own MTP client: its card's objects by their WPD ids"""
    _OBJ = '{EF6B490D-5CD8-437A-AFFC-DA8B60EE4A3C}'  # WPD_OBJECT_PROPERTIES_V1
    _DEV = '{26D4979A-E643-4626-9E2B-736DC0C92FDC}'  # WPD_DEVICE_PROPERTIES_V1
    _CLIENT = '{204D9F0C-2292-4080-9F42-40664E70F859}'  # WPD_CLIENT_INFORMATION_PROPERTIES_V1
    _RESOURCE = '{E81E79BE-34F0-41BF-B53F-F1A06AE87842}'  # WPD_RESOURCE_DEFAULT (pid 0)
    FOLDER = '{27E2E392-A111-48E0-AB0C-E17705A05F85}'  # WPD_CONTENT_TYPE_FOLDER
    FUNCTIONAL = '{99ED0160-17FF-4C44-9D98-1D7A6F941921}'  # WPD_CONTENT_TYPE_FUNCTIONAL_OBJECT (a storage)
    GENERIC_FILE = '{0085E0A6-8D34-45D7-BC5C-447E59C73D48}'  # WPD_CONTENT_TYPE_GENERIC_FILE
    FORMAT_UNSPECIFIED = '{30000000-AE6C-4804-98BA-C57B46965FE7}'  # MTP's 0x3000
    FORMAT_FOLDER = '{30010000-AE6C-4804-98BA-C57B46965FE7}'  # MTP's 0x3001 (WPD_OBJECT_FORMAT_PROPERTIES_ONLY)

    def __init__(self):
        comtypes = _comtypes()
        import comtypes.client
        import ctypes
        self.ct, self.comtypes = ctypes, comtypes
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)  # (the Builder sends from a thread of its own)
            self.inited = True
        except OSError:
            self.inited = False  # (this thread has COM already)
        comtypes.client.GetModule('portabledeviceapi.dll')
        comtypes.client.GetModule('portabledevicetypes.dll')
        from comtypes.gen import PortableDeviceApiLib as api, PortableDeviceTypesLib as types
        self.api, self.types = api, types
        self.dev = None
        try:
            self._open()
        except BaseException:
            self.close()
            raise

    # ---- COM's plumbing
    def _create(self, mod, cls, iface):
        import comtypes.client
        return comtypes.client.CreateObject(getattr(mod, cls), clsctx=self.comtypes.CLSCTX_INPROC_SERVER, interface=getattr(mod, iface))

    def _key_class(self, mod):
        """the PROPERTYKEY structure as mod's methods take it: from a method's own argument types (the name comtypes gives it varies)"""
        cache = self.__dict__.setdefault('_keys', {})
        if id(mod) not in cache:
            found = None
            where = ((self.types, 'IPortableDeviceKeyCollection', 'Add', 0), (self.types, 'IPortableDeviceValues', 'SetStringValue', 0),
                     (self.api, 'IPortableDeviceResources', 'GetStream', 1))
            for m, iface, method, arg in where:
                if m is not mod or not hasattr(m, iface):
                    continue
                for spec in getattr(getattr(m, iface), '_methods_', ()):
                    if spec[1] == method:
                        t = spec[2][arg]
                        found = getattr(t, '_type_', t)
                        break
                if found is not None:
                    break
            cache[id(mod)] = found or getattr(mod, '_tagpropertykey', None) or getattr(self.types, '_tagpropertykey')
        return cache[id(mod)]

    def _key_for(self, obj, method, arg, fmtid, pid):
        """a PROPERTYKEY of the very structure obj's method takes: comtypes makes one per type library, and a method refuses the
        other's (an object one library's method returns can be of the other's kind)"""
        cls = None
        iface = getattr(type(obj), '_type_', None)
        for spec in getattr(iface, '_methods_', ()):
            if spec[1] == method:
                t = spec[2][arg]
                cls = getattr(t, '_type_', t)
                break
        if cls is None:
            return self._key(self.types, fmtid, pid)
        key = cls()
        key.fmtid = self.comtypes.GUID(fmtid)
        key.pid = pid
        return key

    def _key_classes(self, obj, method, arg):
        """every PROPERTYKEY structure there is, the one obj's method says it takes first, then the one that worked last time for
        it: comtypes makes one per type library (portabledeviceapi's, portabledevicetypes'), and what a method of one library returns
        can be an interface of the other's, so which one a call takes can't always be read beforehand"""
        cache = self.__dict__.setdefault('_key_ok', {})
        first = self._key_for(obj, method, arg, self._OBJ, 0).__class__
        out = [cache.get((type(obj), method)), first]
        for m in (self.api, self.types):
            out += [getattr(m, n) for n in dir(m) if n.lower().lstrip('_').startswith('tagpropertykey')]
        seen = []
        for c in out:
            if c is not None and c not in seen:
                seen.append(c)
        return seen

    def _call(self, obj, method, fmtid, pid, *args):
        """obj.method(PROPERTYKEY(fmtid, pid), *args), with the structure the method takes"""
        last = None
        for cls in self._key_classes(obj, method, 0):
            key = cls()
            key.fmtid = self.comtypes.GUID(fmtid)
            key.pid = pid
            try:
                r = getattr(obj, method)(key, *args)
            except self.ct.ArgumentError as e:  # (the other library's structure)
                last = e
                continue
            self._key_ok[(type(obj), method)] = cls
            return r
        raise last

    def _key(self, mod, fmtid, pid):
        key = self._key_class(mod)()
        key.fmtid = self.comtypes.GUID(fmtid)
        key.pid = pid
        return key

    def _values(self):
        return self._create(self.types, 'PortableDeviceValues', 'IPortableDeviceValues')

    def _devices(self):
        ct = self.ct
        mgr = self._create(self.api, 'PortableDeviceManager', 'IPortableDeviceManager')
        try:
            mgr.RefreshDeviceList()
        except Exception:
            pass
        n = ct.c_ulong(0)
        mgr._IPortableDeviceManager__com_GetDevices(None, ct.byref(n))
        if not n.value:
            return []
        ids = (ct.c_wchar_p * n.value)()
        mgr._IPortableDeviceManager__com_GetDevices(ct.cast(ids, ct.POINTER(ct.c_wchar_p)), ct.byref(n))
        return list(ids[:n.value])

    def _open(self):
        client = self._values()
        self._call(client, 'SetStringValue', self._CLIENT, 2, 'Retro Switch')
        for pid in (3, 4, 5):
            self._call(client, 'SetUnsignedIntegerValue', self._CLIENT, pid, 1 if pid == 3 else 0)
        self._call(client, 'SetUnsignedIntegerValue', self._CLIENT, 8, 0x20000)  # SECURITY_IMPERSONATION
        seen = []
        for pnp in self._devices():
            # the launcher's device by its USB ids, which Windows puts in its name; else by the name it gives
            ours = any(m in pnp.lower() for m in PNP_MARKS)
            dev = self._create(self.api, 'PortableDeviceFTM' if hasattr(self.api, 'PortableDeviceFTM') else 'PortableDevice', 'IPortableDevice')
            try:
                dev.Open(pnp, client)
            except Exception as e:
                if ours:
                    raise OSError(f'Windows would not open the Switch ({_what(e)}). Is another program using it?')
                continue
            content = dev.Content()
            props = content.Properties()
            names, why = [], ''
            for pid in (12, 8):  # WPD_DEVICE_FRIENDLY_NAME, WPD_DEVICE_MODEL
                try:
                    names.append(self._get(props, 'DEVICE', self._DEV, pid, 'str'))
                except Exception as e:
                    why = why or _what(e)
            seen.append(' / '.join(n for n in names if n) or pnp)
            if ours or any(DEVICE_NAME.lower() in (n or '').lower() for n in names):
                self.dev, self.content, self.props = dev, content, props
                self.name = next((n for n in names if n), DEVICE_NAME)
                try:
                    storages = [e for e in self._list('DEVICE') if not e.is_dir]
                except Exception as e:
                    raise OSError(f'the Switch is there, but its card could not be listed ({_what(e)}'
                                  + (f'; its name: {why}' if why else '') + ')')
                if not storages:
                    raise NotFound('The Switch is there, but without its SD card (is the Retro Launcher showing the games?).')
                self.card = storages[0].id
                return
            try:
                dev.Close()
            except Exception:
                pass
        raise NotFound('No Switch on USB. Open the Retro Launcher on the Switch (NS2xUSBDirect on a Switch 2) and join it to this PC with a USB cable'
                       + (f' (devices here: {", ".join(seen)})' if seen else '') + '.')

    STORAGE_PROPS = '{01A3057A-74D6-4E80-BEA7-DC4C212CE50A}'  # WPD_STORAGE_OBJECT_PROPERTIES_V1

    def free(self):
        """the card's free bytes (WPD_STORAGE_FREE_SPACE_IN_BYTES), or None"""
        try:
            return int(self._get(self.props, self.card, self.STORAGE_PROPS, 5, 'u64'))
        except Exception:
            return None

    def _get(self, props, oid, fmtid, pid, kind):
        keys = self._create(self.types, 'PortableDeviceKeyCollection', 'IPortableDeviceKeyCollection')
        self._call(keys, 'Add', fmtid, pid)
        vals = props.GetValues(oid, keys)
        method = {'str': 'GetStringValue', 'guid': 'GetGuidValue', 'u64': 'GetUnsignedLargeIntegerValue'}[kind]
        return self._call(vals, method, fmtid, pid)

    def _list(self, parent):
        ct = self.ct
        enum = self.content.EnumObjects(0, parent, None)
        ids = []
        arr = (ct.c_wchar_p * 32)()
        while True:
            got = ct.c_ulong(0)
            enum._IEnumPortableDeviceObjectIDs__com_Next(32, ct.cast(arr, ct.POINTER(ct.c_wchar_p)), ct.byref(got))
            if not got.value:
                break
            ids += arr[:got.value]
        keys = self._create(self.types, 'PortableDeviceKeyCollection', 'IPortableDeviceKeyCollection')
        for pid in (12, 4, 7, 11):  # WPD_OBJECT_ORIGINAL_FILE_NAME, _NAME, _CONTENT_TYPE, _SIZE
            self._call(keys, 'Add', self._OBJ, pid)
        out = []
        for oid in ids:
            vals = self.props.GetValues(oid, keys)
            name, why = '', ''
            for pid in (12, 4):
                try:
                    name = self._call(vals, 'GetStringValue', self._OBJ, pid)
                    if name:
                        break
                except Exception as e:
                    why = why or _what(e)
            if not name and oid != 'DEVICE' and parent != 'DEVICE':
                raise OSError(f'the name of {oid} could not be read ({why or "empty"})')
            try:
                kind = str(self._call(vals, 'GetGuidValue', self._OBJ, 7)).upper()
            except Exception:
                kind = ''
            try:
                size = int(self._call(vals, 'GetUnsignedLargeIntegerValue', self._OBJ, 11))
            except Exception:
                size = 0
            # (a storage, under DEVICE, is a functional object: not a folder)
            out.append(Entry(name, oid, kind == self.FOLDER, size))
        return out

    def _new(self, parent, name, folder, size=0):
        v = self._values()
        k = lambda method, pid, val: self._call(v, method, self._OBJ, pid, val)  # noqa: E731
        k('SetStringValue', 3, parent)  # WPD_OBJECT_PARENT_ID
        k('SetStringValue', 4, name)  # WPD_OBJECT_NAME
        k('SetStringValue', 12, name)  # WPD_OBJECT_ORIGINAL_FILE_NAME
        k('SetGuidValue', 7, self.comtypes.GUID(self.FOLDER if folder else self.GENERIC_FILE))
        k('SetGuidValue', 6, self.comtypes.GUID(self.FORMAT_FOLDER if folder else self.FORMAT_UNSPECIFIED))
        if not folder:
            k('SetUnsignedLargeIntegerValue', 11, size)  # WPD_OBJECT_SIZE
        return v

    # ---- the backend
    def root(self):
        return self.card

    def children(self, oid):
        try:
            return self._list(oid)
        except Exception as e:
            raise OSError(f'listing a folder: {_what(e)}')

    def mkdir(self, parent, name):
        ct = self.ct
        oid = ct.c_wchar_p()
        try:
            self.content._IPortableDeviceContent__com_CreateObjectWithPropertiesOnly(self._new(parent, name, True), ct.byref(oid))
        except Exception as e:
            raise Refused(f'the folder {name} was refused ({_what(e)})')
        return oid.value

    def upload(self, parent, name, f, size, on_block=None):
        ct = self.ct
        stream = ct.POINTER(self.api.IStream)()
        optimal = ct.c_ulong(0)
        try:
            self.content._IPortableDeviceContent__com_CreateObjectWithPropertiesAndData(self._new(parent, name, False, size), ct.byref(stream),
                                                                                        ct.byref(optimal), None)
        except Exception as e:
            raise Refused(f'{name} was refused ({_what(e)})')
        step = max(64 * 1024, min(BLOCK, optimal.value or BLOCK))
        left = size
        while left:
            block = f.read(min(step, left))
            if not block:
                raise OSError('the file got shorter while it was sent')
            buf = (ct.c_ubyte * len(block)).from_buffer_copy(block)
            written = ct.c_ulong(0)
            try:
                _raw(stream, 'RemoteWrite', 'Write')(buf, len(block), ct.byref(written))
            except Exception as e:
                raise Refused(f'{name} was cut short ({_what(e)})')
            left -= len(block)
            if on_block:
                on_block(len(block))
        try:
            stream.Commit(0)
        except Exception as e:
            raise Refused(f'{name} was not written ({_what(e)})')
        return None

    def download(self, oid, limit):
        ct = self.ct
        res = self.content.Transfer()
        stream = ct.POINTER(self.api.IStream)()
        optimal = ct.c_ulong(0)
        for cls in self._key_classes(res, 'GetStream', 1):
            key = cls()
            key.fmtid, key.pid = self.comtypes.GUID(self._RESOURCE), 0
            try:
                res._IPortableDeviceResources__com_GetStream(oid, ct.byref(key), 0, ct.byref(optimal), ct.byref(stream))
                break
            except ct.ArgumentError:
                continue
            except Exception:
                return None
        else:
            return None
        out = bytearray()
        step = max(64 * 1024, optimal.value or 0)
        buf = (ct.c_ubyte * step)()
        while True:
            got = ct.c_ulong(0)
            try:
                _raw(stream, 'RemoteRead', 'Read')(buf, step, ct.byref(got))
            except Exception:
                return None
            if not got.value:
                break
            out += bytes(buf[:got.value])
            if len(out) > limit:
                return None
        return bytes(out)

    def delete(self, oid):
        coll = self._create(self.types, 'PortableDevicePropVariantCollection', 'IPortableDevicePropVariantCollection')
        tmp = self._values()
        self._call(tmp, 'SetStringValue', self._OBJ, 2, oid)
        coll.Add(self._call(tmp, 'GetValue', self._OBJ, 2))
        try:
            self.content._IPortableDeviceContent__com_Delete(1, coll, None)  # WPD_DELETE_WITH_RECURSION
        except Exception as e:
            raise Refused(f'a file could not be removed ({_what(e)})')

    def close(self):
        if self.dev is not None:
            try:
                self.dev.Close()
            except Exception:
                pass
            self.dev = None
        if self.inited:
            self.inited = False
            try:
                self.comtypes.CoUninitialize()
            except Exception:
                pass


# ---------------------------------------------------------------- switch_ftp.Switch's methods, by path
class UsbSwitch:
    """the Switch's card by paths ('/switch/x/x.nro'), as switch_ftp.Switch has it over FTP. The launcher runs the server, so a new launcher
    waits beside the one running (is_launcher)."""
    is_launcher = True

    def free(self):
        """the card's free bytes, when the link can tell (None otherwise)"""
        f = getattr(self.b, 'free', None)
        return f() if f else None

    def __init__(self, progress=None, stop=None, backend=None):
        self.progress = progress or (lambda done, total, what: None)
        self.stop = stop
        self.b = backend if backend is not None else WpdBackend()
        self.where = f'USB ({self.b.name})'
        self.kids = {}  # path: {name: Entry}

    def close(self):
        self.b.close()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def check(self):
        if self.stop is not None and self.stop.is_set():
            raise Stopped()

    # ---- paths
    @staticmethod
    def _norm(path):
        return '/' + '/'.join(p for p in path.split('/') if p)

    def _children(self, path):
        path = self._norm(path)
        if path not in self.kids:
            e = self._find(path)
            self.kids[path] = {c.name: c for c in self.b.children(e.id)} if e and e.is_dir else {}
        return self.kids[path]

    def _find(self, path):
        path = self._norm(path)
        if path == '/':
            return Entry('', self.b.root(), True, 0)
        parent, name = posixpath.split(path)
        return self._children(parent).get(name)

    def _changed(self, path):
        """path's folder changed: what was known of it and below goes"""
        path = self._norm(path)
        for p in list(self.kids):
            if p == path or p.startswith(path.rstrip('/') + '/'):
                del self.kids[p]

    # ---- what is there
    def entries(self, path):
        return {n: (e.is_dir, e.size) for n, e in self._children(path).items()}

    def walk(self, path, skip=()):
        files = {}
        for name, (is_dir, size) in self.entries(path).items():
            if is_dir:
                if name in skip:
                    continue
                for rel, s in self.walk(posixpath.join(path, name)).items():
                    files[name + '/' + rel] = s
            else:
                files[name] = size
        return files

    def read(self, path, limit=1 << 26):
        e = self._find(path)
        return None if e is None or e.is_dir else self.b.download(e.id, limit)

    # ---- putting things there
    def make_dirs(self, path):
        cur = '/'
        for part in [p for p in path.split('/') if p]:
            here = self._children(cur)
            nxt = posixpath.join(cur, part)
            if part not in here:
                parent = self._find(cur)
                if parent is None:
                    raise OSError(f'{cur} is not on the card')
                self.b.mkdir(parent.id, part)
                self._changed(cur)
                if self._find(nxt) is None:
                    raise OSError(f'{nxt} was made, but the card does not list it')
            cur = nxt

    def delete(self, path):
        e = self._find(path)
        if e is not None:
            self.b.delete(e.id)
            self._changed(posixpath.dirname(self._norm(path)))

    def _upload(self, remote, f, size, on_block=None):
        remote = self._norm(remote)
        self.delete(remote)
        parent_path = posixpath.dirname(remote)
        parent = self._find(parent_path)
        if parent is None:
            self.make_dirs(parent_path)
            parent = self._find(parent_path)
            if parent is None:
                raise OSError(f'{parent_path} is not on the card')
        self.b.upload(parent.id, posixpath.basename(remote), f, size, on_block)
        self._changed(parent_path)

    def put(self, local, remote, done, total, what):
        sent = [done]

        def told(n):
            sent[0] += n
            self.progress(sent[0], total, what)
            self.check()
        with open(local, 'rb') as f:
            self._upload(remote, f, os.path.getsize(local), told)

    def write(self, remote, data):
        self._upload(remote, io.BytesIO(data), len(data))


def send_games(switch_dir, slugs=None, progress=None, stop=None, log=print, backend=None):
    """switch_ftp.send_games over USB"""
    return switch_ftp.send_games(lambda p, s: UsbSwitch(p, s, backend), switch_dir, slugs, progress, stop, log)


def fetch_logs(dest, progress=None, stop=None, log=print, backend=None):
    """switch_ftp.fetch_logs over USB"""
    return switch_ftp.fetch_logs(lambda p, s: UsbSwitch(p, s, backend), dest, progress, stop, log)


def present():
    """is the Switch there (the Retro Launcher open, the cable in)? Windows only; False elsewhere"""
    try:
        WpdBackend().close()
        return True
    except Exception:
        return False


def describe_error(e):
    if isinstance(e, Stopped):
        return 'Stopped.'
    if isinstance(e, NotFound):
        return str(e)
    if isinstance(e, Refused):
        return f'The Switch refused it: {e}'
    if isinstance(e, OSError):
        return f'The USB connection to the Switch failed ({e}). Is the Retro Launcher still open? Sending again goes on from where it stopped.'
    return str(e)


if __name__ == '__main__':
    import sys
    if len(sys.argv) < 2 or sys.argv[1] not in ('list', 'send', 'logs') or (sys.argv[1] != 'list' and len(sys.argv) != 3):
        sys.exit(__doc__)
    try:
        if sys.argv[1] == 'list':
            with UsbSwitch() as sw:
                print(sw.where)
                for name, (is_dir, size) in sorted(sw.entries('/').items()):
                    print(f'  {name}{"/" if is_dir else f"  {size} bytes"}')
        elif sys.argv[1] == 'send':
            for slug, title, sent, kept, error in send_games(os.path.join(sys.argv[2], 'switch')):
                print(f'{title}: {sent} sent, {kept} already there' + (f'; refused: {error}' if error else ''))
        else:
            for title, path in fetch_logs(sys.argv[2]):
                print(f'{title}: {path}')
    except Exception as e:
        sys.exit(describe_error(e))
