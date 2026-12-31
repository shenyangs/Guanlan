"""Latest public publisher excerpts for explicit news and recency searches."""

from __future__ import annotations

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING
from urllib.parse import urlsplit
from xml.etree import ElementTree as ET

from guanlan.url_policy import validate_public_url
from guanlan.web.zh_evidence import informative, remove_invisible

if TYPE_CHECKING:
    from guanlan.web.search_types import SearchResult

_CNS = "www.chinanews.com.cn"
_CATEGORIES = {
    "world": "国际",
    "china": "国内|时政",
    "finance": "财经",
    "sports": "体育",
    "culture": "文化",
    "edu": "教育",
    "scroll-news": "滚动",
}
_FEEDS = {name: f"https://{_CNS}/rss/{name}.xml" for name in _CATEGORIES}
_FEEDS.update(
    ithome="https://www.ithome.com/rss/",
    sspai="https://sspai.com/feed",
    gcores="https://www.gcores.com/rss",
    solidot="https://www.solidot.org/index.rss",
)
# Accept only canonical article links from the feed's own host. Neither article
# links nor any query fragment are ever passed to the network callback.
_PATHS = {
    _CNS: r"/[a-z]+/\d{4}/\d\d-\d\d/\d+\.shtml",
    "www.ithome.com": r"/\d+/\d+/\d+\.htm",
    "sspai.com": r"/post/\d+",
    "www.gcores.com": r"/(?:articles|radios|videos)/\d+",
    "www.solidot.org": r"/story\?sid=\d+",
}
_OUTLETS = {
    "it之家": "ithome",
    "机核": "gcores",
    "奇客": "solidot",
    "solidot": "solidot",
    "少数派": "sspai",
    "中新网": "scroll-news",
    "中国新闻网": "scroll-news",
}
_GAME = r"游戏|电竞|任天堂|主机游戏|steam|playstation|xbox|switch|手游|网游|玩家"
_SCIENCE = r"科学|科研|天文|航天|太空|物理|生物|地质|考古|研究发现|望远镜|科学家"
_TECH = r"科技|数码|手机|智能|芯片|显卡|人工智能|(?<![a-z])ai(?![a-z])|大模型|机器人|互联网|开源|苹果|华为|小米|英伟达|处理器|半导体|电脑|软件|硬件|航天|火箭|openai|chatgpt|gemini|deepseek|量子|算法"
_TOPICS = (
    (_GAME, ("gcores", "ithome")),
    (_SCIENCE, ("solidot", "scroll-news")),
    (r"软件|应用|效率工具|硬件|电脑", ("sspai", "ithome")),
    (_TECH + "|汽车", ("ithome", "solidot")),
    (r"文化|文艺|文学|博物馆|非遗|文物|艺术|电影|展览|读书", ("culture",)),
    (r"体育|运动会|赛事|世界杯|足球|篮球|奥运", ("sports",)),
    (r"教育|高校|高考|招生", ("edu",)),
    (r"财经|金融|经济|证券|股市|银行|市场", ("finance",)),
    (r"国际|海外|全球|世界", ("world",)),
    (r"国内|时政|政策", ("china",)),
)
_NEWS = r"新闻|快讯|资讯|要闻|头条|动态|消息|早报|日报|简报|热点|热搜|报道|订阅|rss|今日|今天|昨日|昨天|本周|这周|近期|近日|最近|最新|刚刚|实时"
_EXCLUDE = r"新闻学|新闻传播|新闻写作|动态壁纸|消息通知|热点设置|怎么|如何|为什么|教程|攻略|指南|下载|安装|入口|地址|官网|多少钱|哪个好|推荐|是什么|哪一年|历史|原文|全文|https?://|site:"
_TZ = timezone(timedelta(hours=8))


def select(query: str) -> tuple[str, ...]:
    """Pick at most two fixed feeds, keeping ordinary evergreen queries offline here."""
    q = query.lower().strip()
    if len(q) > 160 or not re.search(_NEWS, q.replace("中国新闻网", "")) or re.search(_EXCLUDE, q):
        return ()
    outlet = next((_OUTLETS[key] for key in _OUTLETS if key in q), "")
    if outlet and outlet != "scroll-news":
        return (outlet,)
    for pattern, sources in _TOPICS:
        if re.search(pattern, q):
            if outlet:
                return sources if sources[0] in _CATEGORIES else (outlet,)
            return sources
    if outlet or re.search(r"新闻|快讯|资讯|要闻|头条|热点|报道|热搜|简报|早报", q):
        return ("scroll-news",)
    return ()


def _matches(query: str, name: str, text: str) -> bool:
    q = query.lower()
    for outlet in _OUTLETS:
        q = q.replace(outlet, " ")
    q = re.sub(_NEWS, " ", q)
    if name in _CATEGORIES:
        q = re.sub(_CATEGORIES[name], " ", q)
    text = re.sub(r"\s+", "", text.lower())
    q = re.sub(
        r"有哪些|有什么|有啥|看一看|一览|汇总|速览|盘点|相关|行业|领域|频道|哪些|关于|看看|一下|文章|综合|滚动|的",
        " ",
        q,
    )
    for term in re.findall(r"[a-z0-9]+|[\u4e00-\u9fff]+", q):
        if term in ("游戏", "科学", "科技"):
            if not re.search({"游戏": _GAME, "科学": _SCIENCE, "科技": _TECH}[term], text):
                return False
        elif term == "ai":
            if not re.search(
                r"(?<![a-z])ai(?![a-z])|openai|人工智能|大模型|chatgpt|deepseek|gemini", text
            ):
                return False
        elif term not in text:
            return False
    return True


