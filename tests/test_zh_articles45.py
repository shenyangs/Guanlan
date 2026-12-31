"""Exercise the exact index builder and reader with invented subjects and offline HTML."""

import json
import sqlite3
from contextlib import closing
from dataclasses import replace

import pytest

from guanlan.web import zh_articles as reader
from guanlan.web import zh_directory as catalog
from guanlan.web import zh_fresh as fresh
from guanlan.web.zh_directory import Entry
from scripts import build_zh_articles as builder

ROOT = "https://www.aihanfu.com/zhishi/zhizuo/"
SAMPLE = Entry(
    "https://www.aihanfu.com/wen/28/", "面料保养入门", "汉服", ROOT, "只在目录里出现的介绍"
)
PROSE = "绢纱绣片的收纳需要防潮。先用无酸纸包住绢纱绣片，然后平铺进干燥的盒子，不要悬挂或直接使用夹子。盒子放在通风阴凉的地方。"
PAGE = (
    f"<title>{SAMPLE.title}</title><div id='main_article'><div class='arc_body'>{PROSE}</div></div>"
)


def test_retrieve_from_postings_read_only_current_body(tmp_path, monkeypatch):
    path = tmp_path / "index.sqlite3"
    monkeypatch.setattr(reader, "_DATA", path)
    monkeypatch.setattr(fresh, "_path", lambda: tmp_path / "fresh.db")
    assert builder.extract(SAMPLE, PAGE) == PROSE
    assert builder.build([SAMPLE], path, bodies={SAMPLE.url: PROSE}) == 1
    assert PROSE.encode() not in path.read_bytes()
    assert SAMPLE.description.encode() not in path.read_bytes()
    with closing(sqlite3.connect(path)) as db:
        assert db.execute("SELECT body_chars FROM articles").fetchone() == (len(PROSE),)
        assert db.execute("SELECT n FROM terms WHERE term='绢纱'").fetchone() == (1,)
    q = "绢纱绣片怎么收纳"
    assert reader.candidates(q)[0].body_hits >= 2
    newer = PAGE.replace("无酸纸", "棉纸")
    monkeypatch.setattr(reader, "_get", lambda url, deadline: newer)
    result = reader.search(q, 2)
    assert result and "棉纸" in result[0].snippet and "无酸纸" not in result[0].snippet
    assert result[0].trace["snippet_origin"] == "page_body"
    assert result[0].url == SAMPLE.url
    with pytest.raises(FileExistsError):
        builder.build([SAMPLE], path)
    with pytest.raises(ValueError):
        builder.build([SAMPLE], tmp_path / "empty.db", bodies={"https://example.com": PROSE})


def test_posting_neighborhood_is_local_not_a_word_position_list():
    body = "梨花" + "春" * 700 + "落叶" + "雨" * 100 + "绢纱"
    bits = builder.locality(body)
    assert not bits["梨花"] & bits["落叶"]
    assert bits["落叶"] & bits["绢纱"]
    assert all(0 < value < 256 for value in bits.values())


def test_undeclared_paths_and_stale_or_hidden_content_are_rejected():
    listing = """
      <article><h3><a href='/wen/62/'>不同衬料的缝法</a></h3></article>
      <article><h3><a href='https://www.aihanfu.com.evil.org/wen/63/'>传统针法名称</a></h3></article>
      <article><h3><a href='/wen/52/?a=b'>面料制作方式</a></h3></article>
      <article><h3><a href='/wen/49/'>招聘小时工</a></h3></article>
    """
    assert [r.title for r in catalog.entries(ROOT, listing)] == ["不同衬料的缝法"]
    assert not catalog.article(SAMPLE, PAGE.replace(SAMPLE.title, "另一个完全不同的标题"))[0]
    assert not catalog.article(SAMPLE, PAGE.replace("class='arc_body'", "hidden class='arc_body'"))[
        0
    ]
    assert not catalog.article(replace(SAMPLE, topic="其他"), PAGE)[0]
    assert not catalog.article(replace(SAMPLE, parent="不存在的小标题"), PAGE)[0]
    assert not catalog.article(replace(SAMPLE, origin="https://www.zhuoyouku.com/rulebook"), PAGE)[
        0
    ]
    with pytest.raises(ValueError):
        reader._get("https://www.aihanfu.com/wen/28/?q=x", 10**9)


