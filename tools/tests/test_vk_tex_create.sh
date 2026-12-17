#!/usr/bin/env bash
# Patch 2118 (OT7, texture-creation bursts): a new texture's UNDEFINED -> GENERAL barrier is recorded into the open
# batch (vk_batch_reserve(0), as vk_eng_recycled does) instead of a flush of the open batch plus a barrier-only
# submit, each waited on; PS3RECOMP_VK_TEX_SYNC=1 keeps the old waited path.
# A source check of the patched tree (tools/ps3recomp-patched.sh first; no GPU), as test_vk_wsi.sh does for the
# backend: it proves the code has this shape, and that every later user of a new image (its uploads, the dummy
# cube, the draw's descriptors) records into the batch after the barrier; descriptor fill reaches the dummy cube's
# create only after the draw has made it. It does not run the backend.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
[[ -f "$P/libs/video/rsx_vulkan_backend.c" ]] || { echo "FAIL: no backend in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
python3 - "$P/libs/video/rsx_vulkan_backend.c" <<'PY'
import re, sys
be = open(sys.argv[1], encoding='utf-8').read()
fails = []
def body(src, sig):
    m = re.search(re.escape(sig) + r'[^{]*\{(.*?)\n\}\n', src, re.S)
    if not m: fails.append(sig + ' not found'); return ''
    return m.group(1)

# 2118: the barrier goes into the open batch unless PS3RECOMP_VK_TEX_SYNC=1.
b = body(be, 'static u32 vk_eng_texture_create(')
m = re.search(r'if \(sync\) \{(.*?)\} else \{(.*?)\}\s*return hd;', b, re.S)
if 'getenv("PS3RECOMP_VK_TEX_SYNC")' not in b: fails.append('texture_create does not read PS3RECOMP_VK_TEX_SYNC')
if not m: fails.append('texture_create has no sync / batch split before return')
else:
    sync, batch = m.group(1), m.group(2)
    if not ('vk_begin()' in sync and 'vk_submit_and_wait()' in sync):
        fails.append('PS3RECOMP_VK_TEX_SYNC=1 no longer submits and waits')
    if 'vk_begin' in batch or 'vk_submit' in batch or 'vk_flush' in batch:
        fails.append('the default path still submits or flushes')
    if not re.search(r'vk_batch_reserve\(0\)\) goto fail;\s*vk_barrier_image\(o->im\.img, VK_IMAGE_ASPECT_COLOR_BIT, VK_IMAGE_LAYOUT_UNDEFINED\);', batch):
        fails.append('the default path does not record the UNDEFINED barrier into the open batch')
    pre = b[:m.start()]
    if re.search(r'vk_begin\(|vk_submit_and_wait\(|vk_flush\(', pre):
        fails.append('texture_create submits before the split')

# Later users of the image record into the same batch, after the barrier.
up = body(be, 'static int vk_eng_upload_region(')
if 'vk_batch_reserve(bytes + 16)' not in up or 'pvkCmdCopyBufferToImage(s_vk.cmd' not in up:
    fails.append('uploads are not recorded into the open batch')
cube = body(be, 'static VkImageView vk_eng_dummy_cube_view(')
if not re.search(r'vk_eng_texture_create\(.*?for \(u32 f = 0; f < 6; f\+\+\)\s*vk_eng_texture_upload\(', cube, re.S):
    fails.append('the dummy cube is not created then uploaded')
m = re.search(r'if \(P->cube_mask && !vk_eng_dummy_cube_view\(\)\).*?vk_batch_reserve_keep\(vbytes.*?vk_eng_write_descriptors\(P\)', be, re.S)
if not m: fails.append('the draw does not make the dummy cube before its reserve and descriptors')
wd = body(be, 'static VkDescriptorSet vk_eng_write_descriptors(')
sv = body(be, 'static VkImageView vk_eng_sample_view(')
if 'texture_create' in sv or 'texture_create' in wd:
    fails.append('descriptor fill creates a texture of its own')
# The one path from descriptor fill to a create is the dummy cube, which the draw has made already (checked above).
if 'vk_eng_dummy_cube_view(' in sv: fails.append('the sample view reaches the dummy cube')
if wd.count('vk_eng_dummy_cube_view(') != 1 or 'split ? vk_eng_dummy_cube_view()' not in wd:
    fails.append('descriptor fill reaches the dummy cube other than under the draw\'s cube_mask check')

for f in fails: print('FAIL:', f)
print('test_vk_tex_create:', 'FAIL' if fails else 'ok')
sys.exit(1 if fails else 0)
PY
