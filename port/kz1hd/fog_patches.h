/*
 * ENHANCEMENT: PS2 Style fog. A level has boxes that say how far the view goes, where the fog starts and ends and how
 * thick it gets. They are the same in the European PS2 game and the HD one, but for level 2's Shaft: there the PS2 has
 * full fog at 48 m and a view of 58 m, the HD game both at 65 m. (The American PS2 game also has other fog in level 5's
 * Fields 2 and level 6's Firebase; the HD game follows the European one, so these stay.)
 */
#ifndef KZ_FOG_PATCHES_H
#define KZ_FOG_PATCHES_H
#include "flash_fields.h"

static inline void kz_fog_patches(FlashArchive& a, FILE* f)
{
    /* the box (RenderZone): its view and where its fog ends, in metres */
    enum { AT = 1316304, SIZE = 176, VIEW = 30, FOG_END = 33 };
    const char* core = "level.2.shaft.core";
    auto metres = [](int word, float v) { uint32_t bits; memcpy(&bits, &v, 4); return FlashField{ word, 0, 32, bits }; };
    const FlashBytes was = a.part(f, core, AT, SIZE);
    a.patch(f, core, { { AT, was, flash_with_fields(was, "2483cecdb884bc9cfb32493285534ef1c5783bf5aa9bd9f8e7d7eefba93b5fd5",
                                                    { metres(VIEW, 58), metres(FOG_END, 48) }) } });
}
#endif
