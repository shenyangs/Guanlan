"""Chinese organic-result formats, scoped evidence and public timetable regressions."""

import json
from urllib.parse import urlencode

import pytest

from guanlan.search_quality import query_entity_terms
from guanlan.web import china, zh_evidence, zh_local, zh_transit
from guanlan.web.zh_pages import parse_page


def test_organic_links_keep_their_own_excerpt():
    url = "https://district.example.org/story"
    href = "//duckduckgo.com/l/?" + urlencode({"uddg": url})
    content = f"""<table><tr><td><a class="result-link" href="{href}">本地办证通知</a></td></tr>
    <tr><td class="result-snippet">办理时间为工作日上午九点至下午五点。</td></tr>
    <tr><td><a class="result-link" href="https://example.org/b">其他结果</a></td></tr>
    <tr data-ad><td><a class="result-link" href="https://example.org/c">广告</a></td></tr>
    <tr><td><a class="result-link" href="http://127.0.0.1">错误</a></td></tr></table>"""
    a, b = parse_page(content, "ddg_cn")
    assert a.url == url and "工作日" in a.snippet and not b.snippet
    with pytest.raises(RuntimeError, match="captcha"):
        parse_page("anomaly-modal" + content, "ddg_cn")
    content = f"""<div class="vrwrap"><h3><a href="{url}">开馆时间</a></h3>
    <p class="card_normal_result__summary_abc">每周三下午开放，节假日另行通知。</p></div>
    <div class="vrwrap"><h3><a href="/link?x=1">不透明跳转</a></h3></div>"""
    (row,) = parse_page(content, "sogou_web")
    assert row.url == url and "周三" in row.snippet


def test_news_js_fields_are_not_script_expressions():
    url = "https://www.chinanews.com.cn/gn/2024/a.shtml"
    row = {
        "title": ["城市<em>图书馆</em>调整开馆时间"],
        "url": url,
        "content_without_tag": "自下月起每周五延长开放到晚上九点。",
    }
    raw = "var docArr = " + json.dumps([row, dict(row, url=url.replace(".cn/", ".cn.fake/"))]) + ";"
    (actual,) = parse_page(raw, "chinanews")
    assert actual.url == url and "周五" in actual.snippet and "<em>" not in actual.title
    assert parse_page(raw + "other()", "chinanews") == []


TITLE = "公共服务中心办理说明"
BODY = "办理业务前应先登录网上服务大厅，进入相应栏目，确认个人信息。提交申请后请留意窗口通知，按要求带好相关材料到场。"


@pytest.mark.parametrize("encoding", ["nuxt", "flight", "encoded"])
def test_hydrated_article_must_match_title_and_be_public(encoding):
    def render(title, paid):
        data = {"article": {"title": title, "content": "<p>" + BODY + "</p>", "isPaid": paid}}
        if encoding == "nuxt":
            table = [
                ["ShallowReactive", 1],
                {"data": 2},
                {"article": 3},
                {"title": 4, "content": 5, "isPaid": 6},
                title,
                BODY,
                paid,
            ]
            scripts = (
                '<script id="__NUXT_DATA__" type="application/json">'
                + json.dumps(table)
                + "</script>"
            )
        elif encoding == "encoded":
            scripts = (
                "<script>window.__INITIAL_STATE__ = JSON.parse("
                + json.dumps(json.dumps(data))
                + ");</script>"
            )
        else:
            record = "b:" + json.dumps(["$", "c", None, data]) + "\n"
            scripts = "".join(
                "<script>self.__next_f.push(" + json.dumps([1, v]) + ");</script>"
                for v in (record[:50], record[50:])
            )
        return "<title>" + TITLE + "</title>" + scripts

    assert zh_evidence.prefer_article(render(TITLE, False), "加载中") == BODY
    assert zh_evidence.read_article(render(TITLE, True)) == ""
    assert zh_evidence.read_article(render("其他文章标题", False)) == ""


def test_invalid_nuxt_reference_and_paywall_are_ignored():
    raw = f'<title>{TITLE}</title><script id="__NUXT_DATA__">[{{"article":0}}]</script>'
    assert not zh_evidence.read_article(raw)
    private = {"@type": "NewsArticle", "articleBody": BODY, "isPaid": True}
    assert not zh_evidence.read_article(
        f'<script type="application/ld+json">{json.dumps(private)}</script>'
    )
    raw = f'<title>{TITLE}</title><div class="k-conWord articleN">{BODY}</div>'
    assert zh_evidence.read_article(raw) == BODY
    assert not zh_evidence.read_article(raw + '<div class="paywall"></div>')


