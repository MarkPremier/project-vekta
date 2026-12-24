/* PS2 Style's view of the game archive (port/kz1hd/flash_archive.h) on an archive made here: the changed entry grows by
 * several blocks, every other entry reads as before, and a file that does not fit is refused. No game data: the change
 * itself (flash_core.h) is only checked to refuse a file it does not know. */
#include "flash_core.h"
#include "glow_patches.h"
#include "impact_patches.h"
#include "fog_patches.h"

static int fails;
#define EXPECT(c, what) do { if (c) printf("ok   %s\n", what); else { fprintf(stderr, "FAIL: %s\n", what); fails++; } } while (0)

static FlashBytes noise(size_t n, unsigned seed)   /* half of it does not compress */
{
    FlashBytes b(n);
    for (size_t i = 0; i < n; i++) { seed = seed * 1103515245u + 12345u; b[i] = i / 70000 % 2 ? (uint8_t)(seed >> 16) : (uint8_t)(i / 100); }
    return b;
}

static void save(const std::string& path, const FlashBytes& b)
{
    FILE* f = fopen(path.c_str(), "wb");
    fwrite(b.data(), 1, b.size(), f);
    fclose(f);
}

static FlashBytes archive(const std::vector<FlashBytes>& entries)
{
    FlashBytes rows, sizes, data;
    auto be = [](FlashBytes& b, uint64_t v, int n) { b.resize(b.size() + n); flash_put(&b[b.size() - n], v, n); };
    size_t blocks = 0;
    for (const auto& e : entries) blocks += (e.size() + 65535) / 65536;
    const size_t toc = 32 + 30 * entries.size() + 2 * blocks;
    for (const auto& e : entries) {
        rows.resize(rows.size() + 16);
        be(rows, sizes.size() / 2, 4); be(rows, e.size(), 5); be(rows, toc + data.size(), 5);
        for (size_t p = 0; p < e.size(); p += 65536) {
            const size_t n = std::min<size_t>(65536, e.size() - p);
            FlashBytes z(compressBound(n));
            uLongf k = z.size();
            compress(z.data(), &k, &e[p], n);
            if (k < n) { data.insert(data.end(), z.begin(), z.begin() + k); be(sizes, k, 2); }
            else { data.insert(data.end(), &e[p], &e[p] + n); be(sizes, n % 65536, 2); }
        }
    }
    FlashBytes out = { 'P', 'S', 'A', 'R', 0, 1, 0, 4, 'z', 'l', 'i', 'b' };
    be(out, toc, 4); be(out, 30, 4); be(out, entries.size(), 4); be(out, 65536, 4); be(out, 0, 4);
    for (const FlashBytes* b : { &rows, &sizes, &data }) out.insert(out.end(), b->begin(), b->end());
    return out;
}

/* Entry i, read the way the format says, not with FlashArchive's reader. */
static FlashBytes unpack(const FlashBytes& a, int i)
{
    const uint8_t* r = &a[32 + 30 * i];
    const uint8_t* size = &a[32 + 30 * flash_be(&a[20], 4) + 2 * flash_be(r + 16, 4)];
    const uint64_t len = flash_be(r + 20, 5);
    uint64_t at = flash_be(r + 25, 5);
    FlashBytes out;
    for (; out.size() < len; size += 2) {
        const size_t n = flash_be(size, 2) ? flash_be(size, 2) : 65536;
        FlashBytes b(65536);
        uLongf k = b.size();
        if (at + n > a.size()) return {};
        if (uncompress(b.data(), &k, &a[at], n) == Z_OK) out.insert(out.end(), b.begin(), b.begin() + k);
        else out.insert(out.end(), &a[at], &a[at] + n);
        at += n;
    }
    return out;
}

static std::string refusal(const std::string& path, const std::function<void(FlashBytes&)>& edit)
{
    FILE* f = fopen(path.c_str(), "rb");
    std::string what;
    try { FlashArchive().build(f, "allweapons.default.core", edit); } catch (const std::exception& e) { what = e.what(); }
    fclose(f);
    return what;
}

