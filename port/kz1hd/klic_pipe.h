/*
 * The install's prepare mode (main.cpp, KZ_KLIC_PIPE): the key the game passes at run time for its data archive goes
 * to the install step that started this process, over a pipe it inherited, and nowhere else. The install step
 * (tools/kzbuild.py data) gives it to the player's own RPCS3, which decrypts the archive; this program decrypts
 * nothing (ps3recomp patch 4023). Header-only so that tools/tests/test_klic_pipe.c builds it on Linux and, under
 * Wine, on Windows.
 *
 * The record on the pipe: KZ_KLIC_TAG (4 bytes) then the 16 bytes of the key, 20 in all, then end of file.
 */
#ifndef KZ_KLIC_PIPE_H
#define KZ_KLIC_PIPE_H

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <sys/stat.h>
#include <unistd.h>
#endif

#define KZ_KLIC_TAG "KZK1"
#define KZ_KLIC_RECORD 20

/* KZ_KLIC_PIPE's value: decimal digits only (no sign, space or other text), a file descriptor above stderr on POSIX,
 * a non-zero HANDLE value on Windows. 1 and *out set when valid, else 0. */
static inline int kz_klic_pipe_parse(const char* s, intptr_t* out)
{
    if (!s || !*s || strlen(s) > 19) return 0;
    uint64_t v = 0;
    for (const char* p = s; *p; p++) {
        if (*p < '0' || *p > '9') return 0;
        v = v * 10 + (uint64_t)(*p - '0');
    }
#ifdef _WIN32
    if (v == 0 || v > (uint64_t)INTPTR_MAX) return 0;
#else
    if (v < 3 || v > (uint64_t)INT_MAX) return 0;
#endif
    *out = (intptr_t)v;
    return 1;
}

/* Is h a pipe that is not one of the standard streams? A value that names a log file or the console is refused, so a
 * stray KZ_KLIC_PIPE can never put the key into a file. The handle is then kept from any child this process starts
 * (close-on-exec, not inheritable). 1 = usable. */
static inline int kz_klic_pipe_check(intptr_t h)
{
#ifdef _WIN32
    HANDLE w = (HANDLE)h;
    const DWORD stds[3] = {STD_INPUT_HANDLE, STD_OUTPUT_HANDLE, STD_ERROR_HANDLE};
    for (int i = 0; i < 3; i++)
        if (GetStdHandle(stds[i]) == w) return 0;
    if (GetFileType(w) != FILE_TYPE_PIPE) return 0;
    return SetHandleInformation(w, HANDLE_FLAG_INHERIT, 0) ? 1 : 0;
#else
    struct stat st;
    if (fstat((int)h, &st) != 0 || !S_ISFIFO(st.st_mode)) return 0;
    return fcntl((int)h, F_SETFD, FD_CLOEXEC) == 0;
#endif
}

/* Is path (the one the game named when it passed a key) its data archive? The base name after / or \. */
static inline int kz_klic_wanted(const char* path)
{
    if (!path) return 0;
    const char* base = path;
    for (const char* p = path; *p; p++) if (*p == '/' || *p == '\\') base = p + 1;
    return strcmp(base, "data_ps3.psarc.edat") == 0;
}

/* Writes the record, closes h and wipes the local copy. 0 when all 20 bytes were written. */
static inline int kz_klic_pipe_send(intptr_t h, const uint8_t klic[16])
{
    uint8_t rec[KZ_KLIC_RECORD];
    memcpy(rec, KZ_KLIC_TAG, 4);
    memcpy(rec + 4, klic, 16);
    size_t done = 0;
#ifdef _WIN32
    while (done < sizeof rec) {
        DWORD n = 0;
        if (!WriteFile((HANDLE)h, rec + done, (DWORD)(sizeof rec - done), &n, NULL) || n == 0) break;
        done += n;
    }
    CloseHandle((HANDLE)h);
#else
    while (done < sizeof rec) {
        ssize_t n = write((int)h, rec + done, sizeof rec - done);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) break;
        done += (size_t)n;
    }
    close((int)h);
#endif
    volatile uint8_t* v = rec;
    for (size_t i = 0; i < sizeof rec; i++) v[i] = 0;
    return done == sizeof rec ? 0 : -1;
}

/* KZ_KLIC_PIPE (default unset: a normal run; set only by tools/kzbuild.py data), read once before the log is set up
 * and before [kz-sys] logs the environment: 1 = prepare mode (*h is
 * the pipe), 0 = a normal run (no variable), -1 = a value that is not such a pipe (main stops with KZ_EXIT_USAGE). The
 * variable is removed either way. */
static inline int kz_klic_pipe_take(intptr_t* h)
{
    const char* v = getenv("KZ_KLIC_PIPE");
    if (!v) return 0;
    intptr_t x = -1;
    const int ok = kz_klic_pipe_parse(v, &x) && kz_klic_pipe_check(x);
#ifdef _WIN32
    _putenv_s("KZ_KLIC_PIPE", "");
#else
    unsetenv("KZ_KLIC_PIPE");
#endif
    if (!ok) return -1;
    *h = x;
    return 1;
}

/* Patch 4024's hook in prepare mode, for each key the game passes: 1 when path is not the data archive (nothing is
 * written), else the record goes to h, which is closed: 0 sent, -1 not. */
static inline int kz_klic_on_key(intptr_t h, const char* path, const uint8_t klic[16])
{
    if (!kz_klic_wanted(path)) return 1;
    return kz_klic_pipe_send(h, klic);
}

#endif /* KZ_KLIC_PIPE_H */
