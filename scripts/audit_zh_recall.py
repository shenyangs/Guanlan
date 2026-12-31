"""Attribute real answers to a source across default, disabled and offline runs.

This is a postprocessor only. It cannot assign grades or influence search.
"""

from __future__ import annotations

import argparse
import json
import math
import statistics
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING or __package__:
    from .summarize_chinese_pairs import summarize
else:
    from summarize_chinese_pairs import summarize


def audit(records: list[dict], offline: list[dict], source: str) -> dict:
    """Match the shuffled search pairs to the offline TSV by question, never by ID."""
    checked = summarize(records)
    if "off" not in checked:
        raise ValueError("An independently audited platforms-off arm is required")
    live = {x["query"]: x for x in records}
    local = {x["query"]: x for x in offline}
    if len(live) != len(records) or len(local) != len(offline) or live.keys() != local.keys():
        raise ValueError("Need exactly one offline row per search question")
    if any(doc["source"] != source for row in offline for doc in row["top"]):
        raise ValueError("Offline index does not match source")

    def attributed(doc: dict) -> bool:
        return source in doc["source"].split("+")

    def key(doc: dict) -> tuple[str, str]:
        return doc["title"][:120], doc["snippet"][:150]

    local_hits = {q for q, row in local.items() if row["top"]}
    ms = sorted(row["ms"] for row in offline)
    result: dict = {
        "questions": len(local),
        "source": source,
        "offline_hits": len(local_hits),
        "offline_p50_ms": statistics.median(ms),
        "offline_p95_ms": ms[math.ceil(0.95 * len(ms)) - 1],
    }
    successes = {}
    for arm in ("after", "off"):
        pools = {q for q, row in live.items() if row[arm]["channel_counts"].get(source, 0)}
        shown = {q: [doc for doc in row[arm]["top"] if attributed(doc)] for q, row in live.items()}
        seen = {q for q, docs in shown.items() if docs}
        identical = {
            q for q in seen if {key(d) for d in shown[q]} & {key(d) for d in local[q]["top"]}
        }
        full = {q for q, docs in shown.items() if any(d["grade"] == 4 for d in docs)}
        successes[arm] = full
        result[arm] = {
            "pool": len(pools),
            "top3": len(seen),
            "same_preview_as_offline": len(identical),
            "offline_without_pool": len(local_hits - pools),
            "pool_without_top3": len(pools - seen),
            "clue": sum(any(d["grade"] >= 3 for d in docs) for docs in shown.values()),
            "standalone": len(full),
            "sole_standalone": sum(
                all(d["source"] == source for d in live[q][arm]["top"] if d["grade"] == 4)
                for q in full
            ),
            "no_baseline_answer": sum(
                all(d["grade"] != 4 for d in live[q]["before"]["top"]) for q in full
            ),
        }
    result["standalone_in_both"] = len(successes["after"] & successes["off"])
    return result


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--pairs", required=True, type=Path)
    cli.add_argument("--offline", required=True, type=Path)
    cli.add_argument("--source", default="zh_handbooks")
    args = cli.parse_args()

    def load(path: Path) -> list[dict]:
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]

    print(json.dumps(audit(load(args.pairs), load(args.offline), args.source), indent=2))


if __name__ == "__main__":
    main()
