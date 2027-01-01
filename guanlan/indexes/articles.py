"""Portable article packs. Deltas address (url, title) and edit individual postings.

Only a fixed schema and values cross the wire. Never deserialize SQL, pickle or
SQLite pages. Content fingerprints ignore SQLite allocation and zlib versions.
"""

from __future__ import annotations

import hashlib
import json
import shutil
import sqlite3
import struct
import zlib
from contextlib import closing
from pathlib import Path

U32 = struct.Struct("<I")
ENTRY = struct.Struct("<BI")
REMOVE = 0xFFFF
SCHEMA = """
CREATE TABLE articles (url TEXT, title TEXT, topic TEXT, origin TEXT, parent TEXT,
    body_chars INTEGER, signals BLOB, stamp BLOB, UNIQUE(url,title));
CREATE TABLE terms (term TEXT PRIMARY KEY, n INTEGER, ids BLOB) WITHOUT ROWID;
CREATE TABLE stats (documents INTEGER);
CREATE TABLE sections (topic TEXT, origin TEXT, PRIMARY KEY (topic,origin)) WITHOUT ROWID;
CREATE TABLE phrases (name TEXT PRIMARY KEY, df INTEGER) WITHOUT ROWID;
PRAGMA user_version=9;
"""


def _open(path: Path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)


def _metadata(path: Path) -> dict:
    with closing(_open(path)) as db:
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (8, 9):
            raise ValueError("unsupported article schema")
        rows = []
        for rid, *row in db.execute("SELECT rowid,* FROM articles ORDER BY rowid"):
            if rid != len(rows) + 1:
                raise ValueError("non-contiguous article ids")
            if version == 8 and len(row[6]) == 7:
                row[6] += b"\0"
            row[6] = row[6].hex()
            if row[7] is not None:
                row[7] = row[7].hex()
            rows.append(row)
        if db.execute("SELECT documents FROM stats").fetchall() != [(len(rows),)]:
            raise ValueError("inconsistent article count")
        return {
            "rows": rows,
            "sections": [list(r) for r in db.execute("SELECT * FROM sections ORDER BY 1,2")],
            "phrases": [list(r) for r in db.execute("SELECT * FROM phrases ORDER BY 1")],
        }


def _unzip(n, raw):
    if not 0 < n <= 250000:
        raise ValueError("bad postings count")
    if n > 16:
        decoder = zlib.decompressobj()
        raw = decoder.decompress(raw, n * 4 + 1)
        if not decoder.eof or decoder.unused_data:
            raise ValueError("invalid posting compression")
    if len(raw) != n * 4:
        raise ValueError("invalid posting length")
    return raw


def _terms(path: Path):
    with closing(_open(path)) as db:
        db.text_factory = bytes
        for term, n, raw in db.execute("SELECT term,n,ids FROM terms ORDER BY term"):
            yield term, _unzip(n, raw)


