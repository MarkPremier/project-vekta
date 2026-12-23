/*
 * ENHANCEMENT: PS2 Style muzzle flashes and glows without a second archive. The game reads data_ps3.psarc through
 * cellFs; ps3recomp patch 4025 lets the port answer those reads. FlashArchive is the player's archive with some entries
 * changed:
 *
 *   the header and its tables    from memory (the changed entries' new sizes and places, more block sizes)
 *   every other entry            from the player's file, moved by what the tables grew
 *   the changed entries          past the end of the file: changed blocks from memory, the others from the player's file
 *
 * Nothing is written to disk and the player's file is only read. Header only: tools/tests/test_flash_archive.cpp.
 */
#ifndef KZ_FLASH_ARCHIVE_H
#define KZ_FLASH_ARCHIVE_H
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <zlib.h>
#include <algorithm>
#include <functional>
#include <stdexcept>
#include <string>
#include <vector>

typedef std::vector<uint8_t> FlashBytes;

static inline void flash_require(bool ok, const char* what) { if (!ok) throw std::runtime_error(what); }
static inline uint64_t flash_be(const uint8_t* p, int n) { uint64_t v = 0; while (n--) v = v << 8 | *p++; return v; }
static inline void flash_put(uint8_t* p, uint64_t v, int n) { while (n--) { p[n] = (uint8_t)v; v >>= 8; } }

/* One axis of a normal as a static mesh of the PS2 game has it: five bits, cut towards zero, that its vertex program
 * reads as n * 8 / 124 - 1. So 1 is 0.94, 0 is -0.03 and -1 stays. */
static inline float flash_ps2_normal(float n) { return (float)((15 + (int)(15 * n)) * 8 / 124.0 - 1); }

class FlashArchive {
public:
    uint64_t size = 0;

    /* Changed bytes of an entry, for patch(): `was` must be there. */
    struct Patch { uint64_t at; std::vector<uint8_t> was, now; };

    /* Reads the archive's tables. Then any edit() and patch(), each for another entry. All throw std::exception. */
    void open(FILE* f)
    {
        flash_require(seek(f, 0, SEEK_END), "unreadable archive");
        file_size = tell(f);
        uint8_t h[32];
        flash_require(read_at(f, 0, h, 32) == 32, "short archive");
        const uint64_t toc = flash_be(h + 12, 4);
        count = (uint32_t)flash_be(h + 20, 4);
        flash_require(!memcmp(h, "PSAR", 4) && !memcmp(h + 8, "zlib", 4) && flash_be(h + 16, 4) == ROW &&
                      flash_be(h + 24, 4) == BLOCK && count >= 2 && count < (1u << 20) &&
                      32 + ROW * (uint64_t)count <= toc && toc <= file_size && toc <= (64u << 20), "unsupported archive");
        header.resize(toc);
        flash_require(read_at(f, 0, header.data(), toc) == toc, "short archive");
        names = entry(f, 0);
        for (uint8_t& c : names) c = c == '\\' ? '/' : (c >= 'A' && c <= 'Z') ? (uint8_t)(c + 32) : c;
        size = file_size;
    }

    /* Opens the entry whose file name is `name` (lower case) and lets change() edit it. */
    void edit(FILE* f, const std::string& name, const std::function<void(FlashBytes&)>& change)
    {
        const uint32_t hit = find(name);
        FlashBytes data = entry(f, hit);
        const size_t before = blocks(data.size());
        change(data);
        const size_t after = blocks(data.size()), extra = after - before;
        flash_require(after >= before && data.size() < (512u << 20), "the entry shrank");

        /* More blocks need more size records: they go behind the entry's own, and everything after them moves. */
        const uint32_t first = (uint32_t)flash_be(row(hit) + 16, 4);
        header.insert(header.begin() + sizes() + 2 * (first + before), 2 * extra, 0);
        shift += 2 * extra;
        flash_put(&header[12], header.size(), 4);
        for (uint32_t i = 0; i < count; i++) {
            const uint32_t index = (uint32_t)flash_be(row(i) + 16, 4);
            if (index >= first + before) flash_put(row(i) + 16, index + extra, 4);
            flash_put(row(i) + 25, flash_be(row(i) + 25, 5) + 2 * extra, 5);
        }
        size += 2 * extra;
        flash_put(row(hit) + 20, data.size(), 5);
        flash_put(row(hit) + 25, size, 5);
        for (size_t b = 0; b < after; b++) {
            const size_t at = b * BLOCK, n = std::min<size_t>(BLOCK, data.size() - at);
            store(&data[at], n, &header[sizes() + 2 * (first + b)]);
        }
    }