def test_multiple_lesson_sections_stay_separate():
    row = Entry(
        "https://www.cnfirst.net/html_new/1234567890123.html",
        "小班活动合集",
        "亲子游戏",
        "https://www.cnfirst.net/youeryuanxiaobanjiaoan/xiaobanyouxijiaoan/",
    )
    page = f"<title>{row.title}</title><div id='newsnr'><h3>小船接力</h3><p>{PROSE}</p><h3>折纸活动</h3><p>{PROSE.replace('绢纱', '棉布')}</p></div>"
    got = builder.extract(row, page)
    assert set(got) == {"小船接力", "折纸活动"}
    child = replace(row, title="折纸活动", parent=row.title)
    body = catalog.article(child, page)[0]
    assert "棉布" in body and "绢纱" not in body
    assert not catalog.article(replace(child, title="被撤下的旧活动"), page)[0]


def test_named_activity_prefers_concrete_rules_and_rechecks_them(tmp_path, monkeypatch):
    from guanlan.web import zh_structure as structure

    lesson = Entry(
        "https://www.cnfirst.net/html_new/1234567890123.html",
        "中班教案《小船接力》",
        "亲子游戏",
        "https://www.cnfirst.net/youeryuanxiaobanjiaoan/xiaobanyouxijiaoan/",
    )
    more = replace(lesson, url=lesson.url.replace("123.html", "124.html"))
    intro = "活动目标：喜欢参加小船接力游戏，能遵守游戏规则。\n玩法：今天我们要来做一个特别有趣的游戏，名字叫小船接力。"
    steps = (
        "规则：幼儿分成两组，排成两队。每队第一人把纸船交给下一位，"
        "依次传到队尾。最后一位举起小船，先举起来的一组获胜。"
    )
    text = intro + "\n" + steps + "\n活动反思：并非每个孩子都参与了本次活动。"
    path = tmp_path / "lessons.sqlite"
    monkeypatch.setattr(reader, "_DATA", path)
    builder.build([lesson, more], path, bodies={lesson.url: intro, more.url: text})
    for q in ("和小孩玩小船接力规则", "怎么陪孩子玩小船接力", "亲子活动里的小船接力是什么游戏"):
        assert structure.play_name(q) == "小船接力"
        first = reader.candidates(q)[0]
        assert first.entry.url == more.url
        result = reader._passage(q, first, "", text, "chapter", 0)
        assert result and result[1].snippet == steps and reader.actionable(q, result[1])
        stale = reader._passage(q, first, "", intro, "chapter", 0)
        assert not stale or not reader.actionable(q, stale[1])
    assert not structure.play_rules(intro)
    collection = "捡叶子\n准备：纸片\n" + steps.replace("纸船", "叶子") + "\n小船接力\n" + steps
    assert structure.play_rules(collection, name="小船接力") == steps
    assert not structure.play_rules(collection, name="彩虹伞")
    for q in (
        "亲子活动课程",
        "幼儿园游戏推荐",
        "陪三岁孩子玩小船接力",
        "亲子游戏小船接力怎么分组",
        "跟孩子玩小船接力不用道具怎么玩",
    ):
        assert not structure.play_name(q)


