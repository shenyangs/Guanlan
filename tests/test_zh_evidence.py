"""Synthetic fixtures for zero-configuration evidence and locality. No live URLs needed."""

import gzip
import json
import time

import pytest

from guanlan.explore import documents, net
from guanlan.web import _impl as web
from guanlan.web import china
from guanlan.web import zh_evidence as evidence
from guanlan.web import zh_local as local
from guanlan.web.search_types import SearchResult
from guanlan.web.zh_pages import parse_page


def test_only_attributable_answer_text():
    html = """<style>.bg, .mask {display: none !important}</style>
    <ul class="qa-list"><li class="item"><h3><a class="item__title" href="/q/313">
    东<span class="bg">隐</span>门</a></h3><div class="qa-i-bd">[最佳答案]乘坐
    <span style="font-size:0px">藏</span>环线到<span hidden>藏</span>东门下车即可。</div></li></ul>"""
    (row,) = parse_page(html, "wenda360")
    assert row.title == "东门"
    assert row.snippet.replace(" ", "") == "乘坐环线到东门下车即可。"
    assert row.trace["snippet_origin"] == "answer_excerpt"


def test_literal_description_by_id_no_expressions_or_label_repetition():
    def card(key):
        return f'<div class="bili-video-card__info--right"><a href="//www.bilibili.com/video/{key}/"><h3 class="bili-video-card__info--tit">冰川地貌</h3></a></div>'

    body = card("BV1234") + card("BV7890") + card("BV5555")
    body += """<script>window.__pinia={items:[{bvid:"BV7890",title:"冰川地貌",description:"冰川地貌 #地理#"},
    {bvid:"BV5555",title:"空",description:fetch("external")},
    {bvid:"BV1234",title:"地貌",description:"冰川的侵蚀会留下冰斗。记得三连！"}]}</script>"""
    a, b, c = parse_page(body, "bili_web")
    assert a.snippet == "冰川的侵蚀会留下冰斗。"
    assert a.trace["snippet_origin"] == "video_description"
    assert b.snippet == c.snippet == ""
    assert c.trace["snippet_origin"] == "title_only"


def test_mobile_public_destination_and_short_answer():
    def card(url, extra=""):
        return f'<div class="res-list mso" data-pcurl="{url}" {extra}><h3 class="res-title">车程</h3><div class="summary">约18分钟</div></div>'

    rows = parse_page(
        card("https://example.org/route")
        + card("http://127.0.0.1/")
        + card("https://example.org/advert", 'data-ad="1"'),
        "mobile360",
    )
    assert [(r.url, r.snippet) for r in rows] == [("https://example.org/route", "约18分钟")]


def test_enforce_expanded_byte_limit():
    data = gzip.compress(b"x" * 1024)
    assert evidence.unpack(data, 1024) == b"x" * 1024
    with pytest.raises(ValueError):
        evidence.unpack(data, 1023)
    with pytest.raises(ValueError):
        evidence.unpack(b"abc", 2)


def test_structured_sparse_body_both_readers():
    passage = "旅客请到服务台领取号码牌，沿着走廊向南进入等候区。" * 3
    raw = json.dumps(
        {"@type": "QAPage", "mainEntity": {"acceptedAnswer": {"@type": "Answer", "text": passage}}},
        ensure_ascii=False,
    )
    html = f'<html><head><title>指南</title><script type="application/ld+json">{raw}</script></head><body>加载中</body></html>'
    assert evidence.read_article(html) == passage
    assert passage in web._html_to_markdownish(html)
    assert passage in "\n".join(
        documents._html("https://example.com/", html.encode(), "text/html; charset=utf-8")["lines"]
    )
    assert not evidence.read_article(html.replace("指南", "安全验证"))
    assert evidence.prefer_article(html + "<table></table>", "表格") == "表格"


def test_body_excludes_recommendations_and_list_pages():
    text = "室内滑雪场开放时间请以当天公告为准，工作日开放到下午五点。" * 4
    html = f'<article><div class="post_body"><p>{text}</p><div class="recommend">其他推荐</div><span style="visibility:hidden">无效</span></div></article>'
    assert evidence.read_article(html) == text
    assert not evidence.read_article(html * 2)


