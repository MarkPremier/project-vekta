/* The Vulkan backend's disk caches (patch 2099, rsx_vk_disk_cache.h): the folder on Windows, where no HOME is set
 * (before the patch both caches were off there), a cache file replaced over an existing one (rename() fails on
 * Windows then), and the pipelines.bin header check. Built for Linux by test_vk_disk_cache.sh and for Windows by
 * tools/wine-host-tests.sh. Writes only in its own temporary folder.
 * Since 2113: pipelines.list cleaned at start (a torn tail cut, so nothing appended after it is lost; repeats, other
 * versions and records without their SPIR-V dropped; a clean list left alone) and the SPIR-V files no listed pipeline
 * uses removed after 30 days.
 * Since 2122: a nested cache folder not yet there is made, parents included, and pipelines.list is written in it
 * (one mkdir made only the last folder, so every run on a tester's Windows stayed cold); a file in the way fails. */
#include "rsx_vk_disk_cache.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <utime.h>

static int fails;
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); fails++; } } while (0)

static void put(const char* path, const char* text)
{
    FILE* f = fopen(path, "wb");
    if (!f) { fprintf(stderr, "FAIL: cannot write %s\n", path); exit(1); }
    fputs(text, f);
    fclose(f);
}

/* pipelines.list records as the backend writes them: version, then u32s, the two SPIR-V keys at bytes 32 and 40 */
#define RS 192u
static const uint32_t WANT[4] = { 0x5453494Cu, 0x504C0007u, RS, 0x1234u };
static void rec(uint8_t* r, uint32_t ver, uint32_t id, uint64_t vs, uint64_t ps)
{
    memset(r, 0, RS);
    memcpy(r, &ver, 4);
    memcpy(r + 8, &id, 4);
    memcpy(r + 32, &vs, 8);
    memcpy(r + 40, &ps, 8);
}

static void touch(const char* dir, uint64_t h, time_t mtime)
{
    char p[600];
    snprintf(p, sizeof p, "%s/%016llx.spv", dir, (unsigned long long)h);
    put(p, "spv");
    struct utimbuf t = { mtime, mtime };
    if (utime(p, &t) != 0) { fprintf(stderr, "FAIL: cannot set the time of %s\n", p); exit(1); }
}

static int exists(const char* dir, const char* name)
{
    char p[600];
    snprintf(p, sizeof p, "%s/%s", dir, name);
    FILE* f = fopen(p, "rb");
    if (f) fclose(f);
    return f != NULL;
}

