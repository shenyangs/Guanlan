"""Run a shuffled Chinese community-interest search sample, one request per task.

Example: .venv/bin/python scripts/bench_chinese_circles.py --binary dist/zh34-bin/guanlan \
    --queries docs/reports/zh-circles-0.10.34.tsv --out /tmp/guanlan-new-run

Use the regular CLI, an isolated home per worker, and the standard search pool.
Raw previews stay in the private run directory. Review against the query, not
the domain or the number of shared characters. No grades are used by the CLI.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import random
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from bench_chinese_search import environment, observe


def cases(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        rows = csv.reader(handle, delimiter="\t")
        fields = next(rows)
        items = []
        for row in rows:
            if len(row) != len(fields) or not all(cell.strip() for cell in row):
                raise ValueError("Expected a nonempty field for each tier")
            for tier, q in zip(fields[2:], row[2:], strict=True):
                items.append(
                    dict(id=len(items) + 1, group=row[0], circle=row[1], tier=tier, query=q)
                )
    if not items or len({r["query"] for r in items}) != len(items):
        raise ValueError("Expected unique queries")
    return items


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=3416)
    args = parser.parse_args()
    jobs = cases(args.queries)
    random.Random(args.seed).shuffle(jobs)
    binary = args.binary.absolute()
    root = args.out.absolute()
    root.mkdir(mode=0o700, parents=True, exist_ok=False)
    version = subprocess.check_output(
        [str(binary), "version"], cwd=root, env=environment(root), text=True
    ).strip()
    info = dict(
        version=version,
        seed=args.seed,
        questions_sha256=hashlib.sha256(args.queries.read_bytes()).hexdigest(),
        order=[r["id"] for r in jobs],
    )
    (root / "run.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")

    def worker(lane: int) -> None:
        home = root / f"home{lane}"
        home.mkdir(mode=0o700)
        next_start = time.monotonic() + lane * 1.5
        for index in range(lane, len(jobs), 2):
            job = jobs[index]
            time.sleep(max(0, next_start - time.monotonic()))
            next_start = time.monotonic() + 3
            result = observe(binary, home, job["query"])
            if "anysearch" in result.get("routes", []):
                raise RuntimeError("Unexpected opt-in provider")
            output = {**job, "order": index + 1, "result": result}
            (root / f"{job['id']:03}.json").write_text(
                json.dumps(output, ensure_ascii=False), encoding="utf-8"
            )
            print(index + 1, job["id"], result["status"], result["ms"], flush=True)

    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(worker, [0, 1]))


if __name__ == "__main__":
    main()
