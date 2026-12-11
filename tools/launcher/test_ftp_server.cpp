// The launcher's FTP server on a PC, for tools/switch/test_ftp.py: serves <root> on <port> until its input closes.
#include <csignal>
#include <cstdio>
#include <cstdlib>
#include <thread>

#include "ftp_server.h"

int main(int argc, char **argv) {
    if (argc != 3) {
        fprintf(stderr, "usage: %s <root> <port>\n", argv[0]);
        return 2;
    }
    signal(SIGPIPE, SIG_IGN);
    ftp::start(argv[1], atoi(argv[2]));
    for (int i = 0; i < 100 && !ftp::status().listening; i++) std::this_thread::sleep_for(std::chrono::milliseconds(20));
    printf("%s\n", ftp::status().address.c_str());
    fflush(stdout);
    while (getchar() != EOF) {
    }
    ftp::stop();
    return 0;
}
