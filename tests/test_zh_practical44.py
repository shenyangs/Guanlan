"""Offline checks for source identity, excerpt scope and cross-process quotas."""

import sqlite3
from contextlib import closing

import pytest

from guanlan.web import search_service
from guanlan.web import zh_practical as practical


@pytest.fixture(autouse=True)
def isolated_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(search_service, "cache_dir", lambda: tmp_path)


def test_route_guard():
    for query in ["钓鱼链接怎么处理", "多肉植物 site:host", "养猫喝什么水", "钓鱼游戏"]:
        assert not list(practical.routes(query))
    assert list(practical.routes("多肉换盆后怎么浇水")) == ["drlmeng"]
    assert list(practical.routes("路亚的前导线")) == ["diaoyur"]
    assert practical.search("drlmeng", "海钓技巧", lambda url: pytest.fail(url)) == []


def test_plants_only_complete_same_card():
    host = "https://www.drlmeng.com"
    card = f"""<li class="archive-thumb"><article>
    <h2><a rel="bookmark" href="{host}/tips.html">多肉浇水</a></h2>
    <p>沿着盆边慢慢浇水，等到盆底有水流出再停下。<i hidden>广告</i></p>
    <p class="more"><a class="more-link" href="{host}/tips.html">更多</a></p>
    <p class="post-meta"><a href="{host}/growth">种植养护</a>
    <a href="{host}/tag/duo-rou-jiao-shui" rel="tag">多肉浇水</a></p></article></li>"""
    bad = (
        card.replace("tips.html", "other.html", 1)
        + card.replace("tips.html", "external.html").replace("/growth", "/diary")
        + card.replace("tips.html", "bad.html").replace("duo-rou-jiao-shui", "other")
        + card.replace("tips.html", "hide.html").replace("<article>", "<article hidden>")
    )
    page = '<h1>标签：多肉浇水<a>订阅</a></h1><ul class="posts-ul">' + bad + card * 2 + "</ul>"
    hits = []

    def get(url):
        hits.append(url)
        return page.encode()

    (row,) = practical.search("drlmeng", "多肉浇水有什么讲究", get)
    assert hits == [host + "/tag/duo-rou-jiao-shui"]
    assert row.url == host + "/tips.html" and "广告" not in row.snippet
    assert row.trace["snippet_origin"] == "search_excerpt"
    assert not practical.search("drlmeng", "多肉配土", get)


def test_recipe_markdown_matches_fish_season_and_canonical():
    raw = """---
entity_type: "bait_index"
canonical: "https://www.diaoyur.com/bait"
---
- [配方] [鲫鱼冬季饵料](https://www.diaoyur.com/bait/winter.md)：测试材料和水混合后，等上一段时间再添加其他辅料。
- [窝料] [草鱼夏季饵料](https://www.diaoyur.com/bait/grass.md)：测试材料和水混合后，等上一段时间再添加其他辅料。
- [窝料] [鲫鱼夏季饵料](https://www.diaoyur.com/bait/summer.md)：测试材料和水混合后，等上一段时间再添加其他辅料。
- [窝料] [鲫鱼夏季饵料](https://www.diaoyur.com.evil/bait/spam.md)：测试材料和水混合后，等上一段时间再添加其他辅料。
"""

    def get(url):
        assert url == "https://www.diaoyur.com/bait.md"
        return raw.encode()

    (row,) = practical.search("diaoyur", "夏天钓鲫鱼用什么饵料", get)
    assert row.url == "https://www.diaoyur.com/bait/summer"
    assert "钓鱼人网" in row.title and "混合" in row.snippet
    assert practical.reserve_article(row.url)
    assert not practical.search("diaoyur", "鱼饵", lambda url: b"forbidden")


def test_fishing_blog_visible_card_and_gate():
    html = """<main><h1>路亚之家</h1><article><div>
    <h3><a href="/blog/abc1234567">路亚线如何打结</a></h3>
    <p>先把前导线和主线平行，再按顺序缠绕收紧。</p></div></article></main>"""
    (row,) = practical.search("diaoyur", "路亚前导线打结", lambda _: html.encode())
    assert row.url == "https://www.diaoyur.com/blog/abc1234567"
    assert not practical.search("diaoyur", "海钓前导线打结", lambda _: html.encode())
    with pytest.raises(RuntimeError, match="captcha_or_verification"):
        practical.search("diaoyur", "路亚前导线打结", lambda _: "<title>安全验证</title>".encode())


def test_body_excludes_related_text():
    html = (
        """<title>育苗 – 多肉联萌</title><body class="single-post"><div class="span8">
    <h1 class="post-title">育苗</h1><div class="entry"><p>"""
        + "保持育苗盆透气，观察叶子变化。" * 6
        + """
    </p><p hidden>隐藏</p><div><p>相关推荐</p></div></div><p>评论</p></div></body>"""
    )
    text, origin = practical.article_evidence(html)
    assert origin == "page_body" and text == "保持育苗盆透气，观察叶子变化。" * 6
    assert practical.article_evidence(html.replace("育苗 –", "其他 –")) == ("", "")
    for url in (
        "https://www.drlmeng.com/tag/example",
        "https://www.diaoyur.com/gear/taidiao",
        "https://www.diaoyur.com/bait/summer?q=1",
        "http://www.drlmeng.com/tips.html",
        "https://www.diaoyur.com.evil/blog/1234567890",
    ):
        assert not practical.reserve_article(url)