static void plist_tests(const char* dir)
{
    const time_t now = time(NULL), old = now - 40 * 86400;
    /* the SPIR-V files: 0x100..0x1FF are listed; 0xA1 old and unlisted, 0xA2 new and unlisted */
    for (uint64_t h = 0x100; h < 0x200; h++) touch(dir, h, old);
    touch(dir, 0xA1, old);
    touch(dir, 0xA2, now);
    char other[600];
    snprintf(other, sizeof other, "%s/pipelines.bin", dir);
    put(other, "x");
    snprintf(other, sizeof other, "%s/0123456789ABCDEF.spv", dir);   /* not a name the backend writes */
    put(other, "x");
    size_t nspv = 0;
    rsx_vk_spv_file* spv = rsx_vk_spv_list(dir, &nspv);
    CHECK(spv && nspv == 258);
    CHECK(rsx_vk_spv_has(spv, nspv, 0x1FF) && rsx_vk_spv_has(spv, nspv, 0xA2) && !rsx_vk_spv_has(spv, nspv, 0x200));

    /* the torn list seen in the game: 150 records and 100 bytes of a 151st */
    const size_t cap = 16 + 400 * RS;
    uint8_t* b = (uint8_t*)calloc(1, cap);
    uint8_t* want = (uint8_t*)calloc(1, cap);
    memcpy(b, WANT, 16);
    for (uint32_t i = 0; i < 151; i++) rec(b + 16 + i * RS, WANT[1], i, 0x100 + i % 128, 0x180 + i % 128);
    memcpy(want, b, 16 + 150 * RS);
    int changed = 0;
    size_t n = rsx_vk_plist_clean(b, 16 + 150 * RS + 100, WANT, spv, nspv, &changed);
    CHECK(changed && n == 16 + 150 * RS && !memcmp(b, want, n));
    /* what the next run appends after the cut is read back whole: 150 + 84, none lost */
    for (uint32_t i = 0; i < 84; i++) rec(b + n + i * RS, WANT[1], 1000 + i, 0x100, 0x101);
    n += 84 * RS;
    memcpy(want, b, n);
    size_t m = rsx_vk_plist_clean(b, n, WANT, spv, nspv, &changed);
    CHECK(!changed && m == n && m == 16 + 234 * RS && !memcmp(b, want, n));   /* a clean list is not rewritten */

    /* a repeat, another version and a record without its SPIR-V go; the order of the rest stays */
    rec(b + 16, WANT[1], 7, 0x100, 0x101);
    rec(b + 16 + RS, 0x504C0006u, 8, 0x100, 0x101);
    rec(b + 16 + 2 * RS, WANT[1], 7, 0x100, 0x101);
    rec(b + 16 + 3 * RS, WANT[1], 9, 0x100, 0x200);
    rec(b + 16 + 4 * RS, WANT[1], 10, 0x1FF, 0x100);
    m = rsx_vk_plist_clean(b, 16 + 5 * RS, WANT, spv, nspv, &changed);
    uint32_t id0 = 0, id1 = 0;
    memcpy(&id0, b + 16 + 8, 4);
    memcpy(&id1, b + 16 + RS + 8, 4);
    CHECK(changed && m == 16 + 2 * RS && id0 == 7 && id1 == 10);
    /* no SPIR-V file found (or the folder not read): the records are kept, not all dropped */
    rec(b + 16, WANT[1], 7, 0x100, 0x200);
    rec(b + 16 + RS, WANT[1], 8, 0x900, 0x901);
    CHECK(rsx_vk_plist_clean(b, 16 + 2 * RS, WANT, NULL, 0, &changed) == 16 + 2 * RS && !changed);

    /* another translator's header, a torn header, no file: the list starts over */
    memcpy(b, WANT, 16);
    b[12] ^= 1;
    CHECK(rsx_vk_plist_clean(b, 16 + RS, WANT, spv, nspv, &changed) == 16 && changed && !memcmp(b, WANT, 16));
    CHECK(rsx_vk_plist_clean(b, 10, WANT, spv, nspv, &changed) == 16 && changed && !memcmp(b, WANT, 16));
    CHECK(rsx_vk_plist_clean(b, 0, WANT, spv, nspv, &changed) == 16 && changed);

    /* the sweep: only old SPIR-V files no record names */
    memcpy(b, WANT, 16);
    for (uint32_t i = 0; i < 128; i++) rec(b + 16 + i * RS, WANT[1], i, 0x100 + i, 0x180 + i);
    CHECK(rsx_vk_spv_sweep(dir, spv, nspv, b, 16 + 128 * RS, RS, (int64_t)now, RSX_VK_SPV_MAX_AGE) == 1);
    CHECK(!exists(dir, "00000000000000a1.spv") && exists(dir, "00000000000000a2.spv"));
    CHECK(exists(dir, "0000000000000100.spv") && exists(dir, "00000000000001ff.spv"));
    CHECK(exists(dir, "pipelines.bin") && exists(dir, "0123456789ABCDEF.spv"));
    /* a list that names nothing (just started over) still keeps the new files */
    CHECK(rsx_vk_spv_sweep(dir, spv, nspv, b, 16, RS, (int64_t)now, RSX_VK_SPV_MAX_AGE) == 256);   /* 0xA1 was removed above */
    CHECK(exists(dir, "00000000000000a2.spv"));
    free(spv); free(b); free(want);
}

