"""ENHANCEMENT: enlarge the M82 flare in a private VFS copy. See docs/dev/formats.md."""
import math
import os
import shutil
import struct
import tempfile
import zlib

FLARE = b"weapons/player/m_82_modular_system/effects/flare.coretext"
BLOCK = 65536


def require(ok, message):
    if not ok:
        raise ValueError(message)


def enlarge(data, start, end):
    # ASSUMPTION: 35% more reach about the muzzle attachment approximates the
    # fuller PS2 silhouette. Keep timing, materials and all other meshes intact.
    count, = struct.unpack_from(">I", data, start + 64)
    pos = start + 68
    require(count > 0, "empty flare mesh")
    for _ in range(count):
        _, vertices, fmt, arrays = struct.unpack_from(">4I", data, pos)
        pos += 16
        require(vertices and arrays == 1 and fmt & 0x80 and not fmt & ~0x60e7, "unknown flare vertex format")
        stride = 12 + (12 if fmt & 64 else 0) + (4 if fmt & 32 else 0) + (4 if fmt & 0x6000 else 0) + 8 * (fmt & 7)
        require(pos + vertices * stride + 8 <= end, "short vertex buffer")
        for _ in range(vertices):
            xyz = struct.unpack_from(">3f", data, pos)
            require(all(math.isfinite(v) for v in xyz), "invalid flare position")
            struct.pack_into(">3f", data, pos, *(v * 1.35 for v in xyz))
            pos += stride
        indices, kind = struct.unpack_from(">II", data, pos)
        require(kind == 1 and indices and indices % 3 == 0, "unknown flare indices")
        pos = (pos + 8 + 2 * indices + 14 + 3) & ~3
        require(pos <= (end + 3) & ~3, "short flare primitive")


def edit_core(data):
    def word(p):
        return struct.unpack_from(">I", data, p)[0]

    require(data.startswith(b"Core<1.79><PSX3>"), "unknown core version")
    pos = 28
    strings = []
    for _ in range(word(24)):
        size = word(pos)
        pos += 4
        strings.append(bytes(data[pos:pos + size]).rstrip(b"\0").lower().replace(b"\\", b"/"))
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
    while word(pos) != 0xffffffff:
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
            row += step
            require(pos + size <= len(data), "short core object")
            # ASSUMPTION: CoreTextFilename is at word 4 or 5 as in other resources.
            if name in (b"regularstaticmeshresource", b"regularstaticmeshresourceps3") and size >= 68:
                if word(pos + 16) in names or word(pos + 20) in names:
                    matches.append((pos, pos + size))
            pos = (pos + size + 3) & ~3
        # Some groups pad the final payload to a 16-byte boundary as well.
        if pos % 16 and word(pos) == 0:
            pos = (pos + 15) & ~15
    require(len(matches) == 1, "expected exactly one M82 flare mesh")
    enlarge(data, *matches[0])


def build(src, dst):
    # The VFS file may be a hard link or symlink to the original. Never open
    # it for writing. Replace the directory entry only after a successful copy.
    require(os.path.normcase(os.path.abspath(src)) != os.path.normcase(os.path.abspath(dst)),
            "source must be outside the VFS destination")
    with open(src, "rb") as f:
        magic, _, comp, toc, width, count, block, _ = struct.unpack(">4sI4sIIIII", f.read(32))
        table = 32 + width * count
        require(magic == b"PSAR" and comp == b"zlib" and width == 30 and block == BLOCK
                and count >= 2 and table <= toc <= min(os.fstat(f.fileno()).st_size, 64 << 20), "unsupported PSARC")
        f.seek(0)
        header = bytearray(f.read(toc))

        def entry(i):
            p = 32 + width * i
            idx, = struct.unpack_from(">I", header, p + 16)
            length = int.from_bytes(header[p + 20:p + 25], "big")
            f.seek(int.from_bytes(header[p + 25:p + 30], "big"))
            require(length <= 512 << 20, "unexpected entry size")
            data = bytearray()
            while len(data) < length:
                size, = struct.unpack_from(">H", header, table + 2 * idx)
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
        edit_core(data)
        p = 32 + width * i
        idx, = struct.unpack_from(">I", header, p + 16)
        with tempfile.TemporaryDirectory(dir=os.path.dirname(dst)) as tmp:
            path = os.path.join(tmp, "flash.psarc")
            with open(path, "wb") as out:
                f.seek(0)
                shutil.copyfileobj(f, out, 1024 * 1024)
                # Relocate just this entry so other offsets stay valid even if
                # the recompressed vertices take more space.
                header[p + 25:p + 30] = out.tell().to_bytes(5, "big")
                for off in range(0, len(data), BLOCK):
                    raw = data[off:off + BLOCK]
                    compressed = zlib.compress(raw)
                    chunk = compressed if len(compressed) < len(raw) else raw
                    struct.pack_into(">H", header, table + idx * 2, len(chunk) % BLOCK)
                    out.write(chunk)
                    idx += 1
                out.seek(0)
                out.write(header)
            os.replace(path, dst)
