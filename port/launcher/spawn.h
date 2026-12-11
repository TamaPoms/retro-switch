// A thread for the rest of the program's life. libnx's pthreads can't be detached (its __syscall_thread_detach is marked "Unsupported"), so
// std::thread::detach throws std::system_error: uncaught, it ended the game through abort (2168-0001 on the console, Nov 30). The thread is
// kept instead and never joined; the process ends by svcExitProcess (nx_host.h exit_process).
#pragma once
#include <thread>
#include <utility>

template <typename F>
void spawn(F &&f) {
    new std::thread(std::forward<F>(f));
}
