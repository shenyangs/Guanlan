"""Deterministic Chinese relevance and source routing tests, with no network."""

import io
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from guanlan.source_seeds import public_service_seeds
from guanlan.web import _impl as web
from guanlan.web import china
from guanlan.web.search_types import SearchResult


def result(title, snippet="", source="bing", url="https://example.org/"):
    return SearchResult(title, url, snippet, source=source, rank=1)


def test_public_routes_do_not_require_or_spend_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.delenv("GUANLAN_ANYSEARCH_AUTO", raising=False)
    monkeypatch.setenv("ANYSEARCH_API_KEY", "test-only-unused")
    order = web.backend_order("auto", "china", query="住房租赁政策")
    assert order[:14] == [
        "govcn",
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
        "so360",
    ]
    assert "anysearch" not in order
    assert china.public_sources("住房租赁政策", "example.org") == [
        "toutiao",
        "shenma",
        "quark",
        "yahoo_jp",
        "so360",
    ]
    assert not china.public_sources("open data", None)
    assert web.backend_order("bing", "china", query="住房租赁政策") == ["bing"]


def test_gov_title_query_rejects_foreign_hosts_and_weak_headings(monkeypatch):
    docs = [
        {
            "url": "https://www.gov.cn/a",
            "title": "关于<em>住房租赁</em>的通知",
            "pubtimeStr": "2025.06.02",
            "summary": "支持住房租赁",
        },
        {"url": "https://www.gov.cn/b", "title": "关于农业的通知", "summary": "住房租赁"},
        {"url": "https://gov.cn.example.org/c", "title": "住房租赁政策"},
    ]

    def respond(req, **kwargs):
        qs = parse_qs(urlsplit(req.full_url).query)
        assert qs["q"] == ["住房租赁"] and qs["searchfield"] == ["title"]
        return io.BytesIO(
            json.dumps({"searchVO": {"catMap": {"law": {"listVO": docs + docs}}}}).encode()
        )

    monkeypatch.setattr(web, "_open_url_with_network", respond)
    rows = china.search_public("govcn", "住房租赁 政策", limit=10, network_mode="current")
    assert [(r.title, r.published_at) for r in rows] == [("关于住房租赁的通知", "2025-06-02")]


def test_360_extracts_destinations_only_and_ignores_ads():
    rows = china._parse_so("""
        <li><h3 class="res-title"><a href="https://www.so.com/link?url=redirect"
        data-mdurl="https://example.org/a">江南<em>园林</em></a></h3><p class="res-desc">造园史</p></li>
        <li><h3 class="res-title"><a href="https://www.so.com/link">中转</a></h3></li>
        <li><h3 class="res-title"><a href="https://example.org/b">广告</a></h3><span class="ad-tag">推广</span></li>
        <li><h3 class="res-title"><a href="http://127.0.0.1/">非法</a></h3></li>
    """)
    assert [(r.title, r.url, r.snippet) for r in rows] == [
        ("江南园林", "https://example.org/a", "造园史")
    ]
    with pytest.raises(RuntimeError, match="captcha_or_verification"):
        web._raise_for_search_block("<title>访问异常页面</title>", "so360")


def test_tutorial_checks_actual_paragraphs(monkeypatch):
    documents = iter(
        [
            '<a href="errors.html#exceptions">异常</a><a href="classes.html">类</a>',
            '<section id="exceptions"><h2>异常</h2><p>异常处理包含 try。</p><p>无关</p></section>',
        ]
    )
    monkeypatch.setattr(
        web, "_open_url_with_network", lambda *a, **k: io.BytesIO(next(documents).encode())
    )
    rows = china.search_public("python_zh", "Python 异常 处理", limit=10, network_mode="current")
    assert (
        len(rows) == 1
        and rows[0].url == "https://docs.python.org/zh-cn/3/tutorial/errors.html#exceptions"
    )
    assert "try" in rows[0].snippet


def test_compact_recovery_preserves_sites_and_quotes():
    q = "南京 明城墙 历史"
    weak = result("南京城市门户", "南京南京南京")
    strong = result("明城墙历史", "南京")
    assert china.compact_variant(q, [weak]) == "南京明城墙历史"
    for text in [f"site:gov.cn {q}", f'"{q}"', q + " -旅游"]:
        assert not china.compact_variant(text, [weak])
    assert not china.compact_variant(q, [strong])
    assert china.filter_drift(q, [weak, strong]) == [strong]
    assert china.filter_drift(q, [weak]) == [weak]
    assert china.topical_bonus(q, strong) > china.topical_bonus(q, weak)


@pytest.mark.parametrize(
    "query",
    ["沈阳故宫 开放时间", "香港故宫 预约", "台北故宫 参观", "航班退票 高铁换乘", "汽车增值税"],
)
def test_no_incorrect_manual_seed(query):
    assert not public_service_seeds(query)


def test_site_filter_precedes_relevance_pruning(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))

    def batches(name, *a, **k):
        if name != "so360":
            return [], []
        return [
            result("杭州西湖十景", source=name, url="https://example.org/a"),
            result("西湖游览", "杭州", source=name, url="https://city.example.com/t"),
        ], []

    monkeypatch.setattr(web, "_search_backend_with_network", batches)
    rows = web.search_web(
        "杭州 西湖 十景", site="example.com", trace=True, use_cache=False, recovery_mode="off"
    )
    assert [r["url"] for r in rows] == ["https://city.example.com/t"]
    assert rows[0]["trace"]["backend_order"][0] == "toutiao"


