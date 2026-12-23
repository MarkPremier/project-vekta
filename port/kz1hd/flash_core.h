/*
 * ENHANCEMENT: PS2 Style muzzle flashes, made at start from the player's own AllWeapons.Default.core. The HD release
 * still has the shapes and pictures of the PS2 flashes: a flare is a few flame panels, an end cap across the barrel and
 * long streaks along it. The HD shaders show mostly the streaks. PS2 Style gives the flash materials a corrected copy of
 * these shaders. The M82, whose HD flash is another one, gets the PS2's from the HD parts of it. The new objects get IDs
 * and GUIDs of their own.
 * See docs/BUILDING.md, "5. Play". Offsets and IDs belong to this one file, so its SHA-256 is checked first.
 */
#ifndef KZ_FLASH_CORE_H
#define KZ_FLASH_CORE_H
#include <map>
#include <set>
#include "eboot_check.h"   /* kz_sha256 */
#include "flash_archive.h"

class FlashCore {
public:
    static const char* sha() { return "8d7539c989ad94fffc963f87a8f248e791ef2164d90ba43d9b1a1957f8c25540"; }

    static void edit(FlashBytes& data)
    {
        char hex[65];
        digest(data.data(), data.size(), hex);
        flash_require(!strcmp(hex, sha()), "unsupported AllWeapons.Default.core");
        FlashCore c(data);
        c.parse();
        c.isa_rifle();
        c.other_weapons();
        c.write();
    }

private:
    struct Vertex { float x, y, z, u, v; };
    struct Object { size_t group, row, pos, size; };
    struct Group { size_t header, rows_end, end; };
    struct Added { size_t group; FlashBytes row, body; };

    FlashBytes& d;
    std::map<uint32_t, Object> objects;
    std::vector<Group> groups;
    std::map<uint32_t, Added> added;
    uint32_t next_id = 68000001;

    explicit FlashCore(FlashBytes& data) : d(data) {}

    static void digest(const void* p, size_t n, char hex[65])
    {
        kz_sha256 s;
        kz_sha256_init(&s);
        kz_sha256_update(&s, p, n);
        kz_sha256_hex(&s, hex);
    }
    static uint32_t word(const FlashBytes& b, size_t p)
    {
        flash_require(p + 4 <= b.size(), "short core object");
        return (uint32_t)flash_be(&b[p], 4);
    }
    static float real(const FlashBytes& b, size_t p) { const uint32_t v = word(b, p); float f; memcpy(&f, &v, 4); return f; }
    static void put(FlashBytes& b, size_t p, uint32_t v) { flash_put(&b[p], v, 4); }
    static void put(FlashBytes& b, size_t p, float f) { uint32_t v; memcpy(&v, &f, 4); put(b, p, v); }
    template <class T> static void add(FlashBytes& b, T v) { b.resize(b.size() + 4); put(b, b.size() - 4, v); }
    static void add16(FlashBytes& b, unsigned v) { b.push_back((uint8_t)(v >> 8)); b.push_back((uint8_t)v); }
    static void pad(FlashBytes& b) { b.resize((b.size() + 15) & ~(size_t)15); }

    void parse()
    {
        size_t pos = 28;
        std::vector<std::string> strings;
        for (uint32_t i = 0, n = word(d, 24); i < n; i++) {
            const uint32_t len = word(d, pos);
            strings.emplace_back((const char*)&d[pos + 4]);
            for (char& c : strings.back()) if (c >= 'A' && c <= 'Z') c += 32;
            pos = (pos + 4 + len + 3) & ~(size_t)3;
        }
        /* The string block's size may leave out the count: take the boundary the first group fits. */
        const size_t boundary = (24 + word(d, 20) + 3) & ~(size_t)3;
        for (size_t at : { boundary, boundary + 4 })
            if (at >= pos && word(d, at) >= 24 && (at + 4 + word(d, at)) % 16 == 0) { pos = at; break; }
        while (word(d, pos) != 0xFFFFFFFFu) {
            const size_t header = pos + 4, payload = header + word(d, pos);
            const std::string& name = strings.at(word(d, header));
            const uint32_t count = word(d, header + 4);
            size_t row = header + 16 + 16 * (size_t)word(d, header + 12);
            size_t step = 8 + (word(d, row) ? 16 : 0) + (word(d, row + 4) ? 8 : 0);
            if (name == "weaponpickupresource" || name == "weaponmodelsetresource") step += 8;
            row += 8;
            pos = payload;
            for (uint32_t i = 0; i < count; i++, row += step) {
                pos = (pos + 15) & ~(size_t)15;
                const uint32_t size = word(d, row);
                if (step == 32) objects[word(d, row + 4)] = Object{ groups.size(), row, pos, size };
                pos = (pos + size + 3) & ~(size_t)3;
            }
            if (pos % 16 && word(d, pos) == 0) pos = (pos + 15) & ~(size_t)15;
            groups.push_back(Group{ header, row, pos });
        }
    }

