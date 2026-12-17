/*
 * The GCM user handler waits for its fence before it queues the frame's post jobs, so that PSGL's
 * label wait (func_00355334) never writes into the render thread's command buffer.
 *
 * At the end of each frame the render thread, in PostChain::CopyFrame (func_001109E8), writes
 * GCM_SET_USER_COMMAND (method 0xEB00, func_0036071C) and right after it the fence (glSetFenceNV,
 * func_003210B8) that the user handler waits on. The handler, func_00111078 -> PostChain::
 * QueueFrameJobs (func_00110E74) -> glFinishFenceNV (func_00321518) -> func_00355334, runs on the
 * graphics interrupt thread (cellGcmHleSetIsrThread, stubs.cpp). When the walker has read the
 * 0xEB00 but not yet the fence, the label is short of it, and the wait writes its invalidate at
 * `current` and publishes put. func_00110E74 and func_001109E8 both hold the lwmutex at PostChain
 * +8, so the wait never meets the user command and the fence themselves; but every other render
 * thread write (the post draws after CopyFrame, the HUD, the next frame) takes no lock, and PSGL's
 * own lock pair around the block hand-out (func_0031D668, func_0031D66C) is empty. The two writers
 * then lose each other's packets and leave words nobody wrote below put, and the publish can show
 * the walker words not yet written: the split-screen FIFO corruption (broken HUD, pause menu and
 * menus after a resync; Windows, 2026-11; docs/dev/wws-jm-post.md).
 *
 * On a host thread of the runtime's own (label_wait.h), func_00110E74 first waits, without the
 * lwmutex, until the fence's label is reached or the render thread has queued the frame itself
 * (PostChain +0x184 == the frame; Rasterizer_EndFrame, func_0021E28C, does that when the handler
 * has not), for up to 20 ms. Then the lifted function runs and finds the label reached, or the
 * frame done, and writes nothing. If 20 ms pass first, the handler returns without queuing: the
 * render thread's func_0021E28C queues the frame on its own thread, as the game does whenever the
 * handler is late. This wait holds no lock, so the render thread never waits for it. func_00355334's
 * own check stays as a backstop (a CopyFrame that sets the fence again between the wait and the
 * lwmutex; counted as late): only that backstop waits under the lwmutex, and EndFrame running
 * before CopyFrame in GameSystem::UpdateAndDraw (0x21AB28) makes it practically unreachable. The
 * render thread's own waits are not touched.
 * KZ_USER_HANDLER_WAIT=0 turns this off.
 */
#include "native_ppu.h"
#include "label_wait.h"
#include <atomic>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <thread>

namespace {

constexpr uint64_t kLimitUs = 20000;

/* KZ_USER_HANDLER_WAIT: default on; =0 turns the wait off (the old behaviour, for A/B runs). */
bool enabled()
{
    static const bool v = !(getenv("KZ_USER_HANDLER_WAIT") && !atoi(getenv("KZ_USER_HANDLER_WAIT")));
    return v;
}

/* calls: the handler's calls; waits: those that found the fence short and waited; deferred: of those, left to the render thread
 * after 20 ms; late: func_00355334's backstop ran out of time and wrote (expected to stay 0). */
std::atomic<uint32_t> s_calls{0}, s_waits{0}, s_deferred{0}, s_late{0}, s_max_us{0}, s_win_max_us{0};
std::atomic<uint64_t> s_total_us{0};

void raise_max(std::atomic<uint32_t>& m, uint64_t us)
{
    uint32_t v = m.load(std::memory_order_relaxed);
    while (us > v && !m.compare_exchange_weak(v, (uint32_t)us)) {}
}

void note_wait(uint64_t us)
{
    s_waits.fetch_add(1, std::memory_order_relaxed);
    s_total_us.fetch_add(us, std::memory_order_relaxed);
    raise_max(s_max_us, us);
    raise_max(s_win_max_us, us);
}

uint64_t now_us(void*)
{
    return (uint64_t)std::chrono::duration_cast<std::chrono::microseconds>(
               std::chrono::steady_clock::now().time_since_epoch()).count();
}
void pause_for(void*, uint32_t us)
{
    if (!us) std::this_thread::yield();
    else std::this_thread::sleep_for(std::chrono::microseconds(us));
}

/* func_00355334's label: *(*(TOC - 0x78F0) + 0x10) + 0xC00. */
uint32_t label_addr(uint32_t toc)
{
    return vm_read32(vm_read32(toc - 0x78F0u) + 0x10u) + 0xC00u;
}

/* glFinishFenceNV's lookup of a fence name (func_00321518, psgl_NamespaceIsName func_00371FF0): the
 * context at *(*(TOC - 0x7BF0)), its fence table at +0x16CC and the table's size at +0x16D0. 0 when
 * glFinishFenceNV would not wait on it. */
uint32_t fence_object(uint32_t toc, uint32_t name)
{
    const uint32_t gl = vm_read32(vm_read32(toc - 0x7BF0u));
    if (!gl || !name || name >= vm_read32(gl + 0x16D0u)) return 0;
    const uint32_t obj = vm_read32(vm_read32(gl + 0x16CCu) + name * 4u);
    return obj && vm_read8(obj) ? obj : 0;
}

struct frame_wait { uint32_t chain, frame, label, fence; };
int frame_ready(void* u)
{
    const frame_wait* w = static_cast<const frame_wait*>(u);
    return vm_read32(w->chain + 0x184u) == w->frame || kz_label_reached(vm_read32(w->label), vm_read32(w->fence + 4u));
}

struct label_only { uint32_t label, want; };
int label_ready(void* u)
{
    const label_only* w = static_cast<const label_only*>(u);
    return kz_label_reached(vm_read32(w->label), w->want);
}

void at_quit()
{
    if (!s_waits.load() && !s_late.load()) return;
    fprintf(stderr, "[kz] user handler: waited for its fence %u times (%.1f ms in all, longest %.2f ms), left %u frames"
                    " to the render thread; PSGL's wait wrote after 20 ms %u times\n",
            s_waits.load(), s_total_us.load() / 1e3, s_max_us.load() / 1e3, s_deferred.load(), s_late.load());
}

void register_quit()
{
    static std::atomic<int> registered{0};
    if (!registered.exchange(1)) kz_native_at_quit(at_quit);
}

}  // namespace

