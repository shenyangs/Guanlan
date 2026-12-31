"""Offline checks for the incremental citation cache and its network budget."""

import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from types import SimpleNamespace

import pytest

from guanlan.web import zh_articles as search
from guanlan.web import zh_fresh as fresh
from guanlan.web.zh_directory import Entry
from scripts.build_zh_articles import build

ORIGIN = "https://www.aihanfu.com/zhishi/jianjie/"
OTHER = "https://www.aihanfu.com/zhishi/xuangou/"
START = Entry("https://www.aihanfu.com/wen/232/", "传统衣裳配色", "汉服", ORIGIN)
ADDED = Entry(
    "https://www.aihanfu.com/wen/488/",
    "汉服如何洗涤真丝面料",
    "汉服",
    ORIGIN,
    "目录中的描述不属于回答，也不应被保存",
)


@pytest.fixture
def clock(monkeypatch, tmp_path):
    now = [1740000000.0]
    monkeypatch.setattr(fresh, "_path", lambda: tmp_path / "citations.sqlite3")
    monkeypatch.setattr(fresh, "time", SimpleNamespace(time=lambda: now[0]))
    return now


@pytest.fixture
def index(tmp_path, monkeypatch):
    path = tmp_path / "article-index.sqlite3"
    build([START, replace(START, origin=OTHER, url="https://www.aihanfu.com/wen/333/")], path)
    monkeypatch.setattr(search, "_DATA", path)
    return path


def test_read_without_creation_revalidate_expire(clock, index):
    assert fresh.recent() == []
    assert not fresh._path().exists()
    assert (
        fresh.remember(
            ORIGIN, [START, ADDED, ADDED, replace(ADDED, url=ADDED.url + "?url=x")], index
        )
        == 1
    )
    assert fresh.recent() == [replace(ADDED, description="")]
    assert ADDED.description.encode() not in fresh._path().read_bytes()
    assert search.candidates("汉服如何洗涤真丝面料", extra=fresh.recent())[0].fresh
    clock[0] += 31 * 86400
    assert not fresh.recent()
    assert fresh.remember(ORIGIN, [ADDED], index) == 1
    with closing(sqlite3.connect(fresh._path())) as db:
        db.execute("UPDATE links SET url='http://127.0.0.1/unsafe'")
        db.commit()
    assert not fresh.recent()


def test_malformed_cache_does_not_issue_network_requests(clock, index, monkeypatch):
    fresh._path().write_bytes(b"not a database")
    monkeypatch.setattr(search, "_get", lambda *_: pytest.fail("unexpected request"))
    assert fresh.snapshot() == ([], set(), set())
    assert search.search("汉服传统衣裳配色", 2) == []
    assert not fresh.reserve("https://www.aihanfu.com.example/wen/232/")
    assert not fresh.reserve("https://www.aihanfu.com/wen/232/?to=http://localhost")
    assert not fresh.reserve("http://www.aihanfu.com/wen/232/")


def test_chapter_refresh_compares_by_parent_and_heading(clock, tmp_path, monkeypatch):
    url = "https://www.cnfirst.net/html_new/1234567890123.html"
    origin = "https://www.cnfirst.net/youeryuanxiaobanjiaoan/xiaobanyouxijiaoan/"
    root = Entry(url, "小班手工教案合集", "亲子游戏", origin)
    first = "先把彩色纸片放到碗中，轮流按相同颜色取出，每人取一张，最后比一比手中颜色。" * 2
    second = "让孩子选择一块厚纸板，与家长分别绘制太阳和月亮，各分成四份，再按原样拼好。" * 2
    child = replace(root, title="纸片分类", parent=root.title)
    original = {child.title: first, "拼图游戏": second}
    db = tmp_path / "activities.db"
    build([root], db, bodies={url: original})
    monkeypatch.setattr(search, "_DATA", db)
    assert not fresh.remember_chapters(child, original, db)
    assert not fresh.index_read(child, first, packaged=True)
    new = first.replace("彩色纸片", "竹制积木")
    revision = {child.title: new, "拼图游戏": second, "绘画游戏": second.replace("月亮", "星球")}
    assert not fresh.remember_chapters(replace(child, parent="小班其他教案"), revision, db)
    assert not fresh.remember_chapters(replace(child, origin=url), revision, db)

    def page(parts):
        html = "".join(f"<h3>{k}</h3><p>{v}</p>" for k, v in parts.items())
        return f"<title>{root.title}</title><div id=newsnr>{html}</div>"

    calls = []
    monkeypatch.setattr(search, "_get", lambda u, _: calls.append(u) or page(revision))
    target = search.Candidate(child, 3, frozenset())
    search._visit("幼儿纸片分类怎么玩", target, time.monotonic() + 1)
    assert calls == [url]
    recent = {x.title: x for x in fresh.recent()}
    assert set(recent) == {child.title, "绘画游戏"}
    assert {x.parent for x in recent.values()} == {root.title}
    assert new.encode() not in fresh._path().read_bytes()
    probes = {"积木", "星球", "纸片"}
    assert set(fresh.match(recent[child.title].passage_bits, probes)) == {"积木"}
    assert set(fresh.match(recent["绘画游戏"].passage_bits, probes)) == {"星球"}
    assert not search.directory.chapters(child, page(revision).replace(root.title, root.title + "新"))
    duplicate = page(revision).replace("</div>", f"<h3>{child.title}</h3><p>{second}</p></div>")
    assert not search.directory.article(child, duplicate)[0]
    assert fresh.remember_chapters(child, original, db) == 0
    assert fresh.recent() == []
    assert fresh.remember_chapters(child, revision, db) == 2
    clock[0] += 31 * 86400
    assert fresh.recent() == []


