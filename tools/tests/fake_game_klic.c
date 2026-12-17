/* A stand-in for KZ1HD.exe in its prepare mode, for tools/tests/test_console_feed.py on Windows (under Wine): the
 * real port/kz1hd/klic_pipe.h takes KZ_KLIC_PIPE (the HANDLE tools/kzbuild.py klic_from_game passed) and sends a key
 * made here at run time for the data archive's path, as main.cpp's hook does. Exit 0 sent, 79 not, 2 bad variable. */
#include "klic_pipe.h"
#include <time.h>

int main(void)
{
    intptr_t h = 0;
    if (kz_klic_pipe_take(&h) != 1) return 2;
    uint8_t key[16];
    srand((unsigned)time(NULL) ^ (unsigned)GetCurrentProcessId());
    for (int i = 0; i < 16; i++) key[i] = (uint8_t)(rand() | 1);
    return kz_klic_on_key(h, "C:\\vfs\\dev_hdd0\\game\\X\\USRDIR\\data_ps3.psarc.edat", key) == 0 ? 0 : 79;
}
