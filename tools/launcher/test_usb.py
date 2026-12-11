"""The launcher's MTP server (port/launcher/mtp_server.cpp, built for this PC with tools/launcher/mtp_usb_pc.cpp: a socket in place of the
USB cable) with the Builder's USB client (core/switch_usb.py, its PtpBackend: on Windows the WpdBackend talks to the same server): a game
sent, sent again with nothing changed, changed and sent again (a file gone from data/ removed, save/ untouched), the logs brought back by
the game's name. As tools/switch/test_ftp.py does it over FTP. Needs g++."""
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'core'))
sys.path.insert(0, os.path.join(ROOT, 'tools', 'launcher'))
import switch_ftp  # noqa: E402
import switch_usb  # noqa: E402
from test_ftp import game  # noqa: E402


def main():
    ok = True

    def check(cond, what):
        nonlocal ok
        print(('ok  : ' if cond else 'FAIL: ') + what)
        ok &= bool(cond)

    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, 'mtpd')
        r = subprocess.run(['g++', '-std=gnu++20', '-O1', '-DMTP_TEST_MAIN', '-I' + os.path.join(ROOT, 'port', 'launcher'),
                            os.path.join(ROOT, 'port', 'launcher', 'mtp_server.cpp'),
                            os.path.join(ROOT, 'tools', 'launcher', 'mtp_usb_pc.cpp'), '-lpthread', '-o', exe],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            print(r.stdout)
            return 1
        sd, pc, sock = os.path.join(tmp, 'sd'), os.path.join(tmp, 'pc'), os.path.join(tmp, 'mtp.sock')
        os.makedirs(os.path.join(sd, 'switch'))
        srv = subprocess.Popen([exe, sd], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, env=dict(os.environ, MTP_SOCKET=sock))

        def backend():  # a new connection each time, as each send opens the device anew
            for _ in range(100):
                try:
                    return switch_usb.PtpBackend(switch_usb.SocketTransport(sock))
                except OSError:
                    time.sleep(0.05)
            raise OSError('no server')
        try:
            game(pc, 'g_test', 'Zelda: Test 3D', romfs=b'R' * 3000000)
            launcher = os.path.join(pc, 'switch', 'retro-launcher')
            os.makedirs(launcher)
            open(os.path.join(launcher, 'retro-launcher.nro'), 'wb').write(b'L' * 2000)
            seen = []
            res = switch_usb.send_games(os.path.join(pc, 'switch'), progress=lambda d, t, w: seen.append((d, t)), log=lambda m: None,
                                        backend=backend())
            check(res and res[0][1] == 'Zelda: Test 3D' and res[0][2] == 5 and not res[0][4], f'first send: every file ({res})')
            same = lambda a, b: open(a, 'rb').read() == open(b, 'rb').read()  # noqa: E731
            for rel in ('g_test/g_test.nro', 'g_test/data/romfs.bin', 'g_test/data/exefs/icon.bin', 'g_test/cover.rgba',
                        'retro-launcher/retro-launcher.nro.next'):
                check(same(os.path.join(pc, 'switch', rel.replace('.next', '')), os.path.join(sd, 'switch', rel)), f'{rel} on the card as built')
            # a file the PC gives up on mid-way (Windows, when the card stalls): its next command comes where the data should
            # have; the server drops the part and answers it, and the next send goes on
            import struct
            b = backend()
            code, p, _ = b.command(0x9808, b.STORAGE, b.ROOT, 0x3000, 0, 3 << 20, data=b._name_list('cut.bin'))
            b.tid += 1
            b.t.send(struct.pack('<IHHI', 12, 1, 0x100D, b.tid), True)  # SendObject
            b.t.send(struct.pack('<IHHI', 12 + (3 << 20), 2, 0x100D, b.tid), True)
            b.t.send(b'x' * (1 << 20), True)  # (1 MB of 3, then nothing more)
            code2, ids, d = b.command(0x1004)  # GetStorageIDs, where the rest of the file should have come
            check(code == 0x2001 and code2 == 0x2001 and d and struct.unpack('<I', d[4:8])[0] == b.STORAGE,
                  f'a file given up on: the next command answered ({code:04x} {code2:04x})')
            check(not os.path.exists(os.path.join(sd, 'cut.bin')), 'and the part of it dropped')
            names = [e.name for e in b.children(b.ROOT)]
            check('switch' in names and 'cut.bin' not in names, f'the card listed after it ({names})')
            b.close()
            # the app's send (gui_core.send_folder) over USB: sent again, what arrived already stays
            sys.path.insert(0, os.path.join(ROOT, 'tools', 'switch'))
            import console_link
            import gui_core
            gsd = os.path.join(pc, 'built', 'g2', 'sd')
            os.makedirs(os.path.join(gsd, 'switch', 'retro-switch'))
            os.makedirs(os.path.join(gsd, 'retro-switch', 'games', 'g2'))
            open(os.path.join(gsd, 'switch', 'retro-switch', 'g2.nro'), 'wb').write(b'N' * 5000)
            open(os.path.join(gsd, 'retro-switch', 'games', 'g2', 'romfs.bin'), 'wb').write(b'R' * 2500000)
            puts = []

            def send():
                link = console_link.UsbLink(backend=backend())
                put = link.put
                link.put = lambda l, r, pr=None: (puts.append(r), put(l, r, pr))[1]
                try:
                    gui_core.send_folder(link, gsd)
                finally:
                    link.close()
            send()
            first = list(puts)
            puts.clear()
            send()
            check(len(first) == 2 and not puts, f'sent again: nothing goes again ({first}, {puts})')
            open(os.path.join(gsd, 'switch', 'retro-switch', 'g2.nro'), 'wb').write(b'M' * 5000)
            os.utime(os.path.join(gsd, 'switch', 'retro-switch', 'g2.nro'), (time.time() + 5, time.time() + 5))
            send()
            check(puts == ['/switch/retro-switch/g2.nro'], f'a file built again goes alone ({puts})')
            check(open(os.path.join(sd, 'switch', 'retro-switch', 'g2.nro'), 'rb').read() == b'M' * 5000, 'and is the new one')
            check(seen and seen[-1][0] == seen[-1][1], 'progress reaches the end')
            res = switch_usb.send_games(os.path.join(pc, 'switch'), log=lambda m: None, backend=backend())
            check(res[0][2] == 0 and res[0][3] == 5 and res[1][2] == 0, f'sent again unchanged: nothing goes ({res})')
            res = switch_usb.send_games(os.path.join(pc, 'switch'), [], log=lambda m: None, backend=backend())
            check(len(res) == 1 and res[0][0] == switch_ftp.LAUNCHER and res[0][2] == 0, f'no game asked: the launcher alone ({res})')
            os.makedirs(os.path.join(sd, 'switch', 'g_test', 'save', '0004000000125600'))
            open(os.path.join(sd, 'switch', 'g_test', 'save', '0004000000125600', 'log.txt'), 'w').write('0 hello\n')
            open(os.path.join(sd, 'switch', 'g_test', 'save', '0004000000125600', 'log.txt.prev'), 'w').write('0 before\n')
            open(os.path.join(sd, 'switch', 'g_test', 'save', 'game.sav'), 'w').write('progress')
            open(os.path.join(sd, 'switch', 'g_test', 'data', 'old_dlc.romfs'), 'w').write('old')
            game(pc, 'g_test', 'Zelda: Test 3D', romfs=b'Q' * 3100000)
            res = switch_usb.send_games(os.path.join(pc, 'switch'), log=lambda m: None, backend=backend())
            check(same(os.path.join(pc, 'switch', 'g_test', 'data', 'romfs.bin'), os.path.join(sd, 'switch', 'g_test', 'data', 'romfs.bin')),
                  'the new romfs replaced the old')
            check(not os.path.exists(os.path.join(sd, 'switch', 'g_test', 'data', 'old_dlc.romfs')), 'a file the build no longer has is gone')
            check(open(os.path.join(sd, 'switch', 'g_test', 'save', 'game.sav')).read() == 'progress', 'the save is untouched')
            logs = switch_usb.fetch_logs(os.path.join(pc, 'logs'), log=lambda m: None, backend=backend())
            check(len(logs) == 1 and os.path.basename(logs[0][1]) == 'Zelda Test 3D - log.txt' and open(logs[0][1]).read() == '0 hello\n',
                  f'the log, named after the game ({logs})')
            check(open(os.path.join(pc, 'logs', 'Zelda Test 3D - log (previous).txt')).read() == '0 before\n', 'and the one before')
        finally:
            srv.stdin.close()
            srv.wait(timeout=10)
    print('PASS' if ok else 'FAILED')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