@pytest.mark.parametrize("soft_match", [True, False])
def test_chapter_retry_uses_one_page_and_one_section(clock, tmp_path, monkeypatch, soft_match):
    url = "https://www.cnfirst.net/html_new/1234567890123.html"
    origin = "https://www.cnfirst.net/youeryuanxiaobanjiaoan/xiaobanyouxijiaoan/"
    root = Entry(url, "中班集体游戏课", "亲子游戏", origin)
    off = "运动场西面摆好桌椅，划分场地，准备足够的道具，小朋友和老师一起到外面去。" * 2
    on = "找朋友游戏玩法：每个孩子拿一张卡片，听到口令后，找到图案相同的另一位小朋友，先找到的两人获胜。"
    parts = {"游戏活动": off, "找朋友游戏": on + "可以轮流发出下一个口令。"}
    db = tmp_path / "games.db"
    build([root], db, bodies={url: parts})
    monkeypatch.setattr(search, "_DATA", db)
    html = "".join(f"<h3>{k}</h3><p>{v}</p>" for k, v in parts.items())
    page = f"<title>{root.title}</title><div id=newsnr>{html}</div>"
    calls = []
    monkeypatch.setattr(search, "_get", lambda u, _: calls.append(u) or page)
    rows = [
        search.Candidate(replace(root, title=k, parent=root.title), score, frozenset())
        for k, score in zip(parts, [3, 2.8], strict=True)
    ]
    monkeypatch.setattr(search, "_base", lambda *args: rows)
    if soft_match:
        original = search._passage

        def passage(q, item, html, body, method, added):
            if item.entry.title == "游戏活动":
                return 1000, search.SearchResult("游戏活动", url, off, source="zh_articles", rank=1)
            return original(q, item, html, body, method, added)

        monkeypatch.setattr(search, "_passage", passage)
    query = "找朋友游戏怎么玩"
    results = search.candidates(query, limit=1)
    assert len(results) == 1 and results[0].siblings == (rows[1],)
    got = search._visit(query, results[0], time.monotonic() + 1)
    assert calls == [url] and got and got[1].title == "找朋友游戏"
    assert "口令" in got[1].snippet and "桌椅" not in got[1].snippet
    assert not fresh.recent()


def test_concurrent_reservation_and_backoff(clock):
    with ThreadPoolExecutor(max_workers=5) as pool:
        assert sum(pool.map(fresh.reserve, [START.url] * 5)) == 1
    assert not fresh.reserve(ADDED.url)
    assert fresh.snapshot()[1] == {"www.aihanfu.com"}
    fresh.finish(START.url, ok=False, restricted=True)
    clock[0] += 1799
    assert not fresh.reserve(ADDED.url)
    clock[0] += 2
    assert fresh.reserve(ADDED.url)
    fresh.finish(ADDED.url, ok=True)
    clock[0] += 4
    assert fresh.reserve(START.url)
    fresh.finish(START.url, ok=False)
    clock[0] += 11
    assert fresh.reserve(ADDED.url)


