/* ps3recomp patch 4025: with ppu_fs_set_view_hook, the guest's cellFs calls on a file opened for reading see the host's
 * view of it (other bytes, another size); other files, and a run without a hook, see the file on disk. */
#include "ppu_fs.cpp"   /* the handlers are private to it */
#include <map>
#include <string>

static std::map<std::string, void (*)(ppu_context*)> s_calls;
static uint8_t s_mem[0x20000];
extern "C" {
uint8_t* vm_base = s_mem;
uint32_t ppu_vm_size = sizeof s_mem;
void ps3_hle_register_ctx(uint32_t, const char* name, void (*fn)(ppu_context*)) { s_calls[name] = fn; }
void vm_write32(uint64_t a, uint32_t v) { v = __builtin_bswap32(v); memcpy(s_mem + a, &v, 4); }
void vm_write64(uint64_t a, uint64_t v) { v = __builtin_bswap64(v); memcpy(s_mem + a, &v, 8); }
void ydkj_host_bt(const char*) {}
void ppu_guest_caller(char* out, size_t n) { if (n) *out = 0; }
void ps3_vfs_ps3game_fallback(char*, size_t) {}
const char* edat_resolve(const char* p, char*, size_t) { return p; }
}
ps3_guest_caller_fn g_ps3_guest_caller;
void ps3_dev_flash_path(char*, size_t, const char*, const char*) {}

enum { PATH = 0x100, OUT = 0x400, BUF = 0x1000 };
static uint64_t be64(uint32_t a) { uint64_t v; memcpy(&v, s_mem + a, 8); return __builtin_bswap64(v); }
static uint32_t be32(uint32_t a) { uint32_t v; memcpy(&v, s_mem + a, 4); return __builtin_bswap32(v); }
static int64_t call(const char* name, uint64_t a = 0, uint64_t b = 0, uint64_t c = 0, uint64_t d = 0, uint64_t e = 0)
{
    ppu_context x = {};
    x.gpr[3] = a; x.gpr[4] = b; x.gpr[5] = c; x.gpr[6] = d; x.gpr[7] = e;
    s_calls.at(name)(&x);
    return (int64_t)x.gpr[3];
}
static uint32_t open_guest(const char* path) { strcpy((char*)s_mem + PATH, path); return call("cellFsOpen", PATH, 0, OUT) ? 0 : be32(OUT); }
static std::string read_guest(uint32_t fd, uint64_t n)
{
    call("cellFsRead", fd, BUF, n, OUT);
    return std::string((char*)s_mem + BUF, be64(OUT));
}

/* The file's bytes, then "TAIL". */
static size_t view_read(const ppu_fs_view* v, FILE* f, uint64_t pos, void* dst, size_t n)
{
    size_t k = 0;
    for (; k < n; k++, pos++) {
        int c = pos >= 10 ? "TAIL"[pos - 10] : (fseek(f, (long)pos, SEEK_SET), fgetc(f));
        ((char*)dst)[k] = (char)c;
    }
    return k;
}
static const ppu_fs_view s_view = { 14, view_read };
static const ppu_fs_view* hook(const char* guest, const char*) { return strstr(guest, "changed") ? &s_view : nullptr; }

static int fails;
#define EXPECT(c, what) do { if (c) printf("ok   %s\n", what); else { fprintf(stderr, "FAIL: %s\n", what); fails++; } } while (0)

int main(int, char** argv)
{
    ppu_vfs_root = argv[1];
    setenv("PS3_HDD0_ROOT", argv[1], 1);
    for (const char* n : { "/changed.bin", "/plain.bin" }) {
        FILE* f = fopen((std::string(argv[1]) + n).c_str(), "wb");
        fputs("0123456789", f);
        fclose(f);
    }
    ppu_fs_register();
    uint32_t fd = open_guest("/dev_hdd0/changed.bin");
    EXPECT(fd && read_guest(fd, 100) == "0123456789", "no hook: the file on disk");
    call("cellFsClose", fd);

    ppu_fs_set_view_hook(hook);
    fd = open_guest("/dev_hdd0/changed.bin");
    EXPECT(read_guest(fd, 8) == "01234567" && read_guest(fd, 4) == "89TA" && read_guest(fd, 9) == "IL" && read_guest(fd, 9) == "",
           "reads follow each other through the view, to its end");
    EXPECT(!call("cellFsLseek", fd, (uint64_t)-3, 2, OUT) && be64(OUT) == 11 && read_guest(fd, 9) == "AIL", "a seek from the end uses the view's size");
    EXPECT(!call("cellFsLseek", fd, 12, 0, OUT) && be64(OUT) == 12 && read_guest(fd, 1) == "I", "a seek past the file's end");
    EXPECT(!call("cellFsReadWithOffset", fd, 9, BUF, 3, OUT) && be64(OUT) == 3 && !memcmp(s_mem + BUF, "9TA", 3) && read_guest(fd, 1) == "L",
           "a read with an offset leaves the position");
    EXPECT(!call("cellFsFstat", fd, OUT) && be64(OUT + 0x24) == 14, "cellFsFstat gives the view's size");
    strcpy((char*)s_mem + PATH, "/dev_hdd0/changed.bin");
    EXPECT(!call("cellFsStat", PATH, OUT) && be64(OUT + 0x24) == 14, "cellFsStat too");
    const uint32_t other = open_guest("/dev_hdd0/plain.bin");
    EXPECT(read_guest(other, 100) == "0123456789", "another file is the one on disk");
    call("cellFsClose", fd);
    call("cellFsClose", other);
    fd = open_guest("/dev_hdd0/plain.bin");
    EXPECT(read_guest(fd, 100) == "0123456789", "a closed view does not stay on its descriptor");
    return fails != 0;
}
