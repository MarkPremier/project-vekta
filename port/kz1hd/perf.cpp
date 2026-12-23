/*
 * Killzone 1 HD -- frame measurement: the interval between presents (what
 * the player sees), its percentiles and histogram, each thread's CPU over the
 * same window and the process's memory. A window opens with kz_perf_begin and
 * is reported with kz_perf_report:
 *
 *   - a route replay (route.cpp): from its first frame to its summary line,
 *     each loop of KZ_ROUTE_LOOP its own window
 *   - KZ_PERF_EVERY=<secs>: every <secs> seconds of a plain run
 *
 * The report is a few "[perf]" lines on stderr. KZ_PERF_OUT=<file> also
 * appends each window's intervals, one per line in ms after a "# <tag>"
 * line, for tools/perf/frametimes.py (histogram, comparison of two runs).
 *
 * The histogram's edges are the frame times of common refresh rates (240,
 * 165, 144, 120, 90, 60 and 30 Hz). A stutter is an interval over twice the
 * window's median. The thread table is CPU time over wall time, from
 * /proc/self/task on Linux and GetThreadTimes on Windows (perf_threads.h):
 * 100% is a thread that never waited (docs/dev/measuring.md).
 *
 * KZ_STALL_MS=<frame ms>[,<wait ms>] (default 50,20; 0 turns that part off):
 * a "[kz-stall]" line for every interval between presents of <frame ms> or
 * more, naming what the port was doing (stall_log.h), and an "[rsx stall]"
 * line for every single program or pipeline the RSX thread waited <wait ms>
 * or more for (patch 2110). Always on, a window or not: a player's play.log
 * then says whether a stutter was shaders, textures or something else.
 *
 * KZ_RENDERDOC=<n>[,<count>]: in a run started under RenderDoc
 * (renderdoccmd capture, or qrenderdoc), capture <count> frames (default 1)
 * from present to present, starting at frame n of a replayed route
 * (KZ_ROUTE_PLAY: the same frames in every run) or else at the n-th present.
 * Headless runs have no swapchain for RenderDoc to cut frames at.
 */
#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include "perf_threads.h"
#include "stall_log.h"
#ifdef __linux__
#include <dlfcn.h>
#endif
#if defined(__linux__) && __has_include(<renderdoc_app.h>)
#include <renderdoc_app.h>
#define KZ_RENDERDOC 1
#endif

extern "C" volatile unsigned kz_route_frame;   /* route.cpp */
extern "C" volatile unsigned kz_view_3d;       /* pcoptions.cpp: 3D pictures drawn */
extern "C" int kz_sail_movie_size(int* w, int* h);   /* sail.cpp: 1 while a movie is open */
/* patch 2110 (rsx_draw_engine.h) */
extern "C" void rsx_stall_read(uint64_t* ns, uint32_t* count);
extern "C" uint64_t rsx_stall_wait_log_ns;

