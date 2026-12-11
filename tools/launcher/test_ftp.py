"""The launcher's FTP server (port/launcher/ftp_server.cpp) with the Builder's client (core/switch_ftp.py), on this PC: a game sent,
sent again with nothing changed, changed and sent again (a file gone from data/ removed, save/ untouched), the logs brought back by the
game's name; and what other FTP clients use (ftplib's own commands). Needs g++."""
import ftplib
import io
import os
import shutil
import socket
import struct
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'core'))
import switch_ftp  # noqa: E402


def smdh(title):
    d = bytearray(0x36C0)
    d[:4] = b'SMDH'
    for lang in range(16):
        enc = title.encode('utf-16-le')
        d[8 + lang * 0x200:8 + lang * 0x200 + len(enc)] = enc
    return bytes(d)


def game(folder, slug, title, romfs=b'R' * 300000):
    g = os.path.join(folder, 'switch', slug)
    os.makedirs(os.path.join(g, 'data', 'exefs'), exist_ok=True)
    open(os.path.join(g, slug + '.nro'), 'wb').write(b'NRO' * 1000)
    open(os.path.join(g, 'data', 'exheader.bin'), 'wb').write(b'E' * 1024)
    open(os.path.join(g, 'data', 'romfs.bin'), 'wb').write(romfs)
    open(os.path.join(g, 'data', 'exefs', 'icon.bin'), 'wb').write(smdh(title))
    open(os.path.join(g, 'cover.rgba'), 'wb').write(b'C' * 5000)


