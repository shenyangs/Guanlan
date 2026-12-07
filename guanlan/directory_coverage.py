"""Check public directory entries with an explicit denominator and read budget."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timezone
from urllib.parse import urlsplit

from guanlan.grounded_search import citable
from guanlan.site_map import (
    _collect_page_link_candidates,
    _filter_rank_candidates,
    _normalize_input_url,
)


def check_directory(
    url,
    keyword,
    *,
    include_patterns,
    exclude_patterns,
    expected_count=None,
    include_subdomains=False,
    read_top=2,
    offset=0,
    timeout=8,
    read_backend="auto",
    max_read_chars=12000,
    read=None,
    previous=None,
):
    from guanlan.web.read import read_url_with_trace

    if not keyword.strip() or not include_patterns:
        raise ValueError("请用 --check 指定正文关键词，并用 --include 选择目录成员链接")
    if expected_count is not None and expected_count < 1:
        raise ValueError("--expected-count 必须为正整数")
    if read_top < 0 or read_top > 20 or offset < 0:
        raise ValueError("--read-top 须为 0–20，--offset 须为非负整数")
    url = _normalize_input_url(url)
    events = []
    candidates = _collect_page_link_candidates(url, timeout=timeout, source_events=events)
    members = _filter_rank_candidates(
        candidates,
        base_host=urlsplit(url).netloc,
        query="",
        limit=len(candidates),
        include_subdomains=include_subdomains,
        include_patterns=include_patterns,
        exclude_patterns=exclude_patterns,
    )
    settings = {
        "mode": "directory_coverage_v1",
        "directory_url": url,
        "keyword": keyword,
        "include": include_patterns,
        "exclude": exclude_patterns,
        "expected_count": expected_count,
        "include_subdomains": include_subdomains,
    }
    old = {}
    if previous is not None:
        if not isinstance(previous, dict) or any(previous.get(k) != v for k, v in settings.items()):
            raise ValueError("上次报告的目录或核查条件不同")
        old = {row["url"]: row for row in previous["members"]}
        if {(row["url"], row["title"]) for row in members} != {
            (u, row["name"]) for u, row in old.items()
        }:
            raise ValueError("目录成员有变化，请开始新一轮核查")
    rows = []
    for i, member in enumerate(members):
        row = {"name": member["title"], "url": member["url"], "status": "unchecked"}
        if not offset <= i < offset + read_top:
            rows.append(old.get(member["url"], row))
            continue
        rows.append(row)
        row["checked_at"] = datetime.now(timezone.utc).isoformat()
        try:
            packet = (read or read_url_with_trace)(
                member["url"], backend=read_backend, fallback_search=False, max_chars=max_read_chars
            )
        except (OSError, ValueError, RuntimeError) as exc:
            row.update(status="unavailable", error=str(exc)[:200])
            continue
        if not citable(packet):
            row["status"] = "unavailable"
            continue
        excerpt = packet.get("extract_contract", {}).get("truncation", {}).get("content_truncated")
        row["status"] = "partial_read" if excerpt else "checked_no_match"
        lines = str(packet.get("content") or "").splitlines()
        start = lines.index("Markdown Content:") + 1 if "Markdown Content:" in lines else 0
        for line, quote in enumerate(lines[start:], start + 1):
            if quote.startswith(("URL Source:", "Title:", "Markdown Content:")):
                continue
            if keyword.strip().casefold() in quote.casefold():
                row.update(status="found", quote=quote.strip(), line=line)
                break
    counts = dict(Counter(row["status"] for row in rows))
    exact = bool(
        expected_count and len(rows) == expected_count and any(e["status"] == "ok" for e in events)
    )
    return {
        **settings,
        "sources": events,
        "observed_members": len(rows),
        "counts": counts,
        "members": rows,
        "offset": offset,
        "scope": "declared_directory" if exact else "open",
        "complete": exact
        and counts.get("found", 0) + counts.get("checked_no_match", 0) == len(rows),
        "boundary": "分母来自调用方核对的目录数，仅检查匹配的成员链接与本次读取的页面。",
    }
