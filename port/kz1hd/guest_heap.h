/*
 * The game's own memory, for the [kz-stats] line (KZ_STATS=1, main.cpp): the guest heap, the rumble slots and the
 * current level's name. heap= on that line is the host's allocator (heap_bytes.h); the game's heap lives in guest
 * memory, which malloc never counts. Pure: every guest word comes through rd32 (a big-endian read at a guest
 * address), so tools/tests/test_guest_heap.sh runs it over a fake image.
 *
 * Read from the US EBOOT (NPUA80856; data and bss have the same addresses in the EU edition, re/eu/address_map.tsv,
 * so no KZ_GA is needed):
 *   gHeap 0x12F9940 (allocator func_0001D56C, statistics walker func_0001E1E8): +0x00 start, +0x04 end, +0x38 the
 *     top chunk (the untouched tail, its size at top+4 with bit 0 a flag; sizes are multiples of 16), +0x450 bytes
 *     in use (whole chunks with headers, kept by every alloc and free).
 *   gGameSystem *0x828734: +0x78 GamePlayInfo, whose +0x0C is the level name (char[100], e.g. "2.Offices"; set by
 *     func_0020B438, which ignores names of 100 chars or more); +0xB0 the rumble manager: +0x04 slot count, +0x08
 *     capacity (func_0020525C reuses a free slot, else grows the array; the shot and camera-shake paths never free
 *     theirs, so the count can only tell whether they pile up).
 * Every pointer read from the game is checked to lie in the heap or in the data segment before it is followed, so
 * a read early in boot or in the middle of a change cannot leave the committed memory. The reads take no lock: a
 * value may be one allocation stale, which is fine for a line every 2 s.
 */
#ifndef KZ_GUEST_HEAP_H
#define KZ_GUEST_HEAP_H
#include <stdint.h>

#define KZ_GHEAP 0x012F9940u
#define KZ_GGAMESYSTEM 0x00828734u
/* the data segment and bss, the same in both editions (re/eu/address_map.tsv) */
#define KZ_GDATA_LO 0x005C0000u
#define KZ_GDATA_HI 0x0137FE98u

typedef uint32_t (*kz_rd32_fn)(void* ctx, uint32_t addr);

typedef struct {
    uint32_t in_use;       /* gHeap+0x450, bytes; 0 when the heap is not set up */
    uint32_t top;          /* the top chunk's size, bytes; 0 when it cannot be read */
    uint32_t rumble_count; /* the rumble manager's slots; 0/0 when there is none */
    uint32_t rumble_cap;
    char level[100];       /* "-" when there is none; no spaces or '=' (the line is split on both) */
} kz_guest_stats;

/* [lo, hi) holds n bytes at a, without wrapping */
static inline int kz_gh_in(uint32_t a, uint32_t n, uint32_t lo, uint32_t hi)
{
    return a >= lo && a < hi && n <= hi - a;
}

static inline void kz_guest_stats_read(kz_rd32_fn rd32, void* ctx, kz_guest_stats* s)
{
    s->in_use = s->top = s->rumble_count = s->rumble_cap = 0;
    s->level[0] = '-'; s->level[1] = 0;
    const uint32_t lo = rd32(ctx, KZ_GHEAP), hi = rd32(ctx, KZ_GHEAP + 4);
    /* the heap is a sys_memory block in user memory (0x11000000..0x1C7FFFF0 in every run) */
    if (lo < 0x10000000u || hi <= lo || hi > 0x20000000u) return;
    const uint32_t used = rd32(ctx, KZ_GHEAP + 0x450);
    s->in_use = used <= hi - lo ? used : 0;
    const uint32_t top = rd32(ctx, KZ_GHEAP + 0x38);
    if (kz_gh_in(top, 8, lo, hi)) {
        const uint32_t size = rd32(ctx, top + 4) & ~0xFu;
        s->top = size <= hi - top + 0x10u ? size : 0;   /* the last chunk ends at most 16 bytes past end */
    }
#define KZ_GH_OK(p, n) (kz_gh_in((p), (n), lo, hi) || kz_gh_in((p), (n), KZ_GDATA_LO, KZ_GDATA_HI))
    const uint32_t gs = rd32(ctx, KZ_GGAMESYSTEM);
    if (!KZ_GH_OK(gs, 0xB4)) return;
    const uint32_t mgr = rd32(ctx, gs + 0xB0);
    if (KZ_GH_OK(mgr, 0x10)) {
        const uint32_t n = rd32(ctx, mgr + 4), cap = rd32(ctx, mgr + 8);
        if (n <= cap && cap <= 0x10000u) { s->rumble_count = n; s->rumble_cap = cap; }
    }
    const uint32_t gpi = rd32(ctx, gs + 0x78);
    if (!KZ_GH_OK(gpi, 0x0C + 100)) return;
#undef KZ_GH_OK
    int len = 0;
    for (uint32_t w = 0; w < 25 && len < 99; w++) {
        const uint32_t v = rd32(ctx, gpi + 0x0C + 4 * w);
        for (int b = 3; b >= 0 && len < 99; b--) {
            const char c = (char)(v >> (8 * b));
            if (!c) { w = 25; break; }
            s->level[len++] = c > ' ' && c < 0x7F && c != '=' ? c : '_';
        }
    }
    if (len) s->level[len] = 0;
}
#endif
