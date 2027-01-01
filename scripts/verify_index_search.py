"""Offline installed-build comparison. Run with python -I, directing JSONL to a file.

Use --previous PATH in a second invocation to compare every legacy GLR2
posting and text block with the installed index instead of sampling queries.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import struct
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit


def _offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "urllib.Request"}:
        raise SystemExit("unexpected network request")


def compare(previous, ref):
    old = previous.read_bytes()
    new = ref._index()
    fmt, count, blocks, size = struct.unpack_from("<4sIII", old)
    assert fmt == b"GLR2"
    assert struct.unpack_from("<4sIII", new) == (b"GLR3", count, blocks, size)
    for i in range(blocks):
        assert ref._block(old, i) == ref._block(new, i), i
    base = 20 + blocks * 4
    for i in range(size):
        key = struct.unpack_from("<I", old, base + 8 * i)[0]
        if ref._posting(old, base, size, key) != ref._compact_posting(new, base, size, key):
            raise AssertionError(f"posting mismatch at {i}")
    print(json.dumps({"texts": count, "blocks": blocks, "postings": size}))


def measure(channel, questions, search, fields):
    for q in questions:
        start = time.perf_counter_ns()
        rows = search(q)
        ms = (time.perf_counter_ns() - start) / 1e6
        print(
            json.dumps(
                {"channel": channel, "query": q, "ms": ms, "cards": [fields(row) for row in rows]},
                ensure_ascii=False,
            )
        )


def replay(articles, folder, questions):
    """Use immutable origin snapshots and suppress cross-query discovery state."""

    def snapshot(url, deadline):
        key = hashlib.sha256(url.encode()).hexdigest()[:16]
        path = folder / f"{urlsplit(url).hostname}-{key}.txt"
        return path.read_text("utf8")

    def ignore(*args, **kwargs):
        return 0

    articles._get = snapshot
    articles.zh_fresh.snapshot = lambda: ([], set(), set())
    articles.zh_fresh.reserve = lambda *args, **kwargs: True
    for name in ("finish", "remember", "index_read", "remember_chapters"):
        setattr(articles.zh_fresh, name, ignore)
    measure(
        "replay",
        questions,
        lambda q: articles.search(q, 3),
        lambda r: (r.url, r.title, r.snippet[:150]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--snapshots", type=Path)
    parser.add_argument("questions", nargs="*", type=Path)
    args = parser.parse_args()
    sys.addaudithook(_offline)
    from guanlan.web import zh_articles as articles
    from guanlan.web import zh_reference as ref

    if args.previous:
        return compare(args.previous, ref)
    questions = {}
    for file in args.questions:
        with file.open(encoding="utf8") as stream:
            reader = csv.reader(stream, delimiter="\t")
            next(reader)
            for row in reader:
                for value in row[2:]:
                    if value.strip():
                        questions[value.strip()] = None
    if args.snapshots:
        return replay(articles, args.snapshots, questions)
    data = ref._index()
    _, count = struct.unpack_from("<4sI", data)
    titles = []
    for i in range(0, count, max(1, count // 512)):
        line = ref._block(data, i // 16)[i % 16]
        titles.append(line.split("\t")[1] + "是什么")
    measure("reference", titles, lambda q: ref.search(q, 3), lambda r: (r.url, r.title, r.snippet))
    measure(
        "articles",
        questions,
        lambda q: articles.candidates(q, limit=3),
        lambda r: (r.entry.url, r.entry.title),
    )


if __name__ == "__main__":
    main()
