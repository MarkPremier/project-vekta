#!/usr/bin/env bash
# The Vulkan shader and pipeline caches on Windows (patch 2099), on the patched tree (tools/ps3recomp-patched.sh
# first; no GPU). Windows sets no HOME, and the backend took its cache folder from $PS3RECOMP_VK_CACHE or HOME
# only, so on Windows the SPIR-V files, pipelines.bin, the pipeline list built ahead (2044) and the MLAA marker
# (2087) were all off: a tester's log had no "shader cache: translator" line. Checks: test_vk_disk_cache.c (the
# folder pick, a replace over an existing file, the pipelines.bin header check); the backend uses them and logs the
# folder; the port gives Windows its own folder (work/vk-cache) and the uninstaller removes it.
# Since 2113 (2026-12-11), the pipeline list: a torn tail cut and the list rewritten whole before anything is
# appended (a run on 2026-12-09 lost every record appended after 100 torn bytes), every key read counted as written
# (velocity records were appended again each run), the SPIR-V files no listed pipeline uses removed after 30 days
# (only in a folder $PS3RECOMP_VK_CACHE names: the default one may be shared), and nothing appended this run when the
# rewrite fails.
# Since 2122 (2026-12-23), the folder is made with every missing folder above it: a $PS3RECOMP_VK_CACHE naming a
# nested folder not yet there was never made (one mkdir), so pipelines.list could not be written and a tester's
# Windows runs all stayed cold (2026-12-22); a folder that cannot be made is named once in the log.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
[[ -f "$P/libs/video/rsx_vk_disk_cache.h" ]] || { echo "FAIL: no rsx_vk_disk_cache.h in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CC:-cc}" -std=gnu17 -O1 -UNDEBUG -Wall -Werror -I "$P/libs/video" "$ROOT/tools/tests/test_vk_disk_cache.c" -o "$out/t"
timeout 60 "$out/t" "$out"
python3 - "$P/libs/video/rsx_vulkan_backend.c" "$ROOT/port/kz1hd/main.cpp" "$ROOT/installer/vekta.iss" <<'PY'
import re, sys
be, main, iss = (open(p, encoding='utf-8').read() for p in sys.argv[1:])
fails = []
m = re.search(r'static const char\* vk_cache_dir\(void\)\n\{(.*?)\n\}\n', be, re.S)
if not m: fails.append('vk_cache_dir not found')
else:
    body = m.group(1)
    if 'rsx_vk_cache_dir_pick(' not in body or 'getenv("LOCALAPPDATA")' not in body:
        fails.append('vk_cache_dir does not pick the folder with LOCALAPPDATA on Windows')
    if 'VK_LOG("shader cache: %s\\n", dir)' not in body: fails.append('vk_cache_dir does not log its folder')
    if 'rsx_vk_mkdirs(dir)' not in body or 'could not create the folder %s: %s' not in body:
        fails.append('vk_cache_dir does not make the whole path, or does not say why it could not')
m = re.search(r'static (?:void|int) vk_cache_write\(.*?\n\{(.*?)\n\}\n', be, re.S)   # int since 2108
if not m or 'rsx_vk_replace_file(tmp, path)' not in m.group(1) or 'rename(' in m.group(1):
    fails.append('vk_cache_write still renames (fails on Windows over an existing file)')
m = re.search(r'static VkPipelineCache vk_pipeline_cache\(void\)\n\{(.*?)\n\}\n', be, re.S)
if not m or 'rsx_vk_pcache_header_ok(' not in m.group(1): fails.append('pipelines.bin reaches the driver unchecked')
m = re.search(r'static void set_edat_cache\(\)\n\{(.*?)\n\}\n', main, re.S)
if not m or not re.search(r'#ifdef _WIN32\n(?:.*\n)*?\s*setenv\("PS3RECOMP_VK_CACHE", \(std::string\(ppu_vfs_root\) \+ "/\.\./vk-cache"\)\.c_str\(\), 0\);\n#endif', m.group(1)):
    fails.append('the port does not give Windows work/vk-cache')
m = re.search(r'static void vk_plist_start\(void\)\n\{(.*?)\n\}\n', be, re.S)
if not m: fails.append('vk_plist_start not found')
else:
    body = m.group(1)
    if 'rsx_vk_plist_clean(' not in body or 'vk_cache_write(path, buf, clean)' not in body:
        fails.append('pipelines.list is not cleaned and rewritten before it is appended to')
    if '"wb"' in body or 'fopen(path, "ab")' not in body: fails.append('pipelines.list is opened other than for appending')
    if 'rsx_vk_spv_sweep(' not in body: fails.append('the unused SPIR-V files are never removed')
    if not re.search(r'getenv\("PS3RECOMP_VK_CACHE"\);\n\s*if \(was_ok && own && \*own\) \{', body):
        fails.append('the SPIR-V files are swept in the default folder, which other builds and programs share')
    if 'append = 0;' not in body or 's_pl.out = append ? fopen(path, "ab") : NULL;' not in body:
        fails.append('a list that could not be rewritten is still appended to (after a torn tail or another header)')
    seed, skip = body.find('s_pl.added[a] = key'), body.find('rsx_vk_plist_rec_wanted(')
    if seed < 0 or skip < 0 or seed > skip:
        fails.append('a list record skipped at start (velocity) is not counted as written, so it is appended again')
if 'Type: filesandordirs; Name: "{app}\\work\\vk-cache"' not in iss: fails.append('the uninstaller leaves work\\vk-cache')
for f in fails: print('FAIL:', f)
print('test_vk_disk_cache (backend, port, installer):', 'FAIL' if fails else 'ok')
sys.exit(1 if fails else 0)
PY
