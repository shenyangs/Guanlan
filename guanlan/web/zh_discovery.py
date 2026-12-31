"""Public Chinese reference entries and editorial technology search results."""

from __future__ import annotations

import re
from datetime import date
from urllib.parse import quote

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import informative, remove_invisible

PAGES: dict[str, str] = {
    "mba_wiki": "https://wiki.mbalib.com/wiki/",
    # The public review tab excludes the general feed of prices and shopping offers.
    "zol_article": "https://search.zol.com.cn/s/article_more.php?s_kind=3&kword=",
}
_ZOL_ARTICLE = re.compile(r"https://[a-z0-9-]+\.zol\.com\.cn/[0-9]{1,6}/[0-9]{1,12}\.html")
_ENTRY = re.compile(r"[\w\u3400-\u9fff][\w\u3400-\u9fff ·（）()+-]{0,99}")


def _entry(page: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup, SoupStrainer

    # The lead is followed by long appendices, comments and unrelated recommendations.
    soup = BeautifulSoup(
        page[:100_000],
        "html.parser",
        parse_only=SoupStrainer(
            ["h1", "div"], class_=re.compile(r"\b(?:firstHeading|main_content)\b")
        ),
    )
    remove_invisible(soup, page)
    heading = soup.select_one("h1.firstHeading")
    body = soup.select_one("#bodyContent.main_content")
    if not heading or not body or body.select_one(".noarticletext, .redirectMsg"):
        return []
    title = heading.get_text(strip=True)
    if not _ENTRY.fullmatch(title):
        return []
    paragraphs = body.find_all("p", recursive=False, limit=5)
    # A short motto sometimes precedes the actual definition.
    for para in sorted(
        paragraphs,
        key=lambda p: (
            not p.get_text(strip=True).startswith((title + "是", title + "指", title + "又称"))
        ),
    ):
        text = " ".join(para.get_text("").split())
        # Skip the bilingual name alone, navigation and unrelated disambiguation notices.
        if not text.startswith(title) or not re.search("[。；，,]", text):
            continue
        snippet = informative(text, title)
        if not snippet:
            continue
        return [
            SearchResult(
                title,
                PAGES["mba_wiki"] + quote(title.replace(" ", "_")),
                snippet,
                source="mba_wiki",
                rank=1,
                trace={"organic_rank": 1, "snippet_origin": "article_excerpt"},
            )
        ]
    return []


def _articles(page: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup, SoupStrainer

    only = SoupStrainer("ul", class_="search-result-list")
    soup = BeautifulSoup(page, "html.parser", parse_only=only)
    remove_invisible(soup, page)
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for card in soup.select(".search-result-list > li.result-item", limit=40):
        if (
            card.has_attr("data-ad")
            or "ad" in (card.get("class") or ())
            or card.select_one(".ad, [data-ad], .ad-label, video")
        ):
            continue
        link = card.select_one(":scope > .item-header h3.item-title > a[href]")
        paragraph = card.select_one(":scope > .news-abstract > p")
        if not link or not paragraph:
            continue
        url = str(link["href"])
        if not _ZOL_ARTICLE.fullmatch(url) or url in seen:
            continue
        source = card.select_one(".abstract-source > a[href]")
        if source and source["href"] != url:
            continue
        headline = " ".join(link.get_text("").split())
        if headline.endswith(("导购", "报价")):
            continue
        title = headline.partition(" · ")[0]
        snippet = informative(paragraph.get_text(""), title)
        if not title or not snippet:
            continue
        seen.add(url)
        stamp = card.select_one(".abstract-source .time-tag")
        try:
            published = date.fromisoformat(stamp.get_text(strip=True)).isoformat() if stamp else ""
        except ValueError:
            published = ""
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title[:240],
                url,
                snippet,
                source="zol_article",
                rank=rank,
                published_at=published,
                trace={"organic_rank": rank, "snippet_origin": "search_excerpt"},
            )
        )
    return rows


def parse_page(backend: str, html: str) -> list[SearchResult]:
    """Read only visible reference leads or the excerpt attached to one editorial result."""
    if backend == "mba_wiki":
        return _entry(html)
    if backend == "zol_article":
        return _articles(html)
    return []
