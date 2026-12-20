/* A Font body's kerning lists freed with the body (port/kz1hd/font_kerning.h, native_ppu/font.cpp). The game's body
 * destructor func_00046558 frees the {ptr, n} array at +0x48 but not each entry's list, which Font_ReadBody
 * func_00048DF0 allocates: 22 lists, 433,536 bytes of the guest heap per Level 1 enter and quit (2026-12-17). Here a
 * small heap model plays Font_ReadBody (including a re-read that shrinks the count) and the destructor, and checks
 * that nothing is left live, that every list is freed once, and that a null body (the deleting variant) is left alone. */
#include <stdio.h>
#include <string.h>
#include "font_kerning.h"

static uint32_t mem[0x4000];    /* guest words, from address 0 */
static int live[0x4000];        /* allocation at word index: 1 live */
static uint32_t brk_ = 0x1000;  /* the next allocation */
static int fails, double_frees;

static uint32_t rd(uint32_t ea) { return mem[ea / 4]; }
static void wr(uint32_t ea, uint32_t v) { mem[ea / 4] = v; }
static uint32_t alloc(uint32_t n) { uint32_t p = brk_; brk_ += (n + 15) & ~15u; live[p / 4] = 1; return p; }
static void game_free(uint32_t p, void* user)
{
    (*(int*)user)++;
    if (!p) return;
    if (!live[p / 4]) double_frees++;
    live[p / 4] = 0;
}
static int count_live(void) { int n = 0; for (int i = 0; i < 0x4000; i++) n += live[i]; return n; }
static void check(const char* what, long got, long want)
{
    if (got != want) { fprintf(stderr, "FAIL: %s = %ld, want %ld\n", what, got, want); fails++; }
    else printf("ok   %s = %ld\n", what, got);
}

/* Font_ReadBody's kerning part: count, capacity grown by realloc with the new entries zeroed, each entry's old list
 * freed and a new one of n * 6 bytes read */
static void read_body(uint32_t body, int count, int* frees)
{
    uint32_t arr = rd(body + 0x48);
    if ((int)rd(body + 0x40) < count && (int)rd(body + 0x44) < count) {
        const uint32_t na = alloc((uint32_t)count * 8);
        if (arr) { memcpy(&mem[na / 4], &mem[arr / 4], rd(body + 0x44) * 8); game_free(arr, frees); }
        arr = na; wr(body + 0x48, arr); wr(body + 0x44, (uint32_t)count);
    }
    for (int i = (int)rd(body + 0x40); i < count; i++) { wr(arr + i * 8, 0); wr(arr + i * 8 + 4, 0); }
    wr(body + 0x40, (uint32_t)count);
    for (int i = 0; i < count; i++) {
        if (rd(arr + i * 8)) game_free(rd(arr + i * 8), frees);
        wr(arr + i * 8 + 4, 100u + i);
        wr(arr + i * 8, alloc((100u + i) * 6));
    }
}

/* func_00046558's part that matters: the array is freed, its entries are not */
static void destroy_body(uint32_t body, int* frees) { game_free(rd(body + 0x48), frees); wr(body + 0x48, 0); }

static int cycle(int fix, int shrink)
{
    memset(mem, 0, sizeof mem); memset(live, 0, sizeof live); brk_ = 0x1000; double_frees = 0;
    int frees = 0;
    const uint32_t body = 0x100;   /* Font_InitDefaults leaves +0x40..+0x48 zero */
    read_body(body, 22, &frees);
    if (shrink) read_body(body, 5, &frees);   /* entries 5..21 keep lists Font_ReadBody never frees again */
    int lists = 0;
    if (fix) lists = (int)font_kerning_free(body, rd, wr, game_free, &frees);
    destroy_body(body, &frees);
    check(fix ? (shrink ? "fix, shrunk: lists freed" : "fix: lists freed") : "no fix: lists freed", lists,
          fix ? 22 : 0);
    check("double frees", double_frees, 0);
    return count_live();
}

int main(void)
{
    check("live allocations after the destructor, fix on", cycle(1, 0), 0);
    check("live allocations after a shrinking re-read and the destructor, fix on", cycle(1, 1), 0);
    check("live allocations after the destructor, fix off (the PS3 leak)", cycle(0, 0), 22);
    int frees = 0;
    check("null body: lists freed", font_kerning_free(0, rd, wr, game_free, &frees), 0);
    check("null body: frees", frees, 0);
    /* a stray capacity is not walked */
    memset(mem, 0, sizeof mem); wr(0x100 + 0x48, 0x2000); wr(0x100 + 0x44, 0x7FFFFFFF);
    check("stray capacity: lists freed", font_kerning_free(0x100, rd, wr, game_free, &frees), 0);
    if (fails) { fprintf(stderr, "%d check(s) failed\n", fails); return 1; }
    printf("all font kerning checks passed\n");
    return 0;
}