def main():
    ok = True

    def check(cond, what):
        nonlocal ok
        print(('ok  : ' if cond else 'FAIL: ') + what)
        ok &= bool(cond)

    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, 'ftpd')
        r = subprocess.run(['g++', '-std=gnu++20', '-O1', '-I' + os.path.join(ROOT, 'port', 'launcher'),
                            os.path.join(ROOT, 'port', 'launcher', 'ftp_server.cpp'),
                            os.path.join(ROOT, 'tools', 'launcher', 'test_ftp_server.cpp'), '-lpthread', '-o', exe],
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if r.returncode:
            print(r.stdout)
            return 1
        sd, pc = os.path.join(tmp, 'sd'), os.path.join(tmp, 'pc')
        os.makedirs(os.path.join(sd, 'switch'))
        s = socket.socket()
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]
        s.close()
        srv = subprocess.Popen([exe, sd, str(port)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        try:
            print('the server says:', srv.stdout.readline().strip())
            addr = f'127.0.0.1:{port}'
            game(pc, 'g_test', 'Zelda: Test 3D')
            launcher = os.path.join(pc, 'switch', 'retro-launcher')
            os.makedirs(launcher)
            open(os.path.join(launcher, 'retro-launcher.nro'), 'wb').write(b'L' * 2000)
            seen = []
            res = switch_ftp.send_games(addr, os.path.join(pc, 'switch'), progress=lambda d, t, w: seen.append((d, t)), log=lambda m: None)
            check(res and res[0][1] == 'Zelda: Test 3D' and res[0][2] == 5 and not res[0][4], f'first send: every file ({res})')
            same = lambda a, b: open(a, 'rb').read() == open(b, 'rb').read()  # noqa: E731
            for rel in ('g_test/g_test.nro', 'g_test/data/romfs.bin', 'g_test/data/exefs/icon.bin', 'g_test/cover.rgba',
                        'retro-launcher/retro-launcher.nro.next'):
                check(same(os.path.join(pc, 'switch', rel.replace('.next', '')), os.path.join(sd, 'switch', rel)), f'{rel} on the card as built')
            check(seen and seen[-1][0] == seen[-1][1], 'progress reaches the end')
            check(not any(f.endswith('.part') for _, _, fs in os.walk(sd) for f in fs), 'no .part left')
            res = switch_ftp.send_games(addr, os.path.join(pc, 'switch'), log=lambda m: None)
            check(res[0][2] == 0 and res[0][3] == 5 and res[1][2] == 0, f'sent again unchanged: nothing goes ({res})')
            res = switch_ftp.send_games(addr, os.path.join(pc, 'switch'), [], log=lambda m: None)
            check(len(res) == 1 and res[0][0] == switch_ftp.LAUNCHER and res[0][2] == 0, f'no game asked: the launcher alone ({res})')
            # the game played (a save and a log), then rebuilt: a new romfs, an old file gone
            os.makedirs(os.path.join(sd, 'switch', 'g_test', 'save', '0004000000125600'))
            open(os.path.join(sd, 'switch', 'g_test', 'save', '0004000000125600', 'log.txt'), 'w').write('0 hello\n')
            open(os.path.join(sd, 'switch', 'g_test', 'save', 'game.sav'), 'w').write('progress')
            open(os.path.join(sd, 'switch', 'g_test', 'data', 'old_dlc.romfs'), 'w').write('old')
            game(pc, 'g_test', 'Zelda: Test 3D', romfs=b'Q' * 310000)
            res = switch_ftp.send_games(addr, os.path.join(pc, 'switch'), log=lambda m: None)
            check(same(os.path.join(pc, 'switch', 'g_test', 'data', 'romfs.bin'), os.path.join(sd, 'switch', 'g_test', 'data', 'romfs.bin')),
                  'the new romfs replaced the old')
            check(not os.path.exists(os.path.join(sd, 'switch', 'g_test', 'data', 'old_dlc.romfs')), 'a file the build no longer has is gone')
            check(open(os.path.join(sd, 'switch', 'g_test', 'save', 'game.sav')).read() == 'progress', 'the save is untouched')
            logs = switch_ftp.fetch_logs(addr, os.path.join(pc, 'logs'), log=lambda m: None)
            check(len(logs) == 1 and os.path.basename(logs[0][1]) == 'Zelda Test 3D - log.txt' and open(logs[0][1]).read() == '0 hello\n',
                  f'the log, named after the game ({logs})')
            # other clients: ftplib's own commands
            f = ftplib.FTP()
            f.connect('127.0.0.1', port)
            f.login()
            f.cwd('/switch/g_test')
            check(f.pwd() == '/switch/g_test', 'CWD and PWD')
            check(f.size('g_test.nro') == 3000, 'SIZE')
            check('g_test.nro' in f.nlst(), 'NLST')
            lines = []
            f.retrlines('LIST', lines.append)
            check(any(l.endswith(' data') and l.startswith('d') for l in lines), 'LIST')
            buf = io.BytesIO()
            f.retrbinary('RETR g_test.nro', buf.write, rest=2990)
            check(buf.getvalue() == (b'NRO' * 1000)[2990:], 'REST then RETR')
            f.mkd('/switch/new')
            f.storbinary('STOR /switch/new/a.txt', io.BytesIO(b'abc'))
            f.rename('/switch/new/a.txt', '/switch/new/b.txt')
            f.delete('/switch/new/b.txt')
            f.rmd('/switch/new')
            check(not os.path.exists(os.path.join(sd, 'switch', 'new')), 'MKD, STOR, RNFR/RNTO, DELE, RMD')
            check(f.sendcmd('MDTM g_test.nro').startswith('213 '), 'MDTM')
            f.quit()
            # the app's FTP link (the Wi-Fi a USB send falls back on): a file's size, to go on where a send stopped
            sys.path.insert(0, os.path.join(ROOT, 'tools', 'switch'))
            import console_link
            link = console_link.FtpLink(f'127.0.0.1:{port}')
            check(link.size_of('/switch/g_test/g_test.nro') == 3000 and link.size_of('/switch/g_test/none.bin') is None, 'size_of over FTP')
            link.close()
        finally:
            srv.stdin.close()
            srv.wait(timeout=10)
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
