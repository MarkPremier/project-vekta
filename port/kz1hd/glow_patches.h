/*
 * ENHANCEMENT: PS2 Style glows of the Helghast's eyes, the lamps and signs, and the light beams of the mall.
 *
 * These are flat panels whose strength depends on how squarely they face the camera. The PS2 game's vertex program makes
 * it |facing| (it takes the absolute value of the normal's product with the view, per vertex); the HD game's vertex shader
 * 0.5 + 0.5 * facing. So on the PS2 a glow fades out as it turns away, and in the HD game half of it stays. The same
 * materials ask for it in both games, and the HD files hold the shader 17 times, with the same code each time.
 * The change is one instruction: MAD o1.x, r1.x, c.x, c.x -> MUL o1.x, |r1.x|, c.y, with the shader's own c = (0.5, 1).
 * Facing the camera squarely, a glow is as strong as before in both.
 * Two things that are not glows use the same rule and are left alone: the flies in level 3's station and a sheet of
 * paper in its park.
 */
#ifndef KZ_GLOW_PATCHES_H
#define KZ_GLOW_PATCHES_H
#include "flash_archive.h"

static inline void kz_glow_patches(FlashArchive& a, FILE* f)
{
    struct Shader { const char* core; uint32_t at; };   /* the instruction's place in the unpacked file */
    static const Shader shaders[] = {
        { "entity.helghast.3rd.basecommander.core", 33720 },
        { "entity.helghast.3rd.bodyguard.core", 26488 },
        { "entity.helghast.3rd.elite.core", 31784 },
        { "entity.helghast.3rd.light.core", 27384 },
        { "entity.helghast.3rd.sniper.core", 25496 },
        { "entity.helghast.3rd.soldier.core", 30552 },
        { "entity.player.3rd.hghonline.core", 28168 },
        { "level.3.station.core", 1712424 },
        { "level.3.station.core", 1834552 },
        { "level.4.lift.core", 569352 },
        { "level.4.mall.core", 710520 },
        { "level.4.mall.core", 832616 },
        { "level.4.street1.core", 818200 },
        { "level.4.street2.core", 1682488 },
        { "level.9.alpinevalley.core", 1299912 },
        { "level.shootingrange.core", 111144 },
        { "level.superlevel.core", 270328 },
    };
    const std::vector<uint8_t> hd = { 0x40, 0x1f, 0x9c, 0x6c, 0x01, 0x1d, 0x20, 0x00, 0x02, 0x80, 0x00, 0xc0, 0x00, 0x61, 0x1f, 0x85 };
    const std::vector<uint8_t> ps2 = { 0x40, 0x3f, 0x9c, 0x6c, 0x00, 0x9d, 0x20, 0x00, 0x02, 0x95, 0x40, 0xc0, 0x00, 0x61, 0x1f, 0x85 };
    const size_t n = sizeof shaders / sizeof *shaders;
    for (size_t i = 0; i < n;) {   /* a core's shaders stand together */
        const char* core = shaders[i].core;
        std::vector<FlashArchive::Patch> p;
        for (; i < n && !strcmp(shaders[i].core, core); i++) p.push_back({ shaders[i].at, hd, ps2 });
        a.patch(f, core, p);
    }
}
#endif
