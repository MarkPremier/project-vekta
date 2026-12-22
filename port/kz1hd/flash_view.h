/* PS2 Style muzzle flashes: the game reads data_ps3.psarc with the changed flashes in it (flash_archive.h, flash_core.h).
 * Call before the game's code runs. When they cannot be made, the game gets its own archive and *on becomes false. */
#ifndef KZ_FLASH_VIEW_H
#define KZ_FLASH_VIEW_H
#include <atomic>
void kz_flash_view_install(std::atomic<bool>* on);
#endif
