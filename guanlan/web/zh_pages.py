"""Parse organic web results on public search pages."""

from __future__ import annotations

import json
import re
from typing import TYPE_CHECKING
from urllib.parse import parse_qs, unquote, urlsplit

from guanlan.url_policy import validate_public_url
from guanlan.web import zh_discovery, zh_portals
from guanlan.web.zh_evidence import informative, remove_invisible, video_descriptions

if TYPE_CHECKING:
    from bs4 import Tag

    from guanlan.web.search_types import SearchResult

INDEPENDENT = {
    **zh_discovery.PAGES,
    **zh_portals.PAGES,
    "kepuchina": "https://www.kepuchina.cn/search/index?search=",
    "douban_note": "https://www.douban.com/search?cat=1015&q=",
    "douban_book": "https://www.douban.com/search?cat=1001&q=",
    "zhwiki_search": (
        "https://zh.wikipedia.org/w/api.php?action=query&list=search&format=json"
        "&utf8=1&srprop=snippet&srsearch="
    ),
}
PAGES = {
    **INDEPENDENT,
    "sogou_web": "https://www.sogou.com/web?query=",
    "chinanews": "https://sou.chinanews.com.cn/search.do?sortType=_score&q=",
    "ddg_cn": "https://lite.duckduckgo.com/lite/?kl=cn-zh&q=",
    "toutiao": "https://www.toutiao.com/search/?keyword=",
    "sina_news": "https://search.sina.com.cn/api/news?size=20&q=",
    "cctv_web": "https://search.cctv.com/search.php?type=web&qtext=",
    "netease_web": "https://www.163.com/search?keyword=",
    "csdn_web": "https://so.csdn.net/api/v3/search?t=blog&q=",
    "shenma": "https://m.sm.cn/s?q=",
    "news360": "https://news.so.com/ns?q=",
    "mobile360": "https://m.so.com/s?q=",
    "wenda360": "https://wenda.so.com/search/?q=",
    "quark": "https://quark.sm.cn/s?q=",
    "bili_web": "https://search.bilibili.com/all?keyword=",
    "yahoo_jp": "https://search.yahoo.co.jp/search?p=",
}
_TEMPLATES = {"structure_template_normal", "natural_result~index"}
_DATE = re.compile(r"\b(20\d\d)[年./-](\d{1,2})[月./-](\d{1,2})(?:日|\b)")


