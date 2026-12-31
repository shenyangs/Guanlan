"""Deterministic examples of public result pages and route evidence, without a live service."""

import gzip
import io
import json
from urllib.parse import urlencode

import pytest
from bs4 import BeautifulSoup

from guanlan.web import china, zh_evidence, zh_local, zh_pages, zh_transit

TITLE = "山地步道修缮进展"
PROSE = (
    "北侧步道完成了护栏修复，沿线补种的树木开始发芽。南侧步道要等排水改造完成后，才会向公众开放。"
    * 2
)

PREVIEW = PROSE.replace("。", "。 ").strip()


def test_desktop_card_unwraps_only_public_final_urls():
    def card(target, extra=""):
        link = "https://sou.toutiao.com/search/jump?" + urlencode({"url": target})
        href = "/search/jump?" + urlencode({"url": link})
        return (
            f'<div class="cs-card">{extra}<div class="cs-header">'
            f'<a href="{href}">{TITLE}</a></div><div class="cs-text">{PROSE}</div></div>'
        )

    url = "https://www.toutiao.com/a73610300453/"
    page = (
        card("https://127.0.0.1/abc")
        + card("https://sou.toutiao.com/search?foo")
        + card(url, "<video></video>")
        + card(url + "?source=search")
        + card(url)
        + card("https://example.org/a", '<div class="ad-label">广告</div>')
    )
    rows = zh_pages.parse_page(page, "toutiao")
    assert [(r.title, r.url, r.snippet) for r in rows] == [(TITLE, url, PREVIEW)]


def test_text_index_rejects_video_ads_offsite_and_duplicate():
    url = "https://news.sina.com.cn/a1.shtml"
    item = dict(docType="news", title=f"<em>{TITLE}</em>", url=url, searchSummary=PROSE)
    page = json.dumps(
        {
            "data": {
                "list": [
                    item | {"url": "https://news.sina.com.cn.example.org/1.shtml"},
                    item | {"url": "https://video.sina.com.cn/v.html"},
                    item | {"docType": "video"},
                    item | {"isAd": True},
                    item | {"url": url + "?via=x"},
                    item,
                ]
            }
        }
    )
    rows = zh_pages.parse_page(page, "sina_news")
    assert [(r.title, r.url, r.snippet) for r in rows] == [(TITLE, url, PREVIEW)]


def test_tech_and_newspaper_index():
    post = dict(
        type="blog", title=TITLE, url="https://blog.csdn.net/a/article/details/286", digest=PROSE
    )
    rows = zh_pages.parse_page(
        json.dumps({"result_vos": [post | {"vip_view_auth": 1}]}), "csdn_web"
    )
    assert not rows
    assert zh_pages.parse_page(json.dumps({"result_vos": [post]}), "csdn_web")[0].snippet == PREVIEW
    card = (
        f'<div class="keyword_new"><h3><a href="https://www.163.com/x.html">{TITLE}</a></h3></div>'
    )
    assert zh_pages.parse_page(card, "netease_web")[0].snippet == ""
    card = (
        f'<div class="tright"><h3 class="tit"><a lanmu1="https://news.cctv.com/x.shtml" '
        f'lanmu3="web_normal">{TITLE}</a></h3><p class="bre">{PROSE}</p></div>'
    )
    assert zh_pages.parse_page(card, "cctv_web")[0].snippet == PREVIEW
    assert not zh_pages.parse_page(card.replace("web_normal", "video"), "cctv_web")


def _shell(data, assignment=False):
    raw = json.dumps({"props": {"pageProps": data}})
    script = f'<script id="__NEXT_DATA__" type="application/json">{raw}</script>'
    if assignment:
        script = f"<script>window.__INITIAL_STATE__ = {raw};</script>"
    return f"<title>{TITLE} - 城市日报</title><main>加载中</main>" + script


@pytest.mark.parametrize("assignment", [False, True])
def test_article_hydration_is_current_page_only(assignment):
    item = dict(title=TITLE, content=f'<p>{PROSE}</p><div class="related">推荐阅读</div>')
    page = _shell({"detailData": {"contentDetail": item}}, assignment)
    assert zh_evidence.article_evidence(page) == (PROSE, "page_body")
    assert zh_evidence.prefer_article(page, "加载中") == PROSE
    for data in [
        {"related": [item]},
        {"comments": item},
        {"data": [item]},
        {"article": item | {"title": "山林消防作业安全"}},
        {"article": item | {"isPaid": True}},
        {"article": item, "isAccessibleForFree": False},
    ]:
        assert not zh_evidence.read_article(_shell(data, assignment))
    assert not zh_evidence.read_article(page + '<div class="paywall">需购买</div>')
    assert not zh_evidence.read_article(
        _shell({"article": item}, True).replace(";</script>", ";f()</script>")
    )
    huge = _shell({"article": item, "other": " " * 860000})
    assert not zh_evidence.structured_body(BeautifulSoup(huge, "html.parser"))


