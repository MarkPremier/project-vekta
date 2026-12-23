# Environment switches

Every environment variable the game reads, generated from the code by `tools/switches.py`; never edit it by
hand (`python3 tools/switches.py` rewrites it, a host test runs it with `--check`). What a switch does and its
default are written where it is read (the second column); the third names the docs that explain it. Not listed:
names built at run time (`PAD_SCRIPT_1`..`_3`), and what the pinned ps3recomp reads without a patch of ours.

256 switches: 111 read in `port/kz1hd/`, 150 added by patches to ps3recomp (by patch number, [patch-numbers.md](patch-numbers.md)); 70 named in no doc.

| Switch | Read in | Docs |
|---|---|---|
| `AUDIO_CHSTATS` | patch 3027 |  |
| `AUDIO_QUEUE` | patch 3007 | [port-journal.md](port-journal.md) |
| `AUDIO_RATE` | patch 3010 | [libsre-removal.md](libsre-removal.md), [patch-numbers.md](patch-numbers.md), [port-journal.md](port-journal.md) |
| `AUDIO_WAV` | patch 3010, 3027 | [patch-numbers.md](patch-numbers.md), [ps3recomp-v019-migration.md](ps3recomp-v019-migration.md), [trophies.md](trophies.md) |
| `GCM_CALLDBG` | patch 2006 |  |
| `GCM_PARK_IN_PACKET` | patch 2103 |  |
| `GCM_PARK_SKIP` | patch 2004 | [port-journal.md](port-journal.md), [testing.md](testing.md), [windows-build.md](windows-build.md) |
| `GCM_REPORT_DBG` | patch 2006 |  |
| `GCM_RESYNC_LABEL_SCAN` | patch 2105 |  |
| `GCM_RING_RECYCLE` | patch 2025 | [patch-numbers.md](patch-numbers.md) |
| `GCM_SUBCH1_2D` | patch 2017 |  |
| `HOME` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp); [sys_info.c](../../port/kz1hd/sys_info.c); patch 2010, 2099 | [BUILDING.md](../BUILDING.md), [launchers.md](launchers.md), [windows-build.md](windows-build.md) |
| `KZ_CAM_LOG` | [native_ppu/camera.cpp](../../port/kz1hd/native_ppu/camera.cpp); [native_ppu/hud.cpp](../../port/kz1hd/native_ppu/hud.cpp); [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) | [frame-map.md](frame-map.md), [testing.md](testing.md) |
| `KZ_CG_SKIP` | [native_ppu/cg_skip.cpp](../../port/kz1hd/native_ppu/cg_skip.cpp) | [performance.md](performance.md) |
| `KZ_CONSOLE` | [main.cpp](../../port/kz1hd/main.cpp) | [BUILDING.md](../BUILDING.md), [windows-build.md](windows-build.md) |
| `KZ_CPU_LEVEL_MAX` | [cpu_check.c](../../port/kz1hd/cpu_check.c) | [BUILDING.md](../BUILDING.md) |
| `KZ_CRASH_DIR` | [crash_report.c](../../port/kz1hd/crash_report.c) | [TROUBLESHOOTING.md](../TROUBLESHOOTING.md), [crash-reports.md](crash-reports.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `KZ_CRASH_TEST` | [crash_report.c](../../port/kz1hd/crash_report.c); [main.cpp](../../port/kz1hd/main.cpp) | [crash-reports.md](crash-reports.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `KZ_CRASH_TEST_DELAY` | [crash_report.c](../../port/kz1hd/crash_report.c) | [crash-reports.md](crash-reports.md), [testing.md](testing.md) |
| `KZ_CRASH_WER` | [crash_report.c](../../port/kz1hd/crash_report.c) | [crash-reports.md](crash-reports.md) |
| `KZ_DEBUG_GIVE` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) | [ROADMAP.md](../ROADMAP.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_DEBUG_GOD` | [main.cpp](../../port/kz1hd/main.cpp) | [ROADMAP.md](../ROADMAP.md), [SCREENSHOTS.md](../SCREENSHOTS.md), [editions.md](editions.md), [frame-map.md](frame-map.md), [perf-bench.md](perf-bench.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_DEBUG_MENU` | [stubs.cpp](../../port/kz1hd/stubs.cpp) | [FEATURES.md](../FEATURES.md), [ROADMAP.md](../ROADMAP.md), [perf-bench.md](perf-bench.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_DEFPROG_CACHE` | [native_ppu/defprog.cpp](../../port/kz1hd/native_ppu/defprog.cpp) | [performance.md](performance.md) |
| `KZ_EBOOT_CHECK` | [main.cpp](../../port/kz1hd/main.cpp) | [BUILDING.md](../BUILDING.md) |
| `KZ_FIOS_SPU` | [native_ppu/fios_inflate.cpp](../../port/kz1hd/native_ppu/fios_inflate.cpp) | [performance.md](performance.md) |
| `KZ_FLIP_LATE` | [main.cpp](../../port/kz1hd/main.cpp) | [HOW-IT-WORKS.md](../HOW-IT-WORKS.md) |
| `KZ_FLIP_LOCK30` | [main.cpp](../../port/kz1hd/main.cpp) | [HOW-IT-WORKS.md](../HOW-IT-WORKS.md), [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) |
| `KZ_FLIP_PHASE_US` | [main.cpp](../../port/kz1hd/main.cpp) |  |
| `KZ_FLIP_PLAY_HZ` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) | [port-journal.md](port-journal.md) |
| `KZ_FONT_LEAK_FIX` | [native_ppu/font.cpp](../../port/kz1hd/native_ppu/font.cpp) | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md) |
| `KZ_FRAME_CLOCK_WAIT` | [main.cpp](../../port/kz1hd/main.cpp) |  |
| `KZ_FRAME_WAIT_SPIN` | [native_ppu/clock.cpp](../../port/kz1hd/native_ppu/clock.cpp) | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [performance.md](performance.md) |
| `KZ_GLOW` | [native/jm.c](../../port/kz1hd/native/jm.c) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_GLYPHS` | [glyphs.cpp](../../port/kz1hd/glyphs.cpp) | [port-journal.md](port-journal.md) |
| `KZ_GLYPHS_DUMP` | [glyphs.cpp](../../port/kz1hd/glyphs.cpp) | [port-journal.md](port-journal.md) |
| `KZ_GLYPHS_LOG` | [glyphs.cpp](../../port/kz1hd/glyphs.cpp) |  |
| `KZ_GUEST_VBLANK_HZ` | [main.cpp](../../port/kz1hd/main.cpp) | [HOW-IT-WORKS.md](../HOW-IT-WORKS.md), [perf-bench.md](perf-bench.md), [performance.md](performance.md), [port-journal.md](port-journal.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [testing.md](testing.md) |
| `KZ_HANG_WATCH` | [crash_report.c](../../port/kz1hd/crash_report.c) | [crash-reports.md](crash-reports.md), [testing.md](testing.md) |
| `KZ_HUD_SITES` | [native_ppu/hud.cpp](../../port/kz1hd/native_ppu/hud.cpp) | [testing.md](testing.md) |
| `KZ_HUD_SKIP` | [native_ppu/hud.cpp](../../port/kz1hd/native_ppu/hud.cpp) | [testing.md](testing.md) |
| `KZ_HUD_TRACE` | [native_ppu/hud.cpp](../../port/kz1hd/native_ppu/hud.cpp) | [testing.md](testing.md) |
| `KZ_JITTER_TEST` | [native_ppu/camera.cpp](../../port/kz1hd/native_ppu/camera.cpp) |  |
| `KZ_JM_CAPTURE` | [native/jm.c](../../port/kz1hd/native/jm.c) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_CAPTURE_MODULES` | [native/jm.c](../../port/kz1hd/native/jm.c) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_DUMPIMG` | [native/jm.c](../../port/kz1hd/native/jm.c) | [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_HLE` | [native/jm.c](../../port/kz1hd/native/jm.c) | [port-journal.md](port-journal.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_HLE_PM` | [native/jm.c](../../port/kz1hd/native/jm.c) |  |
| `KZ_JM_IDLE` | [native/jm.c](../../port/kz1hd/native/jm.c) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_LOG` | [native/jm.c](../../port/kz1hd/native/jm.c) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_LOG_FROM` | [native/jm.c](../../port/kz1hd/native/jm.c) |  |
| `KZ_JM_SKIP` | [native/jm.c](../../port/kz1hd/native/jm.c); [stubs.cpp](../../port/kz1hd/stubs.cpp) | [port-journal.md](port-journal.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [weapon-skin-sync.md](weapon-skin-sync.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_SKIP_US` | [native/jm.c](../../port/kz1hd/native/jm.c) | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [perf-bench.md](perf-bench.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [weapon-skin-sync.md](weapon-skin-sync.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_JM_TIME` | [native/jm.c](../../port/kz1hd/native/jm.c) |  |
| `KZ_JM_VERIFY` | [native/jm.c](../../port/kz1hd/native/jm.c) |  |
| `KZ_JM_WATCH` | [native/jm.c](../../port/kz1hd/native/jm.c) |  |
| `KZ_KLIC_PIPE` | [klic_pipe.h](../../port/kz1hd/klic_pipe.h) | [AGENTS.md](../../AGENTS.md), [BUILDING.md](../BUILDING.md) |
| `KZ_LOG` | [cpu_check.c](../../port/kz1hd/cpu_check.c); [main.cpp](../../port/kz1hd/main.cpp) | [BUILDING.md](../BUILDING.md), [windows-build.md](windows-build.md) |
| `KZ_LOOKLOG` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) |  |
| `KZ_LUA_TRACE` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) |  |
| `KZ_MANGOHUD` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) | [FEATURES.md](../FEATURES.md) |
| `KZ_MEMSNAP` | [main.cpp](../../port/kz1hd/main.cpp) | [port-journal.md](port-journal.md) |
| `KZ_MLAA` | [native/jm.c](../../port/kz1hd/native/jm.c) | [FEATURES.md](../FEATURES.md), [perf-bench.md](perf-bench.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_MOTION_BLUR` | [native/jm.c](../../port/kz1hd/native/jm.c) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_NATIVE_PSGL` | [native_ppu/verify.cpp](../../port/kz1hd/native_ppu/verify.cpp) | [performance.md](performance.md), [testing.md](testing.md) |
| `KZ_NATIVE_VERIFY` | [native/native.c](../../port/kz1hd/native/native.c); [native_ppu/native_ppu.cpp](../../port/kz1hd/native_ppu/native_ppu.cpp) | [performance.md](performance.md), [port-journal.md](port-journal.md), [testing.md](testing.md) |
| `KZ_NATIVE_VERIFY_SELF` | [native_ppu/verify.cpp](../../port/kz1hd/native_ppu/verify.cpp) | [performance.md](performance.md) |
| `KZ_NO_MOVIES` | [ffmpeg_dyn.h](../../port/kz1hd/ffmpeg_dyn.h) | [BUILDING.md](../BUILDING.md), [windows-build.md](windows-build.md) |
| `KZ_PERF_EVERY` | [perf.cpp](../../port/kz1hd/perf.cpp) | [measuring.md](measuring.md), [tooling.md](tooling.md) |
| `KZ_PERF_OUT` | [perf.cpp](../../port/kz1hd/perf.cpp) | [measuring.md](measuring.md), [tooling.md](tooling.md) |
| `KZ_PGO_DUMP` | [main.cpp](../../port/kz1hd/main.cpp) |  |
| `KZ_POKE` | [main.cpp](../../port/kz1hd/main.cpp) | [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_POST_LOG` | [native_ppu/post.cpp](../../port/kz1hd/native_ppu/post.cpp) | [testing.md](testing.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_POST_QUEUE` | [native_ppu/post_queue.cpp](../../port/kz1hd/native_ppu/post_queue.cpp) | [wws-jm-post.md](wws-jm-post.md) |
| `KZ_PROF` | [prof.cpp](../../port/kz1hd/prof.cpp) | [measuring.md](measuring.md), [performance.md](performance.md), [port-journal.md](port-journal.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `KZ_PROF_STACK` | [prof.cpp](../../port/kz1hd/prof.cpp) | [measuring.md](measuring.md), [performance.md](performance.md), [port-journal.md](port-journal.md), [testing.md](testing.md) |
| `KZ_PROF_TRIGGER` | [prof.cpp](../../port/kz1hd/prof.cpp) | [testing.md](testing.md) |
| `KZ_PROF_TS` | [prof.cpp](../../port/kz1hd/prof.cpp) | [performance.md](performance.md), [port-journal.md](port-journal.md) |
| `KZ_PROF_WALL` | [prof.cpp](../../port/kz1hd/prof.cpp) | [measuring.md](measuring.md), [performance.md](performance.md), [port-journal.md](port-journal.md) |
| `KZ_PTRACER` | [main.cpp](../../port/kz1hd/main.cpp) | [port-journal.md](port-journal.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `KZ_RENDERDOC` | [perf.cpp](../../port/kz1hd/perf.cpp) | [measuring.md](measuring.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `KZ_RL_ACH` | [rl_bridge.cpp](../../port/kz1hd/rl_bridge.cpp) | [FEATURES.md](../FEATURES.md), [PRIVACY.md](../PRIVACY.md), [trophies.md](trophies.md) |
| `KZ_ROUTE_AUDIO_CLOCK` | [route.cpp](../../port/kz1hd/route.cpp) |  |
| `KZ_ROUTE_EXIT` | [route.cpp](../../port/kz1hd/route.cpp) |  |
| `KZ_ROUTE_LOOP` | [route.cpp](../../port/kz1hd/route.cpp) | [measuring.md](measuring.md) |
| `KZ_ROUTE_LOOSE` | [route.cpp](../../port/kz1hd/route.cpp) | [measuring.md](measuring.md), [perf-bench.md](perf-bench.md), [ps3recomp-v019-migration.md](ps3recomp-v019-migration.md), [testing.md](testing.md) |
| `KZ_ROUTE_PACE` | [route.cpp](../../port/kz1hd/route.cpp) | [weapon-skin-sync.md](weapon-skin-sync.md) |
| `KZ_ROUTE_PLAY` | [perf.cpp](../../port/kz1hd/perf.cpp); [route.cpp](../../port/kz1hd/route.cpp) | [ROADMAP.md](../ROADMAP.md), [measuring.md](measuring.md), [perf-bench.md](perf-bench.md), [testing.md](testing.md), [tooling.md](tooling.md), [trophies.md](trophies.md) |
| `KZ_ROUTE_REBASE` | [route.cpp](../../port/kz1hd/route.cpp) | [ROADMAP.md](../ROADMAP.md), [perf-bench.md](perf-bench.md), [testing.md](testing.md) |
| `KZ_ROUTE_REC` | [route.cpp](../../port/kz1hd/route.cpp) | [ROADMAP.md](../ROADMAP.md), [perf-bench.md](perf-bench.md) |
| `KZ_ROUTE_SHOTS` | [route.cpp](../../port/kz1hd/route.cpp) | [perf-bench.md](perf-bench.md) |
| `KZ_RSX_POLL_US` | [main.cpp](../../port/kz1hd/main.cpp) | [port-journal.md](port-journal.md) |
| `KZ_SAIL_DBG` | [sail.cpp](../../port/kz1hd/sail.cpp) | [port-journal.md](port-journal.md) |
| `KZ_SAIL_LOG` | [sail.cpp](../../port/kz1hd/sail.cpp) | [port-journal.md](port-journal.md) |
| `KZ_SAIL_TRACE` | [sail.cpp](../../port/kz1hd/sail.cpp) | [port-journal.md](port-journal.md) |
| `KZ_SCRIPT_EVERY_FRAME` | [native_ppu/script_update.cpp](../../port/kz1hd/native_ppu/script_update.cpp) | [testing.md](testing.md) |
| `KZ_SCRIPT_LOG` | [native_ppu/script_update.cpp](../../port/kz1hd/native_ppu/script_update.cpp) | [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_SCRIPT_SMOOTH` | [native_ppu/script_update.cpp](../../port/kz1hd/native_ppu/script_update.cpp) | [testing.md](testing.md) |
| `KZ_SKIN_SYNC_AT` | [native/jm.c](../../port/kz1hd/native/jm.c) | [weapon-skin-sync.md](weapon-skin-sync.md) |
| `KZ_SKIN_SYNC_US` | [native/jm.c](../../port/kz1hd/native/jm.c) | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [weapon-skin-sync.md](weapon-skin-sync.md) |
| `KZ_SKIP_INTRO` | [sail.cpp](../../port/kz1hd/sail.cpp) | [FEATURES.md](../FEATURES.md) |
| `KZ_STALL_MS` | [perf.cpp](../../port/kz1hd/perf.cpp) | [measuring.md](measuring.md), [tooling.md](tooling.md) |
| `KZ_STARTED_BY` | [sys_info.c](../../port/kz1hd/sys_info.c) | [crash-reports.md](crash-reports.md), [launchers.md](launchers.md) |
| `KZ_STATS` | [main.cpp](../../port/kz1hd/main.cpp) | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [port-journal.md](port-journal.md), [testing.md](testing.md), [weapon-skin-sync.md](weapon-skin-sync.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_STRICT_FLIP` | [stubs.cpp](../../port/kz1hd/stubs.cpp) |  |
| `KZ_TEST_DISPLAY_SEQ` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) |  |
| `KZ_TICK_HZ` | [main.cpp](../../port/kz1hd/main.cpp) | [GLOSSARY.md](../GLOSSARY.md), [HOW-IT-WORKS.md](../HOW-IT-WORKS.md), [perf-bench.md](perf-bench.md), [performance.md](performance.md), [port-journal.md](port-journal.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_UNLOCK_LEVELS` | [stubs.cpp](../../port/kz1hd/stubs.cpp) | [FEATURES.md](../FEATURES.md), [ROADMAP.md](../ROADMAP.md), [SCREENSHOTS.md](../SCREENSHOTS.md), [editions.md](editions.md), [frame-map.md](frame-map.md), [perf-bench.md](perf-bench.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `KZ_USER_HANDLER_WAIT` | [native_ppu/psgl_label_wait.cpp](../../port/kz1hd/native_ppu/psgl_label_wait.cpp) | [HOW-IT-WORKS.md](../HOW-IT-WORKS.md), [wws-jm-post.md](wws-jm-post.md) |
| `KZ_VBLANK_HZ` | [main.cpp](../../port/kz1hd/main.cpp) | [HOW-IT-WORKS.md](../HOW-IT-WORKS.md), [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [port-journal.md](port-journal.md) |
| `LOCALAPPDATA` | patch 2099 | [BUILDING.md](../BUILDING.md), [INSTALL.md](../INSTALL.md) |
| `NV0039_DBG` | patch 2035 |  |
| `NV0039_DUMP` | patch 2035 | [wws-jm-post.md](wws-jm-post.md) |
| `NV0039_PATTERN` | patch 2035 | [wws-jm-post.md](wws-jm-post.md) |
| `NV0039_STATS` | patch 2041 | [patch-numbers.md](patch-numbers.md), [wws-jm-post.md](wws-jm-post.md) |
| `NV0039_STATS_GO` | patch 2041 | [wws-jm-post.md](wws-jm-post.md) |
| `PAD_KEYLOG` | patch 4004 | [patch-numbers.md](patch-numbers.md), [port-journal.md](port-journal.md) |
| `PAD_KEYMAP` | [glyphs.cpp](../../port/kz1hd/glyphs.cpp); patch 4009 | [port-journal.md](port-journal.md) |
| `PAD_MERGE` | patch 2015, 4010 | [port-journal.md](port-journal.md) |
| `PAD_MOUSE_DEADZONE` | patch 4005 | [port-journal.md](port-journal.md) |
| `PAD_MOUSE_DECAY` | patch 4005 | [port-journal.md](port-journal.md) |
| `PAD_MOUSE_FAKE` | patch 4007 | [trophies.md](trophies.md) |
| `PAD_MOUSE_GAIN` | patch 4005 | [port-journal.md](port-journal.md) |
| `PAD_MOUSE_POS` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp); patch 4008 | [port-journal.md](port-journal.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `PAD_MOUSE_POS_FILE` | patch 4009 | [port-journal.md](port-journal.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `PAD_MOUSE_SENS` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) |  |
| `PAD_MOUSE_STICK` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp) | [ACCESSIBILITY.md](../ACCESSIBILITY.md), [FEATURES.md](../FEATURES.md), [port-journal.md](port-journal.md) |
| `PAD_NO_KEYBOARD` | patch 4002 |  |
| `PAD_NO_MOUSE` | patch 4005 | [port-journal.md](port-journal.md) |
| `PAD_STICK_FILE` | patch 2028 | [perf-bench.md](perf-bench.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [trophies.md](trophies.md) |
| `PAD_TRACE` | patch 4003 | [patch-numbers.md](patch-numbers.md), [port-journal.md](port-journal.md) |
| `PAD_VIRTUAL` | patch 4010, 4019 | [port-journal.md](port-journal.md), [testing.md](testing.md) |
| `PAD_VIRTUAL_FILE` | patch 4010 | [port-journal.md](port-journal.md), [testing.md](testing.md), [trophies.md](trophies.md) |
| `PAD_VIRTUAL_KEYS` | patch 4019 | [testing.md](testing.md) |
| `PPU_RESV_WORD` | patch 3011 |  |
| `PPU_WVAL` | patch 3013 | [testing.md](testing.md) |
| `PPU_WWATCH` | patch 3013 | [port-journal.md](port-journal.md) |
| `PS3RECOMP_AUDIO_CHANNELS` | patch 3027 |  |
| `PS3RECOMP_CAPTURE_KEY` | patch 2089 | [testing.md](testing.md) |
| `PS3RECOMP_CAPTURE_TRIGGER` | patch 2030 | [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [testing.md](testing.md) |
| `PS3RECOMP_DLSS_JITTER_SIGN` | patch 2045 |  |
| `PS3RECOMP_DLSS_MODE` | patch 2045, 2046 |  |
| `PS3RECOMP_ENG_MAIN_COHERENCE` | patch 2034 | [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_ENG_VCACHE` | patch 2062 | [performance.md](performance.md), [testing.md](testing.md) |
| `PS3RECOMP_ENG_VCACHE_STATS` | patch 2062 | [testing.md](testing.md) |
| `PS3RECOMP_ENG_VCACHE_VERIFY` | patch 2062 | [testing.md](testing.md) |
| `PS3RECOMP_ESC_QUITS` | patch 4009 | [port-journal.md](port-journal.md) |
| `PS3RECOMP_FSR3_DEBUG` | patch 2046 |  |
| `PS3RECOMP_FSR3_LIVE` | patch 2096 | [upscalers.md](upscalers.md) |
| `PS3RECOMP_GLOW_GPU` | patch 2078 | [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_GLOW_STRENGTH` | patch 2078 | [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MB_GPU` | patch 2043 | [patch-numbers.md](patch-numbers.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MB_ON` | patch 2043 | [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MLAA_BUILD` | patch 2086 | [testing.md](testing.md) |
| `PS3RECOMP_MLAA_DUMP` | patch 2036 | [FEATURES.md](../FEATURES.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MLAA_DUMP_GLOW` | patch 2078 | [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MLAA_DUMP_MOVING` | patch 2043 | [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MLAA_DUMP_NATIVE` | patch 2080 | [FEATURES.md](../FEATURES.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MLAA_GPU` | patch 2036 | [patch-numbers.md](patch-numbers.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_MLAA_ON` | patch 2072 |  |
| `PS3RECOMP_MLAA_SHADER` | patch 2087 | [testing.md](testing.md) |
| `PS3RECOMP_NV0039` | patch 2035 | [patch-numbers.md](patch-numbers.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_SPIRV_INVARIANT` | patch 2027, 2028 |  |
| `PS3RECOMP_TEMPORAL` | patch 2045, 2066 | [patch-numbers.md](patch-numbers.md), [upscalers.md](upscalers.md) |
| `PS3RECOMP_TEMPORAL_DUMP` | patch 2045 | [upscalers.md](upscalers.md) |
| `PS3RECOMP_TEMPORAL_DUMP_EVERY` | patch 2045 |  |
| `PS3RECOMP_TEMPORAL_OBJECT_MOTION` | patch 2047, 2050 | [upscalers.md](upscalers.md) |
| `PS3RECOMP_UPSCALE_MODE` | patch 2046 | [upscalers.md](upscalers.md) |
| `PS3RECOMP_VK_ANISO` | patch 2032, 2095 | [perf-bench.md](perf-bench.md) |
| `PS3RECOMP_VK_ANISO_LOG` | patch 2032 |  |
| `PS3RECOMP_VK_ASPECT` | [pcoptions.cpp](../../port/kz1hd/pcoptions.cpp); patch 2068 |  |
| `PS3RECOMP_VK_BREADCRUMBS` | patch 2084 | [testing.md](testing.md) |
| `PS3RECOMP_VK_CACHE` | patch 2010, 2099, 2113 | [port-journal.md](port-journal.md) |
| `PS3RECOMP_VK_DISPLAY` | patch 0001 |  |
| `PS3RECOMP_VK_DUMP_BURST` | patch 2028 |  |
| `PS3RECOMP_VK_DUMP_MS` | patch 0001 | [SCREENSHOTS.md](../SCREENSHOTS.md), [port-journal.md](port-journal.md), [testing.md](testing.md) |
| `PS3RECOMP_VK_DUMP_PRESENT` | patch 0001, 2098 | [SCREENSHOTS.md](../SCREENSHOTS.md), [trophies.md](trophies.md) |
| `PS3RECOMP_VK_DUMP_PRESENTS` | patch 2047 |  |
| `PS3RECOMP_VK_DUMP_RECT` | patch 2028 |  |
| `PS3RECOMP_VK_DUMP_TRIGGER` | patch 2028 | [perf-bench.md](perf-bench.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md) |
| `PS3RECOMP_VK_FAKE_DEVICE_LOST` | patch 2085 | [testing.md](testing.md) |
| `PS3RECOMP_VK_FSR_SHARPNESS` | patch 2033 |  |
| `PS3RECOMP_VK_LABELS` | patch 2065, 2066 | [testing.md](testing.md) |
| `PS3RECOMP_VK_PRESENT` | patch 0001, 4004 |  |
| `PS3RECOMP_VK_PREWARM` | patch 2044 | [testing.md](testing.md) |
| `PS3RECOMP_VK_QUALCOMM_NATIVE` | patch 2114 |  |
| `PS3RECOMP_VK_QUIT_WAIT_MS` | patch 2090 |  |
| `PS3RECOMP_VK_REFLEX` | patch 2038 |  |
| `PS3RECOMP_VK_REFLEX_LOG` | patch 2038 | [ROADMAP.md](../ROADMAP.md) |
| `PS3RECOMP_VK_REFRESH` | patch 0001 |  |
| `PS3RECOMP_VK_RESOLUTION` | patch 0001 |  |
| `PS3RECOMP_VK_ROBUST` | patch 2083 | [testing.md](testing.md) |
| `PS3RECOMP_VK_SCALE` | patch 0001 | [upscalers.md](upscalers.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3RECOMP_VK_SCALE_FIT` | patch 0001, 2093, 2094 | [upscalers.md](upscalers.md) |
| `PS3RECOMP_VK_SCALE_XY` | patch 0001 |  |
| `PS3RECOMP_VK_SC_FAIL` | patch 2057 |  |
| `PS3RECOMP_VK_TEX_SYNC` | patch 2118 | [measuring.md](measuring.md) |
| `PS3RECOMP_VK_VALIDATION` | patch 2064, 2065 | [ROADMAP.md](../ROADMAP.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `PS3RECOMP_VK_WINDOW` | [main.cpp](../../port/kz1hd/main.cpp) | [AGENTS.md](../../AGENTS.md), [BUILDING.md](../BUILDING.md), [editions.md](editions.md), [port-journal.md](port-journal.md), [ps3recomp-v020-migration.md](ps3recomp-v020-migration.md), [testing.md](testing.md), [tooling.md](tooling.md), [windows-build.md](windows-build.md) |
| `PS3RECOMP_VK_WINDOW_THREAD` | patch 2090 |  |
| `PS3RECOMP_WTRACK` | patch 3031 | [patch-numbers.md](patch-numbers.md), [ps3recomp-v020-migration.md](ps3recomp-v020-migration.md), [upstream-and-reference-ports.md](upstream-and-reference-ports.md) |
| `PS3_EDAT_CACHE` | patch 4014 |  |
| `PS3_GCM_MAX_QUEUED_FLIPS` | patch 2012 | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [patch-numbers.md](patch-numbers.md), [performance.md](performance.md), [port-journal.md](port-journal.md), [windows-build.md](windows-build.md) |
| `PS3_HDD1_ROOT` | [main.cpp](../../port/kz1hd/main.cpp) |  |
| `PS3_LANG` | [trophy_list.h](../../port/kz1hd/trophy_list.h); patch 5002 | [editions.md](editions.md), [trophies.md](trophies.md), [upstream-and-reference-ports.md](upstream-and-reference-ports.md) |
| `PS3_LFQ_TRACE` | patch 1022 | [libsre-removal.md](libsre-removal.md) |
| `PS3_LWCOND_POLL_MS` | patch 3005 |  |
| `PS3_SDK_VERSION` | patch 1022 |  |
| `PS3_SPURS_IDLE_MAX` | patch 1014 | [port-journal.md](port-journal.md) |
| `PS3_SPURS_INSTANCE_SPUS` | patch 0002 | [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md) |
| `PS3_SPURS_PM_SELECT` | patch 1018 | [patch-numbers.md](patch-numbers.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md) |
| `PS3_SPURS_POLL_US` | patch 1014 | [port-journal.md](port-journal.md) |
| `PS3_SPURS_WANTED` | patch 1017, 1018 | [KNOWN_ISSUES.md](../KNOWN_ISSUES.md), [performance.md](performance.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md) |
| `PS3_SPURS_WID_LANES` | patch 1014 | [port-journal.md](port-journal.md), [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md), [wws-jm-post.md](wws-jm-post.md) |
| `PS3_SYSCALL_HIST` | patch 3003 | [patch-numbers.md](patch-numbers.md), [port-journal.md](port-journal.md) |
| `PS3_TIMEBASE_SCALE` | patch 3006 | [patch-numbers.md](patch-numbers.md), [port-journal.md](port-journal.md) |
| `PS3_TITLE` | [main.cpp](../../port/kz1hd/main.cpp) |  |
| `PS3_TRACE` | patch 2009 | [measuring.md](measuring.md), [patch-numbers.md](patch-numbers.md), [performance.md](performance.md), [port-journal.md](port-journal.md), [testing.md](testing.md), [tooling.md](tooling.md) |
| `PS3_TRACE_MIN_US` | patch 3004 | [patch-numbers.md](patch-numbers.md) |
| `PS3_TROPHY_TRP` | patch 5001 |  |
| `PS3_USLEEP_MAX_US` | patch 3002 | [patch-numbers.md](patch-numbers.md), [port-journal.md](port-journal.md) |
| `PS3_USLEEP_NAP` | patch 3050 | [ps3recomp-v020-migration.md](ps3recomp-v020-migration.md) |
| `PS3_USLEEP_WAIT_US` | patch 3050 | [ps3recomp-v020-migration.md](ps3recomp-v020-migration.md) |
| `PS3_VFS_ROOT` | [main.cpp](../../port/kz1hd/main.cpp) |  |
| `RL_SESSION` | [rl_bridge.cpp](../../port/kz1hd/rl_bridge.cpp) | [PRIVACY.md](../PRIVACY.md), [trophies.md](trophies.md) |
| `RSX_DAC_LOG` | patch 0002 | [wws-jm-post.md](wws-jm-post.md) |
| `RSX_ENGINE_MAIN_TEX_LOG` | patch 2034 | [wws-jm-post.md](wws-jm-post.md) |
| `RSX_ENGINE_NO_BLEND` | patch 2007 | [port-journal.md](port-journal.md) |
| `RSX_ENGINE_NO_DEPTH` | patch 2007 |  |
| `RSX_ENGINE_NO_STENCIL` | patch 2007 |  |
| `RSX_ENGINE_PASS_DUMP_CONSTS` | patch 2007 | [port-journal.md](port-journal.md) |
| `RSX_ENGINE_PASS_DUMP_DRAWS` | patch 2021 |  |
| `RSX_ENGINE_PASS_DUMP_EVERY` | patch 2007 | [port-journal.md](port-journal.md) |
| `RSX_ENGINE_PASS_DUMP_MAX` | patch 2021 |  |
| `RSX_ENGINE_PS_DEBUG` | patch 2007 | [port-journal.md](port-journal.md), [testing.md](testing.md) |
| `RSX_ENGINE_SAMPLE_LOG` | patch 2034 | [wws-jm-post.md](wws-jm-post.md) |
| `RSX_ENGINE_SKIP_PARTIAL_CLEAR` | patch 2007 | [port-journal.md](port-journal.md) |
| `RSX_ENGINE_STATE_LOG` | patch 2016 | [port-journal.md](port-journal.md), [testing.md](testing.md) |
| `RSX_HASH_BYTES` | patch 2026 | [performance.md](performance.md) |
| `RSX_PIPE_STATS` | patch 2044 |  |
| `RSX_TEMPORAL_STATS` | patch 2047 |  |
| `RSX_TEX_NEW_LOG` | patch 2119 | [measuring.md](measuring.md) |
| `RSX_VK_DRAW_STATS` | patch 2007 | [port-journal.md](port-journal.md) |
| `RSX_VK_SYNC` | patch 0001 | [performance.md](performance.md) |
| `RSX_VK_WAIT_STATS` | patch 0001 | [port-journal.md](port-journal.md) |
| `RSX_VTX_SLOW` | patch 2026 | [performance.md](performance.md) |
| `RSX_WTRACK_STATS` | patch 3031 |  |
| `SPU_COH_KEEP_MARKS` | patch 0002, 0004 | [ps3recomp-v018-migration.md](ps3recomp-v018-migration.md) |
| `SPU_DMA_STATS` | patch 1009 | [patch-numbers.md](patch-numbers.md) |
| `SPU_EXITTRACE` | patch 1004 |  |
| `SPU_GET_WATCH` | patch 3010 |  |
| `SPU_JOBDRAIN` | patch 1004 |  |
| `SPU_PUT_PARK_LAST` | patch 1023 |  |
| `SPU_PUT_TEAR_MS` | patch 1023 |  |
| `SPU_STEPTRACE` | patch 1004 |  |
| `USERPROFILE` | [sys_info.c](../../port/kz1hd/sys_info.c) |  |
