"""Search public practical archives locally, without sending the query to a publisher."""

from __future__ import annotations

import re
import time
from collections.abc import Callable, Iterator
from contextlib import closing

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import article_evidence as generic_evidence
from guanlan.web.zh_evidence import informative, remove_invisible, unpack

SOURCES = frozenset({"drlmeng", "diaoyur", "outdoor8264"})
_GARDEN = "https://www.drlmeng.com"
_ANGLING = "https://www.diaoyur.com"
_OUTDOOR = "https://www.8264.com/"
# Use only first-page inline answers. Never submit a search, follow a
# thread or treat a question URL as an article.
_OUTDOOR_TOPICS = {
    "10000057": ("露营经验", re.compile(r"露营|野营|扎营|帐篷|睡袋")),
    "10000010": ("骑行技巧", re.compile(r"骑行|骑车|自行车|公路车|山地车")),
    "10000029": ("滑雪技术", re.compile(r"滑雪|雪道|雪板|雪场")),
}
# The publisher sometimes files an unrelated question under another sport.
# Require the sport or its equipment in the actual card as well.
_OUTDOOR_GEAR = {
    "10000057": re.compile(r"营地|天幕|地钉|地布|防潮垫|内帐|外帐|帐杆"),
    "10000010": re.compile(r"单车|骑友|内胎|外胎|踏频|牙盘|飞轮|车把|车座|车架|变速器"),
    "10000029": re.compile(r"双板|单板|雪杖|雪靴|雪镜|雪坡|雪具|雪鞋"),
}
_OUTDOOR_FILLER = re.compile(
    r"请问|请教|新手|入门|初学者|户外|技巧|经验|教程|攻略|方法|注意事项|"
    r"如何|怎么[样办]?|什么|怎样|哪些|为什么|需要|可以|应该|推荐|选择|比较|"
    r"有没有|能不能|是不是|要不要|的时候|注意|问题|准备|建议|有什么|[的了呢吗呀]|[^\w]"
)
# Fixed publisher taxonomy only. Both gardening and angling sites restrict /search.
_TAGS = (
    ("生石花种植攻略", "sheng-shi-hua-zhong-zhi-gong-lue", r"生石花"),
    ("多肉水培", "duo-rou-shui-pei", r"水培|水养"),
    ("叶插枝插", "ye-cha-zhi-cha", r"叶插|扦插|枝插"),
    ("病害防治", "bing-hai-fang-zhi", r"病害|虫害|蚧壳虫|白粉|黑腐"),
    ("多肉浇水", "duo-rou-jiao-shui", r"浇水|缺水|控水|断水|淋雨|浸盆"),
    ("配土介质", "duo-rou-pei-tu", r"配土|用土|介质|颗粒土|泥炭|珍珠岩|椰糠|控型土"),
    ("多肉换盆", "duo-rou-huan-pen", r"换盆|服盆|上盆|修根|换土|晾根|发根|生根"),
    ("多肉度夏", "duo-rou-du-xia", r"夏天|夏季|度夏|高温|防晒"),
    ("多肉选购", "duo-rou-xuan-gou", r"选购|挑选|购买"),
    ("养护要点", "yang-hu-yao-dian", r"养护|怎么养|如何养|种植|上色"),
)
_BLOGS = {"a": "钓鱼技巧", "luya": "路亚之家", "haidiao": "海钓之家", "erliao": "钓鱼饵料"}
_GATE = re.compile(r"人机验证|访问过于频繁|安全验证|滑动验证|访问受限|验证码|captcha", re.I)
_PROMO = re.compile(r"广告推广|登录后|会员可见|付费阅读|添加微信|扫码关注|1[3-9]\d{9}")
_BLOG = re.compile(r"/blog/[a-z0-9]{8,16}")
_RECIPE = re.compile(
    r"- \[[^\]\n]{1,24}\] \[([^\]\n<>]{2,140})\]"
    r"\((https://www\.diaoyur\.com/bait/[a-z0-9][a-z0-9-]{1,140})\.md\)：([^<>\n]{8,500})"
)
_ARTICLE = re.compile(
    r"https://(?:www\.drlmeng\.com/[a-z0-9][a-z0-9-]{0,80}\.html|"
    r"www\.diaoyur\.com/(?:blog/[a-z0-9]{8,16}|bait/[a-z0-9][a-z0-9-]{1,140}))"
)


