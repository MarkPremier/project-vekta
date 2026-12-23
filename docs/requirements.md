# Requirements

## Your game

Your own Killzone HD (NPUA80856, or the European NPEA00418 or BCES-01743) from the Killzone Trilogy disc, the
European disc or the PlayStation Store. The install has RPCS3 (yours, or the official one it downloads) make the
decrypted copies the port reads; no PS3 system software is needed: [GETTING-FILES.md](GETTING-FILES.md).
No PlayStation Network account is used.

## PC

| | Tested | Minimum |
|---|---|---|
| Operating system | CachyOS (Linux x64); the maintainer's Windows install for the cross-built exe; Wine and Proton (GE-Proton 11, proton-cachyos) | Linux x64; Windows x64 (other Windows versions and machines not tried) |
| CPU | the maintainer's desktop CPU with AVX-512 (`KZ_MARCH=x86-64-v4`) | x86-64 with AVX2 (`x86-64-v3`, Intel Haswell or AMD Zen and newer), the default build target; `KZ_MARCH=""` builds for any x86-64, untested |
| GPU | NVIDIA GeForce RTX 3070 Ti, driver 615 | a Vulkan GPU and driver; NVIDIA DLSS needs an NVIDIA RTX GPU, AMD FSR 3.1 runs on any; a tester's AMD Radeon 8060S on Windows runs it with open problems ([KNOWN_ISSUES.md](KNOWN_ISSUES.md), issues #17 and #18), other GPUs not tried yet |
| Memory | | building: several GB for the lifted code (use fewer jobs on small machines); playing: not measured |
| Disk | counted 2026-12-23 from what the install's own PC check asks for (`tools/release/precheck.py`, `tools/release/intake.py`); the build's share was measured 2026-11-14 on the maintainer's machine (main at 698c28c) and is not measured again for 0.9.0 | about 4 GB for your game files, plus free space in the port's folder for the build and for the decrypted copies of your game. The build: 3 GB on Windows, 2.5 GB on Linux (measured: Windows 1.6 GB for the lifted code 0.13 GB, `work\build-win` 0.38 GB, `work\win-deps` 0.20 GB and the game folder `work\vfs` with the movies taken out of the archive 0.92 GB; Linux 1.3 GB; the rest is the unpacked compiler and room, not measured), beside the release folder itself (0.75 GB on Windows, 0.57 GB on Linux, v0.4.0 downloads). Your copy, on top of that: a game installed in RPCS3 about 3 GB (the decrypted EBOOT and data archive: 3.0 GB American, 3.2 GB European); the Killzone Trilogy disc's package or a disc image of it 7 GB (the installed game 3.2 GB, the decrypted files 3.1 GB, with room); a PlayStation Store package twice its size and about 3 GB; the European disc's folder next to nothing (its archive is read where it is); and where the official RPCS3 is downloaded, about 0.2 GB on Windows and 0.1 GB on Linux. A copy on a disc, a removable drive or a mounted image is copied in first and takes its own size too. So from about 6 GB (a game in your RPCS3) to about 10 GB (the Trilogy disc's package) on Windows, and about half a GB less on Linux. The install shows the exact figure for your copy and your drive before it writes anything (the Windows setup program's first screen names a fixed 5.8 GB; the check after you choose your copy has the real figure) |

How fast it runs: 60 fps steady at the default settings; about 131 to 134 fps in the 144 Hz mode in Level 1 and
Level 7 (Linux, RTX 3070 Ti). The main PPU thread is the limit, so a faster CPU core matters most.
Reports from other hardware are welcome: open an issue with the performance template.
