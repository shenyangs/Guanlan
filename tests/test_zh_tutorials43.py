"""Public table-of-contents lookup, no network involved."""

from types import SimpleNamespace

import pytest

from guanlan.explore import net
from guanlan.web import zh_tutorials as tutorials

ROOT = "https://www.runoob.com/python3/"
INDEX = ROOT + "python3-tutorial.html"
ARTICLE = ROOT + "python3-list.html"
BODY = "Python3 列表采用从零开始的索引，第一个元素的索引是零，第二个元素的索引是一。列表允许保留多个相同的元素。"
PAGE = f"<article><h1>Python3 列表</h1><p>{BODY}</p></article>"


def directory(links):
    return f'<title>Python3 教程 | 示例</title><div id="leftcolumn">{links}</div>'


def link(href):
    return f'<a href="{href}">Python3 列表</a>'


def mock_fetch(monkeypatch, index, page=PAGE):
    calls = []

    def fake(url, *, limit, timeout, allow_redirects):
        assert not allow_redirects
        assert 0 < timeout <= 0.65
        assert limit <= 680000
        calls.append(url)
        return url, (index if url == INDEX else page).encode(), "text/html; charset=utf-8"

    monkeypatch.setattr(net, "fetch", fake)
    return calls


def test_no_lookup_unless_topic_is_explicit(monkeypatch):
    calls = mock_fetch(monkeypatch, "")
    for text in [
        "列表如何使用",
        "Python",
        "Python3 作者是谁",
        "HTML 最新新闻",
        "CSS 价格",
        "MySQL 招聘",
        "Python2 列表",
        "Python 与 MySQL 连接",
        "site:x.org python 列表",
        "mypython 列表",
    ]:
        assert not tutorials.eligible(text)
        assert not tutorials.search(text, 1)
    assert not tutorials.search("Python 列表", 0)
    assert not calls
    for text in ["Python3 列表索引", "CSS flexbox", "HTML5 canvas 用法", "MySQL ORDER BY 语法"]:
        assert tutorials.eligible(text)


def test_strict_directory_scope_and_one_read(monkeypatch):
    links = "".join(
        link(href)
        for href in [
            "/css3/css3-list.html",
            "../python3/python3-list.html",
            "http://www.runoob.com/python3/python3-bad.html",
            "//www.runoob.com/python3/python3-bad.html",
            "https://www.runoob.com.evil.org/python3/python3-x.html",
            "https://a@www.runoob.com/python3/python3-user.html",
            "python3-abc.html?x=y",
            "/python3/python3-abc.html#note",
            "python3-foo%2fbar.html",
            "python3-list.html",
            ARTICLE,
            "/python3/python3-other.html",
        ]
    )
    links += '<a href="python3-wrong.html">HTML 列表</a>'
    calls = mock_fetch(monkeypatch, directory(links))
    rows = tutorials.search("Python3 列表", 3)
    assert calls == [INDEX, ARTICLE]
    assert [r.url for r in rows] == [ARTICLE, ROOT + "python3-other.html"]
    assert all(r.source == "zh_tutorials" for r in rows)
    assert rows[0].trace["snippet_origin"] == "page_body"
    assert rows[0].snippet and rows[0].snippet in BODY
    assert rows[1].trace["snippet_origin"] == "title_only" and not rows[1].snippet


@pytest.mark.parametrize(
    "index",
    [
        directory(link(ARTICLE)) + "<div id='leftcolumn'></div>",
        directory("<div hidden>" + link(ARTICLE) + "</div>"),
        directory(link(ARTICLE)) + "<div class='paywall'></div>",
        directory(link(ARTICLE)).replace("Python3 教程", "其他教程"),
    ],
)
def test_untrusted_directories(monkeypatch, index):
    calls = mock_fetch(monkeypatch, index)
    assert not tutorials.search("Python 列表", 2)
    assert calls == [INDEX]


def test_title_only_on_mismatch_or_deadline(monkeypatch):
    index = directory(link(ARTICLE))
    calls = mock_fetch(monkeypatch, index, PAGE.replace("Python3 列表", "其他内容"))
    assert not tutorials.search("Python 列表", 1)[0].snippet
    clock = iter([0, 0, 0.61, 0.61, 0.61])
    monkeypatch.setattr(tutorials, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    assert not tutorials.search("Python 列表", 1)[0].snippet
    assert calls == [INDEX, ARTICLE, INDEX]


def test_unseen_topic_follows_the_live_heading(monkeypatch):
    url = ROOT + "python3-new-section.html"
    index = directory(link(url).replace("列表", "路径运算"))
    calls = mock_fetch(monkeypatch, index, "")
    assert not tutorials.search("Python3 其他主题", 1)
    assert tutorials.search("Python3 路径运算怎么使用", 1)[0].url == url
    assert calls == [INDEX, INDEX, url]