def test_region_qualification_and_scope():
    q = "青岛市市南区图书馆如何补办借阅证"
    local = zh_local.analyze(q)
    assert local and local.district == "市南区"
    assert zh_local.mismatch(local, "青岛市市北区图书馆借阅证", "")
    assert not zh_local.mismatch(local, "青岛市市南区图书馆借阅证", "")
    assert "市民卡" in zh_local.keywords(
        "济南市民卡去哪里补办", zh_local.analyze("济南市民卡去哪里补办")
    )
    assert "青岛" in query_entity_terms(q)
    assert {"ddg_cn", "sogou_web", "chinanews"} <= set(china.public_sources(q, None))
    for site in ("example.org", "gov.cn"):
        assert not {"ddg_cn", "sogou_web", "chinanews"} & set(china.public_sources(q, site))
    assert "ddg_cn" not in china.public_sources("site:example.org " + q, None)
    assert zh_local.answer_fit(q, "打开服务号选择挂失，提交申请。") > zh_local.answer_fit(q, q)


def test_metro_tables_do_not_mix_stations_and_directions():
    q = "青岛地铁一号线台东站往西镇方向末班车几点"
    listing = '<h1>青岛地铁车站列表</h1><a href="/cities/qingdao/stations/taidong">台东</a>'
    card = """<title>台东站时刻表 - 青岛地铁</title><h1>台东</h1>
    <article class="city-timetable-card"><h3>1号线</h3>
    <table aria-label="西镇方向"><tbody><tr><th>节假日</th><td>
    <time datetime="06:03"></time><time data-service-day-offset="1" datetime="00:12"></time>
    </td></tr></tbody></table></article>"""
    local = zh_local.analyze(q)
    assert local and zh_transit.indexes(q, local) == ["metroman"]

    def timetable(content):
        return zh_transit.search(
            "metroman", q, local, lambda url: listing if url.endswith("/stations") else content
        )

    (row,) = timetable(card)
    assert "1号线西镇方向节假日首班06:03、末班次日00:12" in row.snippet
    assert row.trace["snippet_origin"] == "schedule_table"
    assert not timetable(card.replace("台东", "另一站"))
    assert not timetable(card.replace("1号线", "11号线"))
    assert not timetable(card.replace("00:12", "25:12"))


def test_shared_station_needs_same_id():
    def line(number, uid):
        return {"ln": number, "su": "1", "st": [{"n": "中间站", "poiid": uid, "su": "1"}]}

    local = zh_local.analyze("南京地铁一号线和二号线在哪换乘")
    assert local

    def route(uid):
        return zh_transit._metro(
            local, "南京", [line("1号线", "a"), line("2号线", uid)], "https://map.amap.com/"
        )

    assert not route("b")
    assert "中间站" in route("a")[0].snippet


def test_local_web_scheduling_and_backup(monkeypatch):
    down = set()
    monkeypatch.setattr(china, "_blocked", lambda name, **kw: name in down)
    q = "常州市民卡在哪里充值"
    order = china.public_sources(q, None)
    assert order.index("so360") < order.index("yahoo_jp")
    assert "ddg_cn" not in order
    down.add("auto_so360")
    assert "ddg_cn" in china.public_sources(q, None)
    assert "ddg_cn" not in china.public_sources(q, "city.example.org")
    down.clear()
    down.update(("shenma", "news360"))
    order = china.public_sources("烘干衣物为什么会产生静电", None)
    assert order.index("so360") < order.index("yahoo_jp")
    assert not china._subject("办理营业执照的流程有哪些")
    assert china._subject("大陆架的定义") == "大陆架"


def test_main_column_stream_ends_after_organic_cards():
    import io
    import time

    content = """<div id="main"><li><h3 class="res-title"><a href="https://abc.example.org/text">档案服务</a></h3>
    <div class="res-desc">提交申请，在线查询。</div></li></div>"""
    raw = (content + '<div id="side">' + content).encode()
    main = china._read_index(io.BytesIO(raw), "so360", time.monotonic() + 1, 10000)
    assert main == content.encode()
    (row,) = china._parse_so(main.decode())
    assert row.title == "档案服务" and "在线查询" in row.snippet
    assert china._read_index(io.BytesIO(raw), "other", time.monotonic() + 1, 10000) == raw


def test_county_scope_and_ambiguous_names():
    q = "德清县图书馆开放时间"
    local = zh_local.analyze(q)
    assert local and local.regions == ("湖州",) and local.district == "德清县"
    assert zh_local.discovery_terms(q, local).startswith("湖州 德清县 ")
    assert zh_local.covers_local(local, "德清县图书馆", "开放时间为周六上午")
    assert not zh_local.covers_local(local, "长兴县图书馆", "湖州市周六开放时间")
    q = "朝阳区居住证如何办理"
    local = zh_local.analyze(q)
    assert local and not local.regions and local.district == "朝阳区"
    assert zh_local.analyze("长春市" + q).regions == ("长春",)
    assert zh_local.mismatch(zh_local.analyze("北京" + q), "长春朝阳区办理指南", "")
    q = "昆山市民卡如何补办"
    assert "市民卡" in zh_local.keywords(q, zh_local.analyze(q))
    q = "青岛市南区政务服务中心在哪里"
    terms = zh_local.discovery_terms(q, zh_local.analyze(q))
    assert "办理地点" in terms and "路线" not in terms and "市南区" in terms