@pytest.mark.parametrize("large", [True, False])
def test_inline_related_and_terminal_headings_are_not_evidence(large):
    url = "https://xingfuzhuazhua.com/parrot-climbing-frames/"
    row = Entry(url, "异宠 · 攀爬支架与环境布置", "异宠", url)
    intro = "观察鸟活动的路线，选择足够牢靠的支架，留出安全空间，保持食物和水源清洁。" * 5
    page = (
        "<title>攀爬支架与环境布置</title><h1 class=entry-title>攀爬支架与环境布置</h1>"
        "<div class=entry-content><p>相关阅读</p>"
        "<p>同时阅读：<a href='/elsewhere'>温控器故障排查</a></p>"
        f"<p>{intro}</p><p>文中的延伸阅读说明应保留。</p>"
        "<ul><li>每天清洁。</li><li>推荐<a href='/other'>训练手册</a></li></ul>"
        "<aside><p>羽毛颜色</p></aside><h3>延伸阅读：</h3><p>冬季如何保暖</p></div>"
        + ("<!--" + "x" * 4800 + "-->" if large else "")
    )
    assert list(catalog.entries(url, page))[0].title == row.title
    text, method, _ = catalog.article(row, page)
    assert intro in text and "应保留" in text and "每天清洁" in text
    assert not any(k in text for k in ("故障", "训练", "颜色", "保暖"))
    assert method == "article_body"
    if large:
        assert catalog._single_block(row, page, catalog.site_for(url))[0] == text


def test_named_facility_dated_row_requires_exact_identity_and_current_headers():
    row = Entry(
        "https://wglj.gz.gov.cn/ggfw/whl/whcgylb/content/post_1000000.html",
        "某地公共文化设施目录",
        "广州公共文化设施",
        "https://wglj.gz.gov.cn/ggfw/whl/whcgylb/",
    )
    first = "<tr><td>广州市甲图书馆</td><td>甲区南路</td><td>每日八点开馆</td><td>其他</td></tr>"
    page = (
        f"<title>{row.title}</title><div class='listpage'>发布时间：2025-06-12<div class='content'>"
        "<table><tr><td>名称</td><td>地址</td><td>开放时间</td><td>备注</td></tr>"
        + first
        + "<tr><td>广州市乙图书馆</td><td>乙区北路</td><td>每日九点开馆</td><td>无关</td></tr></table></div></div>"
    )
    result = catalog.chapters(row, page)
    assert len(result) == 2
    child = replace(row, title="广州市甲图书馆", parent=row.title)
    body, origin, _ = catalog.article(child, page)
    assert origin == "table_row" and body == result[child.title]
    assert "八点" in body and "2025-06-12" in body
    assert "九点" not in body and "其他" not in body
    assert reader._venue("广州甲图书馆开馆时间", child.title)
    assert not reader._venue("广州市乙图书馆开馆时间", child.title)
    branch = child.title + "（城南馆）"
    assert reader._venue("广州甲图书馆城南馆周日开放吗", branch)
    assert not reader._venue("广州甲图书馆周日开放吗", branch)
    assert not reader._venue("广州甲图书馆城北馆周日开放吗", branch)
    assert child.title not in catalog.chapters(row, page.replace(first, first * 2))
    assert not catalog.chapters(row, page.replace("发布时间", "录入时间"))


def test_rulebook_sections_keep_context_and_edition():
    base = "https://www.zhuoyouku.com/rulebook"
    rows = list(
        catalog.entries(
            base,
            "<main><li><a href='/rulebook/rule_xy_20'><strong>南瓜棋</strong><span>2022版</span></a></li></main>",
        )
    )
    assert len(rows) == 1 and "2022版" in rows[0].title
    page = (
        f"<title>{rows[0].title}</title><article><div><h1>南瓜棋</h1><p>适合2-5人</p></div>"
        f"<section><div>结局规则。{PROSE}</div></section></article><aside>相关推荐</aside>"
    )
    body = builder.extract(rows[0], page)
    assert "2-5人" in body and "结局规则" in body and "相关推荐" not in body


def test_forum_state_only_approved_first_post():
    row = Entry(
        "https://wiki.vrast.cn/d/135", "游戏开局规则细节", "宝藏工坊", "https://wiki.vrast.cn/"
    )
    post = {
        "number": 1,
        "isApproved": True,
        "contentType": "comment",
        "renderFailed": False,
        "contentHtml": f"<p>{PROSE}</p>",
    }

    def page(extra=None, title=row.title):
        payload = {
            "apiDocument": {
                "data": {
                    "type": "discussions",
                    "attributes": {"title": title, "isApproved": True},
                    "relationships": {"posts": {"data": [{"id": "8", "type": "posts"}]}},
                },
                "included": [
                    {
                        "type": "posts",
                        "id": "9",
                        "attributes": dict(
                            post, number=2, contentHtml=PROSE.replace("绢纱", "冒名")
                        ),
                    },
                    {"type": "posts", "id": "8", "attributes": dict(post, **(extra or {}))},
                ],
            }
        }
        return f'<title>{row.title}</title><script id="flarum-json-payload" type="application/json">{json.dumps(payload, ensure_ascii=False)}</script>'

    body, origin, _ = catalog.article(row, page())
    assert origin == "article_state" and "绢纱" in body and "冒名" not in body
    for extra in [{"number": 3}, {"isApproved": False}, {"renderFailed": True}, {"isHidden": True}]:
        assert not catalog.article(row, page(extra))[0]
    assert not catalog.article(row, page(title="不相关的标题"))[0]