def test_successful_weekly_rotation_and_transport_recovery(clock, index):
    one = search._section("汉服整理")
    assert one in (ORIGIN, OTHER)
    two = OTHER if one == ORIGIN else ORIGIN
    assert fresh.reserve(one, refresh=True)
    fresh.finish(one, ok=True)
    _, busy, checked = fresh.snapshot()
    assert not search._section("汉服", busy, checked)
    clock[0] += 4
    assert search._section("汉服", *fresh.snapshot()[1:]) == two
    assert fresh.reserve(two, refresh=True)
    fresh.finish(two, ok=False)
    clock[0] += 3599
    assert not fresh.reserve(two, refresh=True)
    assert not search._section("汉服", *fresh.snapshot()[1:])
    clock[0] += 2
    assert fresh.reserve(two, refresh=True)
    assert not fresh.reserve(one, refresh=True)
    clock[0] += 7 * 86400
    assert fresh.reserve(one, refresh=True)


def test_live_directory_uses_no_query_and_reads_new_article_only_after_discovery(
    clock, index, monkeypatch
):
    # Discovery cannot return a directory snippet even when its title is a match.
    html = f"<article><h3><a href='{ADDED.url}'>{ADDED.title}</a></h3></article>"
    page = f"<title>{ADDED.title}</title><div id='main_article'><div class='arc_body'>" + (
        "真丝面料应按洗标说明洗涤。先将衣物翻到反面，使用清水轻柔漂洗，切忌拧绞和直接暴晒，"
        "平铺在干燥洁净的毛巾上吸去多余水分后阴干。</div></div>"
    )
    calls = []

    def get(url, deadline):
        calls.append(url)
        return page if url == ADDED.url else html

    monkeypatch.setattr(search, "_get", get)
    q = "请问汉服如何洗涤真丝面料"
    assert not search.search(q, 2, budget=0)
    assert not calls
    assert not search.search(q, 2)
    assert len(calls) == 1 and calls[0] in (ORIGIN, OTHER)
    assert q != ADDED.title and q.encode() not in fresh._path().read_bytes()
    clock[0] += 4
    got = search.search(q, 2)
    assert calls[-1] == ADDED.url
    assert len(got) == 1 and got[0].trace["discovery"] == "recent"
    assert "轻柔漂洗" in got[0].snippet
    assert "轻柔漂洗".encode() not in fresh._path().read_bytes()
    # A completely different request can discover this article by body
    # terms. An offline or changed original must never emit the cached text.
    again = "衣物怎么用毛巾吸去多余水分"
    recent = fresh.recent()
    assert recent[0].passage_bits
    assert not search.candidates(again, extra=[ADDED])
    second = search.candidates(again, extra=recent)
    assert second and second[0].body_hits >= 3 and second[0].fresh
    assert len(calls) == 2
    clock[0] += 4
    page = "<title>暂时无法访问</title>"
    assert not search.search(again, 2)
    assert calls == [calls[0], ADDED.url, ADDED.url]
    assert again.encode() not in fresh._path().read_bytes()


def test_passage_cache_does_not_outlive_title_origin_or_read(clock, index):
    body = "实测时可把衣料摊平。轻柔漂洗时尽量避免缠绕和拧动。" * 3
    assert not fresh.index_read(START, body)
    assert fresh.remember(ORIGIN, [ADDED], index)
    assert not fresh.index_read(replace(ADDED, origin=OTHER), body)
    assert fresh.index_read(ADDED, body)
    packed = fresh.recent()[0].passage_bits
    assert fresh.match(packed, {"缠绕", "羽毛"}).keys() == {"缠绕"}
    assert not fresh.match(packed[:-1], {"缠绕"})
    assert not fresh.match(packed * 4096, {"缠绕"})
    assert "缠绕".encode() not in fresh._path().read_bytes()
    clock[0] += 6 * 86400
    assert fresh.remember(ORIGIN, [ADDED], index)
    assert fresh.recent()[0].passage_bits == packed
    clock[0] += 25 * 86400
    assert not fresh.recent()[0].passage_bits
    assert fresh.index_read(ADDED, body)
    assert fresh.remember(ORIGIN, [replace(ADDED, title="新的文章标题")], index)
    assert not fresh.recent()[0].passage_bits
    assert not fresh.index_read(ADDED, body)