namespace {

using Clock = std::chrono::steady_clock;

std::mutex s_lock;
bool s_open;
Clock::time_point s_t0, s_last;
bool s_have_last;
std::vector<float> s_iv;       /* the window's present intervals, ms */

using kz_perf::Cpu;
using kz_perf::thread_cpu;
using kz_perf::mem;
std::vector<Cpu> s_cpu0;

/* the fps of the slowest fraction of frames: their count over their time */
double low_fps(const std::vector<float>& sorted, double frac)
{
    const size_t k = std::max<size_t>(1, (size_t)(sorted.size() * frac));
    double sum = 0;
    for (size_t i = sorted.size() - k; i < sorted.size(); i++) sum += sorted[i];
    return sum > 0 ? 1000.0 * k / sum : 0;
}

float pct(const std::vector<float>& sorted, double p)
{
    return sorted[std::min(sorted.size() - 1, (size_t)(p * (sorted.size() - 1) + 0.5))];
}

/* a window's intervals and start, taken under s_lock; the report is made from
 * them with s_lock released, so a present never waits for the thread table
 * (a Toolhelp32 walk on Windows, 100 ms and more), the memory or the file */
struct Window { std::vector<float> iv; Clock::time_point t0; std::vector<Cpu> cpu0; };

Window take_locked()
{
    Window w;
    w.iv.swap(s_iv);
    w.t0 = s_t0;
    w.cpu0.swap(s_cpu0);
    return w;
}

void report(const char* tag, const Window& w)
{
    const double secs = std::chrono::duration<double>(Clock::now() - w.t0).count();
    std::vector<float> t = w.iv;
    std::sort(t.begin(), t.end());
    if (t.empty()) { fprintf(stderr, "[perf] %s: no presents in %.1f s\n", tag, secs); return; }
    const float med = pct(t, 0.5);
    size_t stutters = 0;
    for (float x : t) stutters += x > 2 * med;
    fprintf(stderr, "[perf] %s: %zu presents in %.2f s = %.1f fps; ms p50 %.2f p90 %.2f p99 %.2f p99.9 %.2f max %.2f; "
            "1%% low %.1f fps, 0.1%% low %.1f fps; %zu stutters (> 2x median)\n",
            tag, t.size(), secs, t.size() / secs, med, pct(t, 0.9), pct(t, 0.99), pct(t, 0.999), t.back(),
            low_fps(t, 0.01), low_fps(t, 0.001), stutters);
    /* the edges: 240, 165, 144, 120, 90, 60, 30 Hz */
    static const float edge[] = {4.17f, 6.06f, 6.94f, 8.33f, 11.1f, 16.7f, 33.3f};
    constexpr int kE = sizeof edge / sizeof edge[0];
    size_t n[kE + 1] = {};
    for (float x : t) { int b = 0; while (b < kE && x >= edge[b]) b++; n[b]++; }
    std::string h;
    char buf[64];
    for (int b = 0; b <= kE; b++) {
        if (b == 0) snprintf(buf, sizeof buf, "<%.2f", edge[0]);
        else if (b == kE) snprintf(buf, sizeof buf, " | >=%.1f", edge[kE - 1]);
        else snprintf(buf, sizeof buf, " | %.2f-%.2f", edge[b - 1], edge[b]);
        h += buf;
        snprintf(buf, sizeof buf, " %.2f%%", 100.0 * n[b] / t.size());
        h += buf;
    }
    fprintf(stderr, "[perf] %s: histogram ms: %s\n", tag, h.c_str());

    /* each thread's CPU over the window; threads born in it count from 0 */
    const std::string th = kz_perf::thread_cpu_line(w.cpu0, thread_cpu(), secs);
    if (!th.empty()) fprintf(stderr, "[perf] %s: thread CPU: %s\n", tag, th.c_str());
    long rss, hwm, threads, fds;
    mem(&rss, &hwm, &threads, &fds);
    if (rss) fprintf(stderr, "[perf] %s: memory RSS %.1f MB (peak %.1f), %ld threads, %ld fds\n",
                     tag, rss / 1024.0, hwm / 1024.0, threads, fds);

    if (const char* out = getenv("KZ_PERF_OUT")) {
        if (FILE* f = fopen(out, "a")) {
            fprintf(f, "# %s\n", tag);
            for (float x : w.iv) fprintf(f, "%.3f\n", x);
            fclose(f);
        }
    }
}

void begin()
{
    std::vector<Cpu> cpu0 = thread_cpu();   /* before s_lock: see Window */
    std::vector<float> iv;
    iv.reserve(1u << 16);
    std::lock_guard<std::mutex> g(s_lock);
    s_iv.swap(iv);
    s_have_last = false;
    s_t0 = Clock::now();
    s_cpu0.swap(cpu0);
    s_open = true;
}

#ifdef KZ_RENDERDOC
/* KZ_RENDERDOC: called at each present, on the presenting thread */
void renderdoc_present()
{
    static RENDERDOC_API_1_1_2* api;
    static int state = -1;     /* -1 unread, 0 off, 1 waiting, 2 capturing, 3 done */
    static unsigned at, count = 1, presents, started;
    static bool by_route;
    if (state == 0 || state == 3) return;
    if (state < 0) {
        state = 0;
        const char* e = getenv("KZ_RENDERDOC");
        if (!e || !*e) return;
        at = (unsigned)atoi(e);
        if (const char* c = strchr(e, ',')) count = std::max(1, atoi(c + 1));
        by_route = getenv("KZ_ROUTE_PLAY") != nullptr;
        void* lib = dlopen("librenderdoc.so", RTLD_NOW | RTLD_NOLOAD);
        auto get = lib ? (pRENDERDOC_GetAPI)dlsym(lib, "RENDERDOC_GetAPI") : nullptr;
        if (!get || !get(eRENDERDOC_API_Version_1_1_2, (void**)&api)) {
            fprintf(stderr, "[perf] KZ_RENDERDOC: not running under RenderDoc\n");
            return;
        }
        state = 1;
    }
    presents++;
    if (state == 1 && (by_route ? kz_route_frame >= at && kz_route_frame > 0 : presents >= at)) {
        api->StartFrameCapture(nullptr, nullptr);
        started = presents; state = 2;
        fprintf(stderr, "[perf] RenderDoc: capturing %u frame(s) from present %u (route frame %u)\n", count, presents, kz_route_frame);
    } else if (state == 2 && presents - started >= count) {
        api->EndFrameCapture(nullptr, nullptr);
        state = 3;
        fprintf(stderr, "[perf] RenderDoc: capture done\n");
    }
}
#else
void renderdoc_present() {}
#endif

double s_stall_ms = -1;   /* KZ_STALL_MS's frame part; -1 unread, 0 off */

void stall_init()
{
    s_stall_ms = 50;
    double wait_ms = 20;
    if (const char* e = getenv("KZ_STALL_MS")) {
        s_stall_ms = atof(e);
        const char* c = strchr(e, ',');
        wait_ms = c ? atof(c + 1) : (s_stall_ms > 0 ? wait_ms : 0);
    }
    rsx_stall_wait_log_ns = wait_ms > 0 ? (uint64_t)(wait_ms * 1e6) : 0;
}

/* at each present, on the presenting thread: the last interval's line when it was long */
void stall_present(Clock::time_point now)
{
    static Clock::time_point last;
    static uint64_t ns0[STALL_CAUSES];
    static uint32_t n0[STALL_CAUSES];
    static unsigned frames, view0;
    if (s_stall_ms < 0) stall_init();
    if (s_stall_ms <= 0) return;
    uint64_t ns[STALL_CAUSES];
    uint32_t n[STALL_CAUSES];
    rsx_stall_read(ns, n);
    const unsigned view = kz_view_3d;
    struct stall_frame f = {};
    f.ms = std::chrono::duration<double, std::milli>(now - last).count();
    if (frames++ && f.ms >= s_stall_ms) {
        for (int i = 0; i < STALL_CAUSES; i++) { f.ns[i] = ns[i] - ns0[i]; f.n[i] = n[i] - n0[i]; }
        int w, h;
        f.movie = kz_sail_movie_size(&w, &h);
        f.no_3d = view == view0;
        char line[320];
        stall_format(line, sizeof line, std::chrono::duration<double>(now.time_since_epoch()).count(), frames, &f);
        fprintf(stderr, "%s\n", line);
    }
    memcpy(ns0, ns, sizeof ns0);
    memcpy(n0, n, sizeof n0);
    view0 = view;
    last = now;
}

}  // namespace