def test_no_cross_author_splice():
    row = Entry(
        "https://www.8264.com/wenda/789.html",
        "户外装备收纳办法",
        "户外装备",
        "https://www.8264.com/wenda/list-0-10000031-1.html",
    )
    part = "<div class='answerone'><div class='answer_r_box'><div class='editable_content bigyw'>{}</div></div></div>"
    page = (
        f"<title>{row.title}</title>"
        + part.format(PROSE)
        + part.format(PROSE.replace("绢纱", "丝绸"))
    )
    body, method, _ = catalog.article(row, page, query="绢纱怎么收纳")
    assert method == "single_answer"
    assert "绢纱" in body and "丝绸" not in body


def test_faq_uses_only_declared_section_and_revalidates_heading(tmp_path):
    url = "https://hetaobiaomei.com/faq/care?page=2"
    intro = "<main><h1>纸艺工作室答疑</h1>"
    other = "用竹片夹住纸面之后，再压到玻璃板下面。" * 4
    page = (
        intro
        + "<details><summary>怎么包好绣片？</summary>"
        + f"<p>{PROSE}</p><details><summary>补充</summary><p>注意保持干燥。</p></details></details>"
        + f"<details><summary>如何压平？</summary><p>{other}</p></details>"
        + f"<p>课程广告</p></main><details><summary>另一个问题</summary><p>{other}</p></details>"
    )
    (entry,) = catalog.entries(url, page)
    assert not entry.description
    assert builder.body_candidates([entry]) == [url]
    chapters = catalog.chapters(entry, page)
    assert set(chapters) == {"怎么包好绣片？", "如何压平？"}
    assert list(builder.documents({url: entry}, {})) == []
    with pytest.raises(ValueError, match="No indexable"):
        builder.build([entry], tmp_path / "empty.db")
    assert builder.build([entry], tmp_path / "faq.db", bodies={url: chapters}) == 1
    with closing(sqlite3.connect(tmp_path / "faq.db")) as db:
        assert db.execute("SELECT documents FROM stats").fetchone() == (2,)
    child = replace(entry, title="怎么包好绣片？", parent=entry.title)
    body, method, more = catalog.article(child, page)
    assert method == "faq_answer" and "保持干燥" in body and not more
    assert "课程广告" not in body and other not in body
    for changed in (
        page.replace(child.title, "另外的问题"),
        page.replace("纸艺工作室答疑", "测试"),
        page.replace(PROSE, ""),
    ):
        assert catalog.article(child, changed)[0] == ""


def test_ambiguous_faq_never_inherits_another_reply():
    url = "https://hetaobiaomei.com/faq/care"
    section = "<details><summary>保存时能否水洗？</summary><p>" + PROSE + "</p></details>"
    page = "<main><h1>纸艺保存常见问题</h1>" + section.replace(PROSE, "") + section + "</main>"
    assert not list(catalog.entries(url, page))
    assert not list(catalog.entries(url + "?page=1&next=abc", page))
    assert not list(catalog.entries(url + "/../other", page))