def test_segmented_article_and_visible_table_boundaries():
    def render(title, gated=False):
        blocks = [
            {"type": "paragraph", "text": BODY[:25]},
            {"type": "card", "text": "推荐文章"},
            {"type": "text", "text": BODY[25:], "isPaid": gated},
        ]
        state = {"article": {"title": title, "blocks": blocks}}
        return f'<title>{TITLE}</title><script id="__NEXT_DATA__" type="application/json">{json.dumps(state)}</script>'

    text = zh_evidence.read_article(render(TITLE))
    assert text.replace("\n", "") == BODY
    assert not zh_evidence.read_article(render(TITLE, True))
    assert not zh_evidence.read_article(render("无关文章"))
    html = f'<div class="TRS_UEDITOR"><p>{BODY}</p><table><tr><td>一楼</td><td>12:30</td></tr></table></div>'
    assert "一楼 12:30" in zh_evidence.read_article(html)


def test_city_rail_listing_still_requires_both_requested_stations():
    q = "杭州东站到上海虹桥站高铁"
    local = zh_local.analyze(q)
    urls = []

    def get(url):
        urls.append(url)
        return (
            '<h1>杭州去上海高鐵</h1><table class="train-list-table"><tr><td>5月4日</td></tr>'
            "<tr><td>09:50 杭州東 10:55 上海虹橋 直達 G1234</td></tr></table>"
        )

    (row,) = zh_transit.search("trip_rail", q, local, get)
    assert urls[0].endswith("/hangzhou-to-shanghai/") and "杭州东" in row.snippet
    assert not zh_transit.search("trip_rail", q, local, lambda url: get(url).replace("虹橋", "南"))


def test_article_failure_retries_once_on_a_different_host(monkeypatch):
    import time

    from guanlan.explore import net
    from guanlan.web.search_types import SearchResult

    reads = []

    def fail(url, **kw):
        reads.append(url)
        raise ValueError("HTTP 202")

    monkeypatch.setattr(net, "fetch", fail)
    monkeypatch.setattr(china, "_blocked", lambda *args, **kw: False)
    rows = [
        SearchResult(TITLE, "https://" + name + "/a.html", "摘要")
        for name in ["a.gov.cn", "a.gov.cn", "b.gov.cn", "c.gov.cn"]
    ]
    china._enrich(TITLE, rows, time.monotonic() + 1)
    assert reads == [rows[0].url, rows[2].url]
    assert all(r.snippet == "摘要" for r in rows)


def test_web_index_transient_timeout_recovers_before_rate_limit(monkeypatch, tmp_path):
    web = china._network()
    monkeypatch.setattr(web, "_backend_health_persistence_enabled", lambda: True)
    monkeypatch.setattr(web, "cache_dir", lambda: tmp_path)
    china.note_failure("so360", "network_unreachable")
    china.note_failure("bing", "network_unreachable")
    assert china.paused_fallbacks() == {"so360", "bing"}
    now = china.time.time()
    monkeypatch.setattr(china.time, "time", lambda: now + 21)
    assert china.paused_fallbacks() == {"bing"}
    china.note_failure("so360", "blocked")
    assert china._blocked("so360")
    monkeypatch.setattr(china.time, "time", lambda: now + 200)
    assert china._blocked("so360")


def test_local_service_over_generic_place_and_time():
    from guanlan.web.search_types import SearchResult

    q = "武汉市武昌区图书馆周末几点开放"
    assert "图书" in zh_local.service_terms(q)
    assert "武昌" not in zh_local.service_terms(q)
    a = SearchResult("武汉市武昌区图书馆", "https://x.example/a", "周末上午九点开放")
    b = SearchResult("武汉市武昌区购物街", "https://x.example/b", "周末上午九点开放")
    assert china.topical_bonus(q, a) > china.topical_bonus(q, b) + 4


def test_selector_priority_and_unique_combined_class():
    content = f'<main><div class="article-content">{"其他内容" * 24}</div><div class="content-box article-content">{BODY}</div></main>'
    assert zh_evidence.read_article(content) == BODY