void kz_user_handler_stats(unsigned* calls, unsigned* waits, unsigned* deferred, unsigned* late, unsigned* max_us)
{
    *calls = s_calls.load(std::memory_order_relaxed);
    *waits = s_waits.load(std::memory_order_relaxed);
    *deferred = s_deferred.load(std::memory_order_relaxed);
    *late = s_late.load(std::memory_order_relaxed);
    *max_us = s_win_max_us.exchange(0, std::memory_order_relaxed);
}

/* Before PostChain::QueueFrameJobs(chain, frame), on a host thread of the runtime's own: the wait
 * above, outside the lwmutex. 0 when the frame is left to the render thread. */
int kz_user_handler_frame_wait(ppu_context* ctx)
{
    if (!kz_label_wait_applies(ctx->thread_id) || !enabled()) return 1;
    const uint32_t chain = (uint32_t)ctx->gpr[3], toc = (uint32_t)ctx->gpr[2];
    if (!chain) return 1;
    s_calls.fetch_add(1, std::memory_order_relaxed);
    frame_wait w = { chain, (uint32_t)ctx->gpr[4], label_addr(toc), fence_object(toc, vm_read32(chain + 0x17Cu)) };
    if (!w.fence || frame_ready(&w)) return 1;
    register_quit();
    const kz_label_wait_io io = { frame_ready, now_us, pause_for, &w };
    uint64_t us = 0;
    const int ok = kz_label_wait(&io, kLimitUs, &us);
    note_wait(us);
    if (ok) return 1;
    const uint32_t n = s_deferred.fetch_add(1) + 1;
    if (n <= 8 || !(n & (n - 1)))
        fprintf(stderr, "[kz] user handler: its fence is still short after 20 ms; the render thread queues the frame"
                        " (%u times so far)\n", n);
    return 0;
}

/* Before func_00355334's lifted body, on a host thread of the runtime's own: the backstop. */
void kz_user_handler_label_wait(ppu_context* ctx)
{
    if (!kz_label_wait_applies(ctx->thread_id) || !enabled()) return;
    label_only w = { label_addr((uint32_t)ctx->gpr[2]), vm_read32((uint32_t)ctx->gpr[3] + 4u) };
    if (label_ready(&w)) return;
    register_quit();
    const kz_label_wait_io io = { label_ready, now_us, pause_for, &w };
    uint64_t us = 0;
    if (kz_label_wait(&io, kLimitUs, &us)) return;
    const uint32_t n = s_late.fetch_add(1) + 1;
    if (n <= 8 || !(n & (n - 1)))
        fprintf(stderr, "[kz] user handler: its label (0x%08X) is still short of 0x%08X after 20 ms under the lock;"
                        " PSGL's own wait runs (%u times so far)\n", vm_read32(w.label), w.want, n);
}

void func_00110E74(ppu_context* ctx)
{
    if (kz_user_handler_frame_wait(ctx)) func_00110E74_lifted(ctx);
}

void func_00355334(ppu_context* ctx)
{
    kz_user_handler_label_wait(ctx);
    func_00355334_lifted(ctx);
}
