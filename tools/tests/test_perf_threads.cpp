/*
 * port/kz1hd/perf_threads.h: the [perf] thread CPU and memory lines. The
 * /proc stat parser and the line's formatting from fixed numbers, then the
 * live part: a named thread that spins for 0.3 s of its own CPU time (at
 * most 10 s of wall time, so a loaded host does not flake) must show up with its name
 * and its CPU time, and the memory figures must be filled. Built for Linux
 * (test_perf_threads.sh) and for Windows under Wine (tools/wine-host-tests.sh),
 * where it checks the Toolhelp32/GetThreadTimes/GetThreadDescription path.
 */
#include "perf_threads.h"
#include <atomic>
#include <chrono>
#include <thread>
#ifdef __linux__
#include <pthread.h>
#include <time.h>
#endif

/* the calling thread's own CPU time, read apart from perf_threads.h */
static double own_cpu()
{
#ifdef __linux__
    timespec ts;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
    return ts.tv_sec + ts.tv_nsec * 1e-9;
#elif defined(_WIN32)
    FILETIME c, x, k, u;
    GetThreadTimes(GetCurrentThread(), &c, &x, &k, &u);
    return kz_perf::filetime_secs(k) + kz_perf::filetime_secs(u);
#else
    return 1.0;
#endif
}

static int fails;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); fails++; } } while (0)

using kz_perf::Cpu;

int main()
{
    /* a comm with spaces and parentheses; utime 250 + stime 50 at 100 Hz = 3 s */
    Cpu c{};
    CHECK(kz_perf::parse_task_stat("4242 (spu (x) 1) S 1 2 3 4 5 6 7 8 9 10 250 50 0 0 20 0 1 0", 100.0, &c));
    CHECK(c.tid == 4242 && c.name == "spu (x) 1" && c.secs == 3.0);
    CHECK(!kz_perf::parse_task_stat("4242 no comm here", 100.0, &c));
    CHECK(!kz_perf::parse_task_stat("4242 (cut) S 1 2", 100.0, &c));

    /* over 10 s: 'a' 5 s -> 50 %, 'b' born in the window 2 s -> 20 %, 'c' 0.05 s -> under 1 %, dropped */
    std::vector<Cpu> before = {{1, "a", 10.0}, {3, "c", 1.0}};
    std::vector<Cpu> now = {{3, "c", 1.05}, {2, "b", 2.0}, {1, "a", 15.0}};
    std::string line = kz_perf::thread_cpu_line(before, now, 10.0);
    CHECK(line == "a/1 50.0%, b/2 20.0%");
    if (line != "a/1 50.0%, b/2 20.0%") fprintf(stderr, "  got '%s'\n", line.c_str());
    CHECK(kz_perf::thread_cpu_line(before, {{1, "a", 10.0}}, 10.0).empty());
    std::vector<Cpu> many;
    for (int i = 0; i < 12; i++) many.push_back({i, "t", 1.0 + i});
    line = kz_perf::thread_cpu_line({}, many, 100.0);
    CHECK(line.rfind("t/11 12.0%, t/10 11.0%", 0) == 0);
    CHECK(std::count(line.begin(), line.end(), '%') == 10);

    /* live: a thread named "kz busy" spinning for 0.3 s of CPU */
    std::atomic<int> tid{0};
    std::atomic<bool> done{false}, stop{false};
    std::thread t([&] {
#ifdef __linux__
        pthread_setname_np(pthread_self(), "kz busy");
        tid = (int)gettid();
#elif defined(_WIN32)
        SetThreadDescription(GetCurrentThread(), L"kz busy");
        tid = (int)GetCurrentThreadId();
#endif
        const auto cap = std::chrono::steady_clock::now() + std::chrono::seconds(10);
        volatile unsigned x = 0;
        while (own_cpu() < 0.3 && std::chrono::steady_clock::now() < cap)
            for (int i = 0; i < 100000; i++) x = x + 1;
        done = true;
        while (!stop) std::this_thread::sleep_for(std::chrono::milliseconds(5));
    });
    while (!done) std::this_thread::sleep_for(std::chrono::milliseconds(5));
    std::vector<Cpu> v = kz_perf::thread_cpu();
    bool seen = false;
    for (const Cpu& e : v) {
        if (e.tid != tid) continue;
        seen = true;
        CHECK(e.name == "kz busy");
        CHECK(e.secs >= 0.2 && e.secs < 5.0);
        if (e.name != "kz busy" || e.secs < 0.2) fprintf(stderr, "  thread '%s' %.3f s\n", e.name.c_str(), e.secs);
    }
    CHECK(seen);
    CHECK(v.size() >= 2);
    long rss, hwm, threads, fds;
    kz_perf::mem(&rss, &hwm, &threads, &fds);
    bool want_fds = true;
#ifdef _WIN32
    /* Wine's GetProcessHandleCount is a stub that reports 0 (Wine 11.0, 2026-12-11); Windows counts the handles */
    want_fds = !GetProcAddress(GetModuleHandleA("ntdll.dll"), "wine_get_version");
#endif
    CHECK(rss > 0 && hwm >= rss && threads >= 2 && (fds > 0 || !want_fds));
    if (!(rss > 0 && hwm >= rss && threads >= 2 && fds > 0))
        fprintf(stderr, "  rss %ld hwm %ld threads %ld fds %ld\n", rss, hwm, threads, fds);
    stop = true;
    t.join();
    if (fails) return 1;
    printf("ok   test_perf_threads (%zu threads, rss %ld kB, %ld fds)\n", v.size(), rss, fds);
    return 0;
}
