// The GCM user handler's fence wait (port/kz1hd/native_ppu/label_wait.h, psgl_label_wait.cpp). The compare wraps as
// func_00355334's does; only a host thread of the runtime's own waits. Before PostChain::QueueFrameJobs
// (func_00110E74) it waits without the lwmutex until the fence's label is written (by another thread here, as the
// walker does) or the render thread has queued the frame itself, and then PSGL's wait writes nothing; the render
// thread is never held by it; with the label never written it gives up after 20 ms and leaves the frame to the render
// thread, writing nothing and never taking the lwmutex. func_00355334's own check stays as a backstop.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <chrono>
#include <mutex>
#include <thread>
uint8_t* vm_base;
static void (*g_quit)(void);
void kz_native_at_quit(void (*fn)(void)) { g_quit = fn; }
#include "psgl_label_wait.cpp"

static const uint32_t TOC = 0x00108000u, Q = 0x00200000u, LABELS = 0x00300000u, FENCE = 0x00400000u,
                      GLP = 0x00410000u, GL = 0x00420000u, TABLE = 0x00430000u, CHAIN = 0x00440000u, NAME = 3;
static const uint32_t LABEL = LABELS + 0xC00u;
static int g_wrote;      /* what PSGL's wait wrote: once per call that found the label short */
static int g_queued;     /* frames func_00110E74's body queued */
static std::mutex g_lwmutex;   /* PostChain +8 */

void func_00355334_lifted(ppu_context* ctx)
{
    const uint32_t want = vm_read32((uint32_t)ctx->gpr[3] + 4u);
    if (!kz_label_reached(vm_read32(vm_read32(vm_read32((uint32_t)ctx->gpr[2] - 0x78F0u) + 0x10u) + 0xC00u), want)) g_wrote++;
}
/* func_00110E74's body: the lwmutex, done if +0x184 holds the frame, else glFinishFenceNV and the jobs. */
void func_00110E74_lifted(ppu_context* ctx)
{
    std::lock_guard<std::mutex> l(g_lwmutex);
    const uint32_t chain = (uint32_t)ctx->gpr[3], frame = (uint32_t)ctx->gpr[4];
    if (vm_read32(chain + 0x184u) == frame) return;
    ppu_context f = *ctx;
    f.gpr[3] = FENCE;
    func_00355334(&f);
    g_queued++;
    vm_write32(chain + 0x184u, frame);
}

static int fails;
static void check(bool ok, const char* what) { printf("%s %s\n", ok ? "ok  " : "FAIL", what); if (!ok) fails++; }
static double ms_since(std::chrono::steady_clock::time_point t0)
{
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
}
static ppu_context ctx_of(uint64_t thread, uint32_t frame)
{
    ppu_context c{};
    c.thread_id = thread; c.gpr[2] = TOC; c.gpr[3] = CHAIN; c.gpr[4] = frame;
    return c;
}
/* CopyFrame: the next frame's fence, its label one short. */
static void new_frame(uint32_t frame)
{
    vm_write32(FENCE + 4u, 0x100u + frame);
    vm_write32(LABEL, 0x100u + frame - 1u);
    g_wrote = 0; g_queued = 0;
}

