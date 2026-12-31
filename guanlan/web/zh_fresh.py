"""Bounded incremental citation discovery for public Chinese article directories.

The wheel is immutable. Keep recently seen public links, their titles,
scheduling information and unordered term fingerprints from verified articles
that are new or differ from the packaged snapshot.
No query, user input or page text is persisted here. A path must still be
acceptable to the current version on use.
"""

from __future__ import annotations

import struct
import sys
import time
import zlib
from bisect import bisect_left
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING
from urllib.parse import urlsplit

from guanlan.web.zh_directory import (
    SITES,
    Entry,
    body_stamp,
    grams,
    site_for,
    updatable,
    valid_entry,
)

if TYPE_CHECKING:
    import sqlite3

_DAY = 86400
_TTL = 30 * _DAY
_LIMIT = 256
_CHAPTERS = 64
_PER_ANTHOLOGY = 12
_PER_PAGE = 768
_SCHEMA = (
    "CREATE TABLE IF NOT EXISTS visits (host TEXT PRIMARY KEY, ready INTEGER, failures INTEGER)",
    "CREATE TABLE IF NOT EXISTS links (url TEXT PRIMARY KEY, title TEXT, topic TEXT, "
    "origin TEXT, seen INTEGER)",
    "CREATE TABLE IF NOT EXISTS sections (origin TEXT PRIMARY KEY, checked INTEGER)",
    "CREATE TABLE IF NOT EXISTS passages (url TEXT PRIMARY KEY, terms BLOB, updated INTEGER)",
    "CREATE TABLE IF NOT EXISTS chapters (url TEXT, title TEXT, topic TEXT, "
    "origin TEXT, parent TEXT, terms BLOB, updated INTEGER, PRIMARY KEY(url,title)) WITHOUT ROWID",
)


def _path() -> Path:
    from guanlan.web.search_service import cache_dir

    return cache_dir() / "zh-citations-v1.sqlite3"


def _open() -> sqlite3.Connection:
    import sqlite3

    target = _path()
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if target.is_symlink():
        raise OSError
    db = sqlite3.connect(target, timeout=0.006)
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA max_page_count=512")
        db.execute("BEGIN IMMEDIATE")
        for sql in _SCHEMA:
            db.execute(sql)
    except sqlite3.Error:
        db.close()
        raise
    return db


def snapshot() -> tuple[list[Entry], set[str], set[str]]:
    """Fail closed on an invalid cache, and never create a cache during lookup."""
    try:
        import sqlite3
    except ImportError:
        return [], set(), set()
    try:
        target = _path()
        if not target.is_file() or target.is_symlink() or target.stat().st_size > 2_097_152:
            return [], set(), set()
        with closing(sqlite3.connect(f"{target.as_uri()}?mode=ro", uri=True, timeout=0.006)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            now = int(time.time())
            # Read caches written by the previous version without a migration
            # on the read path. Refreshing links cannot extend a passage's TTL.
            tables = {s for (s,) in db.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name IN ('passages','chapters')"
            )}
            indexed = "passages" in tables
            children = []
            if "chapters" in tables:
                rows = db.execute(
                    "SELECT url,title,topic,origin,parent,terms FROM chapters "
                    "WHERE updated BETWEEN ? AND ? AND typeof(terms)='blob' "
                    "AND length(terms) BETWEEN 4 AND 3072 ORDER BY updated DESC,url,title LIMIT ?",
                    (now - _TTL, now, _CHAPTERS),
                )
                children = [
                    child
                    for *values, parent, packed in rows
                    if all(isinstance(s, str) for s in (*values, parent)) and parent
                    and valid_entry(child := Entry(*values, parent=parent, passage_bits=packed))
                    and updatable(child)
                ]
            extra = (
                "LEFT JOIN passages p ON p.url=l.url AND p.updated BETWEEN ?1 AND ?2 "
                "AND typeof(p.terms)='blob' AND length(p.terms) BETWEEN 4 AND 3072 "
                if indexed else ""
            )
            rows = db.execute(
                "SELECT l.url,l.title,l.topic,l.origin," + ("p.terms " if indexed else "NULL ")
                + "FROM links l " + extra
                + "WHERE l.seen BETWEEN ?1 AND ?2 ORDER BY l.seen DESC,l.url LIMIT ?3",
                (now - _TTL, now, _LIMIT - len(children)),
            )
            links = [
                row
                for *values, packed in rows
                if all(isinstance(s, str) for s in values)
                and valid_entry(row := Entry(*values, passage_bits=packed or b""))
            ]
            # Selection is advisory. reserve() below still checks both
            # deadlines inside the write transaction for concurrent readers.
            busy = {
                host
                for (host,) in db.execute(
                    "SELECT host FROM visits WHERE ready > ? LIMIT 256", (time.time(),)
                )
                if host in SITES
            }
            checked = {
                url
                for (url,) in db.execute(
                    "SELECT origin FROM sections WHERE checked > ? LIMIT 4096",
                    (now - 7 * _DAY,),
                )
                if isinstance(url, str)
            }
            return links + children, busy, checked
    except (OSError, ValueError, sqlite3.Error):
        return [], set(), set()


