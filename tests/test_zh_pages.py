"""Public Chinese search, with synthetic HTML and no external services."""

import io
import os
import threading
import time
from urllib.parse import quote, urlencode

import pytest

from guanlan.web import _impl as web
from guanlan.web import china
from guanlan.web.search_types import SearchResult
from guanlan.web.zh_pages import _article_url, parse_page


def card(url, *, flags='{"ads":0}', label="艺术馆开放时间"):
    return f"""<div class="sc" data-tpl="structure_template_normal" data-sc='{flags}' data-reco='{{}}'>
    <a href="{url}"><div class="qk-title">{label}</div></a>
    <div class="qk-paragraph">每周四延时开放</div>
    <div class="qk-source">市民服务中心 · 2025-2-03</div></div>"""


@pytest.mark.parametrize("source", ["shenma", "quark"])
def test_skip_unsafe_ad_redirect_duplicates_and_malformed_metadata(source):
    page = "".join(
        card(url)
        for url in [
            "https://example.org/visit",
            "https://example.org/visit",
            "http://127.0.0.1/",
            "https://m.sm.cn/redirect",
            "https://www.baidu.com/link?url=0",
            "https://[broken",
            "file:///tmp/data",
            "javascript:void(0)",
            "https://visitor@example.org/x",
        ]
    )
    page += card("https://example.org/ad", flags='{"ads":1}')
    page += card("https://example.org/bad", flags="{")
    canonical = quote("https://example.org/event?a=2", safe="")
    page += f"""<div class="sc" data-tpl="natural_result~index" data-reco='{{"norm_url":"{canonical}"}}'>
    <div class="qk-title">节日参观</div></div>"""
    rows = parse_page(page, source)
    assert [r.url for r in rows] == ["https://example.org/visit", "https://example.org/event?a=2"]
    assert [r.rank for r in rows] == [1, 2]
    assert rows[0].published_at == "2025-02-03"
    assert rows[0].snippet == "每周四延时开放"


def jump(target):
    return "/search/jump?" + urlencode({"url": target})


def test_toutiao_uses_only_public_article_no_tracking_or_network():
    article = "https://toutiao.com/group/123456/"
    nested = "https://article.zlink.toutiao.com/test?" + urlencode(
        {"h5_url": article + "?ref=other"}
    )
    link = jump(nested)
    assert _article_url(link) == _article_url(jump(article)) == article
    for u in [
        "http://localhost/x",
        "https://www.toutiao.com/search",
        "https://m.sm.cn/s",
        "http://[x",
    ]:
        assert not _article_url(jump(u))
    assert not _article_url("https://example.org" + link)
    block = f"""<div class="l-view natural-card-common"><a href="{link}">参观须知</a>
    <a href="{link}">附平面图</a><a href="{link}">2026年6月3日</a></div>"""
    ad = block.replace(link, jump("https://example.org/ad")).replace(
        "参观须知", "<b data-ad>广告</b>"
    )
    rows = parse_page(ad + block * 2, "toutiao")
    assert [(r.url, r.snippet, r.published_at) for r in rows] == [
        (article, "附平面图", "2026-06-03")
    ]


def test_vertical_sources_only_accept_supported_public_result_shapes():
    video = """<div class="bili-video-card__info--right"><a href="//www.bilibili.com/video/BV100a/?p=2">
    <h3 class="bili-video-card__info--tit">参观指南</h3></a></div>"""
    qa = """<ul class="qa-list"><li class="item"><h3><a href="/q/123" class="item__title">参观时间</a>
    </h3><div class="qa-i-bd">混杂文本</div></li></ul>"""
    news = """<li class="full-txt res-list"><a href="https://example.org/a"><h3 class="g-title">参观
    </h3></a><p class="summary">实用攻略</p><span class="time">2026-2-3</span></li>"""
    search = """<div id="web"><ol><li><a href="https://example.org/b">开放时间</a>
    <div><span class="util-Text--sub">2026/2/1</span>周五</div></li></ol></div>"""
    assert not parse_page(video.replace("www.bilibili.com", "example.com"), "bili_web")
    assert parse_page(video, "bili_web")[0].url == "https://www.bilibili.com/video/BV100a/"
    assert not parse_page(qa.replace("参观时间", '<b class="x">污染</b>'), "wenda360")
    assert not parse_page(qa.replace("/q/123", "//example.com/q/123"), "wenda360")
    assert not parse_page(qa, "wenda360")[0].snippet
    assert parse_page(news, "news360")[0].snippet == "实用攻略"
    assert parse_page(search, "yahoo_jp")[0].published_at == "2026-02-01"
    assert not parse_page(search.replace("example.org", "127.0.0.1"), "yahoo_jp")
    assert not parse_page(news.replace("example.org", "www.so.com"), "news360")


