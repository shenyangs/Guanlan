"""Intent-specific public indexes. Keep their discovery text distinct from article text."""

from __future__ import annotations

import html
import json
import re
from collections.abc import Callable, Iterator

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import informative

PAGES = {
    "v2ex_search": "https://www.sov2ex.com/api/search?q=",
    "douban_music": "https://www.douban.com/search?cat=1003&q=",
    "douban_movie": "https://www.douban.com/search?cat=1002&q=",
}
LIVE = frozenset({"zh_feeds", "aihot_news"})
_TECH = re.compile(
    r"设备|耳机|数码|相机|摄像|镜头|键盘|主板|鼠标|打印机|路由|投影|平板|显卡|电脑|显示器|"
    r"硬盘|处理器|手机|相纸|音箱|笔记本|内存|无人机|显微镜|电视|手表|电池|充电|扫地机|"
    r"GPU|CPU|SSD|Wi-?Fi|iPhone|iPad|MacBook|安卓|蓝牙|USB|NAS|硬件",
    re.I,
)
_COMMUNITY = re.compile(
    r"维修|电脑改造|装修|搬家|租房|电器|宽带|家用|数码|软件|游戏|下载|网络|开发|编程|服务器|"
    r"办公|开源|系统|算法|代码|自建|备份|存储|数据|报错|程序|插件|效率|工具|通勤|摄影|"
    r"Python|Linux|Docker|Windows|macOS|Android|GitHub|iOS",
    re.I,
)
_RECENT = re.compile(
    r"最近|今日|今天|本周|这周|近[一七7]天|最新|新闻|周报|日报|快讯|动态|资讯|发布了"
)
_AI = re.compile(
    r"人工智能|大模型|生成式AI|智能体|多模态|(?<![A-Za-z])AI(?![A-Za-z])|GPT[-\w.]*|OpenAI|Claude|DeepSeek|Gemini|Anthropic|Qwen|ChatGPT",
    re.I,
)


def routes(query: str, subject: str) -> Iterator[str]:
    if _TECH.search(query):
        yield "zol_article"
        yield "v2ex_search"
    elif _COMMUNITY.search(query):
        yield "v2ex_search"
    if re.search(r"专辑|唱片|乐队|原声带|音乐人|演唱者|作曲家|歌手|单曲|发行曲目", query):
        yield "douban_music"
    elif re.search(r"影片|电影|电视剧|哪部剧|导演|动画片|影评|纪录片|哪部番|主演|剧情", query):
        yield "douban_movie"
    if (
        subject
        and re.fullmatch(r"[\u3400-\u9fff]{2,20}", subject)
        and re.search(
            r"经济|定律|成本|效应|效用|营销|理论|利率|利息|投资|债券|金融|资本|资产|管理|财务|会计|"
            r"市场|企业|基金|战略|收益|博弈|模型|原则|机制|价值|汇率|利润|效能|悖论|预算|折旧|定价",
            subject,
        )
    ):
        yield "mba_wiki"
    from guanlan.web import zh_feeds

    if zh_feeds.select(query):
        yield "zh_feeds"
    if _RECENT.search(query) and _AI.search(query):
        yield "aihot_news"


def v2ex(page: str) -> list[SearchResult]:
    """SoV2EX searches posts. A question does not become an answer by having replies."""
    try:
        data = json.loads(page)
    except (ValueError, RecursionError):
        return []
    hits = data.get("hits") if isinstance(data, dict) else None
    if not isinstance(hits, list):
        return []
    rows: list[SearchResult] = []
    for hit in hits[:30]:
        item = hit.get("_source") if isinstance(hit, dict) and hit.get("_type") == "topic" else None
        if not isinstance(item, dict) or not re.fullmatch(r"[1-9][0-9]{0,10}", str(item.get("id"))):
            continue
        title, body = item.get("title"), item.get("content")
        if not isinstance(title, str) or not title.strip() or not isinstance(body, str):
            continue
        text = " ".join(html.unescape(re.sub(r"<[^>]{1,500}>", "", body[:4000])).split())
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                title.strip()[:240],
                f"https://www.v2ex.com/t/{item['id']}",
                informative(text, title)[:1000],
                source="v2ex_search",
                rank=rank,
                trace={
                    "organic_rank": rank,
                    "snippet_origin": "post_excerpt" if text else "title_only",
                },
            )
        )
    return rows


def live(backend: str, query: str, get: Callable[[str], bytes]) -> list[SearchResult]:
    if backend == "zh_feeds":
        from guanlan.web import zh_feeds

        return zh_feeds.search(query, get)
    if not (match := _AI.search(query)):
        return []
    from datetime import datetime

    from guanlan.feeds import _normalize_ai_vertical_items, build_ai_vertical_items_url
    from guanlan.web import zh_feeds
    from guanlan.web.zh_pages import _destination

    url = build_ai_vertical_items_url(mode="all", keyword=match[0], take=12)
    payload = json.loads(get(url))
    if not isinstance(payload, dict):
        return []
    rows: list[SearchResult] = []
    now = datetime.now(zh_feeds._TZ)
    for item in _normalize_ai_vertical_items(payload, source_url=url, limit=12):
        if not _destination(item["url"]) or item["title"] == item["url"]:
            continue
        published = zh_feeds._published(item["published_at"], query, now)
        if not published or not zh_feeds._matches(
            query, "", item["title"] + " " + item["summary"][:600]
        ):
            continue
        rank = len(rows) + 1
        rows.append(
            SearchResult(
                item["title"][:240],
                item["url"],
                item["summary"][:600],
                source="aihot_news",
                rank=rank,
                published_at=published.date().isoformat(),
                trace={
                    "organic_rank": rank,
                    "snippet_origin": "aggregator_summary" if item["summary"] else "title_only",
                    "aggregator": "AIHOT",
                    "requires_original_verification": True,
                },
            )
        )
    return rows