def _published(stamp: str, query: str, now: datetime) -> datetime | None:
    try:
        dt = (
            datetime.fromisoformat(stamp.replace("Z", "+00:00"))
            if stamp[:1].isdigit()
            else parsedate_to_datetime(stamp)
        )
        if not dt.tzinfo or dt > now + timedelta(minutes=5):
            return None
        dt = dt.astimezone(_TZ)
    except (ValueError, TypeError, OverflowError):
        return None
    age = (now.date() - dt.date()).days
    if re.search("昨天|昨日", query):
        return dt if age == 1 else None
    limit = (
        0
        if re.search("今日|今天|刚刚|实时", query)
        else now.weekday()
        if re.search("本周|这周", query)
        else 6
    )
    return dt if 0 <= age <= limit else None


def news_match(query: str, row: SearchResult) -> bool:
    """A section and publication date can satisfy news intent outside the headline."""
    section = row.trace.get("feed_section")
    if row.source == "zh_feeds":
        if section not in select(query) or row.trace.get("snippet_origin") not in {
            "feed_excerpt",
            "page_body",
            "page_description",
        }:
            return False
        if urlsplit(row.url).netloc != urlsplit(_FEEDS[section]).netloc:
            return False
    elif row.source == "aihot_news" and row.trace.get("snippet_origin") == "aggregator_summary":
        section = ""
    else:
        return False
    return bool(
        row.snippet
        and row.published_at
        and _published(row.published_at + "T00:00:00+08:00", query, datetime.now(_TZ))
        and _matches(query, section, row.title + " " + row.snippet)
    )


def _parse(query: str, name: str, raw: bytes) -> list[tuple[datetime, SearchResult]]:
    from bs4 import BeautifulSoup

    from guanlan.web.search_types import SearchResult

    if not raw or len(raw) > 512000 or b"\0" in raw or b"<!DOCTYPE" in raw or b"<!ENTITY" in raw:
        return []
    try:
        root = ET.fromstring(raw.decode("utf-8-sig"))
    except (UnicodeError, ET.ParseError):
        return []
    host = urlsplit(_FEEDS[name]).netloc
    if root.tag == "rss":
        entries = root.findall("channel/item")
    elif root.tag in ("feed", "{http://www.w3.org/2005/Atom}feed"):
        entries = root.findall("{*}entry")
    else:
        return []
    now = datetime.now(_TZ)
    rows = []
    for entry in entries[:80]:
        title = (entry.findtext("{*}title") or "").strip()
        desc = entry.findtext("{*}description") or entry.findtext("{*}summary") or ""
        link = next(
            (
                (node.text or node.get("href") or "").strip()
                for node in entry.findall("{*}link")
                if node.get("rel", "alternate") == "alternate"
            ),
            "",
        )
        if not title or len(title) > 240 or not desc or len(link) > 512:
            continue
        if not re.fullmatch(r"https://" + re.escape(host) + _PATHS[host], link, re.ASCII):
            continue
        try:
            validate_public_url(link, resolve_dns=False)
        except ValueError:
            continue
        stamp = (
            entry.findtext("{*}pubDate")
            or entry.findtext("{*}published")
            or entry.findtext("{*}updated")
            or ""
        )
        if not (published := _published(stamp.strip(), query, now)):
            continue
        snippet = desc[:2500]
        if "<" in snippet:
            fragment = BeautifulSoup(snippet, "html.parser")
            remove_invisible(fragment, snippet)
            snippet = fragment.get_text(" ", strip=True)
        snippet = informative(snippet.removesuffix("查看全文"), title)[:350]
        if not snippet or not _matches(query, name, title + " " + snippet):
            continue
        rows.append(
            (
                published,
                SearchResult(
                    title,
                    link,
                    snippet,
                    source="zh_feeds",
                    domain=host,
                    published_at=published.date().isoformat(),
                    trace={
                        "snippet_origin": "feed_excerpt",
                        "feed_domain": host,
                        "feed_section": name,
                    },
                ),
            )
        )
        if len(rows) == 6:
            break
    return rows


def search(query: str, get: Callable[[str], bytes]) -> list[SearchResult]:
    """The caller supplies a bounded, anonymous, no-redirect fetch."""
    sources = select(query)
    if not sources:
        return []

    def read(name: str) -> list[tuple[datetime, SearchResult]]:
        url = _FEEDS[name]
        try:
            return _parse(query, name, get(url))
        except (ValueError, OSError, RuntimeError):
            return []

    if len(sources) == 1:
        groups = [read(sources[0])]
    else:
        with ThreadPoolExecutor(max_workers=2) as pool:
            groups = list(pool.map(read, sources))
    by_time = sorted(
        (pair for group in groups for pair in group), key=lambda pair: pair[0], reverse=True
    )
    merged: dict[str, SearchResult] = {}
    for _, item in by_time:
        merged.setdefault(item.url, item)
    rows = list(merged.values())[:8]
    for rank, row in enumerate(rows, 1):
        row.rank = rank
        row.trace["organic_rank"] = rank
    return rows
