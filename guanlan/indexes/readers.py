"""Reuse read-only pages and statements only for the pinned local snapshot."""

from __future__ import annotations

import os
import threading
import weakref
from contextlib import closing, contextmanager
from pathlib import Path

from . import ARTICLES, MANUALS, data_dir

_local = threading.local()


class _Reader:
    def __init__(self, db):
        self.db = db
        self.pid = os.getpid()
        self.close = weakref.finalize(self, db.close)
        db.execute("PRAGMA mmap_size=83886080")


@contextmanager
def reader(path: Path):
    import sqlite3

    uri = f"{path.as_uri()}?mode=ro&immutable=1"
    if path.parent != data_dir() or path.name not in (ARTICLES, MANUALS):
        # Builders and test fixtures can replace files at the same path.
        with closing(sqlite3.connect(uri, uri=True)) as db:
            yield db
        return
    cached = getattr(_local, path.name, None)
    if cached is None or cached.pid != os.getpid() or cached.path != path:
        # A handle is only used by its owner thread. Finalization can happen
        # from another thread on interpreter shutdown.
        cached = _Reader(sqlite3.connect(uri, uri=True, check_same_thread=False))
        cached.path = path
        setattr(_local, path.name, cached)
    try:
        yield cached.db
    except sqlite3.Error:
        cached.close()
        if getattr(_local, path.name, None) is cached:
            delattr(_local, path.name)
        raise
