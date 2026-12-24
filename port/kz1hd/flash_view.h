/* PS2 Style muzzle flashes, glows and fog: the game reads data_ps3.psarc with the changes in it (flash_archive.h,
 * flash_core.h, glow_patches.h, impact_patches.h, fog_patches.h). Call before the game's code runs; NULL leaves that part alone. When a
 * part cannot be made, the game gets its own data for it and *part becomes false. */
#ifndef KZ_FLASH_VIEW_H
#define KZ_FLASH_VIEW_H
#include <atomic>
void kz_flash_view_install(std::atomic<bool>* flashes, std::atomic<bool>* glows, std::atomic<bool>* fog);
#endif
