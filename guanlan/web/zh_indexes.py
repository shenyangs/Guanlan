"""Independent public text indexes. Keep every excerpt bound to its own organic result."""

from __future__ import annotations

import datetime
import html
import json
import re
from collections.abc import Iterator
from urllib.parse import urlsplit

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import informative

_HOSTS = {
    "chinanews": ("chinanews.com.cn", "chinanews.com"),
    "sina_news": ("sina.com.cn", "sina.cn"),
    "cctv_web": ("cctv.com",),
    "netease_web": ("163.com",),
    "csdn_web": ("blog.csdn.net",),
}


def _clean(value: object, *, paragraphs: bool = False) -> str:
    if not isinstance(value, str):
        return ""
    value = re.sub(r"</?(?:em|font|strong|b)\b[^>]*>", "", value[:6000], flags=re.I)
    value = html.unescape(re.sub(r"<[^>]{1,256}>", " ", value))
    if paragraphs:
        # Several indexes use CR rather than punctuation at each step.
        # Preserve boundaries until the passage selector has located the answer.
        return "\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())
    return " ".join(value.split())


def _csdn_body(value: object, title: str, digest: str) -> str:
    """Reject a damaged secondary excerpt without trying to reconstruct its code."""
    text = _clean(value, paragraphs=True)
    # Some CSDN responses omit every lowercase c/n/t/r/l and colon from body
    # alone. Look for broken HTML escapes, enough letters for that absence to
    # be meaningful, or a truncated spelling corroborated by this card.
    if not text or re.search(r"[cntrl:]", text):
        return text
    letters = re.findall(r"[a-z]", text)
    if re.search(r"&;[^&\n]{0,80}&g;", text) or (len(letters) >= 20 and len(set(letters)) >= 5):
        return ""
    words = set(re.findall(r"[A-Za-z]{3,}", text))
    for word in re.findall(r"[A-Za-z]{4,}", title + " " + digest):
        stripped = re.sub(r"[cntrl]", "", word)
        if stripped != word and stripped in words:
            return ""
    return text


def _index(page: str, source: str) -> Iterator[tuple[str, str, str, str, str]]:
    if source == "chinanews":
        # The server renders the result list as a JSON literal, not HTML cards.
        match = re.search(r"(?m)^\s*var\s+docArr\s*=\s*(\[.*\])\s*;\s*$", page)
        if not match or len(match[1]) > 900_000:
            return
        items = json.loads(match[1])
        if not isinstance(items, list):
            return
        for item in items[:30]:
            if not isinstance(item, dict) or item.get("isAd") or item.get("isPaid"):
                continue
            url = item.get("url")
            if not isinstance(url, str) or item.get("primary_channel") in {"shipin", "sp", "tp"}:
                continue
            title = item.get("title")
            if isinstance(title, list):
                title = title[0] if len(title) == 1 else ""
            yield (
                _clean(title),
                url,
                _clean(item.get("content_without_tag")),
                str(item.get("pubtime")),
                "",
            )
        return
    if source in {"sina_news", "csdn_web"}:
        parsed = json.loads(page)
        if not isinstance(parsed, dict):
            return
        data = parsed.get("data")
        items = (
            parsed.get("result_vos")
            if source == "csdn_web"
            else (data.get("list") if isinstance(data, dict) else None)
        )
        if not isinstance(items, list):
            return
        for item in items[:40]:
            if not isinstance(item, dict) or item.get("isAd") or item.get("isPaid"):
                continue
            url = item.get("url")
            if not isinstance(url, str):
                continue
            title = _clean(item.get("title"))
            extra = ""
            if source == "sina_news":
                if item.get("docType") != "news":
                    continue
                snippet = _clean(item.get("searchSummary") or item.get("intro"))
                date = str(item.get("dataTime") or item.get("time"))
            else:
                if item.get("type") != "blog" or item.get("vip_view_auth") not in (0, "0", None):
                    continue
                snippet = _clean(item.get("description") or item.get("digest"))
                extra = _csdn_body(item.get("body"), title, snippet)
                if not snippet:
                    snippet = " ".join(extra.split())
                    extra = ""
                stamp = str(item.get("create_time"))
                date = ""
                if re.fullmatch(r"[12][0-9]{12}", stamp):
                    date = str(
                        datetime.datetime.fromtimestamp(
                            int(stamp) / 1000, datetime.timezone.utc
                        ).date()
                    )
            yield title, url, snippet, date, extra
        return

    from bs4 import BeautifulSoup, SoupStrainer

    cctv = source == "cctv_web"
    container = "tright" if cctv else "keyword_new"
    soup = BeautifulSoup(
        page,
        "html.parser",
        parse_only=SoupStrainer("div", class_=re.compile(r"\b" + container + r"\b")),
    )
    for card in soup.select("." + container, limit=40):
        if card.select_one("video, .ad, [data-ad]"):
            continue
        link = card.select_one('h3.tit [lanmu1][lanmu3="web_normal"]' if cctv else "h3 a[href]")
        if not link:
            continue
        url = str(link.get("lanmu1" if cctv else "href", ""))
        desc = card.select_one("p.bre") if cctv else None
        stamp_node = card.select_one(".tim" if cctv else ".keyword_time")
        yield (
            link.get_text("", strip=True),
            url,
            desc.get_text("", strip=True) if desc else "",
            stamp_node.get_text(strip=True) if stamp_node else "",
            "",
        )


def articles(
    page: str, source: str, *, passages: dict[str, str] | None = None
) -> list[SearchResult]:
    from guanlan.web.zh_pages import _destination

    rows: list[SearchResult] = []
    seen: set[str] = set()
    for title, url, snippet, stamp, extra in _index(page, source):
        url = url.split("?", 1)[0].split("#", 1)[0]
        if not title or not _destination(url) or url in seen:
            continue
        parsed = urlsplit(url)
        host = parsed.hostname or ""
        if parsed.netloc != host or not any(
            host == h or host.endswith("." + h) for h in _HOSTS[source]
        ):
            continue
        if host.startswith(("video.", "tv.", "v.", "search.")) or "/video/" in parsed.path:
            continue
        if source == "csdn_web":
            if not re.fullmatch(r"/[\w-]+/article/details/\d+", parsed.path):
                continue
        elif not parsed.path.endswith((".shtml", ".html", ".htm")):
            continue
        date = re.search(r"20\d\d-\d\d-\d\d", stamp)
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title[:240],
                url,
                informative(snippet, title)[:360],
                source=source,
                rank=rank,
                published_at=date[0] if date else "",
                trace={"organic_rank": rank},
            )
        )
        # Bind only to the accepted row, after removing tracking and checking duplicates.
        if passages is not None and extra and extra != snippet and len(extra) >= 35:
            passages[url] = extra[:2400]
        seen.add(url)
    return rows
