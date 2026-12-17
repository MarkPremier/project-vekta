# shellcheck shell=bash
# Shared paths for the build and run scripts (sourced, not run). Every value can be set in the environment
# first; the defaults keep everything inside the repository, in folders git ignores:
#
#   Game/   your own files (docs/GETTING-FILES.md):
#             Game/NPUA80856/        the game as installed from the Killzone Trilogy disc's PS3_EXTRA package
#                                    (PARAM.SFO, TROPDIR/, USRDIR/), e.g. copied from RPCS3's dev_hdd0/game/
#             Game/EBOOT.elf         the decrypted EBOOT
#             Game/data_ps3.psarc    the decrypted data archive
#   work/   everything the scripts make from them: the patched ps3recomp, the lift, the run folder (vfs/)
#
# KZ_JOBS: parallel jobs for the lift and the compile (default: tools/release/firstrun.py's cap from free memory and
# physical cores, at most 16).

# The caller sets KZ_ROOT (the repository root) before sourcing: POSIX sh cannot find a sourced file's own path.
: "${KZ_ROOT:?set KZ_ROOT to the repository root before sourcing tools/env.sh}"
# Where tools/install.sh (tools/release/firstrun.py) last found your files; a variable already set wins.
if [ -f "${KZ_WORK:-$KZ_ROOT/work}/paths.env" ]; then . "${KZ_WORK:-$KZ_ROOT/work}/paths.env"; fi
KZ_GAME=${KZ_GAME:-$KZ_ROOT/Game/NPUA80856}
KZ_EBOOT=${KZ_EBOOT:-$KZ_ROOT/Game/EBOOT.elf}
KZ_PSARC=${KZ_PSARC:-$KZ_ROOT/Game/data_ps3.psarc}
KZ_WORK=${KZ_WORK:-$KZ_ROOT/work}
KZ_VFS=${KZ_VFS:-$KZ_WORK/vfs}
PS3RECOMP_DIR=${PS3RECOMP_DIR:-$KZ_WORK/ps3recomp-patched}
KZ_PY=${KZ_PY:-$KZ_WORK/venv/bin/python}
# cmake and ninja from the venv when they are there (docs/BUILDING.md)
if [ -d "$KZ_WORK/venv/bin" ]; then PATH="$KZ_WORK/venv/bin:$PATH"; fi
export PATH KZ_ROOT KZ_GAME KZ_EBOOT KZ_PSARC KZ_WORK KZ_VFS PS3RECOMP_DIR KZ_PY
# KZ_KLIC_PIPE is set only by tools/kzbuild.py data, for the one game run it starts itself; never for a run from here.
unset KZ_KLIC_PIPE