    /* n bytes at `at` of an entry that is not changed yet. */
    FlashBytes part(FILE* f, const std::string& name, uint64_t at, size_t n)
    {
        const uint32_t hit = find(name);
        const uint64_t length = flash_be(row(hit) + 20, 5);
        const uint32_t first = (uint32_t)flash_be(row(hit) + 16, 4);
        uint64_t from = flash_be(row(hit) + 25, 5) - shift;
        flash_require(at + n <= length, "a part past the end");
        FlashBytes out;
        for (uint64_t b = 0; b * BLOCK < at + n; b++) {
            const size_t size = stored(&header.at(sizes() + 2 * (first + b)));
            if ((b + 1) * BLOCK > at) {
                const FlashBytes data = block(f, from, size, std::min<uint64_t>(BLOCK, length - b * BLOCK));
                out.insert(out.end(), data.begin() + (at > b * BLOCK ? at - b * BLOCK : 0), data.begin() + std::min<uint64_t>(data.size(), at + n - b * BLOCK));
            }
            from += size;
        }
        return out;
    }

    /* Changes a few bytes: only their blocks are unpacked, the entry's others still come from the file. */
    void patch(FILE* f, const std::string& name, const std::vector<Patch>& patches)
    {
        const uint32_t hit = find(name);
        const uint64_t length = flash_be(row(hit) + 20, 5);
        const uint32_t first = (uint32_t)flash_be(row(hit) + 16, 4);
        uint64_t from = flash_be(row(hit) + 25, 5) - shift;
        flash_put(row(hit) + 25, size, 5);
        for (const Patch& p : patches)
            flash_require(p.was.size() == p.now.size() && p.at + p.was.size() <= length && p.at % BLOCK + p.was.size() <= BLOCK, "a patch does not fit");
        for (uint64_t at = 0; at < length; at += BLOCK) {
            uint8_t* rec = &header.at(sizes() + 2 * (first + at / BLOCK));
            const size_t want = std::min<uint64_t>(BLOCK, length - at), n = stored(rec);
            FlashBytes data;
            for (const Patch& p : patches)
                if (p.at / BLOCK == at / BLOCK) {
                    if (data.empty()) data = block(f, from, n, want);
                    flash_require(std::equal(p.was.begin(), p.was.end(), data.begin() + p.at % BLOCK), "unexpected content");
                    std::copy(p.now.begin(), p.now.end(), data.begin() + p.at % BLOCK);
                }
            if (!data.empty()) store(data.data(), want, rec);
            else append(false, from, n);
            from += n;
        }
    }

    void build(FILE* f, const std::string& name, const std::function<void(FlashBytes&)>& change) { open(f); edit(f, name, change); }

    /* n bytes at pos, fewer at the end. Moves f. */
    size_t read(FILE* f, uint64_t pos, void* out, size_t n) const
    {
        uint8_t* d = (uint8_t*)out;
        size_t done = 0;
        while (done < n && pos < size) {
            size_t k = n - done;
            if (pos < header.size()) {
                k = std::min<uint64_t>(k, header.size() - pos);
                memcpy(d + done, &header[pos], k);
            } else if (pos < file_size + shift) {
                k = std::min<uint64_t>(k, file_size + shift - pos);
                const size_t got = read_at(f, pos - shift, d + done, k);
                if (got < k) return done + got;
            } else {
                const uint64_t p = pos - file_size - shift;
                const Piece& e = *(std::upper_bound(pieces.begin(), pieces.end(), p, [](uint64_t v, const Piece& x) { return v < x.at; }) - 1);
                k = std::min<uint64_t>(k, e.at + e.size - p);
                if (e.memory) memcpy(d + done, &tail[e.from + p - e.at], k);
                else {
                    const size_t got = read_at(f, e.from + p - e.at, d + done, k);
                    if (got < k) return done + got;
                }
            }
            done += k;
            pos += k;
        }
        return done;
    }

private:
    enum { ROW = 30, BLOCK = 65536 };
    struct Piece { uint64_t at, size, from; bool memory; };   /* what follows the file's end: from `tail` or the file */
    FlashBytes header, tail, names;
    std::vector<Piece> pieces;
    uint64_t file_size = 0, shift = 0;
    uint32_t count = 0;

