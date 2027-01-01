"""Lossless GLR2 -> GLR3 conversion and compact transport. No query-time rebuild."""

import hashlib
import struct
import zlib
from pathlib import Path

HEADER = struct.Struct("<4sIII")
U32 = struct.Struct("<I")
PAIR = struct.Struct("<HI")
BUCKETS = 65537
MASK = (1 << 23) - 1


def compact(data: bytes) -> bytes:
    """Prefix directory, then (suffix, 9-bit title count | 23-bit word offset)."""
    magic, count, blocks, size = HEADER.unpack_from(data)
    if magic == b"GLR3":
        return data
    if magic != b"GLR2" or count > 65535 or blocks != (count + 15) // 16:
        raise ValueError("unknown reference format")
    base = 20 + blocks * 4
    offsets = struct.unpack_from(f"<{blocks + 1}I", data, 16)
    if offsets[-1] != len(data):
        raise ValueError("bad reference length")
    bucket = bytearray()
    records = bytearray()
    ids = bytearray()
    upper = -1
    for i in range(size):
        key, start, _, end = struct.unpack_from("<4I", data, base + i * 8)
        if not 2 <= end - start <= 8192 or end > offsets[0]:
            raise ValueError("bad posting bounds")
        if key >> 16 > upper:
            bucket.extend(U32.pack(i) * ((key >> 16) - upper))
            upper = key >> 16
        titles = struct.unpack_from("<H", data, start)[0]
        if titles >= 512 or titles * 2 > end - start - 2:
            raise ValueError("title count does not fit GLR3")
        records.extend(PAIR.pack(key & 65535, (titles << 23) | (len(ids) // 2)))
        ids.extend(data[start + 2 : end])
    if len(ids) // 2 > MASK:
        raise ValueError("posting list does not fit GLR3")
    bucket.extend(U32.pack(size) * (65536 - upper))
    records.extend(PAIR.pack(0, len(ids) // 2))
    delta = base + len(bucket) + len(records) + len(ids) - offsets[0]
    return b"".join(
        (
            HEADER.pack(b"GLR3", count, blocks, size),
            struct.pack(f"<{blocks + 1}I", *(x + delta for x in offsets)),
            bucket,
            records,
            ids,
            data[offsets[0] :],
        )
    )


def _parts(data: bytes):
    magic, count, blocks, size = HEADER.unpack_from(data)
    if magic != b"GLR3" or not 0 < count <= 65535 or blocks != (count + 15) // 16:
        raise ValueError("bad GLR3 header")
    base = 20 + blocks * 4
    offsets = struct.unpack_from(f"<{blocks + 1}I", data, 16)
    if offsets[-1] != len(data) or offsets[0] < base + BUCKETS * 4 + (size + 1) * 6:
        raise ValueError("bad GLR3 offsets")
    yield data[:16]
    yield data[base : offsets[0]]
    for start, end in zip(offsets, offsets[1:]):
        decoder = zlib.decompressobj()
        block = decoder.decompress(data[start:end], 65536)
        if not decoder.eof or decoder.unused_data or len(block) >= 65536:
            raise ValueError("bad GLR3 text")
        yield block


def fingerprint(data: bytes) -> str:
    # Deflate implementations may emit different bytes for identical blocks.
    digest = hashlib.sha256()
    for part in _parts(data):
        digest.update(U32.pack(len(part)))
        digest.update(part)
    return digest.hexdigest()


def transport(data: bytes) -> bytes:
    # Only the text is transferred. The same deterministic bigrams can be
    # regenerated from these exact blocks at install time on a cold machine.
    parts = _parts(data)
    header = next(parts)
    next(parts)
    return header + b"\n".join(parts)


def restore(raw: bytes, dest: Path) -> None:
    """Bounded memory rebuild. Keep 16-bit ids as bytes, not Python integer lists."""
    import re

    magic, count, blocks, size = HEADER.unpack_from(raw)
    rows = raw[16:].split(b"\n")
    if magic != b"GLR3" or count != len(rows) or count > 65535 or blocks != (count + 15) // 16:
        raise ValueError("bad reference payload")
    titles: dict[int, bytearray] = {}
    texts: dict[int, bytearray] = {}
    han = re.compile(r"[\u3400-\u9fff]{2,}")
    for i, row in enumerate(rows):
        _, title, body = row.decode().split("\t")
        number = struct.pack("<H", i)
        for field, index in ((title, titles), (body, texts)):
            keys = {
                (ord(a) << 16) | ord(b)
                for word in han.findall(field)
                for a, b in zip(word, word[1:])
            }
            for key in keys:
                if key not in index:
                    index[key] = bytearray(number)
                elif index is titles or len(index[key]) <= 1024:
                    index[key].extend(number)
    keys = sorted(titles.keys() | {k for k, v in texts.items() if len(v) <= 1024})
    if len(keys) != size:
        raise ValueError("reference token count mismatch")
    table = bytearray()
    ids = bytearray()
    base = 20 + 4 * blocks + 8 * (size + 1)
    for key in keys:
        head = titles.get(key, b"")
        body = texts.get(key, b"")
        table.extend(struct.pack("<II", key, base + len(ids)))
        ids.extend(struct.pack("<H", len(head) // 2))
        ids.extend(head)
        if len(body) <= 1024:
            ids.extend(body)
    table.extend(struct.pack("<II", 0xFFFFFFFF, base + len(ids)))
    del titles, texts, keys
    offsets = bytearray()
    compressed = bytearray()
    for i in range(0, len(rows), 16):
        offsets.extend(U32.pack(base + len(ids) + len(compressed)))
        compressed.extend(zlib.compress(b"\n".join(rows[i : i + 16]), 7))
    offsets.extend(U32.pack(base + len(ids) + len(compressed)))
    dest.write_bytes(compact(b"".join((b"GLR2", raw[4:16], offsets, table, ids, compressed))))
