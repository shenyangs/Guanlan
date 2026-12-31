"""Regression checks for public discovery, bounded reading and platform isolation."""

import json
import time
import urllib.request

import pytest

from guanlan.web import _impl as web
from guanlan.web import china, zh_policy, zh_portals, zh_terms
from guanlan.web.search_types import SearchResult


def test_routing_keeps_recent_and_evergreen_queries_separate():
    assert {"zh_feeds", "aihot_news"} <= set(china.public_sources("今天的人工智能新闻", None))
    assert not zh_portals.LIVE.intersection(china.public_sources("人工智能算法是什么", None))
    assert "v2ex_search" in china.public_sources("家用网络如何备份", None)
    assert "zol_article" in china.public_sources("打印机怎么选", None)
    assert "douban_music" in china.public_sources("爵士乐队专辑", None)
    assert "douban_movie" in china.public_sources("电影导演简介", None)
    assert "mba_wiki" in china.public_sources("什么是机会成本", None)
    assert not set(zh_portals.PAGES).intersection(
        china.public_sources("电影导演简介", "example.org")
    )


def test_community_origin_and_destination():
    ok = {
        "_type": "topic",
        "_source": {"title": "设备维修经验", "content": "<b>打印头</b>先清洁再校准。", "id": 812},
    }
    bad = {"_type": "topic", "_source": {**ok["_source"], "id": "812?q=1"}}
    hits = [None, bad, ok, {**ok, "_type": "reply"}]
    (result,) = zh_portals.v2ex(json.dumps({"hits": hits}))
    assert result.url == "https://www.v2ex.com/t/812"
    assert result.trace["snippet_origin"] == "post_excerpt"
    assert "<b>" not in result.snippet
    assert zh_portals.v2ex("not-json") == []


def test_no_platform_leaks_through_mixed_source_or_redirect(monkeypatch):
    monkeypatch.setenv("GUANLAN_WEB_DISABLE_TT_BILI", "1")
    assert not zh_policy.PLATFORMS.intersection(china.public_sources("家用网络如何备份", None))
    for name in zh_policy.PLATFORMS:
        assert not china.search_public(name, "网络如何备份", limit=3, network_mode="current")
    for url in ["https://m.toutiao.com/a", "https://www.BILIBILI.com./video", "https://b23.tv/a"]:
        assert zh_policy.excluded(url)
        with pytest.raises(ValueError):
            zh_policy.SearchRedirect().redirect_request(None, None, 302, "", {}, url)
    assert not zh_policy.excluded("https://bilibili.com.example.org/path")
    req = urllib.request.Request("https://www.ithome.com/rss/")
    req.guanlan_no_redirect = True
    with pytest.raises(ValueError):
        zh_policy.SearchRedirect().redirect_request(req, None, 302, "", {}, "https://example.com")

    def search(name, q, **kwargs):
        if name in zh_policy.PLATFORMS:
            pytest.fail("Platform mistakenly scheduled")
        return [
            SearchResult(q, "https://m.toutiao.com/a", "示例文字", source=name, rank=1),
            SearchResult(q, "https://example.org/a", "独立来源", source=name, rank=2),
        ], []

    monkeypatch.setattr(web, "_search_backend_with_network", search)
    rows = web.search_web("网络如何备份", trace=True, use_cache=False, recovery_mode="off")
    assert rows and all(not zh_policy.excluded(r["url"]) for r in rows)


def test_recovery_demands_a_second_facet_in_actual_body(monkeypatch):
    query = "显卡驱动更新后显示器频繁黑屏怎么办"
    assert "显卡" in zh_terms.index_words(query)
    calls = []

    def enrich(q, rows, deadline, *, discovery):
        assert discovery
        calls.append(rows[0].url)
        rows[0].trace["snippet_origin"] = origin
        rows[0].snippet = content

    monkeypatch.setattr(china, "_enrich", enrich)
    for origin, content, accept in [
        ("page_description", "显卡驱动更新后显示器频繁黑屏，可回退驱动。", False),
        ("page_body", "显卡性能介绍。", False),
        ("page_body", "显卡驱动更新后显示器频繁黑屏，可回退驱动。", True),
    ]:
        results = [
            SearchResult(
                "显卡故障汇总",
                f"https://blog.csdn.net/name/article/details/{i}",
                "",
                source="csdn_web",
                rank=i,
            )
            for i in range(1, 4)
        ]
        row = china._recover_article(query, results, time.monotonic() + 0.4)
        assert bool(row) is accept
    assert len(calls) == 3


def test_subscription_route_without_recent_word():
    assert "zh_feeds" in china.public_sources("少数派订阅", None)
    assert "zh_feeds" in china.public_sources("昨日体育消息", None)
    assert "zh_feeds" not in china.public_sources("如何订阅少数派", None)


def test_maintenance_is_query_specific(monkeypatch):
    import io

    flags = []
    monkeypatch.setattr(china, "_blocked", lambda key, **kw: flags.append(kw) or False)
    monkeypatch.setattr(
        web,
        "_open_url_with_network",
        lambda *a, **kw: io.BytesIO("<title>360问答服务升级</title>".encode()),
    )
    assert not china.search_public("wenda360", "家用网络如何备份", limit=3, network_mode="current")
    assert not any(k.get("record") for k in flags)


def test_stream_read_uses_remaining_time(monkeypatch):
    import io
    from types import SimpleNamespace

    chunks = io.BytesIO(b"hello")
    budgets = []
    chunks.fp = SimpleNamespace(
        raw=SimpleNamespace(
            _sock=SimpleNamespace(
                fileno=lambda: 42, gettimeout=lambda: 0.75, settimeout=budgets.append
            )
        )
    )
    clock = iter([1.0, 1.8])
    monkeypatch.setattr(china.time, "monotonic", lambda: next(clock))
    assert china._read_index(chunks, "test", 2.0, 100) == b"hello"
    assert budgets == pytest.approx([0.75, 0.2])