def test_nested_geography_and_city_conflicts():
    q = "广东东莞居住证办理材料"
    info = local.analyze(q)
    assert local.mismatch(info, "广东珠海居住证办理材料", "")
    assert not local.mismatch(info, "广东省居住证办理指南", "")
    assert not local.mismatch(local.analyze("广东居住证办理"), "东莞居住证办理指南", "")
    assert not local.analyze("大同小异是什么意思")
    assert (
        china.filter_drift(q, [SearchResult("广东珠海居住证办理材料", "https://example.org/")])
        == []
    )
    assert "mobile360" in china.public_sources(q, None)
    assert "mobile360" not in china.public_sources(q, "example.org")
    assert "mobile360" not in china.public_sources("site:example.org " + q, None)


def test_route_direction_duration_and_exact_line():
    q = "从宁波到温州坐高铁要多久"
    info = local.analyze(q)
    assert info.route == ("宁波", "温州")
    assert local.keywords(q, info) == "宁波 温州 高铁 时间"
    correct = local.local_fit(info, "宁波到温州高铁", "车程为90分钟")
    assert correct > local.local_fit(info, "温州到宁波高铁", "车程为90分钟")
    assert correct > local.local_fit(info, "宁波到温州高铁", "票价一览")
    q = "石家庄地铁3号线末班车几点"
    info = local.analyze(q)
    assert "3号线" in china._facets(q)
    assert local.local_fit(info, "石家庄3号线首末班时间", "") > local.local_fit(
        info, "石家庄13号线首末班时间", ""
    )


def test_one_public_page_bounded_and_verbatim(monkeypatch):
    title = "市民卡办理材料"
    paragraph = "办理市民卡需要哪些材料？市民卡办理材料包括身份证原件和照片，办理人应前往服务中心，按顺序提交材料。"
    html = '<div class="post_body">' + paragraph * 5 + "</div>"
    calls = []

    def fetch(url, **kw):
        assert kw["allow_redirects"] is False and 0 < kw["timeout"] <= 0.42
        calls.append(url)
        return url, html.encode(), "text/html; charset=utf-8"

    monkeypatch.setattr(net, "fetch", fetch)
    urls = [
        "https://a.gov.cn.evil.org/doc.html",
        "https://www.163.com/x.html?q=one",
        "https://k.sina.com.cn/x.html",
        "https://www.163.com/next.html",
    ]
    rows = [SearchResult(title, url, "了解详情") for url in urls]
    china._enrich(title, rows, time.monotonic() - 1)
    assert calls == []
    china._enrich(title, rows, time.monotonic() + 1)
    assert calls == [urls[2]]
    assert rows[2].trace["snippet_origin"] == "page_body"
    assert rows[2].snippet in paragraph * 5 and "身份证原件" in rows[2].snippet

    def fail(*args, **kwargs):
        raise TimeoutError

    monkeypatch.setattr(net, "fetch", fail)
    china._enrich(title, rows[-1:], time.monotonic() + 1)
    assert rows[-1].snippet == "了解详情"


def test_local_policy_defers_when_only_a_mode_or_reverse_matches():
    info = local.analyze("从福州站坐地铁几号线到体育中心")
    assert info.route == ("福州站", "体育中心")
    assert not local.covers_local(info, "福州站到体育中心地铁", "坐车攻略")
    assert not local.covers_local(info, "体育中心→福州站", "地铁2号线")
    assert local.covers_local(info, "体育中心至福州站往返", "地铁2号线")
    assert local.covers_local(info, "福州站到体育中心", "换乘地铁2号线")
    assert not local.covers_local(local.analyze("合肥年检"), "年检", "办理指南")
    assert local.covers_local(local.analyze("合肥年检"), "合肥年检", "办理指南")


def test_local_fast_pool_keeps_a_full_index_and_its_cooldown(monkeypatch):
    q = "南昌地铁末班车"
    down = set()
    monkeypatch.setattr(china, "_blocked", lambda name, **opts: name in down)
    order = china.public_sources(q, None)
    assert order.index("so360") < order.index("yahoo_jp")
    down.update({"toutiao", "shenma"})
    order = china.public_sources("新手学习素描", None)
    assert order.index("so360") < order.index("yahoo_jp")
    down.add("auto_so360")
    order = china.public_sources(q, None)
    assert order.index("so360") > order.index("yahoo_jp")
    assert "mobile360" not in china.public_sources(q, "example.org")