int main(int argc, char** argv)
{
    char d[512], p[512];
    /* Windows: no HOME, LOCALAPPDATA set (what a player's Windows has) */
    CHECK(rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 1, NULL, NULL, "D:\\LocalAppData"));
    CHECK(strcmp(d, "D:\\LocalAppData/ps3recomp-vk") == 0 && p[0] == 0);
    CHECK(rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 1, "", NULL, "L") && strcmp(d, "L/ps3recomp-vk") == 0);
    /* the port's folder ($PS3RECOMP_VK_CACHE) wins everywhere; "0" is off */
    CHECK(rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 1, "work/vk-cache", "/h", "L") && strcmp(d, "work/vk-cache") == 0);
    CHECK(!rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 1, "0", "/h", "L"));
    CHECK(!rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 0, "0", "/h", NULL));
    /* Linux as before: ~/.cache/ps3recomp-vk, ~/.cache made first; LOCALAPPDATA ignored */
    CHECK(rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 0, NULL, "/h", "L"));
    CHECK(strcmp(d, "/h/.cache/ps3recomp-vk") == 0 && strcmp(p, "/h/.cache") == 0);
    CHECK(!rsx_vk_cache_dir_pick(d, sizeof d, p, sizeof p, 0, NULL, NULL, NULL));

    /* a save over an existing file replaces it */
    const char* dir = argc > 1 ? argv[1] : ".";
    char a[600], b[600];
    snprintf(a, sizeof a, "%s/pipelines.bin.tmp", dir);
    snprintf(b, sizeof b, "%s/pipelines.bin", dir);
    put(b, "old");
    put(a, "new");
    CHECK(rsx_vk_replace_file(a, b) == 0);
    char got[8] = "";
    FILE* f = fopen(b, "rb");
    CHECK(f != NULL);
    if (f) { got[fread(got, 1, sizeof got - 1, f)] = 0; fclose(f); }
    CHECK(strcmp(got, "new") == 0);
    f = fopen(a, "rb");
    CHECK(f == NULL);
    if (f) fclose(f);
    remove(b);

    /* pipelines.bin header: VkPipelineCacheHeaderVersionOne, least significant byte first */
    uint8_t uuid[16], h[48] = {0};
    for (int i = 0; i < 16; i++) uuid[i] = (uint8_t)(0xA0 + i);
    h[0] = 32; h[4] = 1;
    h[8] = 0x02; h[9] = 0x10;              /* vendor 0x1002 */
    h[12] = 0xBF; h[13] = 0x73;            /* device 0x73BF */
    memcpy(h + 16, uuid, 16);
    CHECK(rsx_vk_pcache_header_ok(h, sizeof h, 0x1002, 0x73BF, uuid));
    CHECK(rsx_vk_pcache_header_ok(h, 32, 0x1002, 0x73BF, uuid));
    CHECK(!rsx_vk_pcache_header_ok(h, 31, 0x1002, 0x73BF, uuid));          /* torn */
    CHECK(!rsx_vk_pcache_header_ok(NULL, 0, 0x1002, 0x73BF, uuid));
    CHECK(!rsx_vk_pcache_header_ok(h, sizeof h, 0x10DE, 0x73BF, uuid));    /* another vendor */
    CHECK(!rsx_vk_pcache_header_ok(h, sizeof h, 0x1002, 0x73DF, uuid));    /* another device */
    uuid[15] ^= 1;
    CHECK(!rsx_vk_pcache_header_ok(h, sizeof h, 0x1002, 0x73BF, uuid));    /* another driver */
    uuid[15] ^= 1;
    h[4] = 2;
    CHECK(!rsx_vk_pcache_header_ok(h, sizeof h, 0x1002, 0x73BF, uuid));    /* another header version */
    h[4] = 1; h[0] = 64;
    CHECK(!rsx_vk_pcache_header_ok(h, sizeof h, 0x1002, 0x73BF, uuid));    /* header longer than the file */
    memset(h, 0xFF, sizeof h);
    CHECK(!rsx_vk_pcache_header_ok(h, sizeof h, 0x1002, 0x73BF, uuid));    /* garbage */

    /* (2122) a missing nested folder is made, parents included, and the list is written in it */
    char nest[600], lst[700], lt[720];
    snprintf(nest, sizeof nest, "%s/vk/a/b/", dir);
    CHECK(rsx_vk_mkdirs(nest) == 0);
    CHECK(rsx_vk_mkdirs(nest) == 0);                       /* already there */
    snprintf(lst, sizeof lst, "%s/vk/a/b/pipelines.list", dir);
    snprintf(lt, sizeof lt, "%s.tmp", lst);
    put(lt, "LIST");
    CHECK(rsx_vk_replace_file(lt, lst) == 0);
    f = fopen(lst, "rb");
    CHECK(f != NULL);
    if (f) fclose(f);
#ifdef _WIN32
    snprintf(nest, sizeof nest, "%s\\vk\\w\\x", dir);   /* Windows separators */
    CHECK(rsx_vk_mkdirs(nest) == 0);
#endif
    snprintf(nest, sizeof nest, "%s/vk/a/b/pipelines.list/c", dir);
    CHECK(rsx_vk_mkdirs(nest) != 0);                       /* a file in the way */
    CHECK(rsx_vk_mkdirs("") != 0);

    plist_tests(dir);

    printf("test_vk_disk_cache: %s\n", fails ? "FAIL" : "ok");
    return fails ? 1 : 0;
}
