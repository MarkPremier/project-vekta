/*
 * PostChain::QueueGroup func_00110D50, wrapped: jm_post's jobs are not published when the port would finish them
 * unrun anyway.
 *
 * PostChain::QueueFrameJobs (func_00110E74, its only caller; no function descriptor) calls it for each of the frame's
 * groups (39 a frame, 624 jobs; re-kb note 36 section 2.4). It rewrites the group's 4-byte header (u16 +0 = the low
 * half of the job count at +4, byte +2 = jm_post's workload id, byte +3 = 8), takes the port-1 gate (sleeping
 * 100 us at a time in FUN_0006028C while another thread holds it), publishes each job one by one (func_000677F0 ->
 * the atomic publish 0x3A8EC4), gives the gate back and closes the group with its barrier (func_00067928). Its return
 * value is not used (r3 is reloaded at 0x110FC0).
 *
 * Under KZ_JM_SKIP (default) native/jm.c's worker takes each of those jobs and finishes it without running it (no
 * output, only the slot and the barrier), because nothing the port draws reads their result: the post effects come
 * from the renderer's GPU passes, started by the NV0039 copy CopyFrame (func_001109E8) writes (docs/dev/wws-jm-post.md).
 * Publishing them is then main-thread (or GCM user handler thread) time for nothing. So, when kz_jm_post_skipped()
 * says the worker finishes them unrun with no hold, this returns at once and the group is never published; everything
 * else func_00110E74 does (the guard at +0x184, the fence, the parameter block, the parity, the report clear) stays in
 * its lifted body. The waits on port 1 (func_00067ADC from CopyFrame and the GetTarget getters 0x110CE0, 0x110D18)
 * loop (JobPort::WaitIdleBody 0x679F8, FUN_0006028C 100 us) until IsListDone 0x3A952C says done. ASSUMPTION: they
 * return at once with nothing ever pushed. The empty list meets the list test, but IsListDone also needs bytes +0x20
 * (contention) and +0x23 (ready count) of cellSpursGetWorkloadInfo for jm_post to be 0. They were 0 in four snapshots,
 * all taken with pushes; with no push at all that is inferred (re-kb note 36, section 6 item 1 and U2). If either byte
 * stays non-zero, CopyFrame and the menus' getters wait forever: a hang every frame, not a timing change. Not for a
 * release until a B-side snapshot and a menu and level run show those waits return.
 * Differences, intended: under the default no frame ever publishes, so QueueGroup never writes the group header
 * (u16 +0, wid byte +2, 8 at +3) or its barrier word; they keep what PostChain::Build 0x10E9F8 and Create 0x110604
 * left, not the values QueueGroup would write. jm_worker idles; and the gate wait above no longer happens (a thread
 * holding port 1's gate, inside func_00067ADC, no longer delays the caller). ASSUMPTION: nothing outside the job
 * manager reads the group header or barrier word; in re-kb the groups
 * are reached only through PostChain +0x164 (PostChain::Build 0x10E9F8, Create 0x110604, func_00110E74), and the other
 * users of gPostChain (0x8285A0) wait on the port (func_00067ADC), not on a group. Run 2026-12-17:
 * menus, Level 1 and the Level 1 and Level 9 routes, no hang.
 *
 * KZ_POST_QUEUE=1 publishes them as before (A/B runs, KZ_JM_LOG). Read once. KZ_JM_SKIP=0, KZ_MLAA=spu (which sets
 * KZ_JM_SKIP=0 unless it is set), KZ_JM_SKIP_US=<us> and KZ_JM_HLE=0 always publish (kz_jm_post_skipped).
 * At quit it prints how many calls came on the render thread and on the GCM user handler's thread, which
 * share the queuing through func_00110E74's +0x184 guard.
 */
#include "native_ppu.h"
#include "label_wait.h"
#include <atomic>
#include <cstdio>
#include <cstdlib>

/* native/jm.c; weak, jm.c is built with the SPU lift: without it the jobs are published */
extern "C" int kz_jm_post_skipped(void) __attribute__((weak));

namespace {
std::atomic<uint32_t> s_render{0}, s_handler{0};
bool s_publish;

void report()
{
    fprintf(stderr, "[kz] post queue: %s; QueueGroup calls %u on the render thread, %u on the GCM user handler's\n",
            s_publish ? "published" : "not published (jm_post skipped; KZ_POST_QUEUE=1 publishes)",
            s_render.load(), s_handler.load());
}

bool publish()
{
    static const bool v = [] {
        const char* e = getenv("KZ_POST_QUEUE");
        s_publish = (e && atoi(e)) || !kz_jm_post_skipped || !kz_jm_post_skipped();
        kz_native_at_quit(report);
        return s_publish;
    }();
    return v;
}
}

void func_00110D50(ppu_context* ctx)
{
    (kz_label_wait_applies(ctx->thread_id) ? s_handler : s_render).fetch_add(1, std::memory_order_relaxed);
    if (publish()) func_00110D50_lifted(ctx);
}