def test_old_citation_cache_does_not_need_rebuilding(clock, index):
    with closing(sqlite3.connect(fresh._path())) as db:
        for statement in fresh._SCHEMA[:3]:
            db.execute(statement)
        db.execute(
            "INSERT INTO links VALUES(?,?,?,?,?)",
            (ADDED.url, ADDED.title, ADDED.topic, ADDED.origin, clock[0]),
        )
        db.commit()
    assert fresh.recent() == [replace(ADDED, description="")]
    assert fresh.index_read(ADDED, "测试文章中的公开内容。" * 10)
    assert fresh.recent()[0].passage_bits


def test_packaged_title_gets_local_passages_only_after_a_real_read(clock, index, monkeypatch):
    # Only the index's title is initially available. A directory mention
    # cannot add passage matches. A verified article can.
    assert not fresh.remember(ORIGIN, [START], index)
    assert not fresh.recent()
    candidate = next(c for c in search.candidates("传统衣裳配色") if c.entry.url == START.url)
    assert candidate.title_only and not candidate.fresh
    html = (
        f"<title>{START.title}</title><div id='main_article'><div class='arc_body'>"
        "传统衣裳配色先看面料的冷暖和明暗。柿子色和栗棕色同时使用时，"
        "可以在中间增加一条窄白边，将两块颜色隔开，再比较相邻色块的面积。"
        "</div></div>"
    )
    calls = []
    monkeypatch.setattr(search, "_get", lambda u, t: calls.append(u) or html)
    search.search("传统衣裳配色", 1)
    assert calls == [START.url]
    cached = fresh.recent()
    assert len(cached) == 1 and cached[0].url == START.url
    assert fresh.match(cached[0].passage_bits, {"柿子", "栗棕", "窄白", "无关"}).keys() == {
        "柿子", "栗棕", "窄白"
    }
    assert "窄白边".encode() not in fresh._path().read_bytes()
    assert not fresh.index_read(replace(START, title="另一件衣服"), "无关文字" * 30, packaged=True)
    assert fresh.recent()[0].passage_bits == cached[0].passage_bits
    clock[0] += 31 * 86400
    assert not fresh.recent()


@pytest.mark.parametrize("replacement", ["柿子色和栗棕色", "石榴红和青绿色"])
def test_packaged_article_reindexes_only_verified_edits(clock, tmp_path, monkeypatch, replacement):
    # A correction may replace a condition without changing the length.
    old = (
        "传统衣裳配色先看面料的冷暖和明暗。石榴红和青绿色同时使用时，"
        "可以在中间增加一条窄白边，将两块颜色隔开，再比较相邻色块的面积。"
    )
    new = old.replace("石榴红和青绿色", replacement)
    index = tmp_path / "article.sqlite3"
    build([START], index, bodies={START.url: old})
    original = index.read_bytes()
    monkeypatch.setattr(search, "_DATA", index)
    html = (
        f"<title>{START.title}</title><div id='main_article'><div class='arc_body'>"
        f"{new}</div></div>"
    )
    calls = []
    monkeypatch.setattr(search, "_get", lambda u, t: calls.append(u) or html)
    search.search("传统衣裳配色", 1)
    assert calls == [START.url] and index.read_bytes() == original
    cached = fresh.recent()
    if new == old:
        assert cached == []
        return
    assert len(cached) == 1 and cached[0].url == START.url
    assert set(fresh.match(cached[0].passage_bits, {"柿子", "栗棕", "石榴"})) == {"柿子", "栗棕"}
    assert replacement.encode() not in fresh._path().read_bytes()
    query = "柿子色和栗棕色怎么搭配"
    assert not search.candidates(query)
    assert search.candidates(query, extra=cached)[0].fresh