def _json(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()


def fingerprint(path: Path) -> str:
    digest = hashlib.sha256(_json(_metadata(path)))
    for term, raw in _terms(path):
        digest.update(ENTRY.pack(len(term), len(raw)))
        digest.update(term)
        digest.update(raw)
    return digest.hexdigest()


def _posting(raw, translate=None):
    values = {}
    for (value,) in struct.iter_unpack("<I", raw):
        doc = (value >> 12) & 0x3FFFF
        if translate is not None:
            doc = translate.get(doc, 0)
        if doc:
            values[doc] = (value & 4095) | ((value >> 30) << 12)
    return values


def _join(first, second):
    """Full outer merge on the sorted term stream in bounded memory."""
    a, b = next(first, None), next(second, None)
    while a or b:
        if not b or (a and a[0] < b[0]):
            yield a[0], a[1], None
            a = next(first, None)
        elif not a or b[0] < a[0]:
            yield b[0], None, b[1]
            b = next(second, None)
        else:
            yield a[0], a[1], b[1]
            a, b = next(first, None), next(second, None)


def _mapping(order, n):
    if len(order) == n and all(doc == i for i, doc in enumerate(order, 1)):
        return None
    return {old: new for new, old in enumerate(order, 1) if old}


def encode(target: Path, base: Path | None = None) -> bytes:
    """Strip stable values before compression. Partition ids and flags by byte."""
    final = _metadata(target)
    prior = _metadata(base) if base else {"rows": []}
    ids = {tuple(row[:2]): i for i, row in enumerate(prior["rows"], 1)}
    order = [ids.get(tuple(row[:2]), 0) for row in final["rows"]]
    translate = _mapping(order, len(ids))
    changed = [
        [i, row]
        for i, (doc, row) in enumerate(zip(order, final["rows"]))
        if not doc or prior["rows"][doc - 1] != row
    ]
    header = _json(
        [
            order if translate is not None else None,
            changed,
            {k: final[k] for k in ("sections", "phrases") if final[k] != prior.get(k)},
        ]
    )
    directory = bytearray()
    columns: tuple[bytearray, ...] = tuple(bytearray() for _ in range(5))
    before = _terms(base) if base else iter(())
    for term, old, new in _join(before, _terms(target)):
        if translate is None and old == new:
            continue
        x = _posting(old or b"", translate)
        y = _posting(new or b"")
        if x == y:
            continue
        changes = [
            (doc, y.get(doc, REMOVE))
            for doc in sorted(x.keys() | y.keys())
            if x.get(doc) != y.get(doc)
        ]
        directory.extend(ENTRY.pack(len(term), len(changes)))
        directory.extend(term)
        prev = 0
        for doc, mask in changes:
            gap = doc - prev
            columns[0].append(gap & 255)
            columns[1].append((gap >> 8) & 255)
            columns[2].append(gap >> 16)
            columns[3].append(mask & 255)
            columns[4].append(mask >> 8)
            prev = doc
    return b"".join(
        (b"GLA1", struct.pack("<II", len(header), len(directory)), header, directory, *columns)
    )


def _changes(raw: bytes, start: int, end: int, size: int):
    n, extra = divmod(len(raw) - end, 5)
    if n < 0 or extra:
        raise ValueError("misaligned article payload")
    pos = end
    while start < end:
        width, count = ENTRY.unpack_from(raw, start)
        start += ENTRY.size
        term = raw[start : start + width]
        start += width
        if not width or not 1 <= count <= size or pos + count > end + n:
            raise ValueError("bad edit count")
        edits = {}
        doc = 0
        for j in range(pos, pos + count):
            gap = raw[j] | raw[j + n] << 8 | raw[j + n * 2] << 16
            doc += gap
            flags = raw[j + n * 3] | raw[j + n * 4] << 8
            if not gap or doc > size or (flags >= 16384 and flags != REMOVE):
                raise ValueError("bad posting edit")
            edits[doc] = flags
        yield term, edits
        pos += count
    if start != end or pos != end + n:
        raise ValueError("truncated article payload")


def _edit(old, edits, translate=None):
    values = _posting(old or b"", translate)
    for doc, mask in (edits or {}).items():
        if mask == REMOVE:
            del values[doc]
        else:
            values[doc] = mask
    return b"".join(
        U32.pack((doc << 12) | (mask & 4095) | ((mask >> 12) << 30))
        for doc, mask in sorted(values.items())
    )


def _merge(base, patches, translate):
    for term, old, edits in _join(_terms(base) if base else iter(()), patches):
        if not edits and translate is None:
            result = old
        else:
            result = _edit(old, edits, translate)
        if result:
            yield (
                term.decode(),
                len(result) // 4,
                zlib.compress(result, 6) if len(result) > 64 else result,
            )


def _update_copy(base, dest, changed, tables, patches):
    """Only for a byte-verified previous build with stable article ids."""
    shutil.copyfile(base, dest)
    with closing(sqlite3.connect(dest)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN")
        db.executemany(
            "UPDATE articles SET topic=?,origin=?,parent=?,body_chars=?,signals=?,stamp=? "
            "WHERE rowid=?",
            ((*row[2:], i + 1) for i, row in changed),
        )
        for table in ("sections", "phrases"):
            if table in tables:
                db.execute(f"DELETE FROM {table}")
                db.executemany(f"INSERT INTO {table} VALUES(?,?)", tables[table])
        for term, edits in patches:
            name = term.decode()
            row = db.execute("SELECT n, ids FROM terms WHERE term=?", (name,)).fetchone()
            raw = _edit(_unzip(*row) if row else b"", edits)
            if raw:
                db.execute(
                    "INSERT OR REPLACE INTO terms VALUES(?,?,?)",
                    (name, len(raw) // 4, zlib.compress(raw, 6) if len(raw) > 64 else raw),
                )
            else:
                db.execute("DELETE FROM terms WHERE term=?", (name,))
        db.commit()
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("article integrity check failed")


def restore(raw: bytes, dest: Path, base: Path | None = None, *, verified_copy=False) -> None:
    if raw[:4] != b"GLA1" or dest.exists():
        raise ValueError("bad article archive or existing target")
    h, d = struct.unpack_from("<II", raw, 4)
    order, changed, tables = json.loads(raw[12 : 12 + h])
    meta = _metadata(base) if base else {"rows": []}
    prior = meta["rows"]
    if order is None:
        order = list(range(1, len(prior) + 1))
    if not 0 < len(order) <= 250000:
        raise ValueError("bad document count")
    translate = _mapping(order, len(prior))
    rows = [prior[doc - 1] if doc else None for doc in order]
    for i, row in changed:
        rows[i] = row
    for row in rows:
        row[6] = bytes.fromhex(row[6])
        if row[7] is not None:
            row[7] = bytes.fromhex(row[7])
    meta.update(tables)
    patches = _changes(raw, 12 + h, 12 + h + d, len(rows))
    if base and verified_copy and translate is None:
        with closing(_open(base)) as source:
            if source.execute("PRAGMA user_version").fetchone() == (9,):
                _update_copy(base, dest, changed, tables, patches)
                return
    # Use a new, private DB. The caller verifies and atomically publishes it.
    with closing(sqlite3.connect(dest)) as db:
        db.executescript(SCHEMA)
        db.executemany("INSERT INTO articles VALUES(?,?,?,?,?,?,?,?)", rows)
        db.execute("INSERT INTO stats VALUES(?)", (len(rows),))
        db.executemany("INSERT INTO sections VALUES(?,?)", meta["sections"])
        db.executemany("INSERT INTO phrases VALUES(?,?)", meta["phrases"])
        db.executemany("INSERT INTO terms VALUES(?,?,?)", _merge(base, patches, translate))
        db.commit()
        db.execute("VACUUM")
        if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("article integrity check failed")