int main()
{
    vm_base = (uint8_t*)calloc(1, 0x00500000u);
    vm_write32(TOC - 0x78F0u, Q);
    vm_write32(Q + 0x10u, LABELS);
    vm_write32(TOC - 0x7BF0u, GLP);
    vm_write32(GLP, GL);
    vm_write32(GL + 0x16CCu, TABLE);
    vm_write32(GL + 0x16D0u, 8);
    vm_write32(TABLE + NAME * 4u, FENCE);
    vm_base[FENCE] = 1;
    vm_write32(CHAIN + 0x17Cu, NAME);
    const uint64_t ISR = 0x7FFF2FD4u, RENDER = 1;

    check(kz_label_reached(5, 5) && kz_label_reached(6, 5) && !kz_label_reached(4, 5), "compare: equal and past reached");
    check(!kz_label_reached(0xFFFFFFF0u, 1u) && kz_label_reached(1u, 0xFFFFFFF0u), "compare wraps");
    check(!kz_label_wait_applies(1) && !kz_label_wait_applies(0x40) && kz_label_wait_applies(0x7FFF0000u) &&
          kz_label_wait_applies(ISR), "only host threads of the runtime's own");
    check(kz_label_wait_pause_us(0) == 0 && kz_label_wait_pause_us(1999) == 0 && kz_label_wait_pause_us(2000) == 100,
          "yields for 2 ms, then 100 us sleeps");

    /* the render thread: no wait, PSGL's wait writes on its own thread as before */
    new_frame(1);
    ppu_context c = ctx_of(RENDER, 1);
    auto t0 = std::chrono::steady_clock::now();
    func_00110E74(&c);
    check(g_wrote == 1 && g_queued == 1 && ms_since(t0) < 5.0 && s_waits.load() == 0, "render thread: not held, as before");

    /* the handler, the label written 3 ms later by the walker */
    new_frame(2);
    c = ctx_of(ISR, 2);
    t0 = std::chrono::steady_clock::now();
    std::thread walker([] { std::this_thread::sleep_for(std::chrono::milliseconds(3)); vm_write32(LABEL, 0x102u); });
    func_00110E74(&c);
    double waited = ms_since(t0);
    walker.join();
    check(g_wrote == 0 && g_queued == 1 && waited >= 2.5 && waited < 18.0 && s_waits.load() == 1 && s_deferred.load() == 0,
          "handler: waits for the label, then queues the frame and PSGL's wait writes nothing");

    /* the label already reached: no wait */
    new_frame(3);
    vm_write32(LABEL, 0x103u);
    c = ctx_of(ISR, 3);
    t0 = std::chrono::steady_clock::now();
    func_00110E74(&c);
    check(g_wrote == 0 && g_queued == 1 && s_waits.load() == 1 && ms_since(t0) < 5.0, "handler: label reached, no wait");

    /* a label past the fence by a wrap */
    g_queued = 0;
    vm_write32(FENCE + 4u, 0xFFFFFFF8u);
    vm_write32(LABEL, 0x00000002u);
    c = ctx_of(ISR, 4);
    func_00110E74(&c);
    check(g_wrote == 0 && g_queued == 1 && s_waits.load() == 1, "handler: a label past the fence across the wrap is reached");

    /* the render thread queues the frame (Rasterizer_EndFrame) while the handler waits: it is not held, and the
     * handler then finds the frame done */
    new_frame(5);
    c = ctx_of(ISR, 5);
    double render_ms = -1;
    t0 = std::chrono::steady_clock::now();
    std::thread render([&render_ms] {
        std::this_thread::sleep_for(std::chrono::milliseconds(3));
        ppu_context r = ctx_of(RENDER, 5);
        const auto r0 = std::chrono::steady_clock::now();
        func_00110E74(&r);
        render_ms = ms_since(r0);
    });
    func_00110E74(&c);
    waited = ms_since(t0);
    render.join();
    check(g_queued == 1 && g_wrote == 1 && render_ms >= 0 && render_ms < 5.0 && waited < 18.0 &&
          s_waits.load() == 2 && s_deferred.load() == 0,
          "render thread queues the frame meanwhile: not held by the handler, the handler queues nothing");

    /* never written: after 20 ms the handler leaves the frame to the render thread, writes nothing and never takes the
     * lwmutex */
    new_frame(6);
    c = ctx_of(ISR, 6);
    bool lock_free = true;
    std::thread prober([&lock_free] {
        for (int i = 0; i < 15; i++) {
            std::this_thread::sleep_for(std::chrono::milliseconds(1));
            if (!g_lwmutex.try_lock()) lock_free = false; else g_lwmutex.unlock();
        }
    });
    t0 = std::chrono::steady_clock::now();
    func_00110E74(&c);
    const double late = ms_since(t0);
    prober.join();
    check(g_wrote == 0 && g_queued == 0 && lock_free && late >= 19.5 && late < 200.0 && s_deferred.load() == 1 &&
          s_waits.load() == 3, "handler: label never written, after 20 ms it leaves the frame and writes nothing");
    c = ctx_of(RENDER, 6);
    func_00110E74(&c);
    check(g_queued == 1 && g_wrote == 1, "the render thread then queues that frame itself, on its own thread");

    /* a fence name glFinishFenceNV would not wait on: no wait, the lifted function as before */
    new_frame(7);
    vm_write32(CHAIN + 0x17Cu, 9);
    vm_write32(LABEL, 0x107u);
    c = ctx_of(ISR, 7);
    t0 = std::chrono::steady_clock::now();
    func_00110E74(&c);
    check(g_queued == 1 && g_wrote == 0 && s_waits.load() == 3 && s_late.load() == 0 && ms_since(t0) < 5.0,
          "handler: an unknown fence name, no wait before the lifted function");
    vm_write32(CHAIN + 0x17Cu, NAME);

    /* the backstop, func_00355334 on the handler's thread with the label never written: 20 ms, then as before */
    new_frame(8);
    const uint32_t late_before = s_late.load();
    c = ctx_of(ISR, 8);
    c.gpr[3] = FENCE;
    t0 = std::chrono::steady_clock::now();
    func_00355334(&c);
    const double back = ms_since(t0);
    check(g_wrote == 1 && back >= 19.5 && back < 200.0 && s_late.load() == late_before + 1,
          "backstop: PSGL's wait runs after 20 ms");

    unsigned n, w, d, l, m;
    kz_user_handler_stats(&n, &w, &d, &l, &m);
    check(n == 6 && w == 3 && d == 1 && l == s_late.load() && m >= 19500, "stats: counts and the longest wait");
    kz_user_handler_stats(&n, &w, &d, &l, &m);
    check(w == 3 && m == 0, "stats: the longest wait starts again with each call");

    if (g_quit) g_quit();
    if (fails) { fprintf(stderr, "test_label_wait: %d failed\n", fails); return 1; }
    puts("test_label_wait: ok");
    return 0;
}
