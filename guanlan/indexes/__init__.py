"""Pin a single immutable local index generation for the life of this process."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path

# Data revisions are independent of program versions. Incompatible schemas get
# a new directory. A full distribution always remains usable without this store.
REVISION = 2026123101
MIN_REVISION = 2026123100
ARTICLES = "zh_articles.sqlite3"
MANUALS = "zh_handbooks.sqlite3"
REFERENCE = "zh_reference.bin"
FILES = (ARTICLES, MANUALS, REFERENCE)


def store() -> Path:
    return Path.home() / ".guanlan" / "indexes" / "v1"


def read_pointer(root: Path, name: str):
    try:
        info = json.loads((root / name).read_bytes())
        if not re.fullmatch(r"[0-9a-f]{32}", info["directory"]):
            return None
        directory = root / info["directory"]
        if type(info["revision"]) is not int or directory.is_symlink():
            return None
        for f in FILES:
            item = info["files"][f]
            stat = (directory / f).stat()
            if not (
                stat.st_size == item["size"] > 0
                and stat.st_mtime_ns == item["mtime_ns"]
                and re.fullmatch(r"[a-f0-9]{64}", item["sha256"])
            ):
                return None
        return directory, info
    except (OSError, KeyError, TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def data_dir() -> Path:
    bundled = Path(__file__).resolve().parents[1] / "data"
    try:
        root = store()
    except RuntimeError:
        return bundled
    minimum = REVISION if (bundled / ARTICLES).is_file() else MIN_REVISION
    for name in ("current.json", f"{REVISION}.json", "previous.json", f"{MIN_REVISION}.json"):
        found = read_pointer(root, name)
        if found and found[1]["revision"] >= minimum:
            return found[0]
    return bundled