def recent() -> list[Entry]:
    return snapshot()[0]


def _code(term: str) -> int:
    return zlib.crc32(term.encode("utf-8")) & 0xFFFFFF


def _pack(body: str, *, minimum: int = 48) -> bytes:
    """Keep a fixed-size sample of unordered term IDs and eight coarse zones.

    Priority by ID samples across the whole article without saving an ordered
    prefix. Collisions and sampling losses are possible. This is retrieval only.
    """
    if len(body) < minimum or len(body) > 60000:
        return b""
    text = body[:12000]
    zones: dict[int, int] = {}
    width = (len(text) + 7) // 8
    for i in range(8):
        for term in grams(text[i * width : (i + 1) * width + 1]):
            code = _code(term)
            zones[code] = zones.get(code, 0) | (1 << i)
    return b"".join(
        struct.pack("<I", code << 8 | zones[code]) for code in sorted(zones)[:_PER_PAGE]
    )


def probes(terms: set[str]) -> tuple[tuple[str, int], ...]:
    """Prepare once for the whole lookup, not once per citation."""
    return tuple((term, _code(term) << 8) for term in terms)


def match(packed: bytes, terms: set[str]) -> dict[str, int]:
    return lookup(packed, probes(terms))


def lookup(packed: bytes, keys: tuple[tuple[str, int], ...]) -> dict[str, int]:
    if not isinstance(packed, bytes) or not 4 <= len(packed) <= 4 * _PER_PAGE or len(packed) % 4:
        return {}
    # The blob is sorted by the upper 24 bits of little-endian integers.
    # Let bisect work on a zero-copy view on the common little-endian hosts.
    words = (
        memoryview(packed).cast("I")
        if sys.byteorder == "little" and struct.calcsize("I") == 4
        else struct.unpack(f"<{len(packed) // 4}I", packed)
    )
    hits = {}
    for term, base in keys:
        pos = bisect_left(words, base)
        if pos < len(words) and 0 < (mask := words[pos] - base) < 256:
            hits[term] = mask
    return hits


def _prune(db: sqlite3.Connection, now: int) -> None:
    db.execute("DELETE FROM chapters WHERE updated < ?", (now - _TTL,))
    db.execute(
        "DELETE FROM chapters WHERE (url,title) IN (SELECT url,title FROM chapters "
        "ORDER BY updated DESC,url,title LIMIT -1 OFFSET ?)",
        (_CHAPTERS,),
    )
    db.execute("DELETE FROM links WHERE seen < ?", (now - _TTL,))
    db.execute(
        "DELETE FROM links WHERE url IN (SELECT url FROM links "
        "ORDER BY seen DESC,url LIMIT -1 OFFSET (? - (SELECT count(*) FROM chapters)))",
        (_LIMIT,),
    )
    db.execute(
        "DELETE FROM passages WHERE updated < ? OR url NOT IN (SELECT url FROM links)",
        (now - _TTL,),
    )


def index_read(row: Entry, body: str, *, packaged: bool = False) -> bool:
    """Update a discovered link or a verified new/revised page in the package."""
    if row.parent or not updatable(row) or not valid_entry(row):
        return False
    if not (packed := _pack(body)):
        return False
    try:
        import sqlite3
    except ImportError:
        return False
    try:
        now = int(time.time())
        with closing(_open()) as db:
            if packaged:
                # This entry comes from the immutable directory. Never bind a
                # previous heading's fingerprint to a newer one, or vice versa.
                db.execute(
                    "INSERT INTO links VALUES (?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET "
                    "seen=excluded.seen WHERE title=excluded.title AND topic=excluded.topic "
                    "AND origin=excluded.origin",
                    (row.url, row.title, row.topic, row.origin, now),
                )
                _prune(db, now)
            count = db.execute(
                "INSERT OR REPLACE INTO passages SELECT url,?,? FROM links "
                "WHERE url=? AND origin=? AND title=? AND topic=? AND seen BETWEEN ? AND ?",
                (packed, now, row.url, row.origin, row.title, row.topic, now - _TTL, now),
            ).rowcount
            db.commit()
            return count == 1
    except (OSError, ValueError, sqlite3.Error):
        return False


