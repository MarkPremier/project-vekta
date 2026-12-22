/*
 * ENHANCEMENT: PS2 Style muzzle flashes, made at start from the player's own AllWeapons.Default.core. The HD release
 * still has the shapes and pictures of the PS2 flashes: a flare is a few flame panels, an end cap across the barrel and
 * long streaks along it. The HD materials show mostly the streaks. PS2 Style gives the flames and the cap, without the
 * streaks, the material of the M82's HD flash (it draws a panel solid) and textures made from the HD flares, and points
 * the weapons at them. All of the original objects stay as they are; the new ones get IDs and GUIDs of their own. See docs/BUILDING.md, "5. Play". Offsets and IDs belong to this one file, so its
 * SHA-256 is checked first.
 */
#ifndef KZ_FLASH_CORE_H
#define KZ_FLASH_CORE_H
#include <math.h>
#include <array>
#include <map>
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
        c.isa_rifle_and_mounted_gun();
        c.other_weapons();
        c.write();
    }

private:
    typedef std::array<int, 4> Pixel;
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

    /* ---- textures ---- */

    /* The top mip of a 128x128 DXT1 flare. */
    std::vector<Pixel> flare(uint32_t id) const
    {
        const FlashBytes t = body(id);
        flash_require(word(t, 32) == 128 && word(t, 36) == 128 && word(t, 40) == 21, "unexpected flare texture");
        std::vector<Pixel> out(16384);
        for (int n = 0; n < 1024; n++) {
            const uint8_t* p = &t[72 + 8 * n];
            const unsigned a = p[0] | p[1] << 8, b = p[2] | p[3] << 8;
            uint32_t bits = p[4] | p[5] << 8 | p[6] << 16 | (uint32_t)p[7] << 24;
            auto rgb = [](unsigned v) { return Pixel{ { (int)(255 * (v >> 11) / 31), (int)(255 * (v >> 5 & 63) / 63), (int)(255 * (v & 31) / 31), 0 } }; };
            Pixel c[4] = { rgb(a), rgb(b), {}, {} };
            for (int k = 0; k < 3; k++)
                if (a > b) { c[2][k] = (2 * c[0][k] + c[1][k]) / 3; c[3][k] = (c[0][k] + 2 * c[1][k]) / 3; }
                else c[2][k] = (c[0][k] + c[1][k]) / 2;
            for (int i = 0; i < 16; i++, bits >>= 2) out[(n / 32 * 4 + i / 4) * 128 + n % 32 * 4 + i % 4] = c[bits & 3];
        }
        return out;
    }

    /* One line of 128 pixels at another length: bilinear up, box down. */
    static void resample(const Pixel* in, int stride, int dim, Pixel* out)
    {
        for (int i = 0; i < dim; i++)
            for (int k = 0; k < 4; k++) {
                if (dim <= 128) {
                    const int step = 128 / dim;
                    int sum = 0;
                    for (int j = 0; j < step; j++) sum += in[(i * step + j) * stride][k];
                    out[i][k] = sum / step;
                } else {
                    const double t = std::max(0.0, (i + 0.5) * 128 / dim - 0.5);
                    const int a = (int)t, x = in[a * stride][k], y = in[std::min(127, a + 1) * stride][k];
                    out[i][k] = (int)nearbyint(x + (y - x) * (t - a));
                }
            }
    }

    /* A 4x4 block as DXT5. `key` is the channel with the flare's shape: red in a warm one, blue in a cold one. */
    static void dxt5(const Pixel* p, int stride, int key, FlashBytes& out)
    {
        Pixel hi = p[0], lo = p[0];
        for (int i = 0; i < 16; i++)
            for (int k = 0; k < 4; k++) {
                hi[k] = std::max(hi[k], p[i / 4 * stride + i % 4][k]);
                lo[k] = std::min(lo[k], p[i / 4 * stride + i % 4][k]);
            }
        uint64_t alpha = 0;
        uint32_t color = 0;
        for (int i = 0; i < 16; i++) {   /* the two ends come first in the format, then the steps between them */
            const Pixel& q = p[i / 4 * stride + i % 4];
            const int a = (int)nearbyint(7.0 * (hi[3] - q[3]) / std::max(1, hi[3] - lo[3]));
            const int c = (int)nearbyint(3.0 * (hi[key] - q[key]) / std::max(1, hi[key] - lo[key]));
            alpha |= (uint64_t) "\0\2\3\4\5\6\7\1"[a] << 3 * i;
            color |= (uint32_t) "\0\2\3\1"[c] << 2 * i;
        }
        out.push_back((uint8_t)hi[3]);
        out.push_back((uint8_t)lo[3]);
        for (int i = 0; i < 6; i++) out.push_back((uint8_t)(alpha >> 8 * i));
        for (const Pixel& e : { hi, lo }) {
            const unsigned v = e[0] >> 3 << 11 | e[1] >> 2 << 5 | e[2] >> 3;
            out.push_back((uint8_t)v);
            out.push_back((uint8_t)(v >> 8));
        }
        for (int i = 0; i < 4; i++) out.push_back((uint8_t)(color >> 8 * i));
    }

    /* A material that draws flare `id` solid: a copy of the M82 flash's `material` and of its 512x512 texture.
     * An opacity of 255 leaves the flare's shape to its own black background.
     * ASSUMPTION: gain and opacity are matched by eye to the PS2 game's brightness. */
    uint32_t solid(uint32_t material, uint32_t id, const double (&gain)[3], int opacity, int key = 0, bool two_sided = false)
    {
        std::vector<Pixel> px = flare(id);
        for (Pixel& p : px) {
            p[3] = opacity == 255 ? 255 : std::min(255, p[key] * opacity);
            for (int k = 0; k < 3; k++) p[k] = std::min(255, (int)(p[k] * gain[k]));
        }
        FlashBytes m = body(material);
        const uint32_t base = word(m, 32);
        FlashBytes t = body(base), mips;
        flash_require(t.size() == 349584, "unexpected M82 texture");
        for (int dim = 512; dim >= 8; dim /= 2) {
            std::vector<Pixel> wide(128 * dim), mip(dim * dim), line(dim);
            for (int y = 0; y < 128; y++) resample(&px[128 * y], 1, dim, &wide[dim * y]);
            for (int x = 0; x < dim; x++) {
                resample(&wide[x], dim, dim, line.data());
                for (int y = 0; y < dim; y++) mip[dim * y + x] = line[y];
            }
            for (int y = 0; y < dim; y += 4)
                for (int x = 0; x < dim; x += 4) dxt5(&mip[dim * y + x], dim, key, mips);
        }
        flash_require(mips.size() == 349504, "unexpected texture size");
        std::copy(mips.begin(), mips.end(), t.begin() + 72);
        put(m, 32, clone(base, t));
        if (two_sided) m[57] = 2;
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
    static FlashBytes mesh_of(FlashBytes like, const std::vector<Vertex>& v, const FlashBytes& end, uint32_t material, bool facing)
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
            const bool keep = facing && ax * bz - az * bx > 0;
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

    /* These panels of HD flare `id`, drawn with `material`. */
    uint32_t flame(uint32_t id, const std::vector<int>& which, uint32_t material, bool facing)
    {
        const FlashBytes src = body(id);
        const std::vector<Vertex> v = panels(src, which);
        const size_t index = 84 + 32 * (size_t)word(src, 72);
        const FlashBytes end(src.begin() + index + 8 + 2 * (size_t)word(src, index), src.end());
        FlashBytes m = mesh_of(src, v, end, material, facing);
        return clone(id, m);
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
    /* Flash group `id` with some of its frames replaced. */
    uint32_t regroup(uint32_t id, const std::map<uint32_t, uint32_t>& with)
    {
        std::vector<uint32_t> kids;
        for (uint32_t s : list(id, 4, 52)) {
            std::vector<uint32_t> frames = list(s, 0, 36);
            for (uint32_t& f : frames) if (with.count(f)) f = with.at(f);
            kids.push_back(sequence(s, frames));
        }
        return clone(id, group_of(id, kids));
    }
    enum { WORLD = 432, FIRST_PERSON = 436 };
    void point(uint32_t weapon, int view, uint32_t was, uint32_t now)
    {
        const size_t p = objects.at(weapon).pos + view;
        flash_require(word(d, p) == was, "unexpected weapon effect");
        put(d, p, now);
    }

    /* ---- the weapons ---- */

    void isa_rifle_and_mounted_gun()
    {
        const uint32_t FLASH1 = 47045984, FLASH2 = 47047972;
        const double bright[3] = { 1.22, 1.26, 1.22 }, steady[3] = { 0.88, 0.90, 0.88 };
        const uint32_t hd[4] = { 26253656, 26253612, 26253568, 26253524 };       /* the M82's own flash, one mesh a frame */
        const uint32_t rifle[4] = { 31963634, 31963612, 0, 31963590 };           /* rifle_flare: flash1, flash2, smoke */
        uint32_t mat[4], mesh[4] = {};
        for (int i = 0; i < 4; i++) {
            const FlashBytes old = body(hd[i]);
            const uint32_t own = word(old, 68);
            mat[i] = solid(own, i % 2 ? FLASH2 : FLASH1, i < 2 ? bright : steady, i < 2 ? 3 : 2);
            if (i == 2) continue;
            const bool smoke = i == 3;
            const FlashBytes src = body(rifle[i]);
            std::vector<Vertex> v = panels(src, { 0, 1, 2, 3, 4, 5, 8 });
            float base = v[0].y;
            for (const Vertex& a : v) base = std::min(base, a.y);
            for (size_t k = 0; k < v.size(); k++) {   /* ASSUMPTION: the size on screen beside the scope */
                const double s = smoke ? 0.32 : 0.86 * (k >= 24 ? 0.92 : 1);
                v[k].x = (float)(v[k].x * s);
                v[k].z = (float)(v[k].z * s);
                if (!smoke) v[k].y = (float)(base + 1.6 * ((double)v[k].y - base));
            }
            FlashBytes m = mesh_of(old, v, FlashBytes(old.begin() + 184, old.end()), smoke ? word(src, 68) : mat[i], true);
            set_box(m, v);
            mesh[i] = clone(hd[i], m);
        }
        const uint32_t dim = mesh[0], full = mesh[1], smoke = mesh[3];

        /* The mounted gun shares its flash with the APC. It gets one of its own. */
        std::map<uint32_t, uint32_t> turret;
        turret[31973094] = as_on_ps2(31973094);   /* its smoke */
        turret[31973138] = flame(31973138, { 0, 1, 2, 5 }, mat[2], false);
        turret[31973116] = flame(31973116, { 0, 1, 2, 5 }, mat[3], false);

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

        point(49843248, WORLD, 28088282, regroup(28088282, turret));
    }

    /* Flash mesh `id` as the PS2 draws it. The HD file has the PS2's shapes and pictures unchanged; its AlphaAdd parts
     * only look thinner because of their HD shader. Those parts get a material that draws them solid from both sides.
     * The smoke after a flash (AlphaBlend) keeps its material and loses its edge-on panels: a cross behind the flash.
     * ASSUMPTION: the PS2 fades these panels by how squarely they face the camera (their materials ask for something the
     * M82's do not, and its pictures show no panel edge-on). The camera is taken to be behind the gun, along y. */
    uint32_t as_on_ps2(uint32_t id)
    {
        const FlashBytes src = body(id);
        FlashBytes m(src.begin(), src.begin() + 68);
        size_t p = 68;
        uint32_t written = 0;
        bool changed = false;
        for (uint32_t part = 0, parts = word(src, 64); part < parts; part++) {
            const uint32_t material = word(src, p), n = word(src, p + 4), format = word(src, p + 8);
            const size_t stride = format == 193 ? 32 : format == 161 ? 24 : 0, vertices = p + 16, index = vertices + stride * (size_t)n;
            flash_require(stride != 0, "unexpected flare mesh");
            const uint32_t count = word(src, index);
            const size_t next = index + 8 + 2 * (size_t)count + 16;
            flash_require(next <= src.size(), "short flare mesh");
            const int blend = body(material)[44];
            if (blend == ALPHA_ADD || blend == ALPHA_BLEND) {
                flash_require(format == 193 && n % 4 == 0 && count == n / 4 * 6, "unexpected flare mesh");
                std::map<int, std::vector<uint32_t>> facing;   /* panels by brightness, in twentieths */
                for (uint32_t q = 0; q < n / 4; q++)
                    if (const int f = (int)lround(20 * along_y(src, vertices + 128 * (size_t)q))) facing[f].push_back(q);
                for (const auto& f : facing) {
                    add(m, blend == ALPHA_ADD ? faded(word(body(material), 32), f.first) : material);
                    add(m, (uint32_t)f.second.size() * 4);
                    add(m, 129u);   /* position and texture coordinates */
                    add(m, word(src, p + 12));
                    for (uint32_t q : f.second)
                        for (size_t v = vertices + 128 * (size_t)q, e = v + 128; v < e; v += 32) {
                            m.insert(m.end(), src.begin() + v, src.begin() + v + 12);
                            m.insert(m.end(), src.begin() + v + 24, src.begin() + v + 32);
                        }
                    add(m, (uint32_t)f.second.size() * 6);
                    add(m, word(src, index + 4));
                    for (uint32_t i = 0; i < f.second.size(); i++)
                        for (uint32_t k = 0; k < 6; k++) {
                            const unsigned v = (unsigned)flash_be(&src[index + 8 + 2 * (6 * (size_t)f.second[i] + k)], 2);
                            flash_require(v / 4 == f.second[i], "unexpected flare mesh");
                            add16(m, 4 * i + v % 4);
                        }
                    m.insert(m.end(), src.begin() + next - 16, src.begin() + next);
                    written++;
                }
                changed = true;
            } else {
                m.insert(m.end(), src.begin() + p, src.begin() + next);
                written++;
            }
            p = next;
        }
        if (!changed) return id;
        put(m, 64, written);
        pad(m);
        return clone(id, m);
    }
    enum { ALPHA_BLEND = 5, ALPHA_ADD = 8 };   /* the materials' blend modes; the glow discs are 3, Add */

    /* How squarely the panel at p faces along y: 1 across it, 0 edge-on. */
    static double along_y(const FlashBytes& b, size_t p)
    {
        double e[2][3];
        for (int i = 0; i < 2; i++)
            for (int k = 0; k < 3; k++) e[i][k] = (double)real(b, p + 32 * (i + 1) + 4 * k) - real(b, p + 4 * k);
        const double x = e[0][1] * e[1][2] - e[0][2] * e[1][1], y = e[0][2] * e[1][0] - e[0][0] * e[1][2], z = e[0][0] * e[1][1] - e[0][1] * e[1][0];
        return fabs(y) / std::max(1e-12, sqrt(x * x + y * y + z * z));
    }

    std::map<std::pair<uint32_t, int>, uint32_t> fades;
    uint32_t faded(uint32_t texture, int twentieths)
    {
        uint32_t& made = fades[{ texture, twentieths }];
        if (!made) {
            const double g = 0.75 * twentieths / 20, gain[3] = { g, g, g };   /* ASSUMPTION: matched to pictures of the PS2 game */
            made = solid(26253854, texture, gain, 255, texture == 47045984 || texture == 47047972 ? 0 : 2, true);
        }
        return made;
    }
    uint32_t group_as_on_ps2(uint32_t id)
    {
        std::map<uint32_t, uint32_t> with;
        for (uint32_t s : list(id, 4, 52))
            for (uint32_t f : list(s, 0, 36))
                if (!with.count(f)) with[f] = as_on_ps2(f);
        return regroup(id, with);
    }

    void other_weapons()
    {
        struct Use { uint32_t weapon; int view; };
        const struct { uint32_t group; std::vector<Use> uses; } flashes[] = {
            { 43650062, { { 30226816, FIRST_PERSON } } },                                    /* pistol */
            { 28077042, { { 29094192, FIRST_PERSON } } },                                    /* SMG */
            { 28081462, { { 31279364, FIRST_PERSON } } },                                    /* chain gun */
            { 28088282, { { 34954722, WORLD }, { 34954852, WORLD } } },                      /* squad cannon */
            { 36363752, { { 49864048, WORLD }, { 49864048, FIRST_PERSON },                   /* Helghast LAR */
                          { 49866648, WORLD }, { 57721060, WORLD } } },                      /* Helghast LMG, pistol */
            { 56676972, { { 57718460, WORLD }, { 57718460, FIRST_PERSON } } },               /* Helghast sniper rifle */
            { 56678532, { { 57721190, WORLD } } },                                           /* Helghast pistol, secondary */
        };
        for (const auto& f : flashes) {
            const uint32_t now = group_as_on_ps2(f.group);
            for (const Use& u : f.uses) point(u.weapon, u.view, f.group, now);
        }
        /* The Helghast grenade pistol shows no flash on the PS2. */
        point(49867038, WORLD, 28088962, 0);
    }
};
#endif
