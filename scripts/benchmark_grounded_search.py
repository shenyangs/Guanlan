"""Replay Chinese questions and rewrites against a fixed, source-linked candidate pool."""

import json
from pathlib import Path

from guanlan.read_evidence import select_representative_read_candidates
from guanlan.web.search_ranking import rank_results
from guanlan.webtools import SearchResult

FIXTURE = Path(__file__).resolve().parents[1] / "tests/fixtures/grounded_search_cases.json"


def evaluate():
    corpus = json.loads(FIXTURE.read_text(encoding="utf-8"))
    docs = corpus["documents"]
    excerpts = {doc["url"]: doc["body"] for doc in docs}
    urls = {doc["id"]: doc["url"] for doc in docs}
    rows = []
    for case in corpus["cases"]:
        for query in case["queries"]:
            candidates = [
                SearchResult(doc["title"], doc["url"], doc["snippet"], rank=i)
                for i, doc in enumerate(docs, 1)
            ]
            ranked = [row.to_dict() for row in rank_results(candidates, query=query)]
            reads = select_representative_read_candidates(ranked, 2, query=query)
            gold = urls[case["gold"]]
            rows.append(
                {
                    "query": query,
                    "gold_url": gold,
                    "hit_at_5": any(row["url"] == gold for row in ranked[:5]),
                    "read_answer_at_2": any(
                        row["url"] == gold and case["answer"] in excerpts[row["url"]]
                        for row in reads
                    ),
                    "read_urls": [row["url"] for row in reads],
                }
            )
    return {
        "queries": len(rows),
        "candidate_count": len(docs),
        "hit_at_5": sum(row["hit_at_5"] for row in rows),
        "read_answer_at_2": sum(row["read_answer_at_2"] for row in rows),
        "cases": rows,
    }


if __name__ == "__main__":
    print(json.dumps(evaluate(), indent=2, ensure_ascii=False))
