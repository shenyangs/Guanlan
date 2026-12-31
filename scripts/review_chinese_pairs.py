"""Blind preview review for bench_chinese_search.py, independent of production code.

Print review cards with --pairs DIR --show 1 8. Supply one line per question
in --grades, e.g. "001 02143" or "002 -" when there are no cards. Reviewers
must use the *same* grade for the same preview in all arms. Scores are
ordinal: off topic, title only, relevant, partial clue, self-contained clue.
Never infer factual accuracy. Keep raw search data local.
"""

from __future__ import annotations

import argparse
import json
import random
from collections.abc import Iterator
from pathlib import Path

Preview = tuple[str, str]
FIELDS = ("top", "non_tt_bili")
VERSIONS = ("before", "after")


def key(record: dict) -> Preview:
    return record["title"], record["snippet"]


def documents_for_review(pair: dict) -> Iterator[dict]:
    versions = (*VERSIONS, "off") if "off" in pair else VERSIONS
    fields = ("top",) if "off" in pair else FIELDS
    for version in versions:
        for field in fields:
            yield from pair[version].get(field, [])


def cards(pair: dict) -> list[Preview]:
    documents = list(dict.fromkeys(key(r) for r in documents_for_review(pair)))
    random.Random(73500 + pair["id"]).shuffle(documents)
    return documents


def decode(pair: dict, digits: str) -> dict[Preview, int]:
    previews = cards(pair)
    if digits == "-" and not previews:
        return {}
    if len(digits) != len(previews) or not digits or set(digits) - set("01234"):
        raise ValueError(f"Check question {pair['id']}, expected {len(previews)} grades")
    return dict(zip(previews, map(int, digits), strict=True))


def attach(pair: dict, digits: str) -> None:
    scores = decode(pair, digits)
    for doc in documents_for_review(pair):
        doc["grade"] = scores[key(doc)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pairs", type=Path, required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--show", nargs=2, type=int)
    group.add_argument("--grades", type=Path)
    args = parser.parse_args()

    def read(i: int) -> dict:
        row = json.loads((args.pairs / f"{i:03}.json").read_text(encoding="utf-8"))
        if row["id"] != i:
            raise ValueError(f"Pair ID mismatch for {i}")
        return row

    if args.show:
        for i in range(args.show[0], args.show[1] + 1):
            row = read(i)
            docs = cards(row)
            print(f"\n{i:03} {row['query']} ({len(docs)})")
            for j, (title, body) in enumerate(docs, 1):
                print(j, title[:60], "|", body.replace("\n", " "))
        return
    seen: set[int] = set()
    for line in args.grades.read_text(encoding="utf-8").splitlines():
        num, grades = line.split()
        i = int(num)
        if i in seen:
            raise ValueError(f"Duplicate question {i}")
        seen.add(i)
        pair = read(i)
        attach(pair, grades)
        print(json.dumps(pair, ensure_ascii=False))
    expected = {int(p.stem) for p in args.pairs.glob("*.json") if p.stem.isdigit()}
    if seen != expected:
        raise ValueError(f"Missing grades for {sorted(expected - seen)}")


if __name__ == "__main__":
    main()
