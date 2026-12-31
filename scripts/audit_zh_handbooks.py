"""Measure handbook recall, retention, visible evidence and negative controls.

Run with an installed interpreter and -I. The TSV identifies documents by
URL and body digests, not mutable database row numbers. Timing and Python
line tracing are deliberately separate. A text match is an evidence proxy,
not a general answer quality judgement.
"""

from __future__ import annotations

import argparse
import ast
import csv
import hashlib
import inspect
import json
import re
import sqlite3
import sys
import textwrap
import time
import unicodedata
import zlib
from contextlib import closing
from dataclasses import replace
from pathlib import Path

from guanlan.web import zh_handbooks as books


def _offline(event, args):
    if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto", "urllib.Request"}:
        raise SystemExit("Unexpected network activity")


def _digest(s):
    return hashlib.sha256(s.encode()).hexdigest()[:24]


def _plain(s):
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", s)).casefold()


def _cases(path):
    with path.open(encoding="utf-8") as f:
        for x in csv.DictReader(f, delimiter="\t"):
            yield x


def _labels(path, cases):
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro&immutable=1", uri=True)) as db:
        by_key = {_digest(url): i for i, url in db.execute("SELECT rowid, url FROM manuals")}
        for x in cases:
            if not x["资料URL散列"]:
                continue
            for key, checksum, span in zip(
                *(x[k].split(",") for k in ("资料URL散列", "正文散列", "证据位置")), strict=True
            ):
                if key not in by_key:
                    raise ValueError(f"missing labelled document in group {x['组']}")
                blob = db.execute(
                    "SELECT body FROM manuals WHERE rowid=?", (by_key[key],)
                ).fetchone()[0]
                body = zlib.decompress(blob).decode()
                start, end = map(int, span.split("-"))
                if _digest(body) != checksum or not all(
                    part in body[start:end] for part in x["原文要点"].split("|")
                ):
                    raise ValueError(f"evidence drift in group {x['组']}")
    return by_key


class Stages:
    """Read both the frozen and current lookup functions without modifying them.

    FTS recall is strictly the first bounded set, before any second pass.
    Track executed rejection lines for debugging, never to assign grades.
    """

    def __init__(self):
        self.targets = {}
        for name in ("_lookup", "_clause_hits", "_reconsider"):
            if not (func := getattr(books, name, None)):
                continue
            fn = inspect.unwrap(func)
            lines, start = inspect.getsourcelines(fn)
            tree = ast.parse(textwrap.dedent("".join(lines)))
            parents = {
                node: parent for parent in ast.walk(tree) for node in ast.iter_child_nodes(parent)
            }
            self.targets[fn.__code__] = keep = {}
            for node in ast.walk(tree):
                if not isinstance(node, ast.Continue):
                    continue
                # An inner loop can skip one token without dropping a row.
                owner = parents[node]
                reason = None
                while not isinstance(owner, (ast.For, ast.While)):
                    if isinstance(owner, ast.If) and reason is None:
                        reason = ast.unparse(owner.test)
                    owner = parents[owner]
                if isinstance(owner, ast.For) and "rank" in ast.unparse(owner.target):
                    keep[start + node.lineno - 1] = (reason or "row")[:180]

    def reset(self):
        self.raw = []
        self.lexical = []
        self.expanded = []
        self.kept = []
        self.rescue = []
        self.reconsidered = set()
        self.clauses = set()
        self.skips = {}
        self.tests = {}

    def trace(self, frame, event, arg):
        if frame.f_code in self.targets:
            if frame.f_code.co_name == "_reconsider":
                self.prior = len(frame.f_locals["matches"])
            return self.collect

    def collect(self, frame, event, arg):
        state = frame.f_locals
        name = frame.f_code.co_name
        if event == "line" and frame.f_lineno in self.targets[frame.f_code]:
            docid = state.get("docid")
            if name == "_reconsider":
                docid = frame.f_back.f_locals["ids"][state["rank"]][0]
            if docid is not None:
                self.skips.setdefault(docid, []).append(f"{name}:{frame.f_lineno}")
                self.tests.setdefault(docid, []).append(self.targets[frame.f_code][frame.f_lineno])
        if event == "return":
            if name == "_lookup":
                self.raw = [v[0] for v in state.get("ids", ())]
                self.lexical = [v[0] for v in state.get("lexical", state.get("ids", ()))]
                self.expanded = list(state.get("reverse", {}))
                self.kept = [_digest(row[1]) for _, row in state.get("matches", ())]
            elif name == "_reconsider":
                self.reconsidered.update(
                    _digest(row[1]) for _, row in state["matches"][self.prior :]
                )
            elif name == "_clause_hits":
                self.rescue.extend(v[0] for v in state.get("ids", ()))
                self.clauses.update(_digest(row[1]) for _, row in (arg or ()))
        return self.collect