def test_placeholder_does_not_hide_other_answers_but_challenges_do(monkeypatch):
    import io

    marks = set()

    def blocked(name, *, record=False, ttl=600):
        if record:
            marks.add((name, ttl))
        return (name, 600) in marks

    monkeypatch.setattr(china, "_blocked", blocked)
    pages = iter(
        [
            "<title>问答服务升级</title>",
            """<ul class="qa-list"><li class="item"><h3><a class="item__title" href="/q/123">月食的成因</a></h3>
        <div class="qa-i-bd">月食发生时地球挡住了太阳光。</div></li></ul>""",
            "<title>安全验证</title>",
        ]
    )
    monkeypatch.setattr(
        web,
        "_open_url_with_network",
        lambda *a, **kw: io.BytesIO(next(pages).encode()),
    )
    assert not china.search_public("wenda360", "日食", limit=5, network_mode="current")
    assert not marks
    (answer,) = china.search_public("wenda360", "月食的成因", limit=5, network_mode="current")
    assert "地球挡住" in answer.snippet
    with pytest.raises(RuntimeError, match="captcha_or_verification"):
        china.search_public("wenda360", "潮汐", limit=5, network_mode="current")
    assert marks == {("wenda360", 600)}
    with pytest.raises(RuntimeError, match="source_cooldown"):
        china.search_public("wenda360", "日食", limit=5, network_mode="current")


def test_time_budget_isolated_to_automatic_fallback_workers():
    order = ["quark", "so360", "bing", "duckduckgo"]

    def run(query):
        return china.prefetch(
            order,
            {s: query for s in order},
            lambda *a, **kw: china.fallback_timeout(8),
            first="bing",
            remaining=10,
            limit=80,
            network_mode="auto",
            profile="china",
        )

    assert 0 < run("日食现象")["bing"][0].result() <= 1.0
    assert run("site:example.org 日食现象")["bing"][0].result() == 8
    assert china.fallback_timeout(8) == 8


def test_answer_body_does_not_mix_related_questions():
    html = '<main id="content"><div>全部回答</div><h3 class="whitespace-pre-line">答复一</h3><h3 class="whitespace-pre-line">答复二</h3><div>相关问题</div></main>'
    assert evidence.read_article(html) == "答复一"
    assert china._article_target("https://you.ctrip.com/asks/city23/12345.html")
    assert not china._article_target("https://you.ctrip.com/users/12345.html")


def test_numbered_lines_in_different_writing_systems():
    query = "成都地铁十八号线首班车几点"
    place = local.analyze(query)
    assert place and place.lines == ("18号线",)
    assert "18号线" in china._facets(query)
    assert local.covers_local(place, "成都地铁18号线首班车", "06:30发车")
    assert not local.covers_local(place, "成都地铁8号线首班车", "06:30发车")
    assert (
        local.normalize_lines("十号线 二十号线 第三十一号线 一路") == "10号线 20号线 第31号线 一路"
    )


def test_flight_question_uses_only_the_current_unambiguous_public_answer():
    title = "临时借阅证在哪里补办"
    body = "借阅证遗失后先到服务台挂失，带好有效证件和登记表，在二楼办证窗口领取新卡。请在工作日的开放时间内办理。"
    answer = {"answerId": "8", "content": body}
    question = {"questionId": "13", "title": title, "answers": [answer]}

    def render(props, head="title"):
        metadata = [["$", head, None, {"children": title}], None]
        record = "J9:" + json.dumps([metadata, ["$", "@a", None, props]]) + "\n"
        return f"<title>{title}</title>" + "".join(
            f"<script>self.__next_f.push({json.dumps([1, part])})</script>"
            for part in (record[:75], record[75:])
        )

    raw = render(question)
    assert evidence.article_evidence(raw) == (body, "page_body")
    assert body in web._html_to_markdownish(raw)
    assert body in documents._html("https://example.org/", raw.encode(), "text/html")["lines"]
    accepted = dict(answer, isAccepted=True)
    other = dict(answer, answerId="7", content="其他回答" * 30)
    assert evidence.read_article(render(dict(question, answers=[other, accepted]))) == body
    for answers in (
        [other, answer],
        [accepted, accepted],
        [dict(answer, questionId="17")],
        [dict(answer, isPaid=True)],
        [dict(answer, isPrivate=True)],
        [dict(answer, content=body + "登录后查看全文")],
        [dict(answer, content={"text": body})],
        [answer] * 24 + [accepted],
        [{"content": body}],
    ):
        assert not evidence.read_article(render(dict(question, answers=answers)))
    assert not evidence.read_article(render(dict(question, needLogin=True)))
    assert not evidence.read_article(render(dict(question, title="另外一座城市的问题")))
    assert not evidence.read_article(render({"relatedQuestions": [question]}))
    assert not evidence.read_article(render(question, "aside"))


