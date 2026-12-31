"""Per-user immutable snapshots. References bind body, ordered links, images and PDF."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from contextlib import closing
from pathlib import Path

TTL = 86400
CACHE_BYTES = 128 * 1024 * 1024


def _connect() -> sqlite3.Connection:
    directory = Path.home() / ".guanlan" / "cache" / "explore"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(directory / "snapshots.sqlite3", timeout=5)
    db.execute(
        "CREATE TABLE IF NOT EXISTS snapshots (ref TEXT PRIMARY KEY, created INTEGER, doc BLOB, pdf BLOB)"
    )
    return db


def save(document: dict, pdf: bytes = b"") -> str:
    data = json.dumps(document, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    if len(data) + len(pdf) > 42 * 1024 * 1024:
        raise ValueError("快照过大，请换用较短的文档")
    digest = hashlib.sha256(data)
    digest.update(pdf)
    ref = "ref_" + digest.hexdigest()[:24]
    now = int(time.time())
    with closing(_connect()) as db, db:
        db.execute("DELETE FROM snapshots WHERE created <= ?", (now - TTL,))
        db.execute("INSERT OR REPLACE INTO snapshots VALUES (?, ?, ?, ?)", (ref, now, data, pdf))
        db.execute(
            """
            DELETE FROM snapshots WHERE ref IN (
                SELECT ref FROM (
                    SELECT ref, sum(length(doc)+length(pdf)) OVER (
                        ORDER BY created DESC, rowid DESC
                    ) AS size FROM snapshots
                ) WHERE size > ?
            )""",
            (CACHE_BYTES,),
        )
    return ref


def load(ref: str, *, include_pdf: bool = False) -> tuple[dict, bytes]:
    with closing(_connect()) as db:
        query = "SELECT doc, pdf" if include_pdf else "SELECT doc, NULL"
        row = db.execute(
            query + " FROM snapshots WHERE ref=? AND created>?", (ref, time.time() - TTL)
        ).fetchone()
    if not row:
        raise ValueError("未找到该引用或快照已过期，请用原网址重新 open")
    return json.loads(row[0]), row[1] or b""