def _stress(query, results, keys):
    """Measure the relevance gate separately, without claiming a result rank."""
    from guanlan.web import china

    if not results:
        return {"alone": False, "mixed": False, "alone_any": False, "mixed_any": False}
    distractor = replace(
        results[0],
        source="toutiao",
        title=query,
        snippet=query * 3,
        url="https://example.org/",
        trace={},
    )
    output = {}
    for name, rows in (("alone", results), ("mixed", [*results, distractor])):
        kept = [r for r in china.filter_drift(query, rows) if r is not distractor]
        output[name] = any(_digest(r.url) in keys for r in kept)
        output[name + "_any"] = bool(kept)
    return output


def measure(cases, ids, *, timing=False, limit=3, stress=False):
    stages = None if timing else Stages()
    for group in cases:
        keys = group["资料URL散列"].split(",") if group["资料URL散列"] else []
        anchors = [_plain(t) for t in group["原文要点"].split("|")]
        for kind in ("直问", "改写", "背景", "多条件", "反例"):
            if not (query := group[kind]):
                continue
            books._lookup.cache_clear()
            if stages:
                stages.reset()
                sys.settrace(stages.trace)
            start = time.perf_counter_ns()
            try:
                results = books.search(query, limit)
            finally:
                if stages:
                    sys.settrace(None)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            hits = [
                dict(
                    key=_digest(row.url),
                    title=row.title,
                    passage=row.snippet[:150],
                    actionable=books.actionable(query, row),
                )
                for row in results
            ]
            targets = [h for h in hits if h["key"] in keys]
            out = dict(
                group=int(group["组"]),
                kind=group["冲突"] if kind == "反例" and not keys else kind,
                query=query,
                condition=group["冲突"] if kind == "反例" else "",
                gold=keys,
                cards=hits,
                hit=bool(targets),
                evidence=any(all(t in _plain(h["passage"]) for t in anchors) for h in targets),
                first=bool(targets and targets[0] == hits[0]),
            )
            if stages:
                raw = [ids[k] for k in keys if ids[k] in stages.raw]
                if stress:
                    out.update(_stress(query, results, keys))
                out.update(
                    recall=bool(raw),
                    lexical=any(ids[k] in stages.lexical for k in keys),
                    reverse=any(ids[k] in stages.expanded for k in keys),
                    rank=min((stages.raw.index(i) + 1 for i in raw), default=0),
                    retained=any(k in stages.kept for k in keys),
                    retried=any(ids[k] in stages.rescue for k in keys),
                    reconsidered=bool(set(keys) & stages.reconsidered),
                    clauses=bool(set(keys) & stages.clauses),
                    rescued=bool(
                        set(keys) & set(stages.kept) & (stages.clauses | stages.reconsidered)
                    ),
                    skips={k: stages.skips[ids[k]] for k in keys if ids[k] in stages.skips},
                    rejected_by={k: stages.tests[ids[k]] for k in keys if ids[k] in stages.tests},
                    candidates=len(stages.raw),
                )
                if kind == "反例":
                    out["stage"] = (
                        "错误加分"
                        if any(h["actionable"] for h in hits)
                        else ("仅相关" if hits else "未返回")
                    )
                elif out["evidence"]:
                    out["stage"] = "证据齐全"
                elif out["hit"]:
                    out["stage"] = "截取"
                elif out["retained"]:
                    out["stage"] = "排序"
                elif out["recall"]:
                    out["stage"] = "过滤"
                else:
                    out["stage"] = "初检"
            else:
                out["ms"] = round(elapsed, 4)
            yield out


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("questions", type=Path)
    parser.add_argument("--timing", action="store_true")
    parser.add_argument(
        "--no-reverse",
        action="store_true",
        help="disable only the question index in this audit process",
    )
    parser.add_argument(
        "--stress",
        action="store_true",
        help="also try a synthetic high-overlap competitor in the merge gate",
    )
    parser.add_argument("--db", type=Path)
    args = parser.parse_args()
    sys.addaudithook(_offline)
    if args.stress and args.timing:
        parser.error("--stress and --timing are separate experiments")
    if args.no_reverse:
        from guanlan.web import zh_reverse

        zh_reverse.locate = lambda *args, **kwargs: {}
    if args.db:
        books._DATA = args.db.resolve()
    cases = list(_cases(args.questions))
    ids = _labels(books._DATA, cases)
    for row in measure(cases, ids, timing=args.timing, stress=args.stress):
        print(json.dumps(row, ensure_ascii=False))


if __name__ == "__main__":
    main()