    static size_t blocks(size_t n) { return (n + BLOCK - 1) / BLOCK; }
    size_t sizes() const { return 32 + ROW * (size_t)count; }
    uint8_t* row(uint32_t i) { return &header[32 + ROW * (size_t)i]; }
    static size_t stored(const uint8_t* rec) { const size_t n = flash_be(rec, 2); return n ? n : (size_t)BLOCK; }

    uint32_t find(const std::string& name) const
    {
        uint32_t hit = 0, line = 1;
        for (size_t a = 0; a < names.size(); line++) {
            const size_t b = std::find(names.begin() + a, names.end(), '\n') - names.begin();
            std::string s(names.begin() + a, names.begin() + b);
            while (!s.empty() && s.back() == '\r') s.pop_back();
            if (s.substr(s.rfind('/') + 1) == name) { flash_require(!hit, "the entry is there twice"); hit = line; }
            a = b + 1;
        }
        flash_require(hit && hit < count, "the entry is missing");
        return hit;
    }

    void append(bool memory, uint64_t from, uint64_t n)
    {
        const uint64_t at = size - file_size - shift;
        if (!pieces.empty() && pieces.back().memory == memory && pieces.back().from + pieces.back().size == from) pieces.back().size += n;
        else pieces.push_back(Piece{ at, n, from, memory });
        size += n;
    }

    /* A whole block is stored as it is (size 0). A short last one is compressed, as in the game's own entries. */
    void store(const uint8_t* data, size_t n, uint8_t* rec)
    {
        const size_t from = tail.size();
        uLongf z = 0;
        if (n < BLOCK) {
            tail.resize(from + compressBound((uLong)n));
            z = (uLongf)(tail.size() - from);
            flash_require(compress(&tail[from], &z, data, (uLong)n) == Z_OK, "zlib failed");
        }
        if (z && z < n) tail.resize(from + z);
        else { tail.resize(from); tail.insert(tail.end(), data, data + n); }
        flash_put(rec, (tail.size() - from) % BLOCK, 2);
        append(true, from, tail.size() - from);
    }
#ifdef _WIN32
    static bool seek(FILE* f, uint64_t p, int w) { return _fseeki64(f, (long long)p, w) == 0; }
    static uint64_t tell(FILE* f) { return (uint64_t)_ftelli64(f); }
#else
    static bool seek(FILE* f, uint64_t p, int w) { return fseeko(f, (off_t)p, w) == 0; }
    static uint64_t tell(FILE* f) { return (uint64_t)ftello(f); }
#endif
    static size_t read_at(FILE* f, uint64_t p, void* d, size_t n) { return seek(f, p, SEEK_SET) ? fread(d, 1, n, f) : 0; }

    static FlashBytes block(FILE* f, uint64_t at, size_t n, size_t want)
    {
        FlashBytes in(n), out(want);
        flash_require(read_at(f, at, in.data(), n) == n, "short archive block");
        uLongf got = (uLongf)want;
        if (uncompress(out.data(), &got, in.data(), (uLong)n) == Z_OK && got == want) return out;
        flash_require(n == want, "bad archive block");   /* a stored block */
        return in;
    }

    FlashBytes entry(FILE* f, uint32_t i)
    {
        size_t index = flash_be(row(i) + 16, 4);
        const uint64_t length = flash_be(row(i) + 20, 5);
        uint64_t at = flash_be(row(i) + 25, 5) - shift;
        flash_require(length <= (512u << 20), "unexpected entry size");
        FlashBytes out;
        out.reserve(length);
        for (; out.size() < length; index++) {
            const size_t rec = sizes() + 2 * index;
            flash_require(rec + 2 <= header.size(), "bad archive table");
            const FlashBytes b = block(f, at, stored(&header[rec]), std::min<size_t>(BLOCK, length - out.size()));
            out.insert(out.end(), b.begin(), b.end());
            at += stored(&header[rec]);
        }
        return out;
    }
};
#endif