/* main.cpp, each guest frame handed to the backend */
extern "C" void kz_perf_present(void)
{
    renderdoc_present();
    stall_present(Clock::now());
    if (!s_open) return;
    const Clock::time_point now = Clock::now();
    std::lock_guard<std::mutex> g(s_lock);
    if (!s_open) return;
    if (s_have_last) s_iv.push_back(std::chrono::duration<float, std::milli>(now - s_last).count());
    s_last = now; s_have_last = true;
}

extern "C" void kz_perf_begin(void)
{
    begin();
}

extern "C" void kz_perf_report(const char* tag)
{
    Window w;
    {
        std::lock_guard<std::mutex> g(s_lock);
        if (!s_open) return;
        w = take_locked();
        s_open = false;
    }
    report(tag, w);
}

/* main.cpp at boot: KZ_PERF_EVERY=<secs>, a window every <secs> seconds */
extern "C" void kz_perf_init(void)
{
    stall_init();
    const char* e = getenv("KZ_PERF_EVERY");
    const int every = e ? atoi(e) : 0;
    if (every <= 0) return;
    std::thread([every] {
        for (unsigned n = 1;; n++) {
            begin();
            std::this_thread::sleep_for(std::chrono::seconds(every));
            char tag[32];
            snprintf(tag, sizeof tag, "window %u", n);
            Window w;
            { std::lock_guard<std::mutex> g(s_lock); w = take_locked(); }
            report(tag, w);
        }
    }).detach();
}
