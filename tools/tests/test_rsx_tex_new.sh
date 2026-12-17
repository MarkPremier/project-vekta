#!/usr/bin/env bash
# Patch 2119 (OT7 diagnostic): the "texture new" stall time (TK7, [kz-stall]) starts before the seen hook and the
# content hashes of a new cache key, and ends after the release of an evicted entry, so a burst of new textures no
# longer leaves that time "unaccounted"; RSX_TEX_NEW_LOG=1 logs each new key, a live entry with the same bytes and the entry it evicts.
# A source check of the patched tree (tools/ps3recomp-patched.sh first): it proves the order of the miss path's
# steps against the timer and that the log exists. It does not run the engine or measure anything.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
[[ -f "$P/libs/video/rsx_draw_engine.c" ]] || { echo "FAIL: no draw engine in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
python3 - "$P/libs/video/rsx_draw_engine.c" <<'PY'
import re, sys
de = open(sys.argv[1], encoding='utf-8').read()
fails = []
def body(src, sig):
    m = re.search(re.escape(sig) + r'[^{]*\{(.*?)\n\}\n', src, re.S)
    if not m: fails.append(sig + ' not found'); return ''
    return m.group(1)

# The miss path, in order: timer, seen hook, hashes, create + upload, release, stall_add.
s = body(de, 'static u32 eng_texture_slot(')
miss = s[s.find('u32 evicted = 0;'):]
i_t0 = miss.find('const u64 t0 = eng_now_ns();')
i_hook = miss.find('if (rsx_texture_seen_hook)')
i_hash = miss.find('eng_texture_content_hash(')
i_up = miss.find('e.handle = eng_texture_upload(')
i_rel = miss.find('g.be->texture_release(g.be->user, evicted)')
i_add = miss.find('rsx_stall_add(RSX_STALL_TEX_NEW, t0')
if min(i_t0, i_hook, i_hash, i_up, i_rel, i_add) < 0: fails.append('miss path pieces not found')
elif not (i_t0 < i_hook < i_hash < i_up < i_rel < i_add):
    fails.append('"texture new" does not span the seen hook, the hashes, the upload and the release')
if 'getenv("RSX_TEX_NEW_LOG")' not in miss or '[rsx-tex] new loc' not in miss or '"evicts entry %u"' not in miss:
    fails.append('no RSX_TEX_NEW_LOG line on a new key')

for f in fails: print('FAIL:', f)
print('test_rsx_tex_new:', 'FAIL' if fails else 'ok')
sys.exit(1 if fails else 0)
PY