@pytest.mark.parametrize("same_title,revised", [(False, True), (True, True), (True, False)])
def test_reviewed_single_article_must_revalidate_exact_heading(
    clock, tmp_path, monkeypatch, same_title, revised
):
    url = "https://age06.edu.sh.cn/age06web/home/content/2007/7376812365716656128.html"
    title = "与宝宝分享阅读的幸福"
    entry = Entry(url, title, "", url)
    old = (
        "和宝宝分享阅读，可以先把绘本翻到一页，指给他看图上的小动物。"
        "读完一小段，等孩子指认图里的白兔，再模仿它蹦蹦跳跳的样子，接着翻页。"
    )
    db = tmp_path / "single.db"
    build([replace(entry, description=old)], db)
    monkeypatch.setattr(search, "_DATA", db)
    header = title if same_title else title + "活动安排"
    changed = old.replace("白兔", "松鼠") if revised else old
    html = f"""<title>{header}</title><h1 class="center-title">{header}</h1>
        <div class="details-content"></div><script>
        const incompleteHtml = `<p>{changed}</p>`;
        const fixedHtml = fixHtml(incompleteHtml);
        const targetElement = document.querySelector('.details-content');
        targetElement.innerHTML = fixedHtml;
        </script>"""
    monkeypatch.setattr(search, "_get", lambda u, t: html)
    search.search(title, 1)
    if not same_title or not revised:
        assert not fresh.recent()
        return
    assert fresh.recent() == [entry]
    assert set(fresh.match(fresh.recent()[0].passage_bits, {"松鼠", "白兔"})) == {"松鼠"}
    query = "绘本里的松鼠怎么模仿"
    assert not search.candidates(query)
    assert search.candidates(query, extra=fresh.recent())[0].fresh
    assert not fresh.reserve(url, refresh=True)


@pytest.mark.parametrize("byteorder", ["little", "big"])
def test_passage_probes_preserve_first_last_and_absent_terms(monkeypatch, byteorder):
    import struct

    monkeypatch.setattr(fresh, "sys", SimpleNamespace(byteorder=byteorder))
    packed = struct.pack("<III", 255, 3 << 8 | 2, 0xFFFFFF01)
    keys = (("a", 0), ("b", 2 << 8), ("c", 3 << 8), ("d", 0xFFFFFF00))
    assert fresh.lookup(packed, keys) == {"a": 255, "c": 2, "d": 1}


def test_busy_first_host_allows_next_two_distinct_origins(clock, index, monkeypatch):
    assert fresh.reserve(START.url)
    entries = [
        START,
        ADDED,
        Entry("https://wiki.vrast.cn/d/29", "桌面游戏", "宝藏工坊", "https://wiki.vrast.cn/"),
        Entry(
            "https://www.8264.com/wenda/345.html",
            "露营装备",
            "户外",
            "https://www.8264.com/wenda/list-0-10000031-1.html",
        ),
    ]
    monkeypatch.setattr(
        search,
        "candidates",
        lambda *args, **kw: [search.Candidate(e, 1.0, frozenset()) for e in entries],
    )
    seen = []
    monkeypatch.setattr(search, "_visit", lambda q, row, deadline: seen.append(row.entry.url))
    assert not search.search("如何整理露营装备", 3)
    assert sorted(seen) == sorted(r.url for r in entries[2:])


def test_stalled_resolution_cannot_block_return_or_write_late(clock, index, monkeypatch):
    blocked, release, finished = threading.Event(), threading.Event(), threading.Event()
    slots = threading.BoundedSemaphore(1)
    late = []

    def stall(url, deadline):
        blocked.set()
        release.wait(3)
        finished.set()
        return "<article>late</article>"

    monkeypatch.setattr(search, "_READ_SLOTS", slots)
    monkeypatch.setattr(search, "_get", stall)
    monkeypatch.setattr(search.directory, "article", lambda *a, **kw: late.append(a))
    target = search.Candidate(START, 1.0, frozenset())
    try:
        now = time.monotonic()
        assert search._visit("传统衣裳配色", target, now + 0.16) is None
        assert blocked.is_set() and not finished.is_set()
        with pytest.raises(TimeoutError):
            search._read_before(ADDED.url, now + 1.5)
        assert time.monotonic() - now < 1
    finally:
        release.set()
    assert finished.wait(1)
    assert slots.acquire(timeout=1)
    slots.release()
    assert not late


def test_read_budget_preserves_failures_and_releases_slot(monkeypatch):
    monkeypatch.setattr(search, "_READ_SLOTS", threading.BoundedSemaphore(1))
    calls = []

    def read(url, deadline):
        calls.append(url)
        if url == START.url:
            raise ValueError("origin HTTP 429")
        return "public article"

    monkeypatch.setattr(search, "_get", read)
    now = time.monotonic()
    with pytest.raises(TimeoutError):
        search._read_before(START.url, now - 1)
    with pytest.raises(ValueError, match="HTTP 429"):
        search._read_before(START.url, now + 1)
    assert search._read_before(ADDED.url, now + 1) == "public article"
    assert calls == [START.url, ADDED.url]
