"""Merge two local Markdown catalogues for human review. Never fetch or install feeds."""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import urlsplit

_BLOGS = "chinese-independent-blogs"
_TOP = "top-rss-list"
_TABLES = {
    _BLOGS: ("博客列表", ["rss feed", "introduction", "address", "tags"]),
    _TOP: ("中文区优质RSS源", ["名称", "源", "查看"]),
}
_BLOCKED = frozenset(
    "toutiao.com toutiao.cn toutiaoapi.com toutiaocdn.com ixigua.com 365yg.com "
    "toutiaovod.com snssdk.com bilibili.com bilibili.tv biliapi.net biliapi.com "
    "bilivideo.com hdslb.com b23.tv bili2233.cn bilibili.cn bilivideo.cn".split()
)
_RELAYS = frozenset(
    "anyfeeder.com feedburner.com feed43.com fetchrss.com rsshub.app rsshub.org "
    "rssweball.top ifeed.cc feedly.com rss.app rssbridge.org feedburner.google.com "
    "google.com bit.ly t.co tinyurl.com t.cn weixin.qq.com".split()
)
_NONPUBLIC = frozenset(
    "localhost local localdomain internal private intranet lan home corp test invalid "
    "example onion arpa alt example.com example.org example.net nip.io sslip.io "
    "localtest.me lvh.me".split()
)
_HOST = re.compile(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_FEED_PATH = re.compile(
    r"(?:/[a-z0-9_-]{1,24}){0,5}/(?:[a-z0-9_-]{1,24}\.)?"
    r"(?:rss2?|atom|feed[s]?|index|posts|all|default)(?:\.(?:xml|rss|atom|php))?/?"
    r"|(?:/[a-z0-9_-]{1,24}){0,5}/[a-z0-9_-]{1,24}\.(?:rss|atom|xml)"
    r"|/index\.php/feed/?",
    re.I,
)
_RELAY = re.compile(
    r"rsshub|rss-?bridge|(?:^|[./_-])(?:rssh|redirect|proxy|forward|go|jump|weixin|"
    r"toutiao|bilibili|podcasts?|token|auth|apikey|private|secret)(?:[./_-]|$)",
    re.I,
)


def _rows(text: str, source: str) -> Iterator[list[str]]:
    heading, columns = _TABLES[source]
    lines = iter(text.splitlines())
    for line in lines:
        if re.fullmatch(r"##\s+" + re.escape(heading), line.strip()):
            break
    else:
        raise ValueError(f"Missing section in {source}")

    stage = 0
    for line in lines:
        line = line.strip()
        if line.startswith("#"):
            break
        if not line.startswith("|"):
            if stage:
                break
            continue
        cells = [v.strip() for v in line[1:].removesuffix("|").split("|")]
        if stage == 0:
            if [v.lower() for v in cells] != columns:
                raise ValueError(f"Unexpected columns in {source}")
        elif stage == 1:
            if len(cells) != len(columns) or not all(re.fullmatch(":?-{3,}:?", v) for v in cells):
                raise ValueError(f"Invalid table in {source}")
        else:
            yield cells
        stage += 1
    if stage < 3:
        raise ValueError(f"Empty or incomplete table in {source}")


def _host(url: str, *, homepage: bool = False) -> str:
    if not re.fullmatch(r"[!-~]{1,512}", url) or any(c in url for c in "#%\\@"):
        raise ValueError("unsafe_url")
    try:
        parts = urlsplit(url)
    except ValueError:
        raise ValueError("unsafe_url") from None
    host = parts.netloc.lower()
    if not _HOST.fullmatch(host) or len(host) > 253:
        raise ValueError("unsafe_host")
    suffixes = {".".join(host.split(".")[i:]) for i in range(host.count(".") + 1)}
    if suffixes & _NONPUBLIC:
        raise ValueError("nonpublic")
    if suffixes & _BLOCKED:
        raise ValueError("excluded_platform")
    if suffixes & _RELAYS or _RELAY.search(host + parts.path):
        raise ValueError("relay_or_restricted_path")
    if parts.scheme != "https" and not (homepage and parts.scheme == "http"):
        raise ValueError("not_https")
    if "?" in url and (homepage or parts.query not in {"feed=rss", "feed=rss2", "feed=atom"}):
        raise ValueError("query")
    if not homepage and not (
        (parts.query and parts.path in {"", "/", "/index.php"})
        or (_FEED_PATH.fullmatch(parts.path) and "sitemap" not in parts.path.lower())
    ):
        raise ValueError("unknown_feed_path")
    return host


def _candidate(row: list[str], source: str) -> tuple[str, str, str, list[str]]:
    if len(row) != len(_TABLES[source][1]):
        raise ValueError("malformed_row")
    if source == _BLOGS:
        cell, title, homepage, tags = row
    else:
        title, cell, _ = row
        homepage = tags = ""
    if re.search(
        r"~~|失效|播客|podcast|电台|justpod|\.fm\b", title + " " + tags, re.I
    ) or re.search(r"~~|失效|podcasts?|anyway\.fm|justpodnews", cell, re.I):
        raise ValueError("inactive_or_podcast")
    match = re.fullmatch(r"\[[^\]]+\]\(([^()]+)\)", cell)
    if not match:
        raise ValueError("no_feed")
    target = match[1]
    host = _host(target)
    if source == _BLOGS:
        site = _host(homepage, homepage=True)
        if site.removeprefix("www.") != host.removeprefix("www."):
            raise ValueError("different_site")
    if (
        not title
        or len(title) > 120
        or re.search(r"https?://|@|[<>]|(?:key|token|pass)=", title + tags, re.I)
    ):
        raise ValueError("unsafe_metadata")
    terms = [t.strip() for t in re.split("[;；,，、]", tags) if 0 < len(t.strip()) <= 40]
    return host, urlsplit(target)._replace(netloc=host).geturl(), title, terms[:24]


def merge(blogs: str, top: str) -> dict:
    merged: dict[str, dict] = {}
    counts: dict[str, dict] = {}
    excluded: Counter[str] = Counter()
    for source, text in ((_BLOGS, blogs), (_TOP, top)):
        rows = accepted = 0
        for row in _rows(text, source):
            rows += 1
            try:
                host, url, title, tags = _candidate(row, source)
            except ValueError as exc:
                excluded[str(exc)] += 1
                continue
            accepted += 1
            # Keep the first listed URL, grouping slash variants on the same host.
            item = merged.setdefault(
                url.rstrip("/"),
                {"domain": host, "url": url, "names": [], "tags": [], "sources": []},
            )
            for key, values in (("names", [title]), ("tags", tags), ("sources", [source])):
                item[key] = sorted(set(item[key]).union(values))
        counts[source] = {"rows": rows, "accepted_rows": accepted}

    items = sorted(merged.values(), key=lambda item: (item["domain"], item["url"]))
    tags = Counter(tag for item in items for tag in item["tags"])
    return {
        "schema_version": 1,
        "status": "unverified",
        "notice": "仅供人工审查，候选未验活，未检查 DNS、重定向或内容，不可自动接入生产。",
        "summary": {
            "catalogues": counts,
            "excluded_rows": dict(sorted(excluded.items())),
            "duplicates": sum(c["accepted_rows"] for c in counts.values()) - len(items),
            "candidates": len(items),
            "domains": len({item["domain"] for item in items}),
            "tagged": sum(bool(item["tags"]) for item in items),
            "top_tags": dict(tags.most_common(20)),
        },
        "candidates": items,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("blogs", type=Path)
    parser.add_argument("top", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    inputs = (args.blogs, args.top)
    if not all(p.is_file() for p in inputs):
        parser.error("Two local Markdown files are required")
    report = merge(*(p.read_text(encoding="utf-8-sig") for p in inputs))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write("\n")
    print(report["notice"])
    print(json.dumps(report["summary"], ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
