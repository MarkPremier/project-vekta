/*
 * The kerning-pair lists a Font body leaves behind when it is destroyed (native_ppu/font.cpp).
 *
 * A Font's body (the Font object + 0x5C; Font_InitDefaults func_00046490 zeroes it) holds at +0x40 a count, at
 * +0x44 a capacity and at +0x48 an array of 8-byte entries {u32 ptr, u32 n}. Font_ReadBody (func_00048DF0, the
 * allocation at 0x000491E8) reads one kerning list per entry into ptr, allocated with func_00062B08(n * 6), and frees
 * an entry's old ptr with mem_free func_00063190 before it reads a new one. The body's destructor func_00046558
 * (called by Font::v4 0x00433A04 and Font::v5 0x00433C38) and its deleting variant func_0004666C free the array at
 * +0x48 but never the entries' ptrs: on the PS3 as well, every font loaded and unloaded leaks its kerning lists
 * (433,536 bytes of the guest heap per Level 1 enter and quit, the menu's fonts reloaded; 2026-12-17,
 * work/v090-evidence/1E/es2-heap). This frees them first; nothing the game draws changes.
 *
 * The entries up to the capacity are freed, not only up to the count: when a re-read shrinks the count, the entries
 * past it keep lists Font_ReadBody never frees again. Every entry below the capacity was zeroed or allocated by
 * Font_ReadBody, so none points at freed memory.
 *
 * Two leaks inside Font_ReadBody stay out of reach here: a re-read with a larger count after a shrink zeroes the
 * entries from the old count to the new one without freeing their lists, and a re-read with count 0 frees the array
 * but not its lists. There is no sign that either happens in practice.
 */
#ifndef KZ_FONT_KERNING_H
#define KZ_FONT_KERNING_H
#include <stdint.h>

#define FONT_KERN_CAP 0x44u
#define FONT_KERN_ARRAY 0x48u
#define FONT_KERN_MAX 65536u    /* ASSUMPTION: no font has more lists; a larger capacity is taken as a stray body */

/* Frees (through fr) and nulls the kerning list of every entry of the Font body at `body`; returns how many it
 * freed. rd/wr read and write a guest word. A null body (the deleting variant may get one) is left alone. */
static inline unsigned font_kerning_free(uint32_t body, uint32_t (*rd)(uint32_t), void (*wr)(uint32_t, uint32_t),
                                         void (*fr)(uint32_t ptr, void* user), void* user)
{
    if (!body) return 0;
    const uint32_t arr = rd(body + FONT_KERN_ARRAY), cap = rd(body + FONT_KERN_CAP);
    if (!arr || cap > FONT_KERN_MAX) return 0;
    unsigned n = 0;
    for (uint32_t i = 0; i < cap; i++) {
        const uint32_t p = rd(arr + i * 8u);
        if (!p) continue;
        fr(p, user);
        wr(arr + i * 8u, 0);
        n++;
    }
    return n;
}
#endif