def test_fast_reader_preserves_first_post_visible_text_and_related_links(monkeypatch):
    pytest.importorskip("selectolax.lexbor")
    origin = "https://bbs.badmintoncn.com/forum.php?mod=forumdisplay&fid=18&filter=digest&digest=1"
    sample = catalog.Entry(
        "https://bbs.badmintoncn.com/thread-133-1-1.html", "怎样给球拍上护边", "羽毛球", origin
    )
    page = f"""
        <html><head><title>{sample.title}</title><style>.masked{{display:none}}</style></head>
        <body><!-- {"x" * 4200} -->
        <table><tr><td class="t_f">{PROSE}<small class="masked">不可见信息</small>
        <div aria-hidden="true">另一个隐藏块</div><span class="quote">其他帖子</span></td></tr>
        <tr><td class="t_f">回帖不属于第一位作者{PROSE}</td></tr></table>
        <div class="masked"><a href="/thread-144-1-1.html">拍柄清理步骤</a></div>
        <a href="/thread-145-1-1.html">拍线检查技巧</a></body></html>"""
    spec = catalog.site_for(sample.url)
    result = catalog._single_block(sample, page, spec)
    assert result is not None
    body, method, links = result
    assert body == PROSE and method == "article_body"
    assert [link.title for link in links] == ["拍线检查技巧"]
    monkeypatch.setattr(catalog, "_single_block", lambda *args: None)
    assert catalog.article(sample, page) == result


@pytest.mark.parametrize(
    "restricted",
    [
        '<form action="/captcha"></form>',
        '<input name="captcha">',
        '<div data-paywall="true"></div>',
        '<div class="paywall"></div>',
        "<!--登录后查看全文-->",
        "<div>开通会员&#21518;阅读全文</div>",
        "<style>.blocked{display:none}</style>",
    ],
)
def test_full_document_rules_apply_before_fast_read(restricted):
    page = PAGE.replace("id='main_article'", "class='blocked' id='main_article'")
    page += f"<div>{'x' * 4100}</div>{restricted}"
    assert catalog.article(SAMPLE, page) == ("", "", [])


def test_literal_public_article_checks_container_and_does_not_evaluate_js():
    origin = "https://age06.edu.sh.cn/age06web/home/content/2026/7123456789012345678.html"
    paragraph = PROSE + "在盒子外面贴上标签，方便下次取用。"
    html = f"""<title>收纳练习</title>
    <h1 class="center-title">收纳练习</h1>
    <style>.private{{display:none}}</style><div class="details-content"></div>
    <script>
    const incompleteHtml = `<p>{paragraph}</p><p class="private">隐藏内容</p>`;
    const fixedHtml = fixHtml(incompleteHtml);
    const targetElement = document.querySelector('.details-content');
    targetElement.innerHTML = fixedHtml;
    </script>"""
    (entry,) = catalog.entries(origin, html)
    assert entry.description == paragraph
    assert catalog.article(entry, html) == (paragraph, "article_state", [])

    for case in (
        html.replace("`<p>", "`<p>${value}"),
        html.replace("fixedHtml;", "other;"),
        html.replace("<h1", "<h1 hidden"),
        html.replace("<div", "<div hidden"),
        html.replace("<script>", '<script src="/code">'),
        html.replace("收纳练习", "别的文章", 1),
        html.replace("const incompleteHtml", "/* const incompleteHtml"),
        html.replace("<p>", "<p>订阅后查看全文"),
        html + '<div class="details-content"></div>',
        html + html,
    ):
        assert not list(catalog.entries(origin, case))
        assert catalog.article(entry, case) == ("", "", [])


def test_requested_action_shares_postings_only_when_unambiguous(tmp_path):
    from guanlan.web import zh_focus as focus

    q = "绢纱绣片怎么存放"
    title = "绢纱绣片保养方法"
    page = replace(SAMPLE, title=title, description="")
    prose = (
        "绢纱绣片的简介。" * 16
        + "绢纱绣片要用无酸纸包好，然后放在阴凉干燥处保存。盒子放在通风阴凉的地方。"
    )
    path = tmp_path / "reworded.sqlite3"
    assert builder.build([page], path, bodies={page.url: prose}) == 1
    candidate = reader._ranks(q, [], path)[0]
    assert "存放" in candidate.matched and "保存" not in candidate.matched
    assert "清洗" not in reader._ranks("绢纱绣片怎么清洗", [], path)[0].matched
    fresh_page = replace(page, title="绢纱绣片的保存", url="https://www.aihanfu.com/wen/90/")
    assert any(
        r.entry == fresh_page and "存放" in r.matched for r in reader._ranks(q, [fresh_page], path)
    )
    snippet = focus.window(q, title, prose)[1][:150]
    assert "阴凉干燥处保存" in snippet and focus.explains_action(q, title, snippet)
    assert not focus.explains_action("绢纱绣片怎么清洗", title, snippet)
    assert not focus.operation_names("洗涤用品怎么清洗")
    assert not focus.operation_names("绢纱绣片怎么存放超过一年")
    assert not focus.operation_names("比较清洗和洗涤有什么区别")
    assert not focus.explains_action(q, title, "绢纱绣片未必需要保存。")