def is_article_url(url: str) -> bool:
    return bool(_ARTICLE.fullmatch(url))


def _reserve_diaoyur() -> bool:
    """Count anonymous requests across CLI processes. Keep only 300 timestamps.

    https://www.diaoyur.com/llms.txt specifies 30/minute and 300/day.
    Failed network attempts count too. Lock contention must not slow the query.
    """
    from guanlan.web.search_service import cache_dir

    try:
        import sqlite3
    except ImportError:
        return False

    try:
        folder = cache_dir()
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        path = folder / "diaoyur_quota.sqlite3"
        with closing(sqlite3.connect(path, timeout=0.015)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS requests (stamp REAL NOT NULL)")
            recent = db.execute(
                "SELECT rowid, stamp FROM requests ORDER BY stamp DESC LIMIT 300"
            ).fetchall()
            now = time.time()
            if len(recent) >= 30 and now - recent[29][1] < 60:
                return False
            if len(recent) >= 300:
                if now - recent[-1][1] < 86400:
                    return False
                db.execute("UPDATE requests SET stamp=? WHERE rowid=?", (now, recent[-1][0]))
            else:
                db.execute("INSERT INTO requests VALUES (?)", (now,))
        return True
    except (OSError, sqlite3.Error, RuntimeError, TypeError):
        return False


def reserve_article(url: str) -> bool:
    """Called immediately before each separately budgeted article GET."""
    return is_article_url(url) and (url.startswith(_GARDEN + "/") or _reserve_diaoyur())


def _archive(query: str) -> tuple[str, str]:
    if len(query) > 96 or re.search(r"[:：/@#\\]", query):
        return "", ""
    if re.search(r"多肉(?![类脯馅])|生石花", query):
        for _, slug, pattern in _TAGS:
            if re.search(pattern, query):
                return "drlmeng", slug
    if re.search(r"钓鱼网站|钓鱼邮件|网络钓鱼|钓鱼链接|游戏|手游", query):
        return "", ""
    if "路亚" in query:
        return "diaoyur", "luya"
    if re.search(r"海钓|矶钓", query):
        return "diaoyur", "haidiao"
    if re.search(
        r"鱼饵|饵料|钓饵|窝料|拉饵|搓饵|打窝|野钓|台钓|钓鱼|调漂|鱼漂|鱼钩|钓竿|钓[\u4e00-\u9fff]鱼",
        query,
    ):
        if re.search(r"鱼饵|饵料|钓饵|窝料|打窝|用什么饵|配饵|自制.*饵", query):
            return "diaoyur", "bait.md"
        return "diaoyur", "erliao" if re.search(r"开饵|拉饵|搓饵|饵水比", query) else "a"
    for topic, (_, subject) in _OUTDOOR_TOPICS.items():
        if subject.search(query) and _outdoor_terms(query, topic):
            return "outdoor8264", topic
    return "", ""


def routes(query: str) -> Iterator[str]:
    backend, _ = _archive(query)
    if backend:
        yield backend


def _visible(page: str):
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(page, "html.parser")
    if soup.title and _GATE.search(soup.title.get_text(strip=True)):
        raise RuntimeError("captcha_or_verification")
    remove_invisible(soup, page)
    for node in soup.select("script, style, iframe, template, noscript, aside, nav, footer, form"):
        node.decompose()
    return soup


def _plants(page: str, slug: str) -> Iterator[tuple[str, str, str]]:
    soup = _visible(page)
    label = next(name for name, key, _ in _TAGS if key == slug)
    tag = f"{_GARDEN}/tag/{slug}"
    if (
        not soup.h1
        or "".join(soup.h1.find_all(string=True, recursive=False)).strip() != "标签：" + label
    ):
        return
    for card in soup.select("ul.posts-ul > li.archive-thumb > article", limit=24):
        links = card.select("h2 > a[rel~=bookmark][href]")
        more = card.select_one("p.more a.more-link[href]")
        body = card.select_one("p:not([class])")
        if len(links) != 1 or not body or not more or card.select_one(".ad, [data-ad], video"):
            continue
        url = str(links[0]["href"])
        if (
            not url.startswith(_GARDEN + "/")
            or not is_article_url(url)
            or more["href"] != url
            or not any(a["href"] == tag for a in card.select("p.post-meta a[rel~=tag][href]"))
            or not any(
                a["href"] in {_GARDEN + "/growth", _GARDEN + "/questions"}
                for a in card.select("p.post-meta a[href]")
            )
        ):
            continue
        yield links[0].get_text(strip=True), url, body.get_text(strip=True)


def _fishing(page: str, slug: str) -> Iterator[tuple[str, str, str]]:
    if slug == "bait.md":
        # The publisher explicitly lists this anonymous Markdown index in llms.txt.
        # Each entry specifies a Markdown mirror of its canonical HTML page.
        if (
            not page.startswith("---\n")
            or 'entity_type: "bait_index"' not in page[:256]
            or (f'canonical: "{_ANGLING}/bait"' not in page[:256])
        ):
            return
        for line in page.splitlines()[:1600]:
            match = _RECIPE.fullmatch(line)
            if match:
                yield match[1], match[2], match[3]
        return
    soup = _visible(page)
    heading = soup.select_one("main h1")
    if not heading or heading.get_text(strip=True) != _BLOGS[slug]:
        return
    for card in soup.select("main article", limit=40):
        links = card.select("h3 > a[href]")
        if len(links) != 1 or card.select_one(".ad, [data-ad], video"):
            continue
        path = str(links[0]["href"])
        body = card.select_one("h3 + p")
        if (
            not body
            or not _BLOG.fullmatch(path)
            or any(a["href"] != path for a in card.select('a[href^="/blog/"]'))
        ):
            continue
        yield links[0].get_text(strip=True), _ANGLING + path, body.get_text(strip=True)


def _outdoor_terms(query: str, topic: str) -> set[str]:
    words = _OUTDOOR_FILLER.sub(" ", _OUTDOOR_TOPICS[topic][1].sub(" ", query))
    terms = set(re.findall(r"(?=(\w\w))", words))
    # A board type restricts the answer, but is not itself a match for a
    # specific manoeuvre. Keep both types when the user is comparing them.
    return terms - {"单板", "双板"} if not {"单板", "双板"} <= terms else terms


def _outdoor_answers(page: str, topic: str) -> Iterator[tuple[str, str, str]]:
    soup = _visible(page)
    label, subject = _OUTDOOR_TOPICS[topic]
    if not soup.title or soup.title.get_text(strip=True) != label + "问答列表 - 8264户外":
        return
    for card in soup.select(".answerlistbox > .asklist", limit=24):
        links = card.select(".al-hd > a[href]")
        answers = card.select(".answergoodcon > .editable_content.wap-wordp > p")
        if (
            len(links) != 1
            or len(answers) != 1
            or card.select_one(".ad, [data-ad], video, .paywall, .asklist")
        ):
            continue
        path = str(links[0]["href"])
        if not re.fullmatch(r"wenda/[1-9]\d{0,9}\.html", path, re.ASCII):
            continue
        if any(a["href"] != path for a in card.select("a[href]")):
            continue
        for link in answers[0].find_all("a"):
            link.decompose()
        title = links[0].get_text(strip=True)
        text = answers[0].get_text(" ", strip=True)[:140]
        visible = title + " " + text
        if subject.search(visible) or _OUTDOOR_GEAR[topic].search(visible):
            yield title, _OUTDOOR + path, text


def search(backend: str, query: str, get: Callable[[str], bytes]) -> list[SearchResult]:
    """One public, static URL per request. No pagination, redirects or automatic retries."""
    source, slug = _archive(query)
    if source != backend or source not in SOURCES:
        return []
    if source == "diaoyur" and not _reserve_diaoyur():
        return []
    # Match each record on its own. Shared subject words alone don't identify a useful result.
    if source == "outdoor8264":
        url = f"{_OUTDOOR}wenda/list-0-{slug}-1.html"
        page = unpack(get(url), 160_000).decode("gb18030", "replace")
        records = _outdoor_answers(page, slug)
        grams = _outdoor_terms(query, slug)
    else:
        base = _GARDEN + "/tag/" if source == "drlmeng" else _ANGLING + "/"
        page = unpack(get(base + slug), 512_000).decode("utf-8", "replace")
        records = _plants(page, slug) if source == "drlmeng" else _fishing(page, slug)
        words = re.sub(
            r"多肉植物|多肉|钓鱼|路亚|野钓|海钓|台钓|怎么|如何|什么|怎样|可以|需要|[^\w]",
            " ",
            query,
        )
        grams = set(re.findall(r"(?=(\w\w))", words))
    required = set(re.findall(r"鲫鱼|鲤鱼|草鱼|青鱼|鲢鳙|鲈鱼|黑鱼|鳊鱼|罗非鱼|生石花", query))
    if source == "outdoor8264":
        required.update(re.findall(r"双板|单板|帐篷|睡袋|公路车|山地车", query))
    seasons = set(re.findall(r"[春夏秋冬]", query))
    seen: set[str] = set()
    ranked: list[tuple[int, SearchResult]] = []
    for rank, (title, url, text) in enumerate(records, 1):
        raw = title + " " + text
        if not title or url in seen or _PROMO.search(raw) or any(s not in raw for s in required):
            continue
        if source == "outdoor8264" and re.search(r"广告|加群|联系我|微信号", raw):
            continue
        if seasons and not seasons.intersection(raw):
            continue
        score = sum(3 if term in title else 1 if term in text else 0 for term in grams)
        if score == 0:
            continue
        snippet = informative(text, title)
        if len(snippet) < 16:
            continue
        seen.add(url)
        if source == "diaoyur":
            title += " - 钓鱼人网（www.diaoyur.com）"
        elif source == "outdoor8264":
            title += " - 8264户外问答"
            snippet = snippet[:140]
        ranked.append(
            (
                score,
                SearchResult(
                    title[:240],
                    url,
                    snippet,
                    source=source,
                    rank=rank,
                    trace={"organic_rank": rank, "snippet_origin": "search_excerpt"},
                ),
            )
        )
    ranked.sort(key=lambda pair: -pair[0])
    if source == "outdoor8264" and ranked:
        # Suppress weak tangential overlaps when there is a precise hit.
        return [row for score, row in ranked[:3] if score * 2 >= ranked[0][0]]
    return [row for _, row in ranked[:12]]


def article_evidence(raw: str) -> tuple[str, str]:
    """Recover the actual WP entry. This template closes <article> before its text."""
    if "多肉联萌" not in raw:
        return generic_evidence(raw)
    try:
        soup = _visible(raw)
    except RuntimeError:
        return "", ""
    heading = soup.select_one("body.single-post .span8 h1.post-title")
    boxes = soup.select("body.single-post .span8 > div.entry")
    if (
        not heading
        or len(boxes) != 1
        or not soup.title
        or soup.title.get_text(strip=True) != (heading.get_text(strip=True) + " – 多肉联萌")
    ):
        return "", ""
    box = boxes[0]
    if box.select_one(".ad, [data-ad], .post-password-form, .paywall") or _PROMO.search(
        box.get_text()
    ):
        return "", ""
    lines = [
        " ".join(p.get_text(" ", strip=True).split()) for p in box.find_all("p", recursive=False)
    ]
    body = "\n".join(line for line in lines if line and "转载请注明作者" not in line)
    return (body[:30000], "page_body") if len(body) >= 60 else ("", "")
