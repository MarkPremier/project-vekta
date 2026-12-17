// PostChain::QueueGroup's wrapper (port/kz1hd/native_ppu/post_queue.cpp). When native/jm.c finishes jm_post's jobs
// unrun (kz_jm_post_skipped) and KZ_POST_QUEUE is not 1, the lifted body is never called: no guest byte changes (the
// group header, its barrier word, the port's list) and the context's registers stay as they were. Otherwise every
// call reaches the lifted body. The decision is taken once: a later change of kz_jm_post_skipped() does not move it.
// Calls are counted by thread (render thread, GCM user handler's host thread).
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
uint8_t* vm_base;
static void (*g_quit)(void);
void kz_native_at_quit(void (*fn)(void)) { g_quit = fn; }
static int g_skipped;
extern "C" int kz_jm_post_skipped(void) __attribute__((weak)); // as post_queue.cpp declares it (clang: before the definition)
extern "C" int kz_jm_post_skipped(void) { return g_skipped; }
#include "post_queue.cpp"

static const uint32_t MEM = 0x00100000u, GROUP = 0x00010000u, JOBS = 0x00010100u, LIST = 0x00020000u, PUT = 0x00020800u;
static int g_lifted;

/* QueueGroup's guest writes: the header from the count word, then each job into the port's list and the closing
 * barrier command pointing at the group. */
void func_00110D50_lifted(ppu_context* ctx)
{
    g_lifted++;
    const uint32_t g = (uint32_t)ctx->gpr[3], n = vm_read32(g + 4u);
    vm_write32(g, (n & 0xFFFFu) << 16 | 1u << 8 | 8u);
    uint32_t put = vm_read32(PUT);
    for (uint32_t i = 0; i < n; i++, put += 8) {
        vm_write32(LIST + put, vm_read32(vm_read32(g + 0xCu) + 8u * i));
        vm_write32(LIST + put + 4u, vm_read32(vm_read32(g + 0xCu) + 8u * i + 4u));
    }
    vm_write32(LIST + put, 2u); vm_write32(LIST + put + 4u, g); put += 8;
    vm_write32(PUT, put);
}

static int fails;
static void check(bool ok, const char* what) { printf("%s %s\n", ok ? "ok  " : "FAIL", what); if (!ok) fails++; }

int main(int argc, char** argv)
{
    if (argc != 3) return 2;
    g_skipped = atoi(argv[1]);
    const bool want = atoi(argv[2]) != 0;
    vm_base = (uint8_t*)calloc(1, MEM);
    vm_write32(GROUP + 4u, 16u);         /* 16 jobs */
    vm_write32(GROUP + 0xCu, JOBS);
    for (uint32_t i = 0; i < 16; i++) { vm_write32(JOBS + 8u * i, 0x00500001u); vm_write32(JOBS + 8u * i + 4u, 0x30000u + 0x80u * i); }
    uint8_t* before = (uint8_t*)malloc(MEM);
    memcpy(before, vm_base, MEM);

    ppu_context render{}, handler{};
    render.thread_id = 1; handler.thread_id = 0x7FFF2FD4u;
    for (int r = 0; r < 32; r++) render.gpr[r] = handler.gpr[r] = 0x1111u * (r + 1);
    render.gpr[3] = handler.gpr[3] = GROUP;
    const ppu_context r0 = render, h0 = handler;

    func_00110D50(&render);
    g_skipped = !g_skipped;   /* read once: a later answer does not change the decision */
    func_00110D50(&handler);
    func_00110D50(&render);

    if (want) {
        check(g_lifted == 3, "published: every call runs the lifted body");
        check(vm_read32(GROUP) == (16u << 16 | 1u << 8 | 8u), "published: the group header is written");
        check(vm_read32(PUT) == 3u * 17u * 8u, "published: 3 x (16 jobs + the barrier) in the list");
        check(s_publish, "published: reported as published");
    } else {
        check(g_lifted == 0, "skipped: the lifted body is never called");
        check(!memcmp(before, vm_base, MEM), "skipped: no guest byte changes (header, barrier word, list)");
        check(!s_publish, "skipped: reported as not published");
        check(!memcmp(&r0, &render, sizeof r0) && !memcmp(&h0, &handler, sizeof h0), "skipped: registers untouched");
    }
    check(s_render.load() == 2 && s_handler.load() == 1, "calls counted by thread: 2 render, 1 handler");
    check(g_quit != nullptr, "the counts are printed at quit");
    if (g_quit) g_quit();
    free(before);
    if (fails) { printf("%d failed\n", fails); return 1; }
    printf("all passed\n");
    return 0;
}