def remember_chapters(row: Entry, parts: dict[str, str], index: Path) -> int:
    """Compare one verified anthology with the package, never index a whole FAQ.

    Derive changes from the complete parse, independent of the requested question.
    Only accept a parent in the immutable index. A moved, withdrawn, or reverted
    section loses its previous fingerprints on the next successful read.
    """
    if not parts or not valid_entry(row) or not (spec := site_for(row.url)) or not spec.chapters:
        return 0
    try:
        import sqlite3
    except ImportError:
        return 0
    parent = row.parent or row.title
    try:
        with closing(sqlite3.connect(f"{index.as_uri()}?immutable=1&mode=ro", uri=True)) as db:
            shipped = dict(db.execute(
                "SELECT title,stamp FROM articles WHERE url=? AND topic=? AND origin=? "
                "AND (parent=? OR (parent='' AND title=?))",
                (row.url, row.topic, row.origin, parent, parent),
            ))
        if not shipped:
            return 0
        now = int(time.time())
        changed = []
        for title, body in parts.items():
            if not 24 <= len(body) <= 60000 or body_stamp(body) == shipped.get(title):
                continue
            child = replace(row, title=title, parent=parent, description="")
            if not valid_entry(child) or not updatable(child):
                continue
            packed = _pack(body, minimum=24 if spec.chapters == "table" else 48)
            if packed:
                changed.append((row.url, title, row.topic, row.origin, parent, packed, now))
            if len(changed) == _PER_ANTHOLOGY:
                break
        with closing(_open()) as db:
            db.execute("DELETE FROM chapters WHERE url=?", (row.url,))
            if changed:
                db.executemany("INSERT INTO chapters VALUES (?,?,?,?,?,?,?)", changed)
                _prune(db, now)
            db.commit()
        return len(changed)
    except (OSError, ValueError, sqlite3.Error):
        return 0


def reserve(url: str, *, refresh: bool = False) -> bool:
    """One reader per host across CLI processes. Refresh only verified sections."""
    if not site_for(url, directory=refresh):
        return False
    try:
        import sqlite3
    except ImportError:
        return False
    host = urlsplit(url).netloc
    try:
        with closing(_open()) as db:
            now = time.time()
            row = db.execute("SELECT ready FROM visits WHERE host=?", (host,)).fetchone()
            if row and row[0] > now:
                return False
            if refresh:
                check = db.execute("SELECT checked FROM sections WHERE origin=?", (url,)).fetchone()
                if check and check[0] > now - 7 * _DAY:
                    return False
                db.execute("INSERT OR REPLACE INTO sections VALUES(?,?)", (url, int(now)))
            db.execute(
                "INSERT INTO visits VALUES(?,?,0) ON CONFLICT(host) DO UPDATE SET ready=excluded.ready",
                (host, now + 3),
            )
            db.commit()
            return True
    except (OSError, TypeError, ValueError, sqlite3.Error):
        return False


def finish(url: str, *, ok: bool, restricted: bool = False) -> None:
    try:
        import sqlite3
    except ImportError:
        return
    if not (site_for(url) or site_for(url, directory=True)):
        return
    host = urlsplit(url).netloc
    if host not in SITES:
        return
    try:
        with closing(_open()) as db:
            if ok:
                db.execute("UPDATE visits SET failures=0 WHERE host=?", (host,))
            else:
                if not restricted and site_for(url, directory=True):
                    # A temporary transport failure must not mark the directory
                    # as refreshed for the whole week. Retry in an hour.
                    db.execute(
                        "UPDATE sections SET checked=? WHERE origin=?",
                        (int(time.time()) - 7 * _DAY + 3600, url),
                    )
                db.execute(
                    "UPDATE visits SET ready=max(ready, ? + (? << min(6,failures))), "
                    "failures=min(6,failures+1) WHERE host=?",
                    (int(time.time()), 1800 if restricted else 10, host),
                )
            db.commit()
    except (OSError, ValueError, sqlite3.Error):
        pass


def remember(origin: str, links: list[Entry], index: Path) -> int:
    """Merge same-site citations. Discard source blurbs and skip shipped URLs."""
    spec = site_for(origin, directory=True)
    if not spec or not links:
        return 0
    try:
        import sqlite3
    except ImportError:
        return 0
    items = {r.url: r for r in links[:160] if r.origin == origin and valid_entry(r)}
    if not items:
        return 0
    try:
        with closing(sqlite3.connect(f"{index.as_uri()}?immutable=1&mode=ro", uri=True)) as shipped:
            for (url,) in shipped.execute(
                "SELECT url FROM articles WHERE url IN (" + ",".join("?" * len(items)) + ")",
                tuple(items),
            ):
                items.pop(url, None)
        if not items:
            return 0
        now = int(time.time())
        with closing(_open()) as db:
            # A reused URL with a new heading cannot inherit its old signals.
            db.executemany(
                "DELETE FROM passages WHERE url=? AND NOT EXISTS "
                "(SELECT 1 FROM links WHERE url=? AND title=? AND topic=? AND origin=?)",
                [(r.url, r.url, r.title, r.topic, origin) for r in items.values()],
            )
            db.executemany(
                "INSERT OR REPLACE INTO links VALUES (?,?,?,?,?)",
                [(r.url, r.title, r.topic, origin, now) for r in items.values()],
            )
            _prune(db, now)
            db.commit()
        return len(items)
    except (OSError, ValueError, sqlite3.Error):
        return 0