def _metadata(value: str) -> dict:
    try:
        parsed = json.loads(value)
    except (ValueError, RecursionError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _destination(url: str) -> bool:
    try:
        validate_public_url(url, resolve_dns=False)
        parsed = urlsplit(url)
        host = (parsed.hostname or "").rstrip(".")
        return (
            parsed.username is None
            and parsed.password is None
            and host not in {"sm.cn", "quark.sm.cn", "quark.cn", "www.quark.cn", "so.com"}
            and not host.endswith((".sm.cn", ".so.com", ".toutiaoapi.com", ".zlink.toutiao.com"))
            and host not in {"so.toutiao.com", "sou.toutiao.com", "zlink.toutiao.com"}
            and not (host == "www.baidu.com" and parsed.path in {"/link", "/s"})
        )
    except ValueError:
        return False


def _article_url(href: str) -> str:
    """Extract the public article without fetching a redirect or retaining its tracking data."""
    try:
        jump = urlsplit(href)
        if jump.path != "/search/jump" or jump.netloc not in {
            "",
            "so.toutiao.com",
            "sou.toutiao.com",
        }:
            return ""
        url = parse_qs(jump.query, max_num_fields=32).get("url", [""])[0]
        parsed = urlsplit(url)
        if parsed.netloc == "sou.toutiao.com" and parsed.path == "/search/jump":
            url = parse_qs(parsed.query, max_num_fields=32).get("url", [""])[0]
            parsed = urlsplit(url)
        if parsed.hostname == "article.zlink.toutiao.com":
            url = parse_qs(parsed.query, max_num_fields=48).get("h5_url", [""])[0]
            parsed = urlsplit(url)
        if not _destination(url):
            return ""
        if parsed.hostname in {"www.toutiao.com", "m.toutiao.com", "toutiao.com"}:
            if not re.fullmatch(r"/(?:(?:group|article|video)/|a)\d+/?", parsed.path):
                return ""
            return "https://" + parsed.hostname + parsed.path
        if parsed.hostname == "www.baike.com" and parsed.path.startswith("/wiki/"):
            return "https://www.baike.com" + parsed.path
        return url
    except ValueError:
        return ""


_AD_CLASSES = frozenset(("ad-tag", "ad-label"))
_DESKTOP_SKIP = _AD_CLASSES | {"cs-video"}
_ORGANIC_SKIP = _AD_CLASSES | {"ad-link", "ad-badge", "biz"}
_QUARK_SKIP = _AD_CLASSES | {"qk-ad"}


def _excluded_card(
    card: Tag, classes: frozenset[str] = _AD_CLASSES, *, video: bool = False, video_id: bool = False
) -> bool:
    """Check descendant markers in one pass, preserving each source's exclusions."""
    for tag in card.find_all(True):
        attrs = tag.attrs
        if (
            "data-ad" in attrs
            or (video and tag.name == "video")
            or (video_id and "data-video-id" in attrs)
            or classes.intersection(attrs.get("class") or ())
        ):
            return True
    return False


def _toutiao(page: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup, SoupStrainer

    from guanlan.web.search_types import SearchResult

    only_cards = SoupStrainer("div", class_=re.compile(r"\b(?:natural-card-common|cs-card)\b"))
    soup = BeautifulSoup(page, "html.parser", parse_only=only_cards)
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for card in soup.find_all(class_=["natural-card-common", "cs-card"], limit=60):
        desktop = "cs-card" in card.get_attribute_list("class")
        if _excluded_card(
            card, _DESKTOP_SKIP if desktop else _AD_CLASSES, video=desktop, video_id=desktop
        ):
            continue
        links = [
            link
            for link in card.find_all("a")
            if "/search/jump?" in str(link.get("href", ""))
            and (not desktop or link.find_parent(class_="cs-header"))
        ]
        if not links:
            continue
        url = _article_url(str(links[0]["href"]))
        title = links[0].get_text("", strip=True)
        if not url or url in seen or not title:
            continue
        snippet = links[1].get_text("", strip=True) if len(links) > 1 else ""
        date_match = _DATE.search(links[-1].get_text("", strip=True)) if len(links) > 2 else None
        if desktop:
            if len(links) != 1 or "/video/" in url:
                continue
            desc = card.select_one(".cs-text:not(.cs-header)")
            snippet = informative(desc.get_text("", strip=True), title) if desc else ""
            date_match = _DATE.search(card.get_text(" ", strip=True)[-85:])
        else:
            snippet = re.sub(r"^\[回答\]\s*", "", snippet).strip()
            if len(snippet) >= 7:
                snippet = informative(snippet, title)
            elif snippet in title:
                snippet = ""
        seen.add(url)
        date = "-".join(v.zfill(2) for v in date_match.groups()) if date_match else ""
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title[:240],
                url,
                snippet[:500],
                source="toutiao",
                rank=rank,
                published_at=date,
                trace={"organic_rank": rank},
            )
        )
    return rows


