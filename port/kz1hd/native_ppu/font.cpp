/*
 * A Font body's destructor without its kerning lists leaked (../font_kerning.h). See native_ppu.h.
 *
 * func_00046558(r3 body) is the destructor of a Font's body (Font::v4 0x00433A04 and Font::v5 0x00433C38 call it
 * with the Font + 0x5C) and func_0004666C(r3 body or 0) its deleting variant. Both free the body's kerning array but
 * not the lists in it; the lists are freed here first, with the game's own mem_free func_00063190 (the free
 * Font_ReadBody func_00048DF0 uses on a re-read), then the lifted body runs unchanged.
 *
 * ENHANCEMENT (a fix of a PS3 bug, no gameplay change): this frees memory the PS3 game leaks too (each Level 1
 * enter and quit left 433,536 bytes of the guest heap behind, 2026-12-17). Nothing the game draws or does changes;
 * only the guest heap stops growing by those lists.
 * KZ_FONT_LEAK_FIX=0 (default 1): the lists leak again, as on the PS3.
 */
#include "native_ppu.h"
#include "../font_kerning.h"
#include <stdio.h>
#include <stdlib.h>

extern "C" PPU_THREAD_LOCAL void (*g_trampoline_fn)(void*);

static uint32_t rd(uint32_t ea) { return vm_read32(ea); }
static void wr(uint32_t ea, uint32_t v) { vm_write32(ea, v); }

static void game_free(uint32_t ptr, void* user)
{
    ppu_context* ctx = (ppu_context*)user;
    ctx->gpr[3] = ptr;
    ctx->lr = KZ_GA(0x00046558);   /* any guest address: the body returns to the host */
    func_00063190(ctx);
    while (g_trampoline_fn) { void (*t)(void*) = g_trampoline_fn; g_trampoline_fn = 0; t(ctx); }
}

static void free_lists(ppu_context* ctx)
{
    static int on = -1;
    if (on < 0) { const char* e = getenv("KZ_FONT_LEAK_FIX"); on = !(e && *e == '0'); }
    if (!on) return;
    const ppu_context saved = *ctx;   /* mem_free may change LR, CTR, CR and the volatile registers: put all back */
    const unsigned n = font_kerning_free((uint32_t)ctx->gpr[3], rd, wr, game_free, ctx);
    *ctx = saved;
    static int said;
    if (n && !said++) fprintf(stderr, "[kz] font kerning lists freed with their font (%u in the first)\n", n);
}

void func_00046558(ppu_context* ctx)
{
    free_lists(ctx);
    func_00046558_lifted(ctx);
}

void func_0004666C(ppu_context* ctx)
{
    free_lists(ctx);
    func_0004666C_lifted(ctx);
}
