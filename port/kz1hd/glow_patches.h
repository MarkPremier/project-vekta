/*
 * ENHANCEMENT: PS2 Style glows of the Helghast's eyes, the lamps and signs, and the light beams of the mall.
 *
 * These are flat panels whose strength depends on how squarely they face the camera. The PS2 game's vertex program makes
 * it |facing| (it takes the absolute value of the normal's product with the view, per vertex); the HD game's vertex shader
 * 0.5 + 0.5 * facing. So on the PS2 a glow fades out as it turns away, and in the HD game half of it stays. The same
 * materials ask for it in both games, and the HD files hold the shader 17 times, with the same code each time.
 * The change is one instruction: MAD o1.x, r1.x, c.x, c.x -> MUL o1.x, |r1.x|, c.y, with the shader's own c = (0.5, 1).
 * The lamps and beams, static meshes, also get the PS2's normals (flash_ps2_normal), and their shader no longer makes a
 * normal's length 1: MUL r1.xyz, r1.x, r2 -> MUL r1.xyz, c.y, r2. That matters for the beams, up to a seventh of their
 * strength; most lamps look along an axis that keeps its 1. The eyes are skinned meshes, whose normals have eight bits an
 * axis on the PS2, so they are as good as the HD game's.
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
    struct Mesh { const char* core; uint32_t at, vertices, format; };   /* the place of its part's header */
    static const Mesh meshes[] = {
        { "level.3.station.core", 17403508, 4, 193 },
        { "level.3.station.core", 19882044, 4, 225 },
        { "level.3.station.core", 19884956, 4, 225 },
        { "level.4.lift.core", 9747456, 4, 225 },
        { "level.4.lift.core", 11090684, 4, 225 },
        { "level.4.lift.core", 11093596, 4, 225 },
        { "level.4.mall.core", 9722356, 43, 193 },
        { "level.4.mall.core", 9724052, 43, 193 },
        { "level.4.mall.core", 9725748, 61, 193 },
        { "level.4.mall.core", 9728068, 46, 193 },
        { "level.4.mall.core", 9729876, 35, 193 },
        { "level.4.mall.core", 9731236, 35, 193 },
        { "level.4.mall.core", 9735364, 48, 193 },
        { "level.4.mall.core", 9737268, 178, 193 },
        { "level.4.mall.core", 9907100, 4, 225 },
        { "level.4.mall.core", 9910012, 4, 225 },
        { "level.4.mall.core", 11783652, 4, 225 },
        { "level.4.street1.core", 11402236, 4, 225 },
        { "level.4.street1.core", 11405148, 4, 225 },
        { "level.4.street2.core", 17553500, 4, 225 },
        { "level.4.street2.core", 17556412, 4, 225 },
        { "level.shootingrange.core", 1830924, 4, 225 },
        { "level.shootingrange.core", 1833836, 4, 225 },
        { "level.superlevel.core", 2748124, 4, 225 },
        { "level.superlevel.core", 2751036, 4, 225 },
    };
    const std::vector<uint8_t> hd = { 0x40, 0x1f, 0x9c, 0x6c, 0x01, 0x1d, 0x20, 0x00, 0x02, 0x80, 0x00, 0xc0, 0x00, 0x61, 0x1f, 0x85 };
    const std::vector<uint8_t> ps2 = { 0x40, 0x3f, 0x9c, 0x6c, 0x00, 0x9d, 0x20, 0x00, 0x02, 0x95, 0x40, 0xc0, 0x00, 0x61, 0x1f, 0x85 };
    const std::vector<uint8_t> unit = { 0x00, 0x00, 0x9c, 0x6c, 0x00, 0x80, 0x00, 0x00, 0x02, 0x86, 0x02, 0x43, 0x60, 0x41, 0xdf, 0xfc };
    const std::vector<uint8_t> as_is = { 0x00, 0x00, 0x9c, 0x6c, 0x00, 0x9d, 0x20, 0x2a, 0x81, 0x86, 0x02, 0x43, 0x60, 0x41, 0xdf, 0xfc };
    const size_t n = sizeof shaders / sizeof *shaders;
    for (size_t i = 0; i < n;) {   /* a core's shaders stand together */
        const char* core = shaders[i].core;
        std::vector<FlashArchive::Patch> p;
        for (; i < n && !strcmp(shaders[i].core, core); i++) {
            p.push_back({ shaders[i].at, hd, ps2 });
            if (!strncmp(core, "level.", 6) && strcmp(core, "level.9.alpinevalley.core"))   /* the others have eyes only */
                p.push_back({ shaders[i].at - 48, unit, as_is });
        }
        for (const Mesh& m : meshes) {
            if (strcmp(m.core, core)) continue;
            const size_t stride = m.format == 193 ? 32 : 36;
            const FlashBytes b = a.part(f, core, m.at, 16 + stride * m.vertices);
            flash_require(flash_be(&b[4], 4) == m.vertices && flash_be(&b[8], 4) == m.format, "unexpected glow mesh");
            for (size_t v = 16; v < b.size(); v += stride)
                for (size_t q = v + 12; q < v + 24; q += 4) {
                    const uint32_t was = (uint32_t)flash_be(&b[q], 4);
                    float x;
                    memcpy(&x, &was, 4);
                    x = flash_ps2_normal(x);
                    uint32_t now;
                    memcpy(&now, &x, 4);
                    FlashBytes bytes(4);
                    flash_put(bytes.data(), now, 4);
                    p.push_back({ m.at + q, FlashBytes(b.begin() + q, b.begin() + q + 4), bytes });
                }
        }
        a.patch(f, core, p);
    }
}
#endif