@pytest.mark.parametrize("html", ["<title>安全验证</title>", "full_redirect", "captcha punish"])
def test_pause_only_challenged_host_and_resume_after_expiry(monkeypatch, tmp_path, html):
    monkeypatch.setenv("GUANLAN_TEST_ALLOW_BACKEND_HEALTH", "1")
    monkeypatch.setattr(web, "cache_dir", lambda: tmp_path)
    calls = []

    def response(*args, **kwargs):
        calls.append(kwargs["timeout"])
        return io.BytesIO((html if len(calls) == 1 else card("https://example.org/visit")).encode())

    monkeypatch.setattr(web, "_open_url_with_network", response)

    def run(source):
        return china.search_public(source, "艺术馆开放时间", limit=5, network_mode="current")

    with pytest.raises(RuntimeError, match="captcha"):
        run("shenma")
    with pytest.raises(RuntimeError, match="source_cooldown"):
        run("shenma")
    assert calls == [0.86]
    assert len(run("quark")) == 1
    marker = next(tmp_path.rglob("*.blocked"))
    assert marker.stat().st_size == 0
    assert not china._blocked("toutiao")
    os.utime(marker, (time.time() - 601,) * 2)
    assert len(run("shenma")) == 1
    assert calls == [0.86, 0.83, 0.86]


def hit(title, path="a", host="example.org", source="shenma"):
    return SearchResult(title, f"https://{host}/{path}", "附参观安排", source=source, rank=1)


def test_question_facets_proximity_and_independent_evidence():
    assert "统计" not in web._expand_search_query("校车票价是多少")
    assert china.coverage("换领通行证", "通行证换领", "")[0] > 0.8
    assert china.coverage("打印机和扫描仪的区别", "打印机选购", "")[0] < 0.5
    q = "松山的面积是多少"
    assert not china.filter_drift(q, [hit("湖泊面积")])
    assert china.topical_bonus(q, hit("松山面积")) > china.topical_bonus(q, hit("松山路广场面积"))
    q = "艺术馆开放时间"
    one = hit(q)
    assert not china.enough_evidence(q, [one, hit(q, "a?tracking=1", source="quark")], 80)
    assert not china.enough_evidence(q, [one, hit(q, "b")], 80)
    assert china.enough_evidence(q, [one, hit(q + "表", "b")], 80)
    assert china.enough_evidence(q, [one, hit(q, host="example.com")], 80)
    assert not china.enough_evidence(q, [hit("无关内容")], 1, final=True)


@pytest.mark.parametrize("limit", [3, 80])
def test_first_wave_parallel_and_sufficient_results_stop_fallback(monkeypatch, limit):
    index = {
        "toutiao",
        "shenma",
        "sogou_web",
        "chinanews",
        "sina_news",
        "cctv_web",
        "netease_web",
        "news360",
        "wenda360",
    }
    barrier = threading.Barrier(len(index), timeout=3)
    calls = []

    def fetch(name, q, **kwargs):
        calls.append(name)
        barrier.wait()
        return [hit(q, host=name + ".example.org", source=name)], []

    monkeypatch.setattr(web, "_search_backend_with_network", fetch)
    rows = web.search_web(
        "艺术馆开放时间", limit=limit, trace=True, use_cache=False, recovery_mode="off"
    )
    assert len(rows) == min(limit, len(index))
    assert set(calls) == index
    assert all(
        b["status"] == "skipped"
        for b in rows[0]["trace"]["backend_diagnostics"]
        if b["backend"] not in index
    )


def test_weak_first_wave_uses_secondary_and_does_not_require_api(monkeypatch):
    calls = []

    def fetch(name, q, **kwargs):
        calls.append(name)
        return ([hit(q, source=name)] if name == "yahoo_jp" else []), []

    monkeypatch.setattr(web, "_search_backend_with_network", fetch)
    rows = web.search_web("小区绿化改造方案", trace=True, use_cache=False, recovery_mode="off")
    assert rows[0]["source"] == "yahoo_jp"
    assert set(calls) == {
        "toutiao",
        "shenma",
        "sogou_web",
        "chinanews",
        "sina_news",
        "cctv_web",
        "netease_web",
        "news360",
        "wenda360",
        "quark",
        "bili_web",
        "yahoo_jp",
    }