def test_sector_hints_use_operations_only_for_relevant_requests(tmp_path, monkeypatch):
    from guanlan.web import zh_sections as markers

    path = tmp_path / "local.sqlite"
    monkeypatch.setattr(reader, "_DATA", path)
    first = replace(SAMPLE, title="绢纱绣片小课堂")
    second = replace(first, url="https://www.aihanfu.com/wen/39/")
    teaser = (
        "绢纱绣片怎么保存？这次公开课主要包括三个部分。"
        "欢迎阅读本期的内容，下面小编为大家介绍绢纱绣片的保存步骤。"
    )
    useful = (
        "绢纱绣片的保存方法。先用干净的棉纸包好绢纱绣片，"
        "然后轻轻放入干燥的盒子中，置于通风阴凉的地方。"
    )
    builder.build([first, second], path, bodies={first.url: teaser, second.url: useful})
    q = "绢纱绣片清洗后如何保存"
    assert markers.intent(q) == markers.intent("绢纱绣片怎么存放")
    assert markers.intent(q) != markers.intent("绢纱绣片怎么清洗")
    assert markers.intent("绢纱绣片的意思是什么") is None
    assert reader.candidates("绢纱绣片怎么保存")[0].entry == replace(second, description="")
    mask = markers.encode([""] * 3 + [useful])
    assert markers.support(markers.intent(q), mask, {"绣片": 8}, {"绣片": 2.0}, len(useful)) > 0
    assert not markers.support(markers.intent(q), mask, {"绣片": 1}, {"绣片": 2.0}, len(useful))


def test_category_plus_intact_skill_must_not_erase_other_constraints():
    from guanlan.web import zh_focus as f

    title = "网球教学 · 反手截击的动作要点"
    answer = "反手截击时先屈膝，保持身体平衡，手腕固定，借助转肩的力量发力向前击球。"
    assert f.conditions_met("网球反手截击怎么发力", title, answer)
    assert not f.conditions_met(
        "网球反手截击怎么发力", title.replace("截击", "平击"), answer.replace("截击", "平击")
    )
    assert not f.conditions_met(
        "网球反手截击怎么发力", title.replace("反手", "正手"), answer.replace("反手", "正手")
    )


def test_teaching_outline_does_not_win_over_a_worked_example():
    from guanlan.web import zh_focus as f

    title = "网球 · 反手截击发力技巧"
    outline = "本次课程主要包括三块内容：反手截击发力、正手截击发力、底线训练。"
    step = "反手截击时要保持手腕的角度，通过肩膀带动手臂向前击球，注意身体重心不要后移。"
    _, preview = f.window("网球反手截击怎么发力", title, outline + "\n" + step, topic="网球")
    assert "通过肩膀" in preview[:100]
    assert "课程" not in preview


