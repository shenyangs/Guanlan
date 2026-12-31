"""Public Chinese article indexes with card-local or record-local evidence."""

from __future__ import annotations

import html
import json
import re
from collections.abc import Iterator
from datetime import date
from typing import Any
from urllib.parse import parse_qs, urlsplit

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import informative, remove_invisible

_KEPU_LINK = re.compile(
    r"https://www\.kepuchina\.cn/article/articleinfo\?business_type=100&classify=0&ar_id=[1-9][0-9]{0,11}"
)

_NOTE_LINK = re.compile(r"https://www\.douban\.com/note/[1-9][0-9]{0,11}/")
_BOOK_LINK = re.compile(r"https://book\.douban\.com/subject/[1-9][0-9]{0,11}/")


def is_article_url(url: str) -> bool:
    """Only the canonical public text pages, never a search redirect or book listing."""
    return bool(_KEPU_LINK.fullmatch(url) or _NOTE_LINK.fullmatch(url))


_TARGETS = {
    "douban_note": _NOTE_LINK,
    "douban_book": _BOOK_LINK,
    "douban_movie": re.compile(r"https://movie\.douban\.com/subject/[1-9][0-9]{0,11}/"),
    "douban_music": re.compile(r"https://music\.douban\.com/subject/[1-9][0-9]{0,11}/"),
}


def _douban_url(href: str, *, source: str) -> str:
    # Extract the destination locally. Do not follow /link2/ or expose tracking fields.
    if len(href) > 4096:
        return ""
    if href.startswith("https://www.douban.com/link2/?"):
        try:
            values = parse_qs(urlsplit(href).query, keep_blank_values=True, max_num_fields=24)
        except ValueError:
            return ""
        targets = values.get("url", [])
        if len(targets) != 1:
            return ""
        href = targets[0]
    href = href.partition("?")[0].partition("#")[0]
    pattern = _TARGETS[source]
    return href if pattern.fullmatch(href) else ""


def _lexbor_cards(page: str, selector: str) -> list[Any]:
    from selectolax.lexbor import LexborHTMLParser

    from guanlan.web.zh_evidence import _HIDDEN, _hidden_classes

    doc = LexborHTMLParser(page)
    hidden = _hidden_classes(el.text() for el in doc.css("style"))
    doc.strip_tags(["script", "style", "template", "noscript"], recursive=True)
    if doc.root is None:
        return []
    # Collect in DOM order, then detach children before their hidden parents.
    # A selector list can return nodes in selector order instead.
    drop = []
    for el in doc.root.traverse():
        attrs = el.attributes
        if (
            "hidden" in attrs
            or attrs.get("aria-hidden") == "true"
            or ("style" in attrs and _HIDDEN.search(attrs.get("style") or ""))
            or (hidden and hidden.intersection((attrs.get("class") or "").split()))
        ):
            if el.tag in {"html", "body"}:
                return []
            drop.append(el)
    for el in reversed(drop):
        el.decompose()
    return doc.css(selector)[:40]


def _soup_cards(page: str, selector: str) -> list[Any]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    remove_invisible(soup, page)
    for el in soup.find_all(["script", "style", "template", "noscript"]):
        el.decompose()
    return list(soup.select(selector, limit=40))


def _index_cards(page: str, source: str) -> Iterator[tuple[str, str, str, str]]:
    """Share link, ad, date and attribution checks across both HTML parsers."""
    science = source == "kepuchina"
    selector = "div.sl_list > .sl_item" if science else "div.result-list > .result"
    try:
        cards = _lexbor_cards(page, selector)
        fast = True
    except ImportError:
        cards = _soup_cards(page, selector)
        fast = False

    def text(node: Any) -> str:
        if node is None:
            return ""
        return str(node.text(strip=True) if fast else node.get_text("", strip=True))

    for card in cards:
        pick = card.css_first if fast else card.select_one
        attrs = card.attributes if fast else card.attrs
        classes = (attrs.get("class") or "").split() if fast else attrs.get("class", ())
        if (
            "data-ad" in attrs
            or "ad" in classes
            or pick("video, .ad, [data-ad]" if science else ".ad, [data-ad]")
        ):
            continue
        link = pick(".sli_text h2.st_name a[href]" if science else ".content > .title h3 a[href]")
        if link is None:
            continue
        url = str((link.attributes.get("href") if fast else link["href"]) or "")
        if science:
            if not _KEPU_LINK.fullmatch(url) or text(pick(".st_type")) != "图文":
                continue
            try:
                published = date.fromisoformat(text(pick(".st_time"))).isoformat()
            except ValueError:
                published = ""
            yield text(link), url, text(pick(".sli_text .desc")), published
        else:
            url = _douban_url(url, source=source)
            if url and (desc := pick(".content > p")) is not None:
                yield text(link), url, text(desc), ""


def _wikipedia(page: str) -> Iterator[tuple[str, str, str, str]]:
    from opencc import OpenCC

    try:
        payload = json.loads(page)
    except (ValueError, RecursionError):
        return
    if not isinstance(payload, dict) or "error" in payload:
        return
    query = payload.get("query")
    records = query.get("search") if isinstance(query, dict) else None
    if not isinstance(records, list):
        return
    # Search highlights can mix variants even when the API requests zh-cn.
    simplify = OpenCC("t2s").convert
    for item in records[:40]:
        if not isinstance(item, dict) or item.get("ns") != 0:
            continue
        page_id = item.get("pageid")
        title = item.get("title")
        snippet = item.get("snippet", "")
        if type(page_id) is not int or not 0 < page_id < 10**12:
            continue
        if not isinstance(title, str) or not isinstance(snippet, str):
            continue
        snippet = re.sub(r'<span class="searchmatch">|</span>', "", snippet[:3000])
        if "<" in snippet or "<" in title:
            continue
        yield (
            simplify(title[:240].strip()),
            f"https://zh.wikipedia.org/?curid={page_id}",
            simplify(html.unescape(snippet)),
            "",
        )


def articles(page: str, source: str) -> list[SearchResult]:
    """Never treat Wiki edit timestamps as publication dates or search tags as excerpts."""
    if source in _TARGETS or source == "kepuchina":
        records = _index_cards(page, source)
    elif source == "zhwiki_search":
        records = _wikipedia(page)
    else:
        return []
    seen: set[str] = set()
    rows: list[SearchResult] = []
    for title, url, snippet, published in records:
        if not title or url in seen:
            continue
        seen.add(url)
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title[:240],
                url,
                informative(snippet, title)[:360],
                source=source,
                rank=rank,
                published_at=published,
                trace={"organic_rank": rank},
            )
        )
    return rows