int main(int, char** argv)
{
    const std::string dir = argv[1], path = dir + "/a.psarc";
    const char list[] = "/a/first.bin\n/Cores/AllWeapons.Default.core\n/z/last.bin";
    std::vector<FlashBytes> e = { FlashBytes(list, list + sizeof list - 1), noise(200000, 1), noise(150000, 2), noise(300001, 3) };
    const FlashBytes original = archive(e);
    save(path, original);

    for (size_t grow : { (size_t)0, (size_t)10, (size_t)46608, (size_t)400000 }) {   /* 46608: up to a whole block */
        FlashBytes changed = e[2];
        const FlashBytes more = noise(grow, 9);
        changed.insert(changed.begin() + 777, more.begin(), more.end());
        changed[5] ^= 1;
        FILE* f = fopen(path.c_str(), "rb");
        FlashArchive a;
        a.build(f, "allweapons.default.core", [&](FlashBytes& b) { if (b == e[2]) b = changed; });
        FlashBytes all(a.size + 100);
        const size_t n = a.read(f, 0, all.data(), all.size());
        all.resize(n);
        printf("grown by %zu\n", grow);
        EXPECT(n == a.size, "a read past the end stops at the end");
        EXPECT(unpack(all, 0) == e[0] && unpack(all, 1) == e[1] && unpack(all, 3) == e[3], "the other entries are as before");
        EXPECT(unpack(all, 2) == changed, "the changed entry reads back");
        bool same = true;
        for (size_t p = 0; p < n; p += 997) {
            uint8_t b[4001];
            const size_t k = a.read(f, p, b, sizeof b);
            same = same && k == std::min(sizeof b, n - p) && !memcmp(b, &all[p], k);
        }
        EXPECT(same, "reads at any place give the same bytes");
        EXPECT(a.read(f, a.size, all.data(), 1) == 0, "nothing at the end");
        fclose(f);
    }
    {   /* small patches in two entries, then a third one that grows */
        std::vector<FlashBytes> want = e;
        for (size_t p : { (size_t)70000, (size_t)199999 }) want[1][p] ^= 0xFF;
        want[3][300000] ^= 0xFF;   /* the short last block */
        want[2].insert(want[2].begin(), 90000, 7);
        auto change = [&](int i, size_t p) { return FlashArchive::Patch{ p, { e[i][p] }, { want[i][p] } }; };
        FILE* f = fopen(path.c_str(), "rb");
        FlashArchive a;
        a.open(f);
        for (size_t p : { (size_t)0, (size_t)65530, (size_t)199000 })
            EXPECT(a.part(f, "first.bin", p, 1000) == FlashBytes(e[1].begin() + p, e[1].begin() + p + 1000), "a part of an entry");
        EXPECT(a.part(f, "first.bin", 65000, 70000) == FlashBytes(e[1].begin() + 65000, e[1].begin() + 135000), "a part over three blocks");
        a.patch(f, "first.bin", { change(1, 70000), change(1, 199999) });
        a.patch(f, "last.bin", { change(3, 300000) });
        a.edit(f, "allweapons.default.core", [&](FlashBytes& b) { b = want[2]; });
        FlashBytes all(a.size);
        printf("patched\n");
        EXPECT(a.read(f, 0, all.data(), all.size()) == all.size(), "the whole view reads");
        for (int i = 0; i < 4; i++) EXPECT(unpack(all, i) == want[i], "an entry of the patched archive");
        bool same = true;
        for (size_t p = 0; p < all.size(); p += 997) {
            uint8_t b[70001];
            const size_t k = a.read(f, p, b, sizeof b);
            same = same && k == std::min(sizeof b, all.size() - p) && !memcmp(b, &all[p], k);
        }
        EXPECT(same, "reads across its pieces give the same bytes");
        auto refused = [&](FlashArchive::Patch p) {
            FlashArchive b;
            b.open(f);
            try { b.patch(f, "first.bin", { p }); } catch (const std::exception& x) { return std::string(x.what()); }
            return std::string();
        };
        EXPECT(refused({ 5, { (uint8_t)(e[1][5] ^ 1) }, { 0 } }) == "unexpected content", "a patch on other content is refused");
        EXPECT(refused({ 200000, { 0 }, { 0 } }) == "a patch does not fit", "a patch past the end is refused");
        EXPECT(refused({ 65535, { 0, 0 }, { 0, 0 } }) == "a patch does not fit", "a patch across blocks is refused");
        EXPECT(flash_ps2_normal(-1) == -1 && flash_ps2_normal(1) == (float)(116 / 124.0) && flash_ps2_normal(0) == (float)(-4 / 124.0) &&
               flash_ps2_normal(-0.56354f) == (float)(-68 / 124.0), "normals as the PS2 stores them");
        std::string what;
        try { kz_glow_patches(a, f); } catch (const std::exception& x) { what = x.what(); }
        EXPECT(what == "the entry is missing", "the glow patches refuse an archive without their files");
        what.clear();
        try { kz_impact_patches(a, f); } catch (const std::exception& x) { what = x.what(); }
        EXPECT(what == "the entry is missing", "the spark patch refuses an archive without its file");
        what.clear();
        try { kz_fog_patches(a, f); } catch (const std::exception& x) { what = x.what(); }
        EXPECT(what == "the entry is missing", "the fog patch refuses an archive without its file");
        fclose(f);
    }
    {   /* fields of a piece known by its hash; the piece is made up */
        const FlashBytes piece = { 0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07 };
        const char* sha = "8a851ff82ee7048ad09ec3847f1ddf44944104d2cbd17ef4e3db22c6785a0d45";
        EXPECT(flash_with_fields(piece, sha, { { 0, 21, 1, 1 }, { 1, 8, 5, 0xFF } }) ==
               FlashBytes({ 0x00, 0x21, 0x02, 0x03, 0x04, 0x05, 0x1F, 0x07 }), "only the named bits change");
        EXPECT(flash_with_fields(piece, sha, { { 1, 0, 32, 0xA1B2C3D4 } }) ==
               FlashBytes({ 0x00, 0x01, 0x02, 0x03, 0xA1, 0xB2, 0xC3, 0xD4 }), "a field can be a whole word");
        for (auto to : { flash_facing_ps2, flash_normal_as_is }) {
            std::string what;
            try { to(FlashBytes(16)); } catch (const std::exception& x) { what = x.what(); }
            EXPECT(what == "unexpected content", "an instruction with another hash is refused");
        }
    }
    FILE* f = fopen(path.c_str(), "rb");
    FlashBytes now(original.size() + 1);
    now.resize(fread(now.data(), 1, now.size(), f));
    fclose(f);
    EXPECT(now == original, "the player's file is as it was");

    auto nothing = [](FlashBytes&) {};
    EXPECT(refusal(path, FlashCore::edit) == "unsupported AllWeapons.Default.core", "an unknown core is refused");
    std::vector<FlashBytes> other = e;
    other[0][10] = 'X'; other[0][25] = 'X';
    save(path, archive(other));
    EXPECT(refusal(path, nothing) == "the entry is missing", "an archive without the entry is refused");
    FlashBytes cut = original;
    cut.resize(flash_be(&original[32 + 60 + 25], 5) + 100);
    save(path, cut);
    EXPECT(!refusal(path, nothing).empty(), "a cut archive is refused");
    cut.resize(20);
    save(path, cut);
    EXPECT(!refusal(path, nothing).empty(), "a cut header is refused");
    cut = original;
    cut[0] = 'X';
    save(path, cut);
    EXPECT(refusal(path, nothing) == "unsupported archive", "another format is refused");
    return fails != 0;
}