def test_visible_answer_wins_over_stronger_title_on_another_origin(tmp_path, monkeypatch):
    path = tmp_path / "local.sqlite"
    monkeypatch.setattr(reader, "_DATA", path)
    monkeypatch.setattr(fresh, "_path", lambda: tmp_path / "fresh.db")
    q = "绢纱绣片怎么收纳"
    promo = Entry(
        "https://www.yjbys.com/edu/yueqi/98766.html",
        "绢纱绣片怎么收纳的要领",
        "",
        "https://www.yjbys.com/edu/yueqi/",
        "",
    )
    blurb = "绢纱绣片的收纳问题。绢纱绣片怎么收纳是大家常问的问题，本文主要包括绢纱绣片的款式以及一些收纳技巧。"
    pages = {
        SAMPLE.url: PAGE,
        promo.url: f"<title>{promo.title}</title><div class='article'><div class='content'>{blurb}</div></div>",
    }
    monkeypatch.setattr(reader, "_get", lambda url, deadline: pages[url])
    builder.build([SAMPLE, promo], path, bodies={SAMPLE.url: PROSE, promo.url: blurb})
    assert reader.candidates(q)[0].entry.url == promo.url
    rows = reader.search(q, 2)
    assert [r.url for r in rows] == [SAMPLE.url, promo.url]
    assert rows[0].trace["organic_rank"] == 1 and rows[1].rank == 2


def test_subheading_posting_is_not_a_title_or_a_printable_excerpt(tmp_path, monkeypatch):
    path = tmp_path / "headings.sqlite3"
    monkeypatch.setattr(reader, "_DATA", path)
    one = replace(SAMPLE, title="户外手艺课堂", description="")
    two = replace(one, url="https://www.aihanfu.com/wen/3998/")
    example = "先将竹条弯成弓形，沿交点用丝线绕紧。"
    body1 = "风筝骨架用竹条制作，下面介绍它的具体方法。\n" + example
    body2 = "3.风筝骨架\n" + example
    builder.build([one, two], path, bodies={one.url: body1, two.url: body2})
    assert builder.headings(body1) == set()
    assert {"风筝", "骨架"} <= builder.headings(body2)
    assert example.encode() not in path.read_bytes()
    entries = reader.candidates("竹条风筝骨架怎么制作")
    assert entries and entries[0].entry == two
    assert entries[0].body_hits > 0


def test_procedure_begins_at_its_label_without_selecting_another_device():
    f = reader.zh_focus
    purchasing = "选购前先对照支架宽度，检查背扣型号。选错的工具会不好装。" * 4
    steps = "画板背扣安装方法\n1、先将背扣卡入横杆下方的小槽内。\n2、再把螺丝沿着顺时针方向拧紧。"
    aside = "画板支架使用方法\n1、将小腿撑开到平稳角度。\n2、把伸缩杆上的旋钮旋开。"
    _, s = f.window("画板背扣怎么装", "画板背扣", purchasing + "\n" + steps + "\n" + aside)
    assert s.startswith("画板背扣安装方法") and "拧紧" in s[:80]
    assert not f._procedure_scores("画板背扣怎么装", steps.replace("2、", "5、"), ("背扣",))
    assert not f._procedure_scores("画板背扣怎么装", aside, ("背扣",))


def test_definition_postings_prefer_a_gloss_to_a_passing_mention(tmp_path, monkeypatch):
    db = tmp_path / "gloss.sqlite3"
    monkeypatch.setattr(reader, "_DATA", db)
    one = replace(SAMPLE, title="篆刻学堂入门课", description="")
    two = replace(one, url="https://www.aihanfu.com/wen/3899/")
    explanation = "“白文”（印出来的字是白色，背景是红色）与朱文不同。"
    mention = "老师今天在课堂上示范了白文印和朱文印的区别。"
    assert not builder.definitions(mention)
    assert not builder.definitions("搜索关键词“白文”，还可以找到许多印章作品。")
    assert "白文" in builder.definitions("“白文”，特指印出来的文字为白色的印。")
    assert "白文" in builder.definitions("“白文”专指印出来的文字为白色的印。")
    assert "白文" in builder.definitions(explanation)
    assert "白文" not in builder.definitions("白文：是什么意思？我想知道答案。")
    assert "白文" in builder.definitions("12. 白文：印出来的文字为白色。")
    assert "白文" not in builder.definitions("2、白文：是什么时候出现的？")
    builder.build([one, two], db, bodies={one.url: mention, two.url: explanation})
    assert explanation.encode() not in db.read_bytes()
    result = reader.candidates("篆刻里的白文是什么意思")
    assert len(result) == 2 and result[0].entry == two and result[0].score > result[1].score
    other = reader.candidates("篆刻白文怎么练习")
    assert len(other) == 2 and other[0].score == other[1].score