def _additional_results(page: str, source: str) -> list[SearchResult]:
    """Join visible organic cards with excerpts from the same response."""
    from bs4 import BeautifulSoup, SoupStrainer

    from guanlan.web.search_types import SearchResult

    rules = {
        "news360": (
            SoupStrainer("li", class_=re.compile(r"\bres-list\b")),
            "li.res-list",
            ".summary",
            ".time",
        ),
        "mobile360": (
            SoupStrainer("div", attrs={"data-pcurl": True}),
            "div.res-list[data-pcurl]",
            ".summary",
            ".time",
        ),
        "wenda360": (
            SoupStrainer("ul", class_="qa-list"),
            ".qa-list li.item",
            ".qa-i-bd",
            ".qa-i-ft",
        ),
        "bili_web": (
            SoupStrainer("div", class_="bili-video-card__info--right"),
            ".bili-video-card__info--right",
            "",
            ".bili-video-card__info--date",
        ),
        "yahoo_jp": (SoupStrainer("div", id="web"), "#web > ol > li", "div", ".util-Text--sub"),
    }
    strainer, selector, snippet_sel, date_sel = rules[source]
    soup = BeautifulSoup(page, "html.parser", parse_only=strainer)
    if source == "wenda360":
        remove_invisible(soup, page)
    descriptions = video_descriptions(page) if source == "bili_web" else {}
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for card in soup.select(selector, limit=60):
        if card.has_attr("data-ad") or _excluded_card(card):
            continue
        if source == "news360":
            heading = card.select_one("a[href] h3.g-title")
            link = heading.find_parent("a") if heading else None
        elif source == "mobile360":
            if not {"mso", "og"}.intersection(card.get("class") or ()) or card.select_one(
                ".res-ad,.ad"
            ):
                continue
            heading = card.select_one("h3.res-title")
            link = card
        elif source == "wenda360":
            heading = link = card.select_one("h3 a.item__title[href]")
            # Some question cards mix presentation-only characters into the text.
            if heading and heading.select_one("[class], [style]") and "<style" not in page:
                continue
        elif source == "bili_web":
            heading = card.select_one("h3.bili-video-card__info--tit")
            link = heading.find_parent("a", href=True) if heading else None
        else:
            heading = link = card.select_one(":scope > a[href]")
        if not link or not heading:
            continue
        url = str(link["data-pcurl" if source == "mobile360" else "href"])
        title = " ".join(heading.get_text("").split())
        description = ""
        if source == "wenda360":
            if not re.fullmatch(r"/q/\d+", url):
                continue
            url = "https://wenda.so.com" + url
        elif source == "bili_web":
            match = re.fullmatch(r"(?:https:)?//www\.bilibili\.com/video/(BV\w+)/?(?:\?.*)?", url)
            if not match:
                continue
            url = f"https://www.bilibili.com/video/{match[1]}/"
            description = descriptions.get(match[1], "")
        elif source == "mobile360" and re.fullmatch(r"https?://wenda\.so\.com/q/\d+", url):
            url = url.replace("http://", "https://")
        elif not _destination(url) or (urlsplit(url).hostname or "").endswith("search.yahoo.co.jp"):
            continue
        if not title or url in seen:
            continue
        seen.add(url)
        paragraph = card.select_one(snippet_sel) if snippet_sel else None
        snippet = " ".join(paragraph.get_text("").split()) if paragraph else description
        if source in {"wenda360", "bili_web", "mobile360"}:
            snippet = informative(snippet, title)
        if source == "news360":
            snippet = " ".join(re.sub(r"\[br\]?", " ", snippet).split())
        label = card.select_one(date_sel)
        match = _DATE.search(label.get_text(" ", strip=True)) if label else None
        date = "-".join(v.zfill(2) for v in match.groups()) if match else ""
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title[:240],
                url,
                snippet[:500],
                source=source,
                rank=rank,
                published_at=date,
                trace={
                    "organic_rank": rank,
                    "snippet_origin": (
                        "title_only"
                        if not snippet
                        else "video_description"
                        if source == "bili_web"
                        else "answer_excerpt"
                        if source == "wenda360"
                        else "search_excerpt"
                    ),
                },
            )
        )
    return rows


def _organic(page: str, source: str) -> list[SearchResult]:
    """Use only organic web links and their own snippets. Never resolve opaque jumps."""
    from bs4 import BeautifulSoup, SoupStrainer

    from guanlan.web.search_types import SearchResult

    lite = source == "ddg_cn"
    if (lite and ("anomaly-modal" in page or "anomaly.js" in page)) or (
        not lite and ("SourceVerifyCode" in page or "antispider" in page[:1500])
    ):
        raise RuntimeError("captcha_or_verification: public web search")
    only = (
        SoupStrainer("tr") if lite else SoupStrainer("div", class_=re.compile(r"\b(?:vrwrap|rb)\b"))
    )
    soup = BeautifulSoup(page, "html.parser", parse_only=only)
    rows: list[SearchResult] = []
    seen: set[str] = set()
    selector = "tr" if lite else "div.vrwrap,div.rb"
    skip = _ORGANIC_SKIP | {"ad", "ads", "video", "vr-video", "recommend", "related", "sponsored"}
    for card in soup.select(selector, limit=80):
        if card.has_attr("data-ad") or _excluded_card(
            card, _ORGANIC_SKIP if lite else skip, video=True, video_id=not lite
        ):
            continue
        link = card.select_one("a.result-link[href]" if lite else "h3 a[href]")
        if not link:
            continue
        title = " ".join(link.get_text("", strip=True).split())
        url = str(link["href"])
        if not lite:
            # The footer's data-url names the result, not its suggested queries.
            # Never follow /link, guess from visible domains or combine cards.
            if (
                skip.intersection(card.get("class") or ())
                or card.has_attr("data-video-id")
                or card.find_parent("div", class_=["vrwrap", "rb"])
                or card.select_one("div.vrwrap,div.rb,.r-sech h3")
                or len(card.select("h3 a[href]", limit=2)) != 1
            ):
                continue
            footers = card.select(".r-sech.ext_query[data-url]", limit=2)
            if len(footers) > 1:
                continue
            canonical = str(footers[0]["data-url"]).strip() if footers else ""
            direct = str(link.get("linkurl", "")).strip()
            if url.startswith("/link?url=") and url != "/link?url=":
                url = direct or canonical
            if (direct and direct != url) or (canonical and canonical != url):
                continue
        try:
            jump = urlsplit(url)
            if (
                lite
                and jump.netloc in {"duckduckgo.com", "lite.duckduckgo.com", ""}
                and jump.path == "/l/"
            ):
                url = parse_qs(jump.query, max_num_fields=20).get("uddg", [""])[0]
            parsed = urlsplit(url)
            host = (parsed.hostname or "").rstrip(".")
            if not lite and (
                (host.endswith(".sogou.com") and host != "baike.sogou.com")
                or host in {"channels.weixin.qq.com", "v.qq.com", "b23.tv"}
                or "/video/" in parsed.path.lower()
            ):
                continue
            if host in {"sogou.com", "www.sogou.com", "duckduckgo.com"} or host.endswith(
                ".duckduckgo.com"
            ):
                continue
        except ValueError:
            continue
        if not _destination(url) or not title or url in seen:
            continue
        if lite:
            next_row = card.find_next_sibling("tr")
            paragraph = (
                next_row.select_one("td.result-snippet")
                if next_row
                and not next_row.has_attr("data-ad")
                and not next_row.select_one("a.result-link,[data-ad]")
                else None
            )
        else:
            paragraph = card.select_one(
                '.struct201102 .text-layout .space-txt,p.star-wiki,[class*="card_normal_result__summary_"]'
            ) or card.select_one(".str_div,.ft")
            if paragraph and paragraph.find_parent(class_="r-sech"):
                paragraph = None
        snippet = informative(paragraph.get_text("", strip=True), title) if paragraph else ""
        seen.add(url)
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title[:240],
                url,
                snippet[:500],
                source=source,
                rank=rank,
                trace={"organic_rank": rank},
            )
        )
    return rows


