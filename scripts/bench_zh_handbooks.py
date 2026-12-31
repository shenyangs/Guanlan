"""Measure independent retrieval with the installed package and a local TSV.

Use the Python interpreter belonging to the CLI under test. Do not set PYTHONPATH
to a checkout when testing a wheel. No scoring heuristics or network access.
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
import time
from pathlib import Path


def _offline(event: str, args: tuple) -> None:
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "urllib.Request"}:
        raise SystemExit("Unexpected network activity in offline manual benchmark")


def questions(path: Path) -> list[str]:
    with path.open(encoding="utf-8") as stream:
        rows = csv.reader(stream, delimiter="\t")
        columns = next(rows, [])
        standard = ["大类", "圈层", "入门", "实操", "限定"]
        if columns not in (standard, [*standard, "复合"]):
            raise ValueError("Expected a five- or six-column Chinese question TSV")
        queries = []
        for row in rows:
            if len(row) != len(columns):
                raise ValueError(f"Bad field count on line {rows.line_num}")
            queries.extend(q.strip() for q in row[2:])
    if not queries or not all(queries) or len(set(queries)) != len(queries):
        raise ValueError("Expected unique, nonempty questions")
    return queries


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", type=Path)
    parser.add_argument("--index", choices=["manuals", "reference"], default="manuals")
    parser.add_argument("--no-reverse", action="store_true")
    parser.add_argument("--seed", type=int, help="shuffle before timing, preserving query IDs")
    args = parser.parse_args()
    sys.addaudithook(_offline)
    if args.index == "manuals":
        from guanlan.web.zh_handbooks import search

        if args.no_reverse:
            from guanlan.web import zh_reverse

            zh_reverse.locate = lambda *args, **kwargs: {}
    else:
        if args.no_reverse:
            parser.error("--no-reverse is only supported by the manuals index")
        from guanlan.web.zh_reference import search
    cases = list(enumerate(questions(args.questions), 1))
    if args.seed is not None:
        random.Random(args.seed).shuffle(cases)
    for i, query in cases:
        start = time.perf_counter_ns()
        hits = search(query, 3)
        ms = round((time.perf_counter_ns() - start) / 1e6, 3)
        top = [
            {"title": hit.title, "snippet": hit.snippet[:150], "url": hit.url, "source": hit.source}
            for hit in hits
        ]
        print(json.dumps(dict(id=i, query=query, ms=ms, top=top), ensure_ascii=False))


if __name__ == "__main__":
    main()