def test_compact_choice_requires_both_sides_of_the_contrast():
    proof = reader.zh_focus.proven_condition
    query = "茶树喜欢酸性还是碱性"
    assert proof(query, "茶树养护", "茶树性喜微酸的土壤，忌碱性土，叶片容易发黄。")
    assert not proof(query, "山楂养护", "性喜微酸的土壤，忌碱性土，叶片容易发黄。")
    assert not proof(query, "茶树养护", "茶树不喜欢微酸的土壤，忌碱性土，叶片容易发黄。")
    assert not proof(query, "茶树养护", "茶树性喜微酸的土壤，排水要好，土层要深厚。")
    assert not proof(
        "衣服适合干洗还是水洗", "衣服洗涤", "整体衣服不宜干洗，注意分清水洗、干洗这两个标识。"
    )
    assert proof("衣服适合干洗还是水洗", "衣服洗涤", "这件衣服建议水洗，不适合干洗，洗后悬挂晾干。")


def test_completed_event_requires_same_action_and_subject():
    proof = reader.zh_focus.proven_condition
    q = "运动做完了怎么拉伸"
    assert not proof(q, "运动方式", "先将双脚分开，伸展身体。上课后需要坐好，练习拉伸。")
    q = "衬衫洗完了怎么晾干"
    preview = "清洗后先用毛巾吸去水分，用衣架撑好衣领再挂起晾干。"
    assert proof(q, "衬衫洗护", preview)
    assert not proof(q, "衬衫洗护", preview.replace("清洗后", "清洗前"))
    assert not proof(q, "球鞋洗护", preview)


def test_numbered_glossary_survives_a_fragment_without_touching_normal_steps():
    records = [
        "常见行业术语",
        "1",
        "平 缝",
        "将两块布边相叠缝起来。",
        "2",
        "定位",
        "见图",
        "3",
        "锁 边",
        "将裁片毛边包住，防止松脱。",
        "4",
        "暗 缝",
        "在面上不露针脚的缝制方法。",
    ]
    body = catalog._public_lines(records)
    assert "3. 锁边：将裁片毛边包住" in body and "4. 暗缝：" in body
    assert "\n2\n定位\n见图\n" in body
    assert catalog._public_lines(["动作分解", *records[1:]]) == "\n".join(
        ["动作分解", *records[1:]]
    )


def test_legacy_positional_paragraph_stays_with_complete_reader():
    pytest.importorskip("selectolax.lexbor")
    url = "https://www.9610.com/xiezi/kaishu.htm"
    entry = catalog.Entry(url, "书法 · 坐姿", "书法", url)
    page = f"""<title>坐姿</title><div class="wrap"><p><font size="6">坐姿</font></p>
        <p>{PROSE}<div>后面的独立小节也属于本篇内容。</div></p></div>"""
    assert catalog._single_block(entry, page, catalog.site_for(url)) is None


def test_article_full_reader_matches_direct_glossary_with_nested_hidden_text(monkeypatch):
    pytest.importorskip("selectolax.lexbor")
    url = "https://finance.sina.cn/2026-01-01/detail-123456789012.d.html"
    page = f"""<title>布料规格与缝纫</title><style>.lock{{display:none}}</style>
       <!--{"x" * 4200}--><h1>布料规格与缝纫</h1>
       <article class="art_box"><div class="art_content"><div class="lock"><p><b>不应露出</b></p></div>
       <p>缝纫名词解释</p><p>缝份</p><p>缝线至裁片边缘的距离。不同面料预留的宽度也有差别。</p>
       <p>回针</p><p>指缝线结束时来回加固的针法。</p>
       <p>锁边</p><p>将裁片毛边包住，防止松脱。</p></div></article>"""
    entry = next(catalog.entries(url, page))
    fast = catalog._single_block(entry, page, catalog.site_for(url))
    assert fast and "缝份：缝线" in fast[0] and "不应露出" not in fast[0]
    monkeypatch.setattr(catalog, "_single_block", lambda *args: None)
    assert fast == catalog.article(entry, page)