def test_quota_shared_rolling_and_private(monkeypatch, tmp_path):
    now = 1000000
    monkeypatch.setattr(practical.time, "time", lambda: now)
    target = "https://www.diaoyur.com/blog/abc1234567"
    for _ in range(29):
        assert practical.reserve_article(target)
    assert not practical.search("diaoyur", "野钓调漂", lambda _: b"")
    assert not practical.reserve_article(target)
    assert not practical.search("diaoyur", "路亚前导线", lambda url: pytest.fail(url))
    (dbfile,) = tmp_path.glob("*.sqlite3")
    with closing(sqlite3.connect(dbfile)) as db, db:
        assert [row[1] for row in db.execute("pragma table_info(requests)")] == ["stamp"]
        assert db.execute("select count(*) from requests").fetchone() == (30,)
        db.executemany("insert into requests values (?)", [(now - 100,)] * 270)
    now += 61
    assert not practical.reserve_article(target)
    now += 86400
    assert practical.reserve_article(target)
    with closing(sqlite3.connect(dbfile)) as db:
        assert db.execute("select count(*) from requests").fetchone() == (300,)


def test_fail_closed_on_unavailable_budget(monkeypatch):
    def fail():
        raise OSError

    monkeypatch.setattr(search_service, "cache_dir", fail)
    assert not practical.search("diaoyur", "野钓调漂", lambda url: pytest.fail(url))
    assert not practical.reserve_article("https://www.diaoyur.com/blog/abc1234567")


def _outdoor_page(card, label="露营经验"):
    return (
        f'<title>{label}问答列表 - 8264户外</title><div class="answerlistbox">{card}</div>'
    ).encode("gbk")


def _answer(title, body, path="wenda/123.html"):
    return f"""<div class="asklist"><div class="al-hd"><a href="{path}">{title}</a></div>
    <div class="answergoodone"><div class="answergoodcon">
    <div class="answer_author_info">作者昵称</div>
    <div class="editable_content wap-wordp"><p>{body}<a href="{path}">[查看全文]</a></p>
    </div></div></div></div>"""


def test_outdoor_first_page_only_gbk_no_thread():
    import gzip

    from guanlan.web import china

    card = _answer("露营如何固定风绳", "先解开绳结，沿着帐杆方向拉紧风绳。" * 12)
    calls = []

    def get(url):
        calls.append(url)
        return gzip.compress(_outdoor_page(card * 2))

    query = "露营怎么固定风绳"
    assert list(practical.routes(query)) == ["outdoor8264"]
    (row,) = practical.search("outdoor8264", query, get)
    assert calls == ["https://www.8264.com/wenda/list-0-10000057-1.html"]
    assert row.url == "https://www.8264.com/wenda/123.html"
    assert row.source == "outdoor8264" and row.trace["snippet_origin"] == "search_excerpt"
    assert "拉紧风绳" in row.snippet and len(row.snippet) <= 140
    assert "作者昵称" not in row.snippet and "查看全文" not in row.snippet
    assert not practical.reserve_article(row.url)
    assert not china._article_target(row.url)


def test_outdoor_same_answer_and_fixed_topic():
    card = _answer("骑行上坡怎么换挡", "开始爬坡之前就要完成换挡，轻踩踏板保持节奏。")
    invalid = [
        card.replace("123.html", "234.html", 1),
        card.replace("wenda/", "//external.test/wenda/"),
        card.replace("123.html", "123.html?next=1"),
        card.replace("al-hd", "ad"),
        card.replace('class="answergoodcon"', 'class="answergoodcon" hidden'),
        card.replace("换挡", "补水"),
        card.replace("换挡", "扫码关注"),
    ]
    query = "骑行上坡怎么换挡"
    assert not practical.search("outdoor8264", query, lambda _: _outdoor_page(card))
    for bad in invalid:
        assert not practical.search(
            "outdoor8264", "骑行怎么换挡", lambda _: _outdoor_page(bad, "骑行技巧")
        )
    (row,) = practical.search("outdoor8264", query, lambda _: _outdoor_page(card, "骑行技巧"))
    assert "保持节奏" in row.snippet


def test_outdoor_topic_alone_or_wrong_equipment_is_not_a_match():
    for query in ("滑雪技巧", "如何骑行", "露营入门", "滑雪游戏怎么减速", "骑行 site:test"):
        assert not list(practical.routes(query))
        assert not practical.search("outdoor8264", query, lambda url: pytest.fail(url))
    card = _answer("单板滑雪怎么减速", "先降低重心，并通过后刃慢慢增加摩擦。")
    card += _answer("双板滑雪站姿", "双脚自然分开，与肩同宽，保持上身放松。")
    assert not practical.search(
        "outdoor8264", "双板滑雪怎么减速", lambda _: _outdoor_page(card, "滑雪技术")
    )
    with pytest.raises(RuntimeError, match="captcha_or_verification"):
        practical.search(
            "outdoor8264", "滑雪如何减速", lambda _: "<title>安全验证</title>".encode("gbk")
        )


def test_outdoor_rejects_misfiled_card_and_blank_answer():
    wrong = _answer("摩托车如何换挡", "摩托车需要捏住离合器再进行换挡操作。")
    empty = _answer("骑行怎么换挡", "", path="wenda/456.html")
    page = _outdoor_page(wrong + empty, "骑行技巧")
    assert not practical.search("outdoor8264", "骑行怎么换挡", lambda _: page)
