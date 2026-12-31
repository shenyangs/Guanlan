"""Public definitions and home repair answers, one fixed-origin request per query."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from urllib.parse import quote

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import informative, remove_invisible, unpack

_PREFIX = {
    "isdpp_pet": "https://www.isdpp.com/search?wd=",
    "zdic": "https://zdic.net/hans/",
    "to8to_ask": "https://www.to8to.com/ask/?keyword=",
}
SOURCES = frozenset(_PREFIX)
_PET = re.compile(r"仓鼠|豚鼠|荷兰猪|龙猫|兔子?|鹦鹉|乌龟|刺猬|猫|狗|犬")
_CARE = re.compile(
    r"换粮|喂养|饲养|喂食|挑食|断奶|饮水|磨牙|磨爪|剪指甲|指甲|洗澡|洗护|梳毛|换毛|掉毛|"
    r"训练|遛狗|遛犬|定点|排便|乱尿|拉尿|咬人|吠叫|乱叫|应激|新家|合笼|"
    r"垫料|笼子|跑轮|猫砂|猫粮|狗粮|主粮|零食|窝垫|保暖|降温|驱虫|绝育|换牙|刷牙|疫苗"
)
_HOME = re.compile(
    r"装修|水电改造|墙面|墙皮|墙纸|墙布|墙体|墙漆|墙砖|地砖|瓷砖|地板|地毯|"
    r"木材|木工|木板|实木|木门|家具|衣柜|橱柜|床垫|窗帘|沙发|吊顶|踢脚线|"
    r"腻子|乳胶漆|油漆|玻璃胶|防水层|美缝|门窗|窗户|纱窗|门锁|合页|抽屉|"
    r"阳台|卫生间|洗手间|卫浴|马桶|坐便器|地漏|下水道|下水管|水管|水槽|"
    r"水龙头|花洒|浴室柜|洗手盆|厨房|燃气灶|油烟机|冰箱|洗衣机|洗碗机|"
    r"热水器|净水器|微波炉|电饭煲|空调|风扇|地暖|暖气|插座|灯具|吸顶灯"
)
_WORD = re.compile(
    r"(?:什么是|什么叫做?|何谓)\s*([\u3400-\u9fff]{1,8})|"
    r"([\u3400-\u9fff]{1,8}?)\s*(?:这个字|这个词|一词|的)?"
    r"(?:是什么意思|什么意思|是什么|是啥意思|怎么读|怎么念|读什么|读音|拼音|释义|含义|意思|解释)"
)
_RESTRICTED = re.compile(
    r"登录.{0,5}可见|会员可见|登录后查看|暂无回答|广告推广|加[微Q]信?|联系电话|1[3-9]\d{9}"
)


def _lookup(query: str) -> tuple[str, str]:
    text = re.sub(r"^(?:请问|请教一下|想问一下)\s*", "", query.strip().rstrip("？?。"))
    if not re.fullmatch(r"[\u3400-\u9fff\w ，、,.-]{1,60}", text):
        return "", ""
    pet, care = _PET.search(text), _CARE.search(text)
    if pet and care:
        topic = care[0]
        return "isdpp_pet", topic if topic.startswith(pet[0]) else pet[0] + topic
    term = re.sub(r"^[\u3400-\u9fff]{2,10}?(?:里的|中的|[里中](?=什么[是叫]))", "", text)
    match = _WORD.fullmatch(term)
    if match and not re.search(r"原因|方法|时间|区别|价格|问题|办法|尺寸|标准", text):
        return "zdic", match[1] or match[2]
    if _HOME.search(text):
        words = re.sub(
            r"^(?:我家(?:的)?|家里的?)|(?:该|要)?(?:怎么办|怎么处理|怎么解决|怎么回事)$", "", text
        )
        words = re.sub(r"为什么|怎么|如何|怎样|[，、,]", " ", words)
        words = " ".join(words.split())
        if 2 <= len(words) <= 30:
            return "to8to_ask", words
    return "", ""


def routes(query: str) -> Iterator[str]:
    source, _ = _lookup(query)
    if source:
        yield source


def _definition(page: str, word: str, url: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    remove_invisible(soup, page)
    # Each public sense belongs to its section. Ignore related words and member-only content.
    for section, reading, definition in (
        ("jbjs", ".jbjs-reading__py", ".jbjs-item__def"),
        ("xxjs", ".xxjs-reading__py", ".xxjs-item__def"),
        ("gyjs", ".gy-reading__py", ".gy-sense__def"),
    ):
        box = soup.select_one(f"section.dict-section#{section}")
        heading = box.select_one("h2 .dict-section__char") if box else None
        if not box or not heading or heading.get_text(strip=True) != word:
            continue
        parts = []
        has_definition = False
        for node in box.select(f"{reading}, {definition}", limit=12):
            value = " ".join(node.get_text(" ", strip=True).split())
            if value and not _RESTRICTED.search(value):
                parts.append(value)
                if definition[1:] in (node.get("class") or ()):
                    has_definition = True
        text = informative(" ".join(parts), word)
        if text and has_definition:
            return [
                SearchResult(
                    word,
                    url,
                    text,
                    source="zdic",
                    rank=1,
                    trace={"organic_rank": 1, "snippet_origin": "article_excerpt"},
                )
            ]
    return []


def _answers(page: str, words: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    remove_invisible(soup, page)
    heading = soup.select_one(".ask-idx-main .ask-idx-list-heading")
    if not heading or heading.get_text(strip=True) != f"“{words}”的搜索结果":
        return []
    rows: list[SearchResult] = []
    seen: set[str] = set()
    subjects = _HOME.findall(words)
    # The site also returns product lists about the same appliance. For fault
    # queries, require evidence of the actual symptom in the same record.
    faults = re.findall(
        r"漏水|漏电|漏气|堵塞|发霉|空鼓|开裂|结冰|跳闸|异响|排水|反味|脱落|起皮|生锈|渗水|制冷|制热",
        words,
    )
    for rank, card in enumerate(
        soup.select(".ask-idx-main .ask-idx-list > article.ask-idx-item", limit=20), 1
    ):
        links = card.select("h3.ask-idx-item-title > a[href]")
        more = card.select_one("a.ask-idx-item-more[href]")
        meta = card.select_one(".ask-idx-item-meta")
        summary = card.select_one("p.ask-idx-item-summary")
        if (
            len(links) != 1
            or not summary
            or not more
            or not meta
            or not re.search(r"[1-9]\d*个回答", meta.get_text(strip=True))
            or card.has_attr("data-ad")
            or "ad" in (card.get("class") or ())
            or card.select_one(".ad, [data-ad], video")
        ):
            continue
        path = str(links[0]["href"])
        if (
            not re.fullmatch(r"/ask/k[1-9][0-9]{0,11}\.html", path)
            or more["href"] != path
            or path in seen
        ):
            continue
        title = " ".join(links[0].get_text("").split())
        body = informative(summary.get_text(""), title)
        if not title or not body or _RESTRICTED.search(title + body):
            continue
        if not any(subject in title + body for subject in subjects):
            continue
        if faults and not any(fault in title + body for fault in faults):
            continue
        seen.add(path)
        rows.append(
            SearchResult(
                title[:240],
                "https://www.to8to.com" + path,
                body,
                source="to8to_ask",
                rank=rank,
                trace={"organic_rank": rank, "snippet_origin": "answer_excerpt"},
            )
        )
    return rows


def _pet_cards(page: str, words: str) -> list[SearchResult]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    remove_invisible(soup, page)
    pet, care = _PET.search(words), _CARE.search(words)
    if not pet or not care or not soup.title or soup.title.get_text(strip=True) != f"搜索“{words}”":
        return []
    rows: list[SearchResult] = []
    seen: set[str] = set()
    for rank, card in enumerate(
        soup.select(".demo-list .enc-box-ul > .enc-box-li.all-search", limit=20), 1
    ):
        kind = card.select_one(".title-box .else-box")
        category = kind.get_text(strip=True) if kind else ""
        path = {"宠物健康": "xq", "专家问答": "issue"}.get(category)
        link = card.select_one(".title-box h2.name > a.search-click-log[href]")
        details = card.select_one(".title-box .cont-box > a.search-click-log[href]")
        if (
            not path
            or not link
            or not details
            or card.has_attr("data-ad")
            or "ad" in (card.get("class") or ())
            or card.select_one(".ad, [data-ad], video")
        ):
            continue
        key = str(link.get("articleid", ""))
        if not re.fullmatch(r"[1-9][0-9]{0,11}", key) or details.get("articleid") != key:
            continue
        url = f"https://www.isdpp.com/{path}-{key}.html"
        if link["href"] != url or details["href"] != url or url in seen:
            continue
        title = link.get_text(strip=True)
        snippet = informative(details.get_text(""), title)
        if not title or not snippet or _RESTRICTED.search(title + snippet):
            continue
        # The index mixes species and also promotes videos and product reviews.
        if pet[0] not in title or care[0] not in title + snippet:
            continue
        seen.add(url)
        rows.append(
            SearchResult(
                title[:240],
                url,
                snippet,
                source="isdpp_pet",
                rank=rank,
                trace={
                    "organic_rank": rank,
                    "snippet_origin": "answer_excerpt" if path == "issue" else "search_excerpt",
                },
            )
        )
    return rows


def search(backend: str, query: str, get: Callable[[str], bytes]) -> list[SearchResult]:
    """The caller supplies the deadline-bound, no-redirect transport."""
    source, words = _lookup(query)
    if source != backend or backend not in SOURCES:
        return []
    url = _PREFIX[backend] + quote(words, safe="")
    page = unpack(get(url), 512_000).decode("utf-8", errors="replace")
    if backend == "zdic":
        return _definition(page, words, url)
    if backend == "isdpp_pet":
        return _pet_cards(page, words)
    return _answers(page, words)
