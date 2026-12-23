/*
 * ENHANCEMENT: PS2 Style sparks where a bullet hits barbed wire. On the PS2, bullets and heavy bullets make the same
 * sparks on it as on other metal. The HD file still has that effect, but barbed wire's two entries for it are empty; the
 * sounds and bullet marks are still there. This puts the effect back in both.
 */
#ifndef KZ_IMPACT_PATCHES_H
#define KZ_IMPACT_PATCHES_H
#include "flash_archive.h"

static inline void kz_impact_patches(FlashArchive& a, FILE* f)
{
    /* an entry is a name, a particle effect, a sound and a mark: "Bullet", none -> 22865094 (as MetalSoft has), the sound */
    a.patch(f, "custom.materialeffects.core", {
        { 23412, { 0x00, 0x00, 0x00, 0x25, 0x00, 0x00, 0x00, 0x00, 0x01, 0x50, 0xfb, 0x3c },
                 { 0x00, 0x00, 0x00, 0x25, 0x01, 0x5c, 0xe4, 0xc6, 0x01, 0x50, 0xfb, 0x3c } },
        { 23428, { 0x00, 0x00, 0x00, 0x2a, 0x00, 0x00, 0x00, 0x00, 0x01, 0x50, 0xfb, 0x3c },
                 { 0x00, 0x00, 0x00, 0x2a, 0x01, 0x5c, 0xe4, 0xc6, 0x01, 0x50, 0xfb, 0x3c } },
    });
}
#endif
