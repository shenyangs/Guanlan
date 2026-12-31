from datetime import datetime, timedelta
from email.utils import format_datetime
from threading import Barrier

import pytest

from guanlan.web import zh_feeds

_NOW = datetime.now(zh_feeds._TZ)
_URL = "https://www.ithome.com/0/123/456.htm"
_TITLE = "新款手机芯片公布"
_TEXT = "厂商计划于下月量产，用于首批折叠屏手机。"


def _item(url: str = _URL, title: str = _TITLE, desc: str = _TEXT, day: int = 0) -> str:
    stamp = format_datetime(_NOW - timedelta(days=day))
    return f"<item><title>{title}</title><link>{url}</link><description><![CDATA[{desc}]]></description><pubDate>{stamp}</pubDate></item>"


def _rss(*items: str) -> bytes:
    return f"<rss><channel>{''.join(items)}</channel></rss>".encode()


@pytest.mark.parametrize(
    "query",
    [
        "科技进步的意义",
        "游戏下载地址",
        "手机使用教程",
        "今日天气",
        "手机动态壁纸",
        "新闻传播学",
        "中国新闻网",
        "如何订阅文化新闻",
        "新闻 https://example.org",
        "site:example.org 最新游戏新闻",
    ],
)
def test_no_fetch(query: str) -> None:
    assert not zh_feeds.select(query)
    assert not zh_feeds.search(query, lambda _: pytest.fail("unexpected network request"))


def test_fixed_sources_parallel_and_partial_failure() -> None:
    calls = []
    barrier = Barrier(2, timeout=2)

    def get(url: str) -> bytes:
        calls.append(url)
        barrier.wait()
        if "solidot" in url:
            raise TimeoutError
        return _rss(
            _item(),
            _item(),
            _item(
                "https://www.ithome.com/0/789/012.htm",
                "本市推出系列博物馆活动",
                "新设多个公共场馆开放日，每周二提供讲解。",
            ),
        )

    rows = zh_feeds.search("今日手机芯片新闻", get)
    assert sorted(calls) == ["https://www.ithome.com/rss/", "https://www.solidot.org/index.rss"]
    assert len(rows) == 1
    row = rows[0]
    assert (row.title, row.snippet, row.url) == (_TITLE, _TEXT, _URL)
    assert (row.source, row.rank, row.domain) == ("zh_feeds", 1, "www.ithome.com")
    assert row.trace == {
        "snippet_origin": "feed_excerpt",
        "feed_domain": row.domain,
        "feed_section": "ithome",
        "organic_rank": 1,
    }
    assert row.published_at == _NOW.date().isoformat()


@pytest.mark.parametrize(
    "bad",
    [
        "https://127.0.0.1/0/123/456.htm",
        "https://name@www.ithome.com/0/123/456.htm",
        _URL + "?next=elsewhere",
        _URL.replace("com", "com.invalid"),
        "https://www.ithome.com/redirect",
        "http://www.ithome.com/0/123/456.htm",
    ],
)
def test_article_origin(bad: str) -> None:
    assert not zh_feeds.search("IT之家最新资讯", lambda _: _rss(_item(bad)))


def test_atom_summary_and_hidden_text() -> None:
    raw = f"""<feed xmlns="http://www.w3.org/2005/Atom"><entry>
      <title>话剧艺术展览</title><link rel="self" href="https://example.org"/>
      <link href="https://www.chinanews.com.cn/cul/2025/05-02/10000000.shtml"/>
      <updated>{_NOW.isoformat()}</updated>
      <summary><![CDATA[<span hidden>隐藏</span><p>本次展览汇集了四十多张话剧手稿以及珍贵剧照。</p>]]></summary>
    </entry></feed>""".encode()
    assert zh_feeds.select("中新网今日文化新闻") == ("culture",)
    rows = zh_feeds.search("中新网今日文化新闻", lambda _: raw)
    assert len(rows) == 1 and rows[0].snippet == "本次展览汇集了四十多张话剧手稿以及珍贵剧照。"
    assert not zh_feeds.search("最新文物新闻", lambda _: raw)


def test_dates_and_description_required() -> None:
    raw = _rss(_item(desc=""), _item(desc=_TITLE), _item(day=1), _item(day=12), _item(day=-1))
    assert not zh_feeds.search("IT之家今日资讯", lambda _: raw)
    assert len(zh_feeds.search("IT之家昨天的新闻", lambda _: raw)) == 1
    assert not zh_feeds.search("IT之家最新消息", lambda _: _rss(_item(day=12)))


@pytest.mark.parametrize(
    "prefix",
    [b"<!DOCTYPE rss>", b"<!ENTITY test 'xx'>", b" " * 512001, b"\x00", b"\xff"],
    ids=["doctype", "entity", "oversize", "nul", "encoding"],
)
def test_invalid_or_oversized_xml(prefix: bytes) -> None:
    assert not zh_feeds.search("IT之家最新资讯", lambda _: prefix + _rss(_item()))


def test_latest_instant_across_publishers() -> None:
    earlier = _NOW - timedelta(minutes=2)

    def get(url: str) -> bytes:
        if "solidot" in url:
            return _rss(_item("https://www.solidot.org/story?sid=12345"))
        return _rss(_item().replace(format_datetime(_NOW), format_datetime(earlier)))

    assert [row.domain for row in zh_feeds.search("科技新闻", get)] == [
        "www.solidot.org",
        "www.ithome.com",
    ]


def test_dated_feed_articles_survive_topic_filter_without_literal_news_words():
    from guanlan.web import china

    q = "今天的科技新闻"
    rows = zh_feeds.search(q, lambda url: _rss(_item()) if "ithome" in url else b"")
    assert len(rows) == 1
    assert china.filter_drift(q, rows) == rows
    assert not china.filter_drift("今天的篮球赛事新闻", rows)
    assert not china.filter_drift("今天的量子计算科技新闻", rows)
    assert not china.filter_drift("昨天的科技新闻", rows)


def test_aggregator_respects_topic_and_publication_day():
    import json

    from guanlan.web import china, zh_portals

    def records(_):
        return json.dumps(
            {
                "items": [
                    {
                        "title": title,
                        "summary": "新一轮产品价格调整，分批推送给开发者。",
                        "publishedAt": (_NOW - timedelta(days=i)).isoformat(),
                        "links": {"original": f"https://www.example.org/articles/{i}"},
                    }
                    for i, title in enumerate(["Qwen 模型降价", "Qwen 模型发布", "软件更新"])
                ]
            }
        ).encode()

    q = "Qwen 今天的最新资讯"
    rows = zh_portals.live("aihot_news", q, records)
    assert [r.title for r in rows] == ["Qwen 模型降价"]
    assert china.filter_drift(q, rows) == rows
    assert not zh_portals.live("aihot_news", "Qwen 今天的多模态新消息", records)
