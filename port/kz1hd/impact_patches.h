/*
 * ENHANCEMENT: PS2 Style sparks where a bullet hits barbed wire. On the PS2, bullets and heavy bullets make the same
 * sparks on it as on other metal. The HD file still has that effect, but barbed wire's two entries for it are empty; the
 * sounds and bullet marks are still there. This puts the effect back in both.
 */
#ifndef KZ_IMPACT_PATCHES_H
#define KZ_IMPACT_PATCHES_H
#include "flash_fields.h"

static inline void kz_impact_patches(FlashArchive& a, FILE* f)
{
    /* An entry is four-byte numbers: a name, a particle effect, a sound and a mark. The effect, none here, becomes the
     * one MetalSoft has. */
    const char* core = "custom.materialeffects.core";
    struct Entry { uint64_t at; const char* sha256; };
    std::vector<FlashArchive::Patch> p;
    for (const Entry& e : { Entry{ 23412, "d477bbd0e189652cef589718196d5ebaa6345c89a55f8ac6dbf7c5164feba1c8" },     /* bullet */
                            Entry{ 23428, "a4551629d3faba6ad2ae40540687be70813ed3d892d2c7bf03ac0192203b4945" } }) { /* heavy bullet */
        const FlashBytes was = a.part(f, core, e.at, 12);
        p.push_back({ e.at, was, flash_with_fields(was, e.sha256, { { 1, 0, 32, 22865094 } }) });
    }
    a.patch(f, core, p);
}
#endif
