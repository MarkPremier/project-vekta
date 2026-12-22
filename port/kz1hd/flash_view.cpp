/* flash_view.h: the archive with PS2 Style's flashes, behind ps3recomp patch 4025's hook. */
#include "flash_view.h"
#include <mutex>
#include "flash_core.h"
#include "ppu_fs_view.h"

static std::atomic<bool>* s_on;
static FlashArchive s_archive;
static ppu_fs_view s_view;

static const ppu_fs_view* archive_view(const char* guest_path, const char* host_path)
{
    static const char kName[] = "data_ps3.psarc";
    const char* slash = strrchr(guest_path, '/');
    if (strcmp(slash ? slash + 1 : guest_path, kName)) return nullptr;
    static std::once_flag once;
    std::call_once(once, [&] {   /* at the game's first look at its archive: about half a second */
        FILE* f = fopen(host_path, "rb");
        try {
            flash_require(f != nullptr, "the archive cannot be opened");
            s_archive.build(f, "allweapons.default.core", FlashCore::edit);
            s_view.size = s_archive.size;
            s_view.read = [](const ppu_fs_view*, FILE* file, uint64_t pos, void* dst, size_t n) { return s_archive.read(file, pos, dst, n); };
            fprintf(stderr, "[kz] muzzle flash: PS2 Style\n");
        } catch (const std::exception& e) {
            s_archive = FlashArchive();
            *s_on = false;
            fprintf(stderr, "[kz] muzzle flash: PS3 Style, because PS2 Style could not be made (%s)\n", e.what());
        }
        if (f) fclose(f);
    });
    return s_view.read ? &s_view : nullptr;
}

void kz_flash_view_install(std::atomic<bool>* on)
{
    s_on = on;
    ppu_fs_set_view_hook(archive_view);
}
