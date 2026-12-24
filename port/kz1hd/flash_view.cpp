/* flash_view.h: the archive with PS2 Style's flashes, glows and fog, behind ps3recomp patch 4025's hook. */
#include "flash_view.h"
#include <mutex>
#include "flash_core.h"
#include "fog_patches.h"
#include "glow_patches.h"
#include "impact_patches.h"
#include "ppu_fs_view.h"

static std::atomic<bool>*s_flashes, *s_glows, *s_fog;
static FlashArchive s_archive;
static ppu_fs_view s_view;

/* One part of the changes. When it fails, the archive is as before it. */
static void make(FILE* f, std::atomic<bool>* on, const char* what, void (*change)(FlashArchive&, FILE*))
{
    if (!on) return;
    FlashArchive a = s_archive;
    try {
        flash_require(f != nullptr, "the archive cannot be opened");
        if (!a.size) a.open(f);
        change(a, f);
        s_archive = std::move(a);
        s_view.size = s_archive.size;
        s_view.read = [](const ppu_fs_view*, FILE* file, uint64_t pos, void* dst, size_t n) { return s_archive.read(file, pos, dst, n); };
        fprintf(stderr, "[kz] %s: PS2 Style\n", what);
    } catch (const std::exception& e) {
        *on = false;
        fprintf(stderr, "[kz] %s: PS3 Style, because PS2 Style could not be made (%s)\n", what, e.what());
    }
}

static const ppu_fs_view* archive_view(const char* guest_path, const char* host_path)
{
    static const char kName[] = "data_ps3.psarc";
    const char* slash = strrchr(guest_path, '/');
    if (strcmp(slash ? slash + 1 : guest_path, kName)) return nullptr;
    static std::once_flag once;
    std::call_once(once, [&] {   /* at the game's first look at its archive: about half a second */
        FILE* f = fopen(host_path, "rb");
        make(f, s_glows, "eye and lamp glow", kz_glow_patches);
        make(f, s_flashes, "muzzle flash", [](FlashArchive& a, FILE* file) { a.edit(file, "allweapons.default.core", FlashCore::edit); });
        /* with the flashes, but on its own: a file it does not know costs only these sparks */
        std::atomic<bool> sparks{ true };
        make(f, s_flashes ? &sparks : nullptr, "barbed wire sparks", kz_impact_patches);
        make(f, s_fog, "fog", kz_fog_patches);
        if (f) fclose(f);
    });
    return s_view.read ? &s_view : nullptr;
}

void kz_flash_view_install(std::atomic<bool>* flashes, std::atomic<bool>* glows, std::atomic<bool>* fog)
{
    s_flashes = flashes;
    s_glows = glows;
    s_fog = fog;
    if (flashes || glows || fog) ppu_fs_set_view_hook(archive_view);
}