    FlashBytes body(uint32_t id) const
    {
        const Object& o = objects.at(id);
        return FlashBytes(d.begin() + o.pos, d.begin() + o.pos + o.size);
    }

    /* A new object beside `id`, with b as its content. */
    uint32_t clone(uint32_t id, const FlashBytes& b)
    {
        const Object& o = objects.at(id);
        FlashBytes row(d.begin() + o.row, d.begin() + o.row + 32), guid(row.begin() + 8, row.begin() + 24);
        put(row, 0, (uint32_t)b.size());
        put(row, 4, next_id);
        add(guid, next_id);
        char hex[65];
        digest(guid.data(), guid.size(), hex);
        for (int i = 0; i < 16; i++) { unsigned v; sscanf(hex + 2 * i, "%2x", &v); row[8 + i] = (uint8_t)v; }
        added[next_id] = Added{ o.group, row, b };
        return next_id++;
    }

    void write()
    {
        for (size_t g = groups.size(); g-- > 0;) {
            FlashBytes rows, bodies;
            uint32_t n = 0;
            for (const auto& a : added)
                if (a.second.group == g) {
                    rows.insert(rows.end(), a.second.row.begin(), a.second.row.end());
                    bodies.insert(bodies.end(), a.second.body.begin(), a.second.body.end());
                    n++;
                }
            if (!n) continue;
            const Group& at = groups[g];
            flash_require(at.end % 16 == 0 && bodies.size() % 16 == 0, "bad group alignment");
            d.insert(d.begin() + at.end, bodies.begin(), bodies.end());
            d.insert(d.begin() + at.rows_end, rows.begin(), rows.end());
            put(d, at.header - 4, word(d, at.header - 4) + (uint32_t)rows.size());
            put(d, at.header + 4, word(d, at.header + 4) + n);
        }
    }

    /* A copy of `material` that draws `picture`. */
    uint32_t with_picture(uint32_t material, uint32_t picture)
    {
        FlashBytes m = body(material);
        put(m, 32, picture);
        return clone(material, m);
    }

    /* ---- shapes ---- */

    std::vector<Vertex> panels(const FlashBytes& mesh, const std::vector<int>& which) const
    {
        flash_require(word(mesh, 76) == 193, "unexpected flare mesh");
        std::vector<Vertex> out;
        for (int p : which)
            for (int i = 0; i < 4; i++) {
                const size_t q = 84 + 32 * (4 * (size_t)p + i);
                out.push_back(Vertex{ real(mesh, q), real(mesh, q + 4), real(mesh, q + 8), real(mesh, q + 24), real(mesh, q + 28) });
            }
        return out;
    }

    /* `like` (a mesh of the wanted kind) with these panels; `end` is what follows its index list. */
    static FlashBytes mesh_of(FlashBytes like, const std::vector<Vertex>& v, const FlashBytes& end, uint32_t material)
    {
        like.resize(84);
        put(like, 68, material);
        put(like, 72, (uint32_t)v.size());
        put(like, 76, 129u);   /* position and texture coordinates */
        FlashBytes index;
        for (size_t i = 0; i < v.size(); i++) {
            for (float f : { v[i].x, v[i].y, v[i].z, v[i].u, v[i].v }) add(like, f);
            if (i % 4) continue;
            /* The side towards the shooter is the front. */
            const double ax = (double)v[i + 1].x - v[i].x, az = (double)v[i + 1].z - v[i].z, bx = (double)v[i + 2].x - v[i].x, bz = (double)v[i + 2].z - v[i].z;
            const bool keep = ax * bz - az * bx > 0;
            for (int k : { 0, keep ? 1 : 2, keep ? 2 : 1, 2, keep ? 3 : 0, keep ? 0 : 3 }) add16(index, (unsigned)i + k);
        }
        add(like, (uint32_t)index.size() / 2);
        add(like, 1u);
        like.insert(like.end(), index.begin(), index.end());
        like.insert(like.end(), end.begin(), end.end());
        pad(like);
        return like;
    }
    static void set_box(FlashBytes& mesh, const std::vector<Vertex>& v)
    {
        float lo[3] = { v[0].x, v[0].y, v[0].z }, hi[3] = { v[0].x, v[0].y, v[0].z };
        for (const Vertex& a : v) {
            const float c[3] = { a.x, a.y, a.z };
            for (int k = 0; k < 3; k++) { lo[k] = std::min(lo[k], c[k]); hi[k] = std::max(hi[k], c[k]); }
        }
        for (int k = 0; k < 3; k++) { put(mesh, 40 + 4 * k, lo[k]); put(mesh, 52 + 4 * k, hi[k]); }
    }