def test_description_is_distinct_from_body():
    raw = f'<title>{TITLE}</title><meta property="og:description" content="{PROSE}"><main>加载中</main>'
    assert zh_evidence.article_evidence(raw) == (PREVIEW, "page_description")
    assert not zh_evidence.read_article(raw)
    assert zh_evidence.article_evidence('<div class="paywall"></div>' + raw) == ("", "")


def test_stream_limits_include_expanded_bytes_and_deadline(monkeypatch):
    raw = gzip.compress(b"word" * 200)

    class Tiny(io.BytesIO):
        def read1(self, n):
            return self.read(1)

    monkeypatch.setattr(china.time, "monotonic", lambda: 1.0)
    assert china._read_index(Tiny(raw), "sina_news", 3.0, 800) == b"word" * 200
    with pytest.raises(ValueError):
        china._read_index(Tiny(raw), "sina_news", 3.0, 799)
    with pytest.raises(ValueError):
        china._read_index(Tiny(raw[:-5]), "sina_news", 3.0, 800)
    clock = iter([1.0, 2.0, 3.0])
    monkeypatch.setattr(china.time, "monotonic", lambda: next(clock))
    with pytest.raises(TimeoutError):
        china._read_index(Tiny(raw), "sina_news", 3.0, 800)


def test_station_ids_and_direction():
    def line(name, *stations):
        return dict(ln=name, su="1", st=[dict(n=n, poiid=id_, su="1") for n, id_ in stations])

    q = "从宁波站到东门口怎么坐地铁"
    local = zh_local.analyze(q)
    assert local and local.route == ("宁波站", "东门口")
    assert zh_transit.indexes(q, local) == ["amap_metro"]
    first = line("2号线", ("宁波火车站", "a"), ("鼓楼", "b"))

    def network(uid):
        last = line("1号线", ("鼓楼", uid), ("东门口", "c"))
        return zh_transit._metro(local, "宁波", [first, last], "https://map.amap.com/route")

    assert not network("other")
    route = network("b")[0]
    assert "鼓楼换乘1号线" in route.snippet
    assert route.trace["snippet_origin"] == "route_derived"
    assert not zh_transit.indexes(q + "票价多少钱", local)
    assert zh_local.mismatch(local, "东门口坐地铁到宁波站", "另见宁波站到东门口")
    assert not zh_local.mismatch(local, "东门口到宁波站往返", "")
    assert zh_local.mismatch(zh_local.analyze("杭州地铁三号线末班车"), "杭州地铁13号线末班车", "")


def test_schedule_table_needs_both_stations_in_order():
    q = "杭州到乌镇大巴"
    local = zh_local.analyze(q)
    assert local
    page = (
        '<title>杭州到乌镇大巴</title><article class="bus-list"><li class="bus-list-li">'
        '<b class="time">08:30</b><b class="from-station">杭州客运中心</b>'
        '<b class="to-station">乌镇汽车站</b><b class="price">35元</b></li></article>'
    )
    assert "08:30" in zh_transit.search("ctrip_bus", q, local, lambda _: page)[0].snippet
    assert not zh_transit.search(
        "ctrip_bus", q, local, lambda _: page.replace("乌镇汽车站", "南站")
    )
    q = "杭州到上海高铁"
    local = zh_local.analyze(q)
    assert local
    page = (
        '<h1>杭州去上海高鐵</h1><table class="train-list-table"><tr><td>5月4日</td></tr>'
        "<tr><td>09:50 杭州東 10:55 上海虹橋 直達 G1234</td></tr></table>"
    )
    row = zh_transit.search("trip_rail", q, local, lambda _: page)[0]
    assert "杭州东" in row.snippet and row.trace["snippet_origin"] == "schedule_table"
    assert not zh_transit.search(
        "trip_rail", q, local, lambda _: page.replace("杭州東", "上海").replace("上海虹橋", "杭州")
    )
    assert not zh_transit.search("trip_rail", q, local, lambda _: page.replace("G1234", "K127"))


def test_index_routing_keeps_site_scope_and_numeric_constraints():
    q = "杭州地铁2号线首班车时间"
    assert not set(china.public_sources(q, "example.org")) & {
        "netease_web",
        "cctv_web",
        "sina_news",
        "amap_metro",
    }
    assert "amap_metro" not in china.public_sources(q, None)
    assert "2号线" in china._index_terms(q, "sina_news", zh_local.analyze(q))
    assert "csdn_web" in china.public_sources("表格函数怎么用", None)


@pytest.mark.parametrize(
    "tail", ["有直达大巴吗", "最早一班车几点发", "末班动车几点开", "坐哪路公交", "公共交通怎么走"]
)
def test_route_endpoint_excludes_travel_questions(tail):
    assert zh_local.analyze("从苏州到无锡" + tail).route == ("苏州", "无锡")
    assert zh_local.analyze("火车站到商业步行街怎么坐车").route == ("火车站", "商业步行街")