def test_embedded_body_isolates_visible_text_and_matches_main():
    title = "城市绿道开放公告"
    body = "滨河绿道将于本周五重新开放，骑行人员请按现场标线通行，遇雨天路滑时请下车推行，注意避让行人。"
    fragment = f"<p>{body}</p><div hidden>测试文案</div><aside>其他内容</aside>"
    article = {"@type": "NewsArticle", "headline": title, "articleBody": fragment}
    state = f'<script type="application/ld+json">{json.dumps(article)}</script>'
    raw = f"<title>{title}</title>{state}<main>下载客户端<p>{body}</p>网站备案信息</main>"
    assert evidence.article_evidence(raw) == (body, "page_body")
    restricted = {"title": title, "originContent": {"text": body, "isLocked": True}}
    assert not evidence.read_article(
        f"<title>{title}</title><script>window.DATA = {json.dumps(restricted)}</script>"
    )


def test_json_ld_does_not_pick_the_longest_related_story():
    title = "湿地步道调整公告"
    body = "本周施工期间请从东侧入口进入保护区，沿指引牌绕行，原木栈道暂时关闭，恢复时间以管理处现场通知为准。"
    story = {"@type": "NewsArticle", "headline": title, "articleBody": body}
    other = dict(story, headline="其他城市的新闻", articleBody="推荐文章" * 35)

    def render(*entries):
        state = json.dumps({"@graph": entries})
        return f'<title>{title}</title><script type="application/ld+json">{state}</script>'

    assert evidence.read_article(render(other, story)) == body
    assert not evidence.read_article(render(other))
    assert not evidence.read_article(render(story, dict(other, headline=title)))


def test_news_body_keeps_layout_and_drops_embedded_navigation():
    body = "本周六起，东门临时停车场关闭，访客请从南侧大门进入。"
    page = f"""<article id="mp-editor"><p>{body}<a id="backsohucom">
    <span>返回首页</span></a></p><div data-ad><p>广告</p></div>
    <table><tr><td>东门</td><td>施工</td></tr></table><p>{body}</p></article>"""
    assert evidence.article_evidence(page) == (f"{body}\n东门 施工\n{body}", "page_body")
    article = f'<div class="post_body post_body">{body * 2}</div>'
    assert evidence.read_article(article) == body * 2
    assert not evidence.read_article(article + article)
    combined = f'<div class="articleN k-conWord">{body * 2}</div>'
    assert evidence.read_article(combined + article.replace("post_body", "extra")) == body * 2


@pytest.mark.parametrize(
    "gate",
    (
        '<div class="popup paywall"></div>',
        '<div id="paywall"></div>',
        '<div data-paywall="true"></div>',
        '<form action="/captcha/start"></form>',
        '<input name="captcha">',
        "订阅后阅读完整内容",
    ),
)
def test_news_checks_access_outside_article_before_extracting(gate):
    text = "校园公共区域使用说明，请提前登记并在入口处出示证件。" * 3
    raw = f'<meta name="description" content="{text}"><div class="post_body">{text}</div>'
    assert evidence.article_evidence(raw + gate) == ("", "")


def test_public_question_description_is_not_a_body_or_repeated_heading():
    title = "校园开学期间访客需要提前预约吗"
    answer = "开学期间可以通过校务平台提交来访登记，审批完成后在门岗出示登记凭证。"
    page = f"""<title>{title}_360问答</title><meta name="description" content="{title} {answer}">
    <div class="answer-content"><div></div></div>"""
    assert evidence.article_evidence(page) == (answer, "page_description")
    assert evidence.article_evidence(page.replace(answer, "")) == ("", "")
