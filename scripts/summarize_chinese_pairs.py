"""Summarize graded CLI pairs. Never impute a score from similar keywords.

Input is the JSONL written by review_chinese_pairs.py --grades. Output contains
no search text. A question counts at most once per metric even if two cards
match. Rates include errors and empty pages in the denominator.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path

if __package__:
    from .bench_chinese_search import BLOCKED
else:
    from bench_chinese_search import BLOCKED


def independent(row: dict) -> bool:
    """Independence here means free of the two specified platforms only."""
    return not BLOCKED.search(row.get("site") or "") and not (
        {"toutiao", "bili_web"} & set(row["source"].split("+"))
    )


def summarize(records: list[dict]) -> dict:
    if not records or len({p["id"] for p in records}) != len(records):
        raise ValueError("Need one record per question ID")
    arms = ["before", "after"]
    if any("off" in p for p in records):
        if not all(p.get("off", {}).get("audit", {}).get("ok") is True for p in records):
            raise ValueError("Missing or failed platform isolation audit")
        arms.append("off")
    result = {}
    for arm in arms:
        docs = [p[arm]["top"] for p in records]
        if any(len(rows) > 3 for rows in docs) or any(
            type(r.get("grade")) is not int or r["grade"] not in range(5)
            for rows in docs
            for r in rows
        ):
            raise ValueError("Expected zero to three graded previews per arm")
        if arm == "off" and any(not independent(r) for rows in docs for r in rows):
            raise ValueError("Blocked platform in graded previews")
        times = sorted(p[arm]["ms"] for p in records)
        sources = sorted({s for rows in docs for r in rows for s in r["source"].split("+")})

        def contributions(groups: list[list[dict]]) -> dict:
            maxima = [max((r["grade"] for r in group), default=-1) for group in groups]
            return {
                "present": sum(n >= 0 for n in maxima),
                "clue": sum(n >= 3 for n in maxima),
                "standalone": maxima.count(4),
            }

        per_source = {}
        for name in sources:
            included = [[r for r in rows if name in r["source"].split("+")] for rows in docs]
            per_source[name] = contributions(included)
            # A co-attributed or mirrored card cannot prove a unique contribution.
            per_source[name]["sole_standalone"] = sum(
                bool(full) and all(r["source"] == name for r in full)
                for rows in docs
                for full in [[r for r in rows if r["grade"] == 4]]
            )
        result[arm] = {
            "n": len(records),
            "p50_ms": statistics.median(times),
            "p95_ms": times[math.ceil(len(times) * 0.95) - 1],
            "all": contributions(docs),
            "without_tt_bili_in_top3": contributions(
                [[r for r in rows if independent(r)] for rows in docs]
            ),
            "page_body": contributions(
                [[r for r in rows if r.get("origin") == "page_body"] for rows in docs]
            ),
            "by_source": per_source,
        }
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("graded", type=Path)
    args = parser.parse_args()
    with args.graded.open(encoding="utf-8") as stream:
        data = [json.loads(line) for line in stream if line.strip()]
    print(json.dumps(summarize(data), ensure_ascii=False, indent=2))