def test_keyword_retrieval_keeps_operators_and_both_sides(monkeypatch):
    from urllib.parse import parse_qs, urlsplit

    q = "有线网络和无线网络有什么区别"
    assert china._keyword_variant(q) == "有线网络 无线网络 区别"
    assert china._keyword_variant("请问电脑怎么不能开机") == "电脑 不能开机"
    assert "办理" in china._facets("网上怎么办理手续")[1]
    for modifier in ["site:a.test ", "after:2020-01-01 ", '"精确短语" ', "-限定词 ", "C++ "]:
        assert china._keyword_variant(modifier + q) == modifier + q
    one = hit("有线网络的优点", source="news360")
    both = hit("无线网络和有线网络区别", source="bili_web")
    both.snippet = ""
    assert china.topical_bonus(q, both) > china.topical_bonus(q, one)
    assert not china.enough_evidence(q, [both], 80)
    assert china.enough_evidence(q, [both], 80, final=True)
    seen = []

    def response(req, **kwargs):
        seen.append(parse_qs(urlsplit(req.full_url).query)["q"][0])
        return io.BytesIO(
            (
                """<li class="res-list"><a href="https://example.org/doc">
        <h3 class="g-title">有线网络与无线网络的区别</h3></a>
        <p class="summary">连接[br]方式</p></li>"""
            ).encode()
        )

    monkeypatch.setattr(web, "_open_url_with_network", response)
    row = china.search_public("news360", q, limit=2, network_mode="auto")[0]
    assert row.trace["query_variant"] == "chinese_keywords"
    assert row.snippet == "连接 方式"
    assert seen == ["有线网络 无线网络 区别"]


def test_encyclopedia_accepts_only_matching_resolved_articles(monkeypatch):
    url = "https://baike.so.com/doc/123-9.html"
    query = "什么是多媒体教学"
    assert "baike360" in china.public_sources(query, None)
    assert "baike360" not in china.public_sources(query, "example.org")
    assert "baike360" not in china.public_sources("site:example.org " + query, None)

    class Response(io.BytesIO):
        def geturl(self):
            return url + "?from=123"

    def load():
        return china.search_public("baike360", query, limit=2, network_mode="auto")

    text = """<title>多媒体教学_360百科</title>
    <meta name="description" content="多媒体教学是使用多种媒体辅助教学的一种方式，具有多种表现形式。">
    <h1>混杂的展示文本</h1>"""
    monkeypatch.setattr(web, "_open_url_with_network", lambda *a, **kw: Response(text.encode()))
    row = load()[0]
    assert row.url == url and row.title == "多媒体教学"
    text = text.replace("多媒体教学", "互动课堂")
    assert not load()
    text = text.replace("互动课堂", "多媒体教学")
    url = "https://baike.so.com.example.org/doc/123-9.html"
    assert not load()


def test_short_circuit_breaker_only_for_auto_with_surviving_candidates(monkeypatch, tmp_path):
    monkeypatch.setenv("GUANLAN_TEST_ALLOW_BACKEND_HEALTH", "1")
    monkeypatch.setattr(web, "cache_dir", lambda: tmp_path)
    calls = []
    include_partial = True
    # Local retrieval bypasses the network stub and could itself satisfy the partial case.
    monkeypatch.setattr(china.zh_reference, "search", lambda *args: [])
    q = "花园的设计"

    def fetch(name, query, **kwargs):
        calls.append(name)
        if name == "bili_web" and include_partial:
            row = hit("花园", source=name)
            row.snippet = ""
            return [row], []
        if name == "duckduckgo":
            raise RuntimeError("network_unreachable")
        if name == "bing":
            return [hit(q, source=name)], []
        return [], []

    def run():
        return web.search_web(q, limit=80, trace=True, use_cache=False, recovery_mode="off")

    monkeypatch.setattr(web, "_search_backend_with_network", fetch)
    assert run() and calls.count("duckduckgo") == 1
    assert china.paused_fallbacks() == {"duckduckgo"}
    rows = run()
    assert calls.count("duckduckgo") == 1
    log = rows[0]["trace"]["backend_diagnostics"]
    assert web._duckduckgo_recovery_blocked_by_health(log)
    assert any(a.get("policy") == "zh_source_cooldown" for a in log)
    include_partial = False
    assert run() and calls.count("duckduckgo") == 2
    monkeypatch.setattr(
        web,
        "_search_backend_with_network",
        lambda name, query, **kw: (calls.append(name) or [hit(q, source=name)], []),
    )
    assert web.search_web(q, backend="duckduckgo", use_cache=False, recovery_mode="off")
    assert calls.count("duckduckgo") == 3
    marker = next(tmp_path.rglob("zh_auto_duckduckgo.blocked"))
    assert marker.stat().st_size == 0
    os.utime(marker, (time.time() - 121,) * 2)
    assert not china.paused_fallbacks()


