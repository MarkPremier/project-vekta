"""ENHANCEMENT: adapt native HD weapon flares in a private VFS copy. See docs/BUILDING.md."""

from pathlib import Path
import hashlib
import sys
import os
import shutil
import struct
import tempfile
import zlib

import kzbuild

FLARE = b"models/weapons/player/m_82_modular_system/effects/flare/model.coretext"
BLOCK = 65536
# How often each 30 Hz flash frame is shown, per variant: port/kz1hd/pc_rates.h, pc_flash_repeats.
REPEATS = (1, 2, 3, 4, 5, 6, 8)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def atlas(raw):
    """Decode the top mip of a 128x128 BC1 flare."""
    pixels = [None] * 16384
    for n, (a, b, bits) in enumerate(struct.iter_unpack("<HHI", raw)):

        def color(v):
            return (255 * (v >> 11) // 31, 255 * ((v >> 5) & 63) // 63, 255 * (v & 31) // 31)

        x, y = color(a), color(b)
        palette = [x, y]
        if a > b:
            palette.extend(tuple((i * c + (3 - i) * d) // 3 for c, d in zip(x, y)) for i in (2, 1))
        else:
            palette.extend((tuple((c + d) // 2 for c, d in zip(x, y)), (0, 0, 0)))
        for i in range(16):
            pixels[(n // 32 * 4 + i // 4) * 128 + n % 32 * 4 + i % 4] = palette[bits & 3]
            bits >>= 2
    return pixels


def bc3(block):
    """Encode a warm flare block using the red channel for palette selection."""

    def encode(c):
        return (c[0] >> 3) << 11 | (c[1] >> 2) << 5 | (c[2] >> 3)

    hi, lo = tuple(map(max, zip(*block))), tuple(map(min, zip(*block)))
    alpha = color = 0
    # BC3 stores the endpoints first, then the interpolated values.
    for i, p in enumerate(block):
        a = round(7 * (hi[3] - p[3]) / max(1, hi[3] - lo[3]))
        b = round(3 * (hi[0] - p[0]) / max(1, hi[0] - lo[0]))
        alpha |= (0, 2, 3, 4, 5, 6, 7, 1)[a] << (3 * i)
        color |= (0, 2, 3, 1)[b] << (2 * i)
    return bytes([hi[3], lo[3]]) + alpha.to_bytes(6, "little") + struct.pack("<HHI", encode(hi), encode(lo), color)


def texture(rgb, stationary=False):
    # ASSUMPTION: gains and opacity approximate the apparent PS2 brightness.
    gain = (0.88, 0.90, 0.88) if stationary else (1.22, 1.26, 1.22)
    pixels = [
        tuple(min(255, int(v * g)) for v, g in zip(c, gain)) + (min(255, c[0] * (2 if stationary else 3)),) for c in rgb
    ]
    result = bytearray()
    for dim in (512, 256, 128, 64, 32, 16, 8):
        # Separable bilinear enlargement and box reduction for lower mips.
        def resample(row):
            if dim <= 128:
                step = 128 // dim
                return [tuple(sum(c) // step for c in zip(*row[i : i + step])) for i in range(0, 128, step)]
            out = []
            for i in range(dim):
                t = max(0, (i + 0.5) * 128 / dim - 0.5)
                a = int(t)
                out.append(tuple(round(x + (y - x) * (t - a)) for x, y in zip(row[a], row[min(127, a + 1)])))
            return out

        rows = [resample(pixels[i : i + 128]) for i in range(0, len(pixels), 128)]
        mip = list(zip(*(resample(col) for col in zip(*rows))))
        for y in range(0, dim, 4):
            for x in range(0, dim, 4):
                result.extend(bc3([p for row in mip[y : y + 4] for p in row[x : x + 4]]))
    require(len(result) == 349504, "DXT5 size mismatch")
    return result


def convert_mesh(old, source, smoke):
    """Use the six radial panels and the end cap of the HD third-person rifle."""
    require(len(old) == 208 and struct.unpack_from(">3I", old, 72) == (4, 129, 1), "unexpected HD mesh")
    require(struct.unpack_from(">3I", source, 72) == (60, 193, 1), "unexpected rifle mesh")
    panels = [struct.unpack_from(">8f", source, 84 + 32 * (4 * p + i)) for p in (0, 1, 2, 3, 4, 5, 8) for i in range(4)]
    base = min(v[1] for v in panels)
    xyz = []
    uv = []
    # ASSUMPTION: projected scale relative to the first-person scope.
    for i, (x, y, z, _, _, _, u, v) in enumerate(panels):
        scale = 0.32 if smoke else 0.86 * (0.92 if i >= 24 else 1)
        xyz.append((x * scale, y if smoke else base + 1.6 * (y - base), z * scale))
        uv.append((u, v))
    result = bytearray(old[:84])
    struct.pack_into(">I", result, 72, 28)
    struct.pack_into(">6f", result, 40, *map(min, zip(*xyz)), *map(max, zip(*xyz)))
    if smoke:
        result[68:72] = source[68:72]
    indices = []
    for i in range(28):
        result.extend(struct.pack(">5f", *xyz[i], *uv[i]))
        if i % 4 == 0:
            u, v = ([a - b for a, b in zip(xyz[j], xyz[i])] for j in (i + 1, i + 2))
            order = (0, 1, 2, 2, 3, 0) if u[0] * v[2] - u[2] * v[0] > 0 else (0, 2, 1, 2, 0, 3)
            indices.extend(i + k for k in order)
    result.extend(struct.pack(">II42H", 42, 1, *indices))
    result.extend(old[184:])
    result.extend(bytes(-len(result) % 16))
    return result


def edit_core(data):
    # Offsets and resource IDs below are specific to this HD lump.
    require(
        hashlib.sha256(data).hexdigest() == "8d7539c989ad94fffc963f87a8f248e791ef2164d90ba43d9b1a1957f8c25540",
        "unsupported AllWeapons.Default.core",
    )

    def word(p):
        return struct.unpack_from(">I", data, p)[0]

    require(data.startswith(b"Core<1.79><PSX3>"), "unknown core version")
    pos = 28
    strings = []
    for _ in range(word(24)):
        size = word(pos)
        pos += 4
        strings.append(bytes(data[pos : pos + size]).rstrip(b"\0").lower().replace(b"\\", b"/"))
        pos = (pos + size + 3) & ~3
    names = {i for i, s in enumerate(strings) if s.split(b":")[-1].lstrip(b"/") == FLARE}
    require(names, "M82 flare path missing")
    # String block sizes may include the count. Check the first group boundary.
    boundary = (24 + word(20) + 3) & ~3
    for candidate in (boundary, boundary + 4):
        if candidate >= pos and word(candidate) >= 24 and (candidate + 4 + word(candidate)) % 16 == 0:
            pos = candidate
            break
    else:
        raise ValueError("invalid core string block")
    matches = []
    textures = {}
    materials = {}
    atlases = {}
    rifle = {}
    objects = {}
    multi = []
    groups = []
    while word(pos) != 0xFFFFFFFF:
        header = pos + 4
        payload = header + word(pos)
        cls, count, _, props = struct.unpack_from(">4I", data, header)
        require(cls < len(strings) and payload % 16 == 0 and payload <= len(data), "invalid core group")
        name = strings[cls]
        row = header + 16 + props * 16
        guid, stream = struct.unpack_from(">II", data, row)
        row += 8
        step = 8 + 16 * bool(guid) + 8 * bool(stream)
        if name in (b"weaponpickupresource", b"weaponmodelsetresource"):
            step += 8
        require(row + count * step <= payload, "short core group")
        pos = payload
        for _ in range(count):
            pos = (pos + 15) & ~15
            size = word(row)
            key = word(row + 4)
            if step == 32:
                objects[key] = (header, row, pos, size)
            if name == b"multimuzzleflashresource":
                multi.append(key)
            row += step
            require(pos + size <= len(data), "short core object")
            if name == b"regularstaticmeshresource" and size >= 68 and word(pos + 28) in names:
                matches.append((row - step, pos, size, word(pos + 68)))
            if name == b"regularstaticmeshresource" and word(row - step + 4) in (31963634, 31963612, 31963590):
                require(b"/rifle_flare/" in strings[word(pos + 28)], "wrong HD rifle asset")
                rifle[word(row - step + 4)] = bytes(data[pos : pos + size])
            if name == b"material" and size >= 36:
                materials[word(row - step + 4)] = word(pos + 32)
            if name == b"texture" and size in (10992, 21904):
                path = strings[word(pos + 16)]
                key = path.split(b"/")[-1].split(b".")[0].decode("ascii", "ignore")
                if b"/gun_flare/" in path and key in ("flash1", "flash2"):
                    require(
                        key not in atlases and word(pos + 32) == word(pos + 36) == 128 and word(pos + 48) == 5,
                        "unexpected atlas layout",
                    )
                    atlases[key] = (pos, size, word(pos + 40))
            if name == b"texture" and size == 349584:
                textures[word(row - step + 4)] = (pos, strings[word(pos + 16)])
            pos = (pos + size + 3) & ~3
        # Some groups pad the final payload to a 16-byte boundary as well.
        if pos % 16 and word(pos) == 0:
            pos = (pos + 15) & ~15
        groups.append((header, row, pos))
    require(len(matches) == 4, "expected four M82 flare variants")
    require(len(rifle) == 3 and len(atlases) == 2, "missing HD rifle assets")
    rgb = []
    for key in ("flash1", "flash2"):
        pos, size, fmt = atlases[key]
        require(fmt == 21 and size == 10992, "unexpected HD DXT1 layout")
        rgb.append(atlas(data[pos + 72 : pos + 72 + 8192]))
    # Preserve all original meshes, materials and textures. Each copy gets a
    # separate ID and GUID so the resource manager can keep both sets resident.
    added = {}

    def word_at(buf, p):
        return struct.unpack_from(">I", buf, p)[0]

    def put(buf, p, v):
        struct.pack_into(">I", buf, p, v)

    def body(key):
        _, _, start, size = objects[key]
        return data[start : start + size]

    def clone(key, buf):
        group, row, _, _ = objects[key]
        new_id = 68000001 + len(added)
        require(new_id not in objects, "flash resource ID collision")
        meta = data[row : row + 32]
        put(meta, 0, len(buf))
        put(meta, 4, new_id)
        meta[8:24] = hashlib.sha256(meta[8:24] + struct.pack(">I", new_id)).digest()[:16]
        added[new_id] = (group, meta, buf)
        return new_id

    adapted_materials = {}
    adapted_meshes = {}
    for i, (row, start, size, material) in enumerate(matches):
        tid = materials[material]
        _, path = textures[tid]
        require(
            tid == (47050996, 47050912, 47050968, 47050940)[i] and b"/gun_flare/newflash" in path,
            "unexpected HD material",
        )
        tex = body(tid)
        tex[72 : 72 + 349504] = texture(rgb[i % 2], i >= 2)
        mat = body(material)
        put(mat, 32, clone(tid, tex))
        adapted_materials[material] = clone(material, mat)
        if i == 2:
            continue
        source = rifle[(31963634, 31963612, 31963634, 31963590)[i]]
        mesh = convert_mesh(data[start : start + size], source, i == 3)
        if i != 3:
            put(mesh, 68, adapted_materials[material])
        key = word(row + 4)
        adapted_meshes[key] = clone(key, mesh)

    # The stationary gun shares the APC effect. Only the emplacement gets
    # the broad radial flames and end cap. Omit the thin star streaks.
    turret = {}
    for key, material in ((31973138, 26253876), (31973116, 26253920)):
        source = body(key)
        require(
            word_at(source, 72) == 36 and word_at(source, 1236) == 54 and len(source) == 1376, "unexpected mounted mesh"
        )
        mesh = source[:84]
        put(mesh, 68, adapted_materials[material])
        put(mesh, 76, 129)
        put(mesh, 72, 16)
        for panel in (0, 1, 2, 5):
            for vertex in range(4):
                q = 84 + 32 * (4 * panel + vertex)
                mesh.extend(source[q : q + 12] + source[q + 24 : q + 32])
        mesh.extend(struct.pack(">II", 24, 1))
        for first in range(0, 16, 4):
            mesh.extend(struct.pack(">6H", *(first + i for i in (0, 2, 1, 2, 0, 3))))
        mesh.extend(source[1352:])
        mesh.extend(bytes(-len(mesh) % 16))
        turret[key] = clone(key, mesh)

    dim, bright, smoke = (adapted_meshes[k] for k in (26253656, 26253612, 26253524))
    rifle_frames = ((dim, dim, dim, smoke), (bright, bright, bright, smoke), (dim, bright, smoke))

    def variant(group, repeat, mounted=False):
        original = body(group)
        ids = []
        for i in range(3 if group == 28077082 else word_at(original, 4)):
            key = word_at(original, 52 + 4 * i)
            seq = body(key)
            frames = struct.unpack_from(">" + str(word_at(seq, 0)) + "I", seq, 36)
            if group == 28077082:
                frames = rifle_frames[i]
                if i == 2:
                    struct.pack_into(">f", seq, 20, 2.0)
                    put(seq, 32, 0x009FFFFF)
            elif mounted:
                frames = [turret.get(k, k) for k in frames]
            elif repeat == 1:
                ids.append(key)
                continue
            frames = [k for k in frames for _ in range(repeat)]
            seq = seq[:36]
            put(seq, 0, len(frames))
            seq.extend(struct.pack(">" + str(len(frames)) + "I", *frames))
            seq.extend(bytes(-len(seq) % 16))
            ids.append(clone(key, seq))
        return clone(group, group_body(original, ids))

    def group_body(original, ids):
        buf = original[:52]
        put(buf, 4, len(ids))
        buf.extend(struct.pack(">" + str(len(ids)) + "I", *ids))
        buf.extend(bytes(-len(buf) % 16))
        return buf

    # MultiMuzzleFlashResource derives from MuzzleFlashResource. The original
    # preload walk visits every child. The shot selector in pcoptions.cpp
    # delegates to one child, preserving the game's own random selection.
    for key in multi:
        original = body(key)

        def choices(mounted):
            # The original's place has no room for all of them: it holds one child, the group of the variants.
            variants = [variant(key, repeat, mounted) for repeat in REPEATS]
            return group_body(original, [clone(key, group_body(original, variants))])

        if key == 28088282:
            weapon = objects[49843248][2]
            require(word(weapon + 432) == key, "unexpected emplacement effect")
            put(data, weapon + 432, clone(key, choices(True)))
        wrapper = choices(False)
        _, row, pos, size = objects[key]
        require(len(wrapper) <= size, "short group")
        data[pos : pos + size] = wrapper.ljust(size, b"\0")

    for h, r, end in reversed(groups):
        copies = [(meta, buf) for group, meta, buf in added.values() if group == h]
        if not copies:
            continue
        rows = b"".join(meta for meta, _ in copies)
        bodies = b"".join(buf for _, buf in copies)
        require(end % 16 == 0 and len(bodies) % 16 == 0, "bad group alignment")
        data[end:end] = bodies
        data[r:r] = rows
        put(data, h - 4, word(h - 4) + len(rows))
        put(data, h + 4, word(h + 4) + len(copies))


def build(src, dst):
    # The VFS file may be a hard link or symlink to the original. Never open
    # it for writing. Replace the directory entry only after a successful copy.
    require(
        os.path.normcase(os.path.abspath(src)) != os.path.normcase(os.path.abspath(dst)),
        "source must be outside the VFS destination",
    )
    with open(src, "rb") as f:
        magic, _, comp, toc, width, count, block, _ = struct.unpack(">4sI4sIIIII", f.read(32))
        table = 32 + width * count
        require(
            magic == b"PSAR"
            and comp == b"zlib"
            and width == 30
            and block == BLOCK
            and count >= 2
            and table <= toc <= min(os.fstat(f.fileno()).st_size, 64 << 20),
            "unsupported PSARC",
        )
        f.seek(0)
        header = bytearray(f.read(toc))

        def entry(i):
            p = 32 + width * i
            (idx,) = struct.unpack_from(">I", header, p + 16)
            length = int.from_bytes(header[p + 20 : p + 25], "big")
            f.seek(int.from_bytes(header[p + 25 : p + 30], "big"))
            require(length <= 512 << 20, "unexpected entry size")
            data = bytearray()
            while len(data) < length:
                (size,) = struct.unpack_from(">H", header, table + 2 * idx)
                chunk = f.read(size or BLOCK)
                expected = min(BLOCK, length - len(data))
                require(len(chunk) == (size or BLOCK), "short PSARC block")
                if size:
                    try:
                        decoder = zlib.decompressobj()
                        decoded = decoder.decompress(chunk, expected + 1)
                        if decoder.eof:
                            chunk = decoded
                    except zlib.error:
                        pass  # uncompressed last block
                require(len(chunk) == expected, "bad PSARC block")
                data.extend(chunk)
                idx += 1
            return data

        names = entry(0).lower().replace(b"\\", b"/").splitlines()
        hits = [i for i, s in enumerate(names, 1) if s.rsplit(b"/", 1)[-1] == b"allweapons.default.core"]
        require(len(hits) == 1 and hits[0] < count, "expected one AllWeapons.Default.core")
        i = hits[0]
        data = entry(i)
        blocks = (len(data) + BLOCK - 1) // BLOCK
        edit_core(data)
        # More texture blocks need extra size records in the archive table.
        extra = (len(data) + BLOCK - 1) // BLOCK - blocks
        if extra:
            first = struct.unpack_from(">I", header, 32 + width * i + 16)[0]
            split = table + 2 * (first + blocks)
            header[split:split] = bytes(2 * extra)
            struct.pack_into(">I", header, 12, len(header))
            for j in range(count):
                q = 32 + width * j
                index = struct.unpack_from(">I", header, q + 16)[0]
                if index >= first + blocks:
                    struct.pack_into(">I", header, q + 16, index + extra)
                offset = int.from_bytes(header[q + 25 : q + 30], "big")
                header[q + 25 : q + 30] = (offset + 2 * extra).to_bytes(5, "big")
        header[32 + width * i + 20 : 32 + width * i + 25] = len(data).to_bytes(5, "big")
        p = 32 + width * i
        (idx,) = struct.unpack_from(">I", header, p + 16)
        with tempfile.TemporaryDirectory(dir=os.path.dirname(dst)) as tmp:
            path = os.path.join(tmp, "flash.psarc")
            with open(path, "wb") as out:
                out.write(header)
                f.seek(toc)
                shutil.copyfileobj(f, out, 1024 * 1024)
                # Relocate just this entry so other offsets stay valid even if
                # the recompressed vertices take more space.
                header[p + 25 : p + 30] = out.tell().to_bytes(5, "big")
                for off in range(0, len(data), BLOCK):
                    raw = data[off : off + BLOCK]
                    compressed = zlib.compress(raw)
                    chunk = compressed if len(compressed) < len(raw) else raw
                    struct.pack_into(">H", header, table + idx * 2, len(chunk) % BLOCK)
                    out.write(chunk)
                    idx += 1
                out.seek(0)
                out.write(header)
            os.replace(path, dst)


def wanted(folder):
    """The saved choice in folder's kz1hd_pc.ini, read as pcoptions.cpp's ini_read does."""
    style = ""
    try:
        text = (Path(folder) / "kz1hd_pc.ini").read_text(encoding="utf8", errors="replace")
    except OSError:
        return False
    for line in text.splitlines():
        key, eq, value = line.partition("=")
        if eq and not line.startswith("#") and key.strip() == "muzzle_flash":
            style = value.strip()
    return style == "ps2"


def discard(env):
    """Free the 3 GB of an earlier PS2 Style start. Only the archive this script made goes."""
    base = Path(env.get("PS3_VFS_ROOT") or env["KZ_VFS"]).absolute()
    mount = base.with_name(base.name + "-flash")
    dst = mount / "PS3_GAME/USRDIR/data_ps3.psarc"
    try:
        if (mount / ".vekta-flash").is_file() and dst.resolve() == mount.parent.resolve() / dst.relative_to(base.parent):
            (mount / "flash.version").unlink(missing_ok=True)
            dst.unlink(missing_ok=True)
    except OSError:
        pass  # in use by a running game: the next start tries again


def select(env):
    """Return an alternate mount for this launch, leaving saves and INI in cwd."""
    base = Path(env.get("PS3_VFS_ROOT") or env["KZ_VFS"]).absolute()
    game = base / "PS3_GAME"
    archive = Path("USRDIR/data_ps3.psarc")
    src = game / archive
    if not src.is_file():
        return None  # no game folder yet, or its archive is still to come (kzbuild.py data)
    mount = base.with_name(base.name + "-flash")
    dst = mount / "PS3_GAME" / archive
    # Never replace an unrelated folder or follow a redirected cache into the installation.
    require(mount.resolve() == base.parent.resolve() / mount.name, "redirected flash cache")
    require(dst.parent.resolve() == mount.resolve() / "PS3_GAME" / archive.parent, "redirected archive directory")
    stamp = mount / "flash.version"
    marker = mount / ".vekta-flash"
    if not marker.is_file():
        require(not mount.exists() or not any(mount.iterdir()), "flash cache folder already in use")
        mount.mkdir(parents=True, exist_ok=True)
        marker.touch(exist_ok=False)
    info = src.stat()
    key = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    signature = f"{key} {src.resolve()} {info.st_size} {info.st_mtime_ns}"
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not (
        dst.is_file() and stamp.is_file() and stamp.read_text(encoding="utf8") == f"{signature} {dst.stat().st_size}"
    ):
        if sys.stderr is not None:
            print("Preparing PS2-style flashes from HD assets...", file=sys.stderr, flush=True)
        stamp.unlink(missing_ok=True)
        build(src, dst)
        stamp.write_text(f"{signature} {dst.stat().st_size}", encoding="utf8")
    # Mirror only read-only game inputs. Never copy user data or the EDAT.
    for path in game.rglob("*"):
        rel = path.relative_to(game)
        if rel in (archive, archive.with_suffix(".psarc.edat")) or not path.is_file():
            continue
        target = mount / "PS3_GAME" / rel
        require(mount.resolve() in target.parent.resolve().parents, "redirected cache directory")
        if target.is_file() and target.samefile(path):
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        kzbuild.link_or_copy(str(path), str(target))
    return mount.as_posix()


def choose(env, warn, folder):
    """The mount for the style saved in folder (the game's saves folder), or None for the game's own archive."""
    if not wanted(folder):
        discard(env)
        return None
    try:
        return select(env)
    except (ValueError, OSError, struct.error, kzbuild.Fail) as exc:
        warn(f"Using PS3 Style because PS2 Style could not be prepared ({exc}).")
        return None


if __name__ == "__main__":
    print(choose(kzbuild.resolve(), lambda msg: print(msg, file=sys.stderr), os.getcwd()) or "")