def test_public_bus_state_binds_both_cities_and_day():
    q = "南京到扬州有直达大巴吗"
    local = zh_local.analyze(q)
    assert local
    trip = dict(
        fromDate="2026-02-28",
        fromTime="09:03",
        fromStationName="客运南站",
        toStationName="客运东站",
        fromCityName="南京",
        toCityName="扬州",
        fullPrice=40,
    )

    def read(*rows):
        state = dict(fromCity="南京", toCity="扬州", list=rows)
        data = json.dumps({"props": {"pageProps": {"initialState": state}}})
        raw = '<title>南京到扬州大巴</title><script id="__NEXT_DATA__">' + data + "</script>"
        return zh_transit.search("ctrip_bus", q, local, lambda _: raw)

    other = dict(trip, toCityName="镇江", fromTime="10:30")
    assert not read(
        other,
        dict(trip, fromTime="25:00"),
        dict(trip, fromDate="2026-02-30"),
        dict(trip, toStationName="<script>"),
        dict(trip, fromCityName="镇江"),
    )
    row = read(other, trip)[0]
    assert row.trace["schedule_format"] == "page_state"
    assert "2026-02-28 09:03" in row.snippet and "10:30" not in row.snippet


def test_article_data_is_json_bound_to_page_and_public():
    def extract(**fields):
        raw = {"title": TITLE, "originContent": {"text": f"<p>{PROSE}</p>"}, **fields}
        page = f"<title>{TITLE}</title><script>window.DATA = {json.dumps(raw)};</script>"
        return zh_evidence.article_evidence(page)

    assert extract() == (PROSE, "page_body")
    assert extract(article_is_pay=True) == ("", "")
    assert extract(payment_column_info_v1={"is_column_pay": True}) == ("", "")
    assert extract(title="另一个页面的标题") == ("", "")
    assert china._article_target("https://new.qq.com/rain/a/20220102ABCDEF")
    assert not china._article_target("https://new.qq.com/rain/a/20220102ABCDEF?src=1")


def test_public_index_preserves_only_its_own_visible_secondary_passage():
    url = "https://blog.csdn.net/abc/article/details/12345"
    post = dict(
        type="blog",
        url=url + "?ref=abc",
        title="收音机出现杂音",
        description="本文介绍收音机出现杂音的几种原因和处理方法，供大家参考。",
        body="收音机出现杂音可以先用干布擦净电池触点，然后再检查天线接口，排除接触不良引起的杂音。",
    )
    docs = [
        post,
        post | {"body": "其他页面" * 20},
        post | {"vip_view_auth": 1, "url": url + "9", "body": "会员" * 40},
    ]
    extra = {}
    (row,) = zh_pages.parse_page(json.dumps({"result_vos": docs}), "csdn_web", passages=extra)
    assert extra == {url: post["body"]}
    china._index_passages("收音机出现杂音怎么处理", [row], extra)
    assert "电池触点" in row.snippet
    assert row.trace["snippet_origin"] == "search_excerpt"
    assert "body_chars" not in row.trace


def test_index_body_does_not_replace_answer_with_unrelated_text():
    from guanlan.web.search_types import SearchResult

    row = SearchResult(
        "皮革鞋怎么保养",
        "https://example.org/a",
        "皮革鞋应先用软布清除鞋面灰尘，再用无色鞋油薄薄地擦一层，放在通风处晾干。",
        source="csdn_web",
    )
    copy = row.snippet
    china._index_passages(
        "皮革鞋怎么保养", [row], {row.url: "阳台栽种的植物需要搬到室内，控制温度和湿度。" * 15}
    )
    assert row.snippet == copy


@pytest.mark.parametrize(
    "body",
    [
        "给元素增加圆角时可使用 bode-adius 属性来设置半径，先选择元素再调整样式。",
        "标签的写法是 &;a&g;，请注意结束标签也必须对应，链接目标可以选用相对路径。",
        "盒子模型由 oe、paddig、bode、magi 共同组成，这里同时讨论 box-sizig 属性。",
    ],
)
def test_csdn_damaged_secondary_excerpt_never_replaces_digest(body):
    doc = {
        "type": "blog",
        "url": "https://blog.csdn.net/demo/article/details/179",
        "title": "网页布局和样式",
        "description": "使用 <em>border-radius</em> 设置圆角，支持给每个角指定不同的半径。",
        "body": body,
    }
    extra = {}
    (row,) = zh_pages.parse_page(json.dumps({"result_vos": [doc]}), "csdn_web", passages=extra)
    assert not extra
    assert "border-radius" in row.snippet


def test_csdn_only_body_preserves_good_code_and_drops_broken_entities():
    post = {
        "type": "blog",
        "url": "https://blog.csdn.net/demo/article/details/733",
        "title": "超链接",
    }
    for body, expected in [
        ("用 &lt;a&gt; 标签的 href 属性指定目标地址。", "用 <a> 标签的 href 属性指定目标地址。"),
        ("用 &;a&g; 标签的 hef 属性指定目标地址。", ""),
        ("尺寸为 5mm，" * 12, "尺寸为 5mm，" * 12),
    ]:
        (row,) = zh_pages.parse_page(
            json.dumps({"result_vos": [post | {"body": body}]}), "csdn_web"
        )
        assert row.snippet == expected