def test_empty_pool_retries_isolated_failure_and_restores_short_outage(monkeypatch, tmp_path):
    import os
    import time

    web = china._network()
    monkeypatch.setattr(web, "_backend_health_persistence_enabled", lambda: True)
    monkeypatch.setattr(web, "cache_dir", lambda: tmp_path)
    china.note_failure("bing", "network_unreachable")
    assert not china.paused_fallbacks(empty=True)
    china.note_failure("duckduckgo", "network_unreachable")
    assert china.paused_fallbacks(empty=True) == {"bing", "duckduckgo"}
    for path in tmp_path.rglob("zh_auto_*.blocked"):
        os.utime(path, (time.time() - 21,) * 2)
    assert not china.paused_fallbacks(empty=True)
    assert china.paused_fallbacks() == {"bing", "duckduckgo"}


def test_preview_looks_for_the_requested_kind_of_answer():
    q = "说明书中第几章有校准流程"
    assert zh_local.answer_fit(q, "校准与维护的相关步骤可参阅手册第六章。") > 0
    assert not zh_local.answer_fit(q, "这本书介绍校准流程与维护技巧。")
    q = "眼镜上的HD是啥意思"
    assert zh_local.answer_fit(q, "镜腿上标注的HD代表高清晰度。") > 0
    assert not zh_local.answer_fit(q, "眼镜上的HD标记是啥意思呢？")


def test_sogou_embedded_originals_and_card_excerpts():
    content = """
    <div class="vrwrap"><div class="struct201102">
    <h3><a href="/link?url=opaque" linkurl="https://one.example/a">植物资料</a></h3>
    <div class="text-layout"><span class="space-txt">每年三月至五月开花，秋季结果。</span></div>
    </div><div class="r-sech ext_query" data-url="https://one.example/a">
    <a href="https://suggest.example/">推荐搜索</a></div></div>
    <div class="rb"><h3><a href="/link?url=other">生活百科</a></h3>
    <p class="star-wiki">家庭养护时应避免长期积水。</p>
    <div class="r-sech ext_query" data-url="https://two.example/b"></div></div>"""
    a, b = parse_page(content, "sogou_web")
    assert a.url == "https://one.example/a" and "秋季结果" in a.snippet
    assert b.url == "https://two.example/b" and "长期积水" in b.snippet
    assert [a.rank, b.rank] == [1, 2]


@pytest.mark.parametrize(
    "extra",
    [
        '<div class="r-sech ext_query" data-url="https://else.example/"></div>',
        '<span class="ad-tag"></span>',
        '<div class="recommend"></div>',
        '<h3><a href="https://other.example/">另一条</a></h3>',
        "<video></video>",
    ],
)
def test_sogou_rejects_mixed_cards(extra):
    card = f"""<div class="vrwrap"><h3><a href="/link?url=x"
    linkurl="https://one.example/">文章</a></h3>{extra}</div>"""
    assert parse_page(card, "sogou_web") == []


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1/",
        "https://www.sogou.com/link?url=x",
        "https://example.org/video/2",
        "javascript:void(0)",
    ],
)
def test_sogou_footer_destination_checks(url):
    card = f"""<div class="vrwrap"><h3><a href="/link?url=x">文章</a></h3>
    <div class="r-sech ext_query" data-url="{url}"></div></div>"""
    assert parse_page(card, "sogou_web") == []


def test_sogou_requires_unambiguous_metadata_on_the_same_result():
    heading = '<h3><a href="/link?url=x">同卡片文章</a></h3>'
    footer = '<div class="r-sech ext_query" data-url="https://one.example/a"></div>'
    ambiguous = f'<div class="rb">{heading}{footer}{footer}</div>'
    suggested = '<div class="rb"><div class="r-sech ext_query" data-url="https://one.example/a">'
    assert parse_page(ambiguous + suggested + heading + "</div></div>", "sogou_web") == []
    direct = heading.replace("<a ", '<a linkurl="https://one.example/b" ')
    (result,) = parse_page(f'<div class="rb">{direct}</div>', "sogou_web")
    assert result.url == "https://one.example/b"


@pytest.mark.parametrize(
    "q",
    [
        "徒步鞋表面有泥怎么清洁",
        "登山杖怎么选长度",
        "骑行时如何调整姿势",
        "衣服沾到果汁怎么去除污渍",
        "录音里怎么去掉杂音",
        "国际象棋开局马怎么走",
    ],
)
def test_travel_homonyms_do_not_block_instructional_search(q):
    assert zh_local.analyze(q) is None


@pytest.mark.parametrize(
    "q",
    [
        "杭州徒步新手攻略",
        "从寺庙到缆车站徒步要多久",
        "怎么去油麻地",
        "徒步路线怎么走",
        "带登山杖能坐高铁吗",
        "登山装备店附近地铁怎么走",
        "北京骑行从东直门到天安门要多久",
    ],
)
def test_real_routes_and_baggage_still_reach_travel(q):
    local = zh_local.analyze(q)
    assert local and local.travel