    /* ---- sequences ---- */

    uint32_t sequence(uint32_t like, const std::vector<uint32_t>& frames, bool smoke_only = false)
    {
        FlashBytes s = body(like);
        s.resize(36);
        if (smoke_only) { put(s, 20, 2.0f); put(s, 32, 0x009FFFFFu); }
        put(s, 0, (uint32_t)frames.size());
        for (uint32_t f : frames) add(s, f);
        pad(s);
        return clone(like, s);
    }
    FlashBytes group_of(uint32_t like, const std::vector<uint32_t>& sequences) const
    {
        FlashBytes g = body(like);
        g.resize(52);
        put(g, 4, (uint32_t)sequences.size());
        for (uint32_t s : sequences) add(g, s);
        pad(g);
        return g;
    }
    std::vector<uint32_t> list(uint32_t id, size_t count_at, size_t first) const
    {
        const FlashBytes b = body(id);
        std::vector<uint32_t> out;
        for (uint32_t i = 0; i < word(b, count_at); i++) out.push_back(word(b, first + 4 * i));
        return out;
    }

    /* ---- the weapons ---- */

    /* A frame of the M82's flash like `like`, with the flames and the end cap of the flare mesh `from`, behind the glow
     * of the chain gun's mesh `glow` if there is one. */
    uint32_t star(uint32_t like, uint32_t from, uint32_t material, uint32_t glow)
    {
        const FlashBytes old = body(like);
        const std::vector<Vertex> v = panels(body(from), { 0, 1, 2, 3, 4, 5, 8 });
        FlashBytes m = mesh_of(old, v, FlashBytes(old.begin() + 184, old.end()), material);
        set_box(m, v);
        if (glow) {
            const FlashBytes sheet = body(glow);
            flash_require(word(sheet, 64) == 2 && word(sheet, 72) == 13 && word(sheet, 76) == 161, "unexpected glow mesh");
            m.insert(m.begin() + 68, sheet.begin() + 68, sheet.begin() + 516);   /* its first part */
            put(m, 64, 2u);
            for (size_t at : { 40, 44, 48 }) put(m, at, std::min(real(m, at), real(sheet, at)));
            for (size_t at : { 52, 56, 60 }) put(m, at, std::max(real(m, at), real(sheet, at)));
            pad(m);
        }
        return clone(like, m);
    }

    void isa_rifle()
    {
        /* The M82. The PS2 game draws the six flames and the end cap of the rifle flare as they are, equally strong from
         * every side, and a wide faint glow over them and the gun, which lights the gun up. The HD game has that glow on its
         * chain gun. The material of the HD M82's flash blends like the PS2's; it gets the flare's picture, which is
         * the PS2's too. */
        const uint32_t FLASH1 = 47045984, FLASH2 = 47047972, SMOKE = 31963590;
        const uint32_t hd[4] = { 26253656, 26253612, 26253568, 26253524 };       /* the HD M82's flash, one mesh a frame */
        const uint32_t dim = star(hd[0], 31963634, with_picture(word(body(hd[0]), 68), FLASH1), 31968518);
        const uint32_t full = star(hd[1], 31963612, with_picture(word(body(hd[1]), 68), FLASH2), 31968496);
        FlashBytes haze = body(word(body(SMOKE), 68));   /* the smoke's picture and blending, with that material's shaders */
        const FlashBytes plain = body(word(body(hd[0]), 68));
        for (int at : { 56, 100, 104 }) put(haze, at, word(plain, at));
        const uint32_t smoke = star(hd[3], SMOKE, clone(word(body(SMOKE), 68), haze), 0);

        /* The M82's frames are 30 Hz ones: three of flash, then smoke. */
        const std::vector<uint32_t> own = list(28077082, 4, 52);
        std::vector<uint32_t> kids;
        kids.push_back(sequence(own[0], { dim, dim, dim, smoke }));
        kids.push_back(sequence(own[1], { full, full, full, smoke }));
        kids.push_back(sequence(own[2], { dim, full, smoke }, true));
        FlashBytes g = group_of(28077082, kids);
        const Object& o = objects.at(28077082);
        flash_require(g.size() <= o.size, "short group");
        g.resize(o.size);
        std::copy(g.begin(), g.end(), d.begin() + o.pos);
    }

