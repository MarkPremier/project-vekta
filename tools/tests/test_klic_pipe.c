/* port/kz1hd/klic_pipe.h: the install's prepare mode. KZ_KLIC_PIPE's value is parsed strictly, only a pipe other than
 * the standard streams is used (never a log file), the archive's name is matched, and the key goes out as exactly 20
 * bytes ("KZK1" and the key) followed by end of file. The key is made at run time: no key value is in this file.
 * Built by test_klic_pipe.sh (Linux) and tools/wine-host-tests.sh (Windows, under Wine). */
#include "klic_pipe.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
#ifndef _WIN32
#include <signal.h>
#endif

int main(void)
{
    intptr_t h = 0;
    assert(kz_klic_pipe_parse("5", &h) && h == 5);
    assert(kz_klic_pipe_parse("1234", &h) && h == 1234);
    const char* bad[] = {"", "-1", "5x", " 5", "5 ", "+5", "0x10", "99999999999999999999", NULL};
    for (int i = 0; bad[i]; i++) assert(!kz_klic_pipe_parse(bad[i], &h));
    assert(!kz_klic_pipe_parse(NULL, &h));
#ifndef _WIN32
    assert(!kz_klic_pipe_parse("1", &h) && !kz_klic_pipe_parse("2", &h));   /* stdout, stderr */
    assert(!kz_klic_pipe_parse("4294967296", &h));
#else
    assert(!kz_klic_pipe_parse("0", &h));
#endif

    assert(kz_klic_wanted("/a/PS3_GAME/USRDIR/data_ps3.psarc.edat"));
    assert(kz_klic_wanted("C:\\x\\USRDIR\\data_ps3.psarc.edat"));
    assert(kz_klic_wanted("data_ps3.psarc.edat"));
    assert(!kz_klic_wanted("/a/USRDIR/x.edat") && !kz_klic_wanted("/a/data_ps3.psarc") &&
           !kz_klic_wanted("/a/data_ps3.psarc.edat.bak") && !kz_klic_wanted("") && !kz_klic_wanted(NULL));

    uint8_t key[16];
    srand((unsigned)time(NULL));
    for (int i = 0; i < 16; i++) key[i] = (uint8_t)rand();

    /* a regular file is refused: a stray value must never write the key into a log */
    char tmpl[] = "klic_pipe_test_XXXXXX";
#ifdef _WIN32
    HANDLE f = CreateFileA("klic_pipe_test.tmp", GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_FLAG_DELETE_ON_CLOSE, NULL);
    assert(f != INVALID_HANDLE_VALUE);
    assert(!kz_klic_pipe_check((intptr_t)f));
    CloseHandle(f);
    (void)tmpl;
    HANDLE r, w;
    SECURITY_ATTRIBUTES sa = {sizeof sa, NULL, TRUE};
    assert(CreatePipe(&r, &w, &sa, 0));
    char num[32];
    snprintf(num, sizeof num, "%llu", (unsigned long long)(uintptr_t)w);
    assert(kz_klic_pipe_parse(num, &h) && h == (intptr_t)w);
    assert(kz_klic_pipe_check(h));
    DWORD flags = 1;
    assert(GetHandleInformation(w, &flags) && !(flags & HANDLE_FLAG_INHERIT));
    assert(kz_klic_pipe_send(h, key) == 0);
    uint8_t got[32];
    DWORD n = 0, total = 0;
    while (ReadFile(r, got + total, sizeof got - total, &n, NULL) && n) total += n;
    assert(total == KZ_KLIC_RECORD);   /* then end of file: the write end was closed */
    CloseHandle(r);
#else
    int fd = mkstemp(tmpl);
    assert(fd >= 3);
    unlink(tmpl);
    assert(!kz_klic_pipe_check(fd));
    close(fd);
    int p[2];
    assert(pipe(p) == 0);
    int w = p[1] < 3 ? fcntl(p[1], F_DUPFD, 3) : p[1];
    char num[32];
    snprintf(num, sizeof num, "%d", w);
    assert(kz_klic_pipe_parse(num, &h) && h == w);
    assert(kz_klic_pipe_check(h));
    assert(fcntl(w, F_GETFD) & FD_CLOEXEC);
    if (w != p[1]) close(p[1]);
    assert(kz_klic_pipe_send(h, key) == 0);
    uint8_t got[32];
    size_t total = 0;
    ssize_t n;
    while ((n = read(p[0], got + total, sizeof got - total)) > 0) total += (size_t)n;
    assert(n == 0 && total == KZ_KLIC_RECORD);   /* then end of file: the write end was closed */
    close(p[0]);
    /* a closed reader: the write fails, it does not kill the process */
    signal(SIGPIPE, SIG_IGN);
    assert(pipe(p) == 0);
    close(p[0]);
    assert(kz_klic_pipe_send(p[1], key) != 0);
#endif
    assert(memcmp(got, KZ_KLIC_TAG, 4) == 0 && memcmp(got + 4, key, 16) == 0);

    /* kz_klic_pipe_take: no variable is a normal run; a bad value is refused; the variable is gone either way */
#ifdef _WIN32
#define SETV(v) assert(_putenv_s("KZ_KLIC_PIPE", v) == 0)
#else
#define SETV(v) assert(setenv("KZ_KLIC_PIPE", v, 1) == 0)
#endif
    intptr_t t = -7;
#ifdef _WIN32
    _putenv_s("KZ_KLIC_PIPE", "");
#else
    unsetenv("KZ_KLIC_PIPE");
#endif
    assert(kz_klic_pipe_take(&t) == 0 && t == -7);
    SETV("abc");
    assert(kz_klic_pipe_take(&t) == -1 && t == -7 && !getenv("KZ_KLIC_PIPE"));
#ifdef _WIN32
    f = CreateFileA("klic_pipe_test.tmp", GENERIC_WRITE, 0, NULL, CREATE_ALWAYS, FILE_FLAG_DELETE_ON_CLOSE, NULL);
    assert(f != INVALID_HANDLE_VALUE);
    snprintf(num, sizeof num, "%llu", (unsigned long long)(uintptr_t)f);
    SETV(num);
    assert(kz_klic_pipe_take(&t) == -1 && !getenv("KZ_KLIC_PIPE"));   /* a regular file */
    CloseHandle(f);
    assert(CreatePipe(&r, &w, &sa, 0));
    snprintf(num, sizeof num, "%llu", (unsigned long long)(uintptr_t)w);
#else
    char tmpl2[] = "klic_pipe_test_XXXXXX";
    fd = mkstemp(tmpl2);
    assert(fd >= 3);
    unlink(tmpl2);
    snprintf(num, sizeof num, "%d", fd);
    SETV(num);
    assert(kz_klic_pipe_take(&t) == -1 && !getenv("KZ_KLIC_PIPE"));   /* a regular file */
    close(fd);
    assert(pipe(p) == 0);
    w = p[1] < 3 ? fcntl(p[1], F_DUPFD, 3) : p[1];
    if (w != p[1]) close(p[1]);
    snprintf(num, sizeof num, "%d", w);
#endif
    SETV(num);
    assert(kz_klic_pipe_take(&t) == 1 && t == (intptr_t)w && !getenv("KZ_KLIC_PIPE"));

    /* kz_klic_on_key: another file's key writes nothing; the archive's goes out, then end of file */
    assert(kz_klic_on_key(t, "/a/USRDIR/other.edat", key) == 1);
    assert(kz_klic_on_key(t, "/a/USRDIR/data_ps3.psarc.edat", key) == 0);
    memset(got, 0, sizeof got);
#ifdef _WIN32
    total = 0;
    while (ReadFile(r, got + total, sizeof got - total, &n, NULL) && n) total += n;
    CloseHandle(r);
#else
    total = 0;
    while ((n = read(p[0], got + total, sizeof got - total)) > 0) total += (size_t)n;
    close(p[0]);
#endif
    assert(total == KZ_KLIC_RECORD && memcmp(got, KZ_KLIC_TAG, 4) == 0 && memcmp(got + 4, key, 16) == 0);
    printf("ok: klic_pipe.h\n");
    return 0;
}
