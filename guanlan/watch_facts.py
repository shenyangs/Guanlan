"""Compare explicitly watched public pages against the last recorded reading."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from datetime import datetime, timezone

from guanlan.claim_ledger import _CLAIM_PATTERNS, build_claim_ledger
from guanlan.grounded_search import citable
from guanlan.site_map import _canonical_url, _host_allowed


def _read_snapshot(url, read):
    reading = read(url, backend="direct", fallback_search=False, use_cache=False, max_chars=24000)
    if not citable(reading):
        return {}, ""
    observed = datetime.now(timezone.utc).isoformat()
    claims = build_claim_ledger({"readings": [reading]}, limit=160)["claims"]
    facts = {}
    ambiguous = set()
    for claim in claims:
        category, scope = claim["category"], claim["scope"]
        if category not in {"price", "date", "software_version", "model_version"}:
            continue
        if category == "date" and not scope["date_role"]:
            continue
        quote = claim["passage"]["quote"]
        # The old and new reading can change several values on the same line.
        # Retain stable field labels. Duplicate field identities are ambiguous below.
        identity = {k: v for k, v in scope.items() if k != "effective"}
        anchor = ""
        if not (scope["column"] and scope["row"]):
            anchor = quote.casefold()
            for _, pattern in _CLAIM_PATTERNS:
                anchor = re.sub(pattern, "{value}", anchor, flags=re.I)
        key = json.dumps([category, identity, anchor], ensure_ascii=False, sort_keys=True)
        value = {
            "value": claim["value"],
            "quote": quote,
            "table_header": claim["passage"]["table_header"],
            "line": claim["passage"]["line"],
            "url": url,
            "observed_at": observed,
        }
        if key in facts and facts[key]["value"] != value["value"]:
            ambiguous.add(key)
        facts[key] = value
    title = (reading.get("structured") or {}).get("title", "")
    return {k: v for k, v in facts.items() if k not in ambiguous}, title


def check_watch_pages(intent, urls, *, record, store_path, read=None):
    from guanlan.web.read import read_url_with_trace

    urls = list(dict.fromkeys(_canonical_url(url) for url in urls))
    if not urls or len(urls) > 8 or not all(urls):
        raise ValueError("请指定 1 至 8 个公开网页 URL")
    site = intent.get("site", "")
    if site and any(
        not _host_allowed(url, base_host=site, include_subdomains=True) for url in urls
    ):
        raise ValueError("监测网址超出此 watch 的 --site 范围")
    snapshots, pages, changes, copies = {}, [], [], {}
    for url in urls:
        try:
            facts, title = _read_snapshot(url, read or read_url_with_trace)
        except (OSError, ValueError, RuntimeError) as exc:
            pages.append({"url": url, "status": "unavailable", "error": str(exc)[:200]})
            continue
        pages.append(
            {
                "url": url,
                "status": "read" if facts else "no_comparable_evidence",
                "fact_count": len(facts),
            }
        )
        snapshots[url] = facts
        headline = re.sub(r"^(?:【转载】|\[转载\]|转载[：:])\s*", "", title).strip()
        if headline and facts:
            signature = (
                headline,
                tuple(sorted((k, v["value"], v["quote"]) for k, v in facts.items())),
            )
            copies.setdefault(signature, []).append(url)
    path = store_path.with_suffix(store_path.suffix + ".facts.sqlite3")
    if record:
        path.parent.mkdir(parents=True, exist_ok=True)
    target = (
        str(path)
        if record
        else (path.resolve().as_uri() + "?mode=ro" if path.exists() else ":memory:")
    )
    new_fields = unchanged_fields = 0
    with closing(sqlite3.connect(target, uri=not record, timeout=10)) as db, db:
        if record or target == ":memory:":
            db.execute(
                "CREATE TABLE IF NOT EXISTS facts (watch TEXT, url TEXT, field TEXT, evidence TEXT, PRIMARY KEY(watch,url,field))"
            )
        if record:
            db.execute("BEGIN IMMEDIATE")
        watch = json.dumps([intent["id"], intent.get("created_at", ""), intent.get("query", "")])
        for url, facts in snapshots.items():
            previous = dict(
                db.execute("SELECT field,evidence FROM facts WHERE watch=? AND url=?", (watch, url))
            )
            for field, current in facts.items():
                old = json.loads(previous[field]) if field in previous else None
                if old and old["observed_at"] >= current["observed_at"]:
                    continue
                if old is None:
                    new_fields += 1
                elif old["value"] == current["value"]:
                    unchanged_fields += 1
                else:
                    changes.append(
                        {"category": json.loads(field)[0], "before": old, "after": current}
                    )
                if record:
                    db.execute(
                        "INSERT OR REPLACE INTO facts VALUES (?,?,?,?)",
                        (watch, url, field, json.dumps(current, ensure_ascii=False)),
                    )
    return {
        "mode": "watch_page_facts_v1",
        "pages": pages,
        "changes": changes,
        "recorded": record,
        "new_fields": new_fields,
        "unchanged_fields": unchanged_fields,
        "repost_candidates": [group for group in copies.values() if len(group) > 1],
    }