def test_unsplit_chinese_query_and_definition(monkeypatch):
    weak = result("城市门户")
    assert china.compact_variant("城市博物馆开放时间", [weak]) == "城市博物馆 开放时间"
    assert not china.compact_variant("城市博物馆开放时间", [result("城市博物馆 开放时间")])
    assert china._subject("请问什么是植物园？") == "植物园"
    assert china._subject("城市园林有哪些") == "城市园林"
    assert china.public_sources("城市园林有哪些", "example.org") == [
        "toutiao",
        "shenma",
        "quark",
        "yahoo_jp",
        "so360",
    ]
    html = """<title>城市古典园林 - 维基百科</title><p>城市古典园林或称城市园林，
    其中有许多历史悠久的景点。<a class="mw-disambig">其他词条</a></p>"""
    monkeypatch.setattr(web, "_open_url_with_network", lambda *a, **kw: io.BytesIO(html.encode()))
    rows = china.search_public("wiki_zh", "城市园林有哪些", limit=5, network_mode="current")
    assert rows[0].title == "城市古典园林"
    assert not china.search_public("wiki_zh", "什么是植物园", limit=5, network_mode="current")


def test_public_prefetch_respects_route_and_pool():
    order = ["so360", "baidu", "bing", "duckduckgo"]
    queries = china.search_queries(order, "案例", "案例 site:example.org", "site:example.org 案例")

    def fetch(name, q, **kwargs):
        if name == "baidu":
            raise ValueError("blocked")
        return q

    def request(first="so360", limit=80, remaining=80):
        return china.prefetch(
            order,
            queries,
            fetch,
            first=first,
            remaining=remaining,
            limit=limit,
            profile="china",
            network_mode="current",
        )

    jobs = request()
    assert list(jobs) == ["so360", "baidu"]
    assert jobs["so360"][0].result() == "site:example.org 案例"
    with pytest.raises(ValueError, match="blocked"):
        jobs["baidu"][0].result()
    assert list(request(first="bing")) == ["bing", "duckduckgo"]
    assert not request(limit=5)
    assert not request(remaining=20)
    order.append("anysearch")
    assert not request()


def test_service_query_ignores_question_words_and_rejects_unrelated_hits():
    wrong = result("如何办理打印预览", "办公技巧")
    right = result("居民居住证申领")
    q = "如何办理居民居住证？"
    assert china.compact_variant(q, [wrong]) == "居民居住证"
    assert not china.compact_variant(q, [right])
    assert not china.filter_drift(q, [wrong])
    assert china.filter_drift(q, [wrong, right]) == [right]
    assert not china.filter_drift("某某大学图书馆开放时间", [result("某某市旅游网")])
    assert public_service_seeds("跨省异地就医备案")[0]["url"].startswith("https://www.nhsa.gov.cn/")
    assert not public_service_seeds("省内异地就医备案")


def test_exact_policy_beats_commentary():
    q = "关于发展数字经济的实施意见"
    assert china.topical_bonus(q, result(q)) > china.topical_bonus(q, result("解读" + q))


def test_campus_navigation_is_live_and_scoped(monkeypatch):
    from guanlan.explore import net

    calls = []
    pages = [
        '<a href="https://fake.org">图书馆</a><a href="http://lib.whu.edu.cn/">图书馆</a>',
        '<a href="https://whu.edu.cn.example.org/">开放时间</a><a href="/hours" title="开馆时间">8-20</a>',
    ]

    def fetch(url, **kwargs):
        calls.append(url)
        return url, pages.pop(0).encode(), "text/html"

    monkeypatch.setattr(net, "fetch", fetch)
    q = "武汉大学图书馆开放时间"
    assert china.public_sources(q, None)[0] == "campus_zh"
    assert "campus_zh" not in china.public_sources(q, "example.org")
    assert not china._campus_request("武汉大学和南京大学图书馆开放时间")
    assert china.search_public("campus_zh", q, limit=1, network_mode="proxy") == []
    results = china.search_public("campus_zh", q, limit=1, network_mode="current")
    assert calls == ["https://www.whu.edu.cn/", "https://lib.whu.edu.cn/"]
    assert results[0].url == "https://lib.whu.edu.cn/hours"


def test_factual_query_checks_text_and_rejects_drift(monkeypatch):
    q = "鄱阳湖的面积是多少"
    assert china._subject(q) == "鄱阳湖"
    assert not china.filter_drift(q, [result("其他城市的面积")])
    assert not china.filter_drift("观景台门票价格", [result("观景攻略")])
    page = "<title>鄱阳湖</title><p>鄱阳湖为位于江西省北部的一座大型淡水湖泊。</p>"
    monkeypatch.setattr(web, "_open_url_with_network", lambda *a, **kw: io.BytesIO(page.encode()))
    assert not china.search_public("wiki_zh", q, limit=3, network_mode="current")
    page += "<p>水域面积随季节而变化。</p>"
    assert "面积" in china.search_public("wiki_zh", q, limit=3, network_mode="current")[0].snippet
    page = "<title>传统节日</title><p>中國的傳統節日包含春節、元宵節和中秋節等。</p>"
    assert china.search_public("wiki_zh", "中国传统节日有哪些", limit=2, network_mode="current")
    page = page.replace("中國", "其它地方")
    assert not china.search_public("wiki_zh", "中国传统节日有哪些", limit=2, network_mode="current")