def test_headline_mentions_subject_and_detail_even_for_a_long_question():
    query = "乐谱中的反复记号是什么意思"
    assert china._facets(query) == ["乐谱", "反复记号"]
    related = hit("乐谱中反复记号的用法", source="bili_web")
    related.snippet = ""
    partial = hit("舞蹈中的反复记号是什么意思")
    partial.snippet = "附乐谱中的反复记号说明"
    assert china._headline_fit(query, related.title, "") > china._headline_fit(
        query, partial.title, partial.snippet
    )
    assert china.topical_bonus(query, related) > china.topical_bonus(query, partial)
    prefixed = "公共建筑的钢筋和木材的区别"
    assert china._comparison_fit(prefixed, "公共建筑中木材与钢筋的区别", "") > 0
    assert china._comparison_fit(prefixed, "公共建筑常见的钢筋品种", "") < 0


def test_compact_query_only_for_short_title_index(monkeypatch):
    from urllib.parse import unquote_plus

    q = "在电脑上如何设置2个显示器"
    compact = "电脑 设置2个显示器"
    assert china._short_terms(q) == compact
    assert "不能" in china._short_terms("无线鼠标怎么不能连接电脑")
    for modifier in ["-干扰项 ", '"限定词" ', "filetype:pdf ", "site:example.org "]:
        assert china._short_terms(modifier + q) == modifier + q
    seen = []

    def response(request, **kwargs):
        seen.append(unquote_plus(request.full_url))
        return io.BytesIO(b"<html></html>")

    monkeypatch.setattr(web, "_open_url_with_network", response)
    for source in ["bili_web", "wenda360"]:
        china.search_public(source, q, limit=3, network_mode="auto")
    assert compact in seen[0] and q in seen[1]


@pytest.mark.parametrize(
    ("host", "suffix", "snippet", "should_stop"),
    [
        ("www.gov.cn", "实施方案", "文件正文", True),
        ("www.gov.cn.example.org", "实施方案", "文件正文", False),
        ("www.gov.cn", "年度简报", "文件正文", False),
        ("www.gov.cn", "实施方案", "", False),
    ],
)
def test_scoped_early_return_requires_domain_full_title_and_excerpt(
    monkeypatch, host, suffix, snippet, should_stop
):
    calls = []

    def fetch(name, query, **kwargs):
        calls.append(name)
        if name == "govcn":
            row = hit("关于发布公共文化场馆建设" + suffix + "的通知", host=host, source=name)
            row.snippet = snippet
            return [row], []
        return [], []

    monkeypatch.setattr(web, "_search_backend_with_network", fetch)
    rows = web.search_web(
        "公共文化场馆建设实施方案", site="gov.cn", trace=True, use_cache=False, recovery_mode="off"
    )
    assert "govcn" in calls
    assert ("yahoo_jp" not in calls) == should_stop
    if should_stop:
        assert rows and rows[0]["url"].startswith("https://www.gov.cn/")


def test_toutiao_desktop_uses_only_header_links_and_excludes_ads_and_video():
    href = jump("https://example.org/story")
    outside = jump("https://example.org/other")
    page = f"""<div class="cs-card extra"><a href="{outside}">无关</a>
    <div class="cs-header cs-text"><span><a href="{href}">通行指南</a></span></div>
    <div class="cs-text">周末请从北侧入口进入展馆。</div></div>"""
    (row,) = parse_page(page, "toutiao")
    assert (row.url, row.snippet) == ("https://example.org/story", "周末请从北侧入口进入展馆。")
    for marker in (
        '<i class="other ad-label"></i>',
        "<i data-video-id></i>",
        "<video></video>",
        '<span class="cs-video"></span>',
    ):
        assert not parse_page(page.replace("周末", marker + "周末"), "toutiao")


def test_skipping_a_paused_source_does_not_renew_health_markers(monkeypatch, tmp_path):
    monkeypatch.setattr(web, "_backend_health_persistence_enabled", lambda: True)
    monkeypatch.setattr(web, "cache_dir", lambda: tmp_path)
    calls = []

    def fetch(name, query, **kwargs):
        calls.append(name)
        if name == "so360":
            raise RuntimeError("source_cooldown: paused")
        return [], []

    monkeypatch.setattr(web, "_search_backend_with_network", fetch)
    web.search_web("花园的设计", limit=80, trace=True, use_cache=False, recovery_mode="off")
    assert "so360" in calls
    assert not china._blocked("so360")
    assert "so360" not in china.paused_fallbacks()
