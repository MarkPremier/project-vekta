/*
 * perf.cpp's report runs with s_lock released: a present (kz_perf_present,
 * which takes s_lock) never waits for the thread table. On Windows that table
 * is a Toolhelp32 walk of 100 ms and more, and KZ_PERF_EVERY's snapshot cost a
 * hitch of that size every window while it held the lock. Here the table is
 * made slow on purpose (kSlow per call); presents must stay far below it.
 */
#include <atomic>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <string>
#include <thread>
#define thread_cpu thread_cpu_real
#include "perf_threads.h"
#undef thread_cpu

static const auto kSlow = std::chrono::milliseconds(400);
namespace kz_perf {
inline std::vector<Cpu> thread_cpu()
{
    std::this_thread::sleep_for(kSlow);
    return thread_cpu_real();
}
}  // namespace kz_perf

/* what perf.cpp takes from the rest of the port */
extern "C" {
volatile unsigned kz_route_frame;
volatile unsigned kz_view_3d;
int kz_sail_movie_size(int*, int*) { return 0; }
void rsx_stall_read(uint64_t* ns, uint32_t* n) { for (int i = 0; i < 4; i++) ns[i] = n[i] = 0; }
uint64_t rsx_stall_wait_log_ns;
}

#include "perf.cpp"

/* the KZ_PERF_EVERY thread is detached and never ends: leave without static destructors */
[[noreturn]] static void leave(int rc)
{
    fflush(stdout);
    fflush(stderr);
    _Exit(rc);
}

static int run(int argc, char** argv)
{
    assert(argc == 2);
    const std::string out = argv[1];
    setenv("KZ_PERF_OUT", out.c_str(), 1);
    setenv("KZ_PERF_EVERY", "1", 1);
    setenv("KZ_STALL_MS", "0", 1);
    kz_perf_init();
    /* presents at about 250 Hz for 4.5 s: two or three windows, each with
     * thread tables of 2 x kSlow at its edges */
    double worst = 0;
    const auto end = Clock::now() + std::chrono::milliseconds(4500);
    while (Clock::now() < end) {
        const auto a = Clock::now();
        kz_perf_present();
        worst = std::max(worst, std::chrono::duration<double, std::milli>(Clock::now() - a).count());
        std::this_thread::sleep_for(std::chrono::milliseconds(4));
    }
    /* the route's own window: begin and report on the caller's thread */
    kz_perf_begin();
    for (int i = 0; i < 10; i++) { kz_perf_present(); std::this_thread::sleep_for(std::chrono::milliseconds(4)); }
    kz_perf_report("route");
    fprintf(stderr, "worst present %.1f ms\n", worst);
    if (worst >= 50) { fprintf(stderr, "FAIL: a present waited %.1f ms for the report\n", worst); return 1; }
    /* the windows still reach KZ_PERF_OUT */
    FILE* f = fopen(out.c_str(), "r");
    if (!f) { fprintf(stderr, "FAIL: no KZ_PERF_OUT\n"); return 1; }
    char line[64];
    bool w1 = false, route = false;
    int route_n = -1;
    while (fgets(line, sizeof line, f)) {
        if (!strcmp(line, "# window 1\n")) w1 = true;
        if (route) route_n++;
        if (!strcmp(line, "# route\n")) route = true, route_n = 0;
    }
    fclose(f);
    if (!w1 || route_n != 9) { fprintf(stderr, "FAIL: KZ_PERF_OUT window 1 %d, route intervals %d\n", w1, route_n); return 1; }
    puts("ok");
    return 0;
}

int main(int argc, char** argv) { leave(run(argc, argv)); }
