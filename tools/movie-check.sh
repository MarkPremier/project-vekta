#!/bin/sh
# Check that every movie of the game decodes with the pinned FFmpeg build (needs your game files; not a host test).
# Builds tools/movie_check.cpp, which loads FFmpeg the way the game does (port/kz1hd/ffmpeg_dyn.h) and decodes every
# stream of every .avi under $KZ_VFS/PS3_GAME/USRDIR the way port/kz1hd/sail.cpp does; it ends with
# "movies: 30, with problems: 0" for the US edition and exits non-zero on any problem.
# Usage: tools/movie-check.sh          build for Linux and run it on $KZ_VFS
#        tools/movie-check.sh --win    build movie_check.exe with the pinned llvm-mingw into $KZ_WORK/movie-check-win,
#                                      beside the FFmpeg DLLs; run it on Windows: movie_check.exe <game>\PS3_GAME\USRDIR
# KZ_FFMPEG: an unpacked FFmpeg archive (include/, lib/, and bin/ on Windows); default the pinned one in
# $KZ_WORK/toolchain-cache (ffmpeg-linux, or ffmpeg with --win; tools/release/fetch_toolchain.py fetches it).
set -eu
KZ_ROOT=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
. "$KZ_ROOT/tools/env.sh"
T="$KZ_WORK/toolchain-cache"
if [ "${1:-}" = "--win" ]; then
    ff=${KZ_FFMPEG:-$T/ffmpeg}
    out="$KZ_WORK/movie-check-win"; mkdir -p "$out"
    "$T/llvm-mingw-linux/bin/x86_64-w64-mingw32-clang++" -std=c++17 -O2 -I "$ff/include" \
        "$KZ_ROOT/tools/movie_check.cpp" -static -o "$out/movie_check.exe"
    cp "$ff"/bin/*.dll "$out/"
    echo "movie-check: built $out/movie_check.exe; on Windows run: movie_check.exe <game>\\PS3_GAME\\USRDIR"
    exit 0
fi
ff=${KZ_FFMPEG:-$T/ffmpeg-linux}
out="$KZ_WORK/movie-check"; mkdir -p "$out"
c++ -std=c++17 -O2 -I "$ff/include" "$KZ_ROOT/tools/movie_check.cpp" -ldl -o "$out/movie_check"
LD_LIBRARY_PATH="$ff/lib" "$out/movie_check" "$KZ_VFS/PS3_GAME/USRDIR"