def parse_page(
    page: str, source: str, *, passages: dict[str, str] | None = None
) -> list[SearchResult]:
    """Use the title link or the organic card's canonical URL, never a suggested query."""
    from bs4 import BeautifulSoup, SoupStrainer

    from guanlan.web.search_types import SearchResult

    if re.search(r"<title[^>]*>\s*(?:安全验证|访问验证|人机验证|验证码|访问异常)", page, re.I):
        raise RuntimeError("captcha_or_verification: search page")
    if len(page) < 20_000 and ("full_redirect" in page or "punish" in page and "captcha" in page):
        raise RuntimeError("captcha_or_verification: search challenge")
    if source in zh_discovery.PAGES:
        return zh_discovery.parse_page(source, page)
    if source == "v2ex_search":
        return zh_portals.v2ex(page)
    if source in INDEPENDENT:
        from guanlan.web.zh_independent import articles as independent_articles

        return independent_articles(page, source)
    if source in {"sogou_web", "ddg_cn"}:
        return _organic(page, source)
    if source in {"sina_news", "cctv_web", "netease_web", "csdn_web", "chinanews"}:
        from guanlan.web.zh_indexes import articles

        return articles(page, source, passages=passages)
    if source == "toutiao":
        return _toutiao(page)
    if source in {"news360", "mobile360", "wenda360", "bili_web", "yahoo_jp"}:
        return _additional_results(page, source)
    only_cards = SoupStrainer("div", attrs={"data-reco": True})
    soup = BeautifulSoup(page, "html.parser", parse_only=only_cards)
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for card in soup.find_all(class_="sc", attrs={"data-reco": True}, limit=60):
        if card.get("data-tpl") not in _TEMPLATES:
            continue
        flags = _metadata(str(card.get("data-sc", "")))
        if (card.has_attr("data-sc") and not flags) or str(flags.get("ads", 0)) != "0":
            continue
        heading = card.find(class_="qk-title")
        if not heading or _excluded_card(card, _QUARK_SKIP):
            continue
        title = " ".join(heading.get_text("", strip=True).split())
        if not title:
            continue
        link = heading.find_parent("a", href=True) or heading.find("a", href=True)
        canonical = str(_metadata(str(card["data-reco"])).get("norm_url", ""))
        if re.match(r"^https?%3a", canonical, re.I):
            canonical = unquote(canonical)
        url = str(link["href"]) if link else canonical
        if not _destination(url) or url in seen:
            continue
        seen.add(url)
        paragraphs = dict.fromkeys(
            p.get_text("", strip=True) for p in card.find_all(class_="qk-paragraph")
        )
        snippet = " ".join(" ".join(paragraphs).removeprefix(title).split())[:500]
        label = card.find(class_="qk-source")
        match = _DATE.search(label.get_text(" ", strip=True)) if label else None
        date = "-".join(v.zfill(2) for v in match.groups()) if match else ""
        rows.append(
            SearchResult(
                title[:240],
                url,
                snippet,
                source=source,
                rank=len(rows) + 1,
                published_at=date,
                trace={"organic_rank": len(rows) + 1},
            )
        )
    return rows
