"""Search public tutorial tables of contents without sending the user's query."""

from __future__ import annotations

import re
import time

from guanlan.web.search_types import SearchResult
from guanlan.web.zh_evidence import read_article, remove_invisible

_HOST = "https://www.runoob.com"
_LANGUAGE = re.compile(r"(?<![a-z0-9_])(python(?: *3)?|css(?: *3)?|mysql|html5?)(?![a-z0-9_])")
_DIR = {"python": "python3", "css": "css3", "html5": "html"}
_FILLER = re.compile(
    r"怎么(?:样)?|如何|怎样|请问|什么是|是什么|有什么|为什么|哪里|哪些|用法|教程|"
    r"入门|介绍|学习|菜鸟|里的|中的|的|使用|相关|方法|指南|示例|实例|推荐"
)
_ALIASES = {
    "python3": {"list": "列表", "dict": "字典", "tuple": "元组", "set": "集合", "str": "字符串"},
    "mysql": {"select": "查询数据", "insert": "插入数据", "groupby": "分组", "排序": "orderby"},
    "css3": {"flex": "弹性盒子", "flexbox": "弹性盒子", "grid": "网格布局"},
    "html": {"table": "表格", "form": "表单", "图片": "图像"},
}
_FILE = re.compile(r"[a-z0-9]+(?:[-_][a-z0-9]+){1,15}\.html")


def _lookup(query: str) -> tuple[str, set[str]]:
    if len(query) > 100 or re.search(
        r"[:/|@#“”\"']|作者|创始人|发明人|人物|谁|简历|招聘|薪资|培训|新闻|最新|价格|出版|下载地址|"
        r"工作|工资|面试|消息|公司|学校|比赛|天气|报名|课程|书籍|书单|好学|有用吗|起源|历史|明星|电影|游戏",
        query,
    ):
        return "", set()
    text = query.lower()
    languages = _LANGUAGE.findall(text)
    if len(languages) != 1:
        return "", set()
    name = languages[0].replace(" ", "")
    folder = _DIR.get(name, name)
    rest = _LANGUAGE.sub(" ", text)
    rest = re.sub(r"(order|group) +by", r"\1by", _FILLER.sub(" ", rest))
    topics = set(re.findall(r"[a-z0-9_]{2,}|[\u3400-\u9fff]{2,}", rest))
    aliases = _ALIASES[folder]
    topics.update(v for k, v in aliases.items() if (k in topics if k.isascii() else k in rest))
    return folder, topics


def eligible(query: str) -> bool:
    return bool(_lookup(query)[1])


def _get(url: str, deadline: float, limit: int) -> str:
    from guanlan.explore.net import fetch

    left = deadline - time.monotonic()
    if left < 0.05:
        return ""
    try:
        final, data, kind = fetch(url, limit=limit, timeout=left, allow_redirects=False)
        if (
            final == url
            and kind.lower().split(";")[0].strip() == "text/html"
            and time.monotonic() < deadline
        ):
            return data.decode("utf-8")
    except (OSError, ValueError):
        pass
    return ""


def _directory(raw: str, folder: str, topics: set[str]) -> list[tuple[int, str, str]]:
    from bs4 import BeautifulSoup

    from guanlan.web.zh_evidence import _gate

    soup = BeautifulSoup(raw, "html.parser")
    remove_invisible(soup, raw)
    if (
        not soup.title
        or not re.match(rf"^{folder}\s*教程\b", soup.title.get_text(strip=True), re.I)
        or _gate(soup)
    ):
        return []
    roots = soup.find_all(id="leftcolumn", limit=2)
    if len(roots) != 1:
        return []
    root = roots[0]
    for tag in root.select("script, template, noscript, aside, .ad, [data-ad]"):
        tag.decompose()
    seen: set[str] = set()
    matches = []
    prefix = f"/{folder}/"
    for tag in root.select("a[href]", limit=200):
        href = str(tag["href"])
        name = (
            href.removeprefix(_HOST + prefix)
            if href.startswith(_HOST)
            else href.removeprefix(prefix)
        )
        if len(name) > 110 or not _FILE.fullmatch(name) or name in seen:
            continue
        title = " ".join(tag.get_text(" ", strip=True).split())
        label = title.lower()
        language = _LANGUAGE.match(label)
        if not language or len(title) > 70:
            continue
        name_hint = language[0].replace(" ", "")
        if _DIR.get(name_hint, name_hint) != folder:
            continue
        subject = label[language.end() :].replace(" ", "")
        tokens = set(re.findall("[a-z0-9_]+", label[language.end() :]))
        tokens.add(subject.split("语句", 1)[0])
        # Match actual directory headings, never a precompiled lesson list.
        # A longer Chinese question may contain a whole short lesson title.
        parts = re.findall(r"[\u3400-\u9fff]{2,}", subject)
        hits = {
            word for word in topics if word in tokens or (not word.isascii() and word in subject)
        }
        hits.update(part for part in parts if any(part in word for word in topics))
        if hits:
            seen.add(name)
            score = max(map(len, hits)) * 10 + 5 * (subject in hits) - min(4, len(subject) // 3)
            matches.append((score, title, _HOST + prefix + name))
    return sorted(matches, key=lambda item: -item[0])


def search(query: str, limit: int) -> list[SearchResult]:
    deadline = time.monotonic() + 0.65
    folder, topics = _lookup(query)
    if not topics or limit <= 0:
        return []
    index = f"{_HOST}/{folder}/{folder}-tutorial.html"
    raw = _get(index, deadline, 256000)
    if not raw:
        return []
    hits = _directory(raw, folder, topics)
    if not hits or time.monotonic() >= deadline:
        return []
    rows = [
        SearchResult(
            title,
            url,
            "",
            source="zh_tutorials",
            rank=n,
            trace={"organic_rank": n, "snippet_origin": "title_only"},
        )
        for n, (_, title, url) in enumerate(hits[:limit], 1)
    ]
    lead = rows[0]
    page = _get(lead.url, deadline, 680000)
    if page:
        from guanlan.web.china import _passage

        body = read_article(page)
        label = "".join(lead.title.lower().split())
        if (
            body
            and label in "".join(body.splitlines()[0].lower().split())
            and time.monotonic() < deadline
        ):
            excerpt = _passage(query, lead.title, body, "")
            if excerpt and time.monotonic() < deadline:
                lead.snippet = excerpt
                lead.trace.update(snippet_origin="page_body", body_chars=len(body))
    return rows