    /* Every other flash. The HD file has the PS2's shapes and pictures unchanged; how strong a panel is differs. The HD
     * vertex shaders make it 0.5 + 0.5 * facing, so a panel seen edge-on, a streak, still shows at half strength and one
     * seen from behind not at all. The PS2's flash materials ask for its vertex program's ALPHA_ANGULAR1D,
     * a + b * |facing|, and the game passes it a = 0 and b = 1. It also takes the normals as they are stored, five bits an
     * axis cut towards zero, which leaves most of them short: an end cap has 0.94 of the full strength, not 1. So the
     * materials get copies of the shaders with the PS2's formula and without the step that makes the normal's length 1,
     * and the meshes the PS2's normals. The view does not matter, so the flashes of the mounted gun, the other characters
     * and the vehicles are right as well. Only flashes use these materials. */
    void other_weapons()
    {
        std::map<uint32_t, uint32_t> now;
        for (uint32_t id : { FLASH_VS, SMOKE_VS }) {
            struct Step { size_t at; uint8_t was[16], is[16]; };
            static const Step steps[] = {
                /* MUL r1.xyz, r1.x, r2 -> MUL r1.xyz, c.y, r2 */
                { 17, { 0x00, 0x00, 0x9c, 0x6c, 0x00, 0x80, 0x00, 0x00, 0x02, 0x86, 0x02, 0x43, 0x60, 0x41, 0xdf, 0xfc },
                      { 0x00, 0x00, 0x9c, 0x6c, 0x00, 0x9d, 0x20, 0x2a, 0x81, 0x86, 0x02, 0x43, 0x60, 0x41, 0xdf, 0xfc } },
                /* MAD o1.x, r1.x, c.x, c.x -> MUL o1.x, |r1.x|, c.y */
                { 20, { 0x40, 0x1f, 0x9c, 0x6c, 0x01, 0x1d, 0x20, 0x00, 0x02, 0x80, 0x00, 0xc0, 0x00, 0x61, 0x1f, 0x85 },
                      { 0x40, 0x3f, 0x9c, 0x6c, 0x00, 0x9d, 0x20, 0x00, 0x02, 0x95, 0x40, 0xc0, 0x00, 0x61, 0x1f, 0x85 } },
            };
            FlashBytes v = body(id);
            const size_t c = 40 + 760, code = 40 + 848;
            flash_require(v.size() >= code + 21 * 16 && real(v, c) == 0.5f && real(v, c + 4) == 1.0f, "unexpected flash shader");
            for (const Step& s : steps) {
                flash_require(!memcmp(&v[code + 16 * s.at], s.was, 16), "unexpected flash shader");
                memcpy(&v[code + 16 * s.at], s.is, 16);
            }
            now[id] = clone(id, v);
        }
        std::set<uint32_t> materials;
        for (const auto& o : objects) {
            if (o.second.size != 128) continue;   /* a material of this kind */
            const auto to = now.find(word(d, o.second.pos + 100));
            if (to != now.end()) { put(d, o.second.pos + 100, to->second); materials.insert(o.first); }
        }
        flash_require(materials.size() == 39, "unexpected flash materials");
        int parts = 0;
        for (const auto& o : objects) parts += ps2_normals(o.second, materials);
        flash_require(parts == PARTS, "unexpected flash meshes");
    }

    /* Gives the parts of mesh `o` that draw one of `materials` the PS2's normals. Returns their number. */
    int ps2_normals(const Object& o, const std::set<uint32_t>& materials)
    {
        const size_t end = o.pos + o.size;
        if (o.size < 100 || word(d, o.pos + 64) > 8) return 0;
        int n = 0;
        size_t p = o.pos + 68;
        for (uint32_t left = word(d, o.pos + 64); left && p + 16 <= end; left--) {
            const uint32_t material = word(d, p), vertices = word(d, p + 4), format = word(d, p + 8);
            const size_t stride = format == 193 ? 32 : format == 161 ? 24 : format == 129 ? 20 : 0;
            const size_t index = p + 16 + stride * (size_t)vertices;
            if (!stride || index + 8 > end) break;   /* no mesh, or none of a flash */
            if (format == 193 && materials.count(material)) {
                for (size_t v = p + 16; v < index; v += stride)
                    for (size_t at : { v + 12, v + 16, v + 20 }) put(d, at, (float)((15 + (int)(15 * real(d, at))) * 8 / 124.0 - 1));
                n++;
            }
            p = index + 8 + 2 * (size_t)word(d, index) + 16;
        }
        return n;
    }
    enum { FLASH_VS = 46887104, SMOKE_VS = 45156228, PARTS = 39 };
};
#endif
