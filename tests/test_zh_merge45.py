"""Integration of preview selection with explicitly disabled platforms."""

import pytest

from guanlan.web import china, search_ranking
from guanlan.web.search_types import SearchResult


@pytest.mark.parametrize("suffix", ["", "#:~:text=part"])
def test_dedup_keeps_best_matching_local_section_and_its_citation(suffix):
    def section(title, text, anchor):
        return SearchResult(
            title,
            "https://example.org/book" + anchor,
            snippet=text,
            source="zh_handbooks",
            trace={"snippet_origin": "local_fulltext", "body_chars": len(text), "offline": True},
        )

    first = section("绘画 · 水彩笔收纳", "洗净后平放。", suffix)
    other = section("绘画 · 画板存放", "将画板放到干燥通风的地方，避免受潮。", suffix.replace("part", "board"))
    ranked = search_ranking.rank_results([first, other], query="水彩笔如何收纳")
    assert len(ranked) == 1
    assert ranked[0].title == "绘画 · 水彩笔收纳"
    assert ranked[0].url == "https://example.org/book" + suffix
    assert ranked[0].snippet == "洗净后平放。"
    assert ranked[0].trace["body_chars"] == len("洗净后平放。")


def test_web_duplicate_still_accepts_longer_preview():
    base = "https://example.org/water"
    first = SearchResult("水彩笔", base, snippet="收纳", source="a")
    other = SearchResult("绘画", base + "#brushes", snippet="洗净后平放。", source="b")
    ranked = search_ranking.rank_results([first, other], query="水彩笔如何收纳")
    assert len(ranked) == 1
    assert ranked[0].snippet == other.snippet
    assert ranked[0].source == "a+b"


@pytest.mark.parametrize("backend", ("zh_articles", "zh_handbooks", "shenma"))
def test_previews_work_without_optional_platforms(monkeypatch, backend):
    seen = []

    def previews(query, ranked):
        seen.append(query)
        return ranked

    monkeypatch.setattr(china, "diversify_previews", previews)
    q = "木工工具怎么收纳"
    page = SearchResult("工具收纳", "https://example.org/tools", source=backend)
    search_ranking.rank_results([page], query=q, backend_order=[backend])
    assert seen == [q]
    search_ranking.rank_results([page], query=q, backend_order=[backend], preferred_scope="news")
    search_ranking.rank_results([page], query="tool storage", backend_order=[backend])
    assert seen == [q]


def test_window_keeps_condition_with_rule_not_neighboring_example():
    from guanlan.web import zh_focus as f

    q = "羽毛球双打单数时应该在哪边发球"
    body = (
        "双打发球记分示例\n1.这一局的最后比分为11:13，王楠在右半场发球，双打发球后王楠拿到一分。"
        + "更多比赛进程记录。" * 17
        + "\n双打发球和接球\n1.得分为奇数时，应站在各自的左半区发球；得分为偶数时，站在各自右半区发球。"
    )
    _, text = f.window(q, "羽毛球双打比赛规则", body)
    assert text.startswith("双打发球和接球 1.得分为奇数")
    assert "左半区" in text[:100]
    assert "11:13" not in text
    assert f._with_heading("双打教学\n1.从这里开始", 5, {"单打"}) == 5


def test_roles_and_modifiers_must_belong_to_same_phrase():
    from guanlan.web import zh_focus as f

    q = "亲子共读时宝宝提问怎么办"
    assert f._relation_score(q, "宝宝经常会主动提问。") > f._relation_score(
        q, "家长提问，宝宝回答。"
    )
    q = "怎么用长毛笔写字"
    assert f._relation_score(q, "长毛笔写字时") > f._relation_score(q, "短毛笔写字时")
    assert not f._actions(q)
    assert f.opposite("室内拍摄", "室外拍摄")
    assert not f.opposite("室内室外拍摄区别", "室外拍摄")


@pytest.mark.parametrize("word", ["把手", "用电", "将军", "给水"])
def test_preserve_leading_word(word):
    from guanlan.web import zh_focus as f

    assert f.subject_text(word + "是指什么").startswith(word)
    assert f.subject_text("怎样用长木条") == "长木条"


def test_counts_and_codes_are_exact():
    from guanlan.web import zh_directory as di
    from guanlan.web import zh_focus as f

    assert f._counts("三克线香要盘哪一圈") == {("3", "克")}
    assert {"x8", "x12", "3mm", "4mm"} <= di.grams("X8X12 的 3mm4mm")
    assert f._covers("x12", "x8x12")
    assert not f._covers("x1", "x12")
    assert not f._covers("x1", "x8x12")
    assert "x1" not in di.grams("X12")


def test_forum_listing_uses_only_public_first_post_for_discovery():
    import json

    from guanlan.web import zh_directory as di

    title = "基础桌游规则介绍"
    discussion = {
        "id": "34",
        "type": "discussions",
        "attributes": {"isApproved": True},
        "relationships": {"firstPost": {"data": {"id": "77", "type": "posts"}}},
    }
    post = {
        "id": "77",
        "type": "posts",
        "attributes": {
            "number": 1,
            "contentType": "comment",
            "renderFailed": False,
            "contentHtml": "<p>掷骰子之后再按顺序选牌，先选牌的人负责分发。所有人依次把手里的牌翻开，比较数字大小，点数最高的玩家获得一枚筹码。</p>",
        },
    }

    def listing():
        payload = {"apiDocument": {"data": [discussion], "included": [post]}}
        page = f'<title>桌游目录</title><div id="flarum-content"><li><a href="/d/34">{title}</a></li></div><script type="application/json" id="flarum-json-payload">{json.dumps(payload)}</script>'
        return list(di.entries("https://wiki.vrast.cn/", page))

    rows = listing()
    assert len(rows) == 1 and rows[0].title == title and "掷骰子" in rows[0].description
    post["attributes"]["number"] = 2
    assert listing()[0].description == ""
    post["attributes"]["number"] = 1
    discussion["attributes"]["isApproved"] = False
    assert listing()[0].description == ""


def test_definition_beats_glossary_preface():
    from guanlan.web import zh_focus as f

    body = (
        "大家常提到增益、混响和相位，这几个词是什么意思？\n"
        + "这一节将介绍常用词汇。" * 18
        + "\n术语表\n混响：声音停止以后，许多反射声在房间里继续存在并且逐渐衰减的现象。"
    )
    _, text = f.window("录音里的混响是什么意思", "录音常见词汇", body)
    assert text.startswith("混响：")


def test_list_items_mark_gaps_and_reject_duplicate_labels():
    from guanlan.web import zh_focus as focus

    a = "轻拨：用指腹轻轻拨动琴弦，然后顺着琴弦回到起始点。"
    b = "按压：双手按住厚度合适的弦，再慢慢放松。"
    c = "扫弦：手指自然弯曲，保持手腕放松，均匀扫过琴弦。"
    items = "\n".join([a, b, c])
    title = "弹奏常用技巧"
    assert focus.labeled_items("轻拨和扫弦有什么区别", title, items) == a + " … " + c
    assert focus.labeled_items("轻拨和按压的区别", title, items) == a + " " + b
    assert focus.labeled_items("轻拨是什么意思", title, items) == a
    assert not focus.labeled_items("轻拨是什么意思", title, items + "\n" + a)
    assert not focus.labeled_items("轻拨和扫弦有什么区别", title, items + "\n" + c)
    assert not focus.labeled_items("轻拨三次怎么做", title, items)


def test_sequential_steps_are_not_sibling_models():
    from guanlan.web import zh_focus as focus

    one = "1、青叶（Alpha）\n" + "把纸张对折后压齐，放在通风的地方。" * 7
    two = "2、红花（Beta）\n" + "准备两个木盒，摇晃两下，然后打开。" * 7
    combined = one + "\n" + two
    assert focus._section_text("红花怎么准备", combined, ("红花",)) == two
    assert focus._section_text("青叶怎么准备", combined, ("青叶",)).strip() == one
    steps = combined.replace("（Alpha）", "").replace("（Beta）", "")
    assert focus._section_text("青叶怎么准备", steps, ("青叶",)) == steps
    assert focus._section_text("青叶和红花的区别", combined, ("青叶", "红花")) == combined


def test_rare_part_of_repeated_equipment_gets_its_maintenance_step():
    from guanlan.web import zh_focus as focus

    body = (
        "无线手持吸尘器的档位有三种。无线手持吸尘器要放置在平坦通风的位置。" * 10
        + "为了保持无线手持吸尘器的性能，建议按月维护。取下滤筒，把表面灰尘清洁干净，再将它装回机器。"
        + "电池必须使用厂家专用充电器，存放时避免高温。" * 6
    )
    answer = focus.window("无线手持吸尘器的滤筒上沾了灰尘怎么清洁", "吸尘器维护手册", body)[1]
    assert "取下滤筒" in answer[:100] and "清洁干净" in answer[:150]


def test_preserve_age_intervals_when_selecting_manuals():
    from guanlan.web import zh_handbooks as manuals

    for age in ("三至五岁", "三岁至五岁", "3~5岁", "3—5岁"):
        assert manuals._age_range(age) == (3, 5)
        assert manuals._matches_age("三四岁", age)
        assert not manuals._matches_age("五六岁", age)
    assert manuals._age_range("十一岁到十三岁") == (11, 13)
    assert manuals._age_range("三岁") == (3, 3)


def test_result_needs_the_tool_object_and_outcome_in_one_instruction():
    from guanlan.web import zh_focus as focus

    q = "用木槌怎么把饼干敲碎"
    good = "把饼干装进双层袋子封口，用木槌捣碎袋子里的饼干，再倒进碗里。"
    assert focus.body_support(q, "厨房记录", good)
    row = SearchResult(
        "厨房记录",
        "https://example.org/baking",
        snippet=good,
        source="zh_articles",
        trace={"snippet_origin": "page_body"},
    )
    assert china.filter_drift(q, [row]) == [row]
    assert china._candidate_fit(q, row)[1] >= 0.8
    row.trace.clear()
    assert china._candidate_fit(q, row)[1] < 0.8
    for wrong in (
        good.replace("饼干", "面团"),
        good.replace("木槌", "榔头"),
        good.replace("捣碎", "敲平"),
        "错误示范：" + good,
        good.replace("用木槌", "不要用木槌"),
        "把木槌收在柜子里。将饼干装入袋子后，用手捏碎。",
    ):
        assert not focus.body_support(q, "厨房记录", wrong)
    for constrained in (
        q.replace("饼干", "300克饼干"),
        q.replace("用", "不用"),
        "左手" + q,
        "不封袋" + q,
    ):
        assert not focus.body_support(constrained, "厨房记录", good)


def test_compound_needs_both_complete_parts_in_the_heading():
    from guanlan.web.zh_handbooks import _title_compound

    assert _title_compound("露营帐篷", "帐篷 · 双人露营") == "营帐"
    assert not _title_compound("露营帐篷", "帐篷 · 趣味野营")
    assert not _title_compound("露营帐篷", "露营帐篷 · 双人")
    assert not _title_compound("onion", "on · ion")


def test_exclusion_is_applied_after_index_lookup(tmp_path):
    import json

    from guanlan.web import zh_handbooks
    from scripts.build_zh_handbook_index import build

    data, output = tmp_path / "recipes.jsonl", tmp_path / "manual.db"
    item = {
        "url": "https://github.com/recipes/cookies",
        "title": "烘焙 · 饼干和面",
        "source": "配方",
        "license": "MIT",
        "text": "制作烘焙饼干时先将黄油软化，再把面粉和黄油混合，加入白糖和面。揉成一个光滑的面团，盖上湿布静置十分钟，然后用擀面杖压扁，切成小块烘烤。",
    }
    data.write_text(json.dumps(item), encoding="utf-8")
    build(data, output)
    assert zh_handbooks._lookup("烘焙饼干怎么和面", output)
    assert not zh_handbooks._lookup("烘焙饼干不用黄油怎么和面", output)


def test_repeated_metadata_does_not_blend_different_exercises():
    from guanlan.web import zh_focus

    text = (
        "1.猜谜语\n适合年龄：五岁以上\n玩法：家长慢慢说出题目，孩子试着猜一猜。这道题需要家长先掌握规则，不能提前给孩子看答案。\n"
        "2.游戏：小马运粮\n材料：小布包和一张凳子。\n玩法：把布包背在肩上，沿着画好的虚线慢慢走，绕过凳子，不许掉下来。家长要在一旁看护。\n"
        "3.踢毽子\n器材：毽子若干。\n玩法：家长先做示范，用脚内侧踢起毽子。先学会用手接住毽子，再练习连续踢毽子。一定要在平坦的场地上玩。"
    )
    query = "小马运粮亲子游戏怎么玩"
    part = zh_focus._section_text(query, text, zh_focus.terms(query))
    assert "绕过凳子" in part and "五岁以上" not in part and "毽子" not in part

    steps = text.replace("材料：", "先取").replace("器材：", "需要准备")
    assert zh_focus._section_text(query, steps, zh_focus.terms(query)) == steps


def test_question_object_must_not_be_replaced_by_more_words_from_the_subject():
    from guanlan.web import zh_focus as f

    q = "非洲灰鹦鹉可以吃哪些蔬菜"
    assert "蔬菜" in f.object_terms(q)
    assert not f.relevant(q, f.terms(q) - {"蔬菜"}, heading="非洲灰鹦鹉的生活习性")
    assert f.relevant(q, f.terms(q), heading="非洲灰鹦鹉吃蔬菜")
    assert not f.object_terms("乒乓球反手拧拉怎么发力")


def test_explicit_age_window_stays_with_its_advice():
    from guanlan.web import zh_focus as f

    body = (
        "不同年龄段怎么选积木？\n家长常常询问带孩子玩积木有没有什么年龄限制。\n"
        "1至3岁\n家长在选择大颗粒积木时，应该尽量选择没有尖角、表面光滑的款式。\n"
        "4至6岁\n家长在选择拼装积木时，要考虑孩子是否能看懂说明图，尝试自己搭建模型。"
    )
    q = "不同年龄段怎么选择积木"
    _, s = f.window(q, "积木选购", body)
    assert "1至3岁" in s and "4至6岁" in s and "大颗粒" in s and "说明图" in s
    assert f.conditions_met(q, "积木选购", s)
    assert not f._missing_counts("两岁宝宝选积木", s)
    assert f._missing_counts("七岁宝宝选积木", s) == {("7", "岁")}
    assert f._missing_counts("两岁需要三块积木", s) == {("3", "块")}
    assert not f._age_choices("不同年龄段怎么选积木", body.replace("4至6岁", "1至3岁"))
    for age, phrase in [("两", "大颗粒"), ("5", "说明图")]:
        _, s = f.window(f"{age}岁宝宝选哪种积木", "积木选购", body)
        assert phrase in s[:75]


@pytest.mark.parametrize(
    ("url", "wrapper"),
    [
        (
            "https://www.fobao.cn/xiangdao/show-4201.html",
            '<div id="content"><div id="article">{text}</div></div>',
        ),
        (
            "https://sspai.com/post/12223",
            '<article class="normal-article"><h1 class="article__header__title">{title}</h1><div class="article__main__content">{text}</div></article>',
        ),
    ],
)
def test_direct_article_build_and_refresh(url, wrapper):
    from guanlan.web import zh_directory as directory
    from scripts import build_zh_articles as builder
    from scripts import refresh_zh_articles as refresh

    def page(
        title="手工笔记本折页与装订技巧",
        text="按纤维方向折叠纸张，把纸张逐张压平叠齐。用夹子临时固定，沿书脊均匀打孔，再用蜡线从中间的孔开始缝合。最后把线头藏进折页，再做封面。",
    ):
        return f"<title>{title}</title>" + wrapper.format(title=title, text=f"<p>{text}</p>")

    assert list(refresh._group([url], seeds=True).values()) == [[url]]
    (entry,) = directory.entries(url, page())
    assert not list(builder.body_candidates([entry]))
    ((record, body),) = builder.documents({url: entry}, {})
    assert not record.description and "纤维方向" in body
    assert "纤维方向" in directory.article(record, page())[0]
    assert not directory.article(record, page(title="临时消息发布页面"))[0]
    for blocked in (
        page(text="提示"),
        page().replace("<p>", "<p hidden>"),
        page() + '<div class="paywall">locked</div>',
    ):
        assert not list(directory.entries(url, blocked))


def test_direct_seeds_do_not_expand_unreviewed_paths():
    from guanlan.web import zh_directory as directory
    from scripts import refresh_zh_articles as refresh

    for url in (
        "https://sspai.com/tag/12345",
        "https://www.fobao.cn/xiangdao/show-9.html?token=x",
        "https://www.xiaokeai.com/other/bird/23441.html",
        "https://sspai.com/post/12345/related",
    ):
        assert not directory.seed_site(url)
        with pytest.raises(ValueError, match="Unreviewed"):
            refresh._group([url], seeds=True)


def test_one_character_material_is_kept_in_a_real_recommendation():
    from guanlan.web import zh_focus as focus

    q = "装订笔记本选用什么纸好"
    start = "装订笔记本要用到很多工具，最好从简单的练习开始。" * 14
    tip = "内页优先选择表面平整的书写纸，注意纹理与书脊平行。"
    assert focus.single_object(q) == "纸"
    assert not focus.single_object("装订笔记本有什么用")
    assert not focus.single_object("用什么方法装订笔记本")
    assert not focus.provides(q, "装订笔记本", start)
    assert not focus.window(q, "装订笔记本", start)[1]
    assert tip in focus.window(q, "装订笔记本", start + tip + start)[1][:105]


def test_condition_before_comma_does_not_replace_subject():
    from guanlan.web import zh_focus as focus

    q = "如果家里有小孩，书柜的隔板怎么固定"
    assert focus.anchors(q)[0] == "书柜"
    assert not focus.relevant(
        q, {"小孩", "隔板", "固定", "如果"}, heading="有小孩的家庭如何固定厨房隔板"
    )
    assert focus.relevant(
        q, {"小孩", "隔板", "书柜", "固定"}, heading="有小孩的家庭如何固定书柜隔板"
    )
    assert focus.opposite("冬季存放时注意什么", "夏季存放手册")


@pytest.mark.parametrize(
    ("query", "title", "text"),
    (
        (
            "跨步跳怎么发力",
            "跨步跳组合练习",
            "主要利用脚掌蹬地，膝关节伸展，手臂向前摆动，身体重心顺势前移。",
        ),
        (
            "玻璃水杯怎么清洗",
            "玻璃水杯日常维护",
            "可以先用清水冲掉表面的浮尘，然后用软布擦拭，最后倒扣在架子上。",
        ),
        (
            "台灯支架怎么固定",
            "台灯支架装配说明",
            "把接口对准底座的槽口，再用螺丝拧紧，最后检查整个底座是否平稳。",
        ),
        (
            "棉麻围巾怎么收纳",
            "棉麻围巾的保养方法",
            "先把干透的围巾叠好，放入干燥的布袋中，然后平放在衣柜里。",
        ),
    ),
)
def test_visible_action_may_explain_the_verb_without_repeating_it(query, title, text):
    from guanlan.web import zh_focus as f

    assert f.explains_action(query, title, text)
    assert not f.explains_action(query, "其他题目", text)
    assert not f.explains_action(query, title, "点击播放视频，" + text)
    assert not f.explains_action(query, title, "下面我们介绍详细的方法。" * 15 + text)


def test_action_does_not_waive_an_explicit_limit():
    from guanlan.web import zh_focus as f

    title = "玻璃水杯的日常维护"
    steps = "可以先用清水冲掉表面的浮尘，然后用软布擦拭，最后倒扣在架子上。"
    assert not f.explains_action("不用水玻璃水杯怎么清洗", title, steps)
    assert not f.explains_action("3分钟内玻璃水杯怎么清洗", title, steps)
    assert not f.explains_action(
        "玻璃水杯怎么清洗", title, "不能用清水冲洗，禁止用软布擦拭，避免造成表面划痕。"
    )
    body = f"大家好，这期教学是清洗。\n{steps}\n扫码关注"
    assert f.window("玻璃水杯怎么清洗", title, body)[1] == steps


@pytest.mark.parametrize("ask", ["需要几根", "要用多少根"])
def test_classifier_matches_quantity_not_unrelated_length(ask):
    from guanlan.web import zh_focus as f

    q = f"竹编小篮{ask}竹条"
    h = "竹编小篮手工教程"
    length = "手柄的长度为16厘米，缠绕时将带子拉平。"
    steps = "编篮底用8根竹条，先分成两组交错叠放，再依次往上挑起四周的篾条，按顺序接上侧边。"
    assert f.words(q) == ("竹编", "小篮", "竹条")
    text = f.window(q, h, length + "\n" + steps)[1]
    assert text.startswith("编篮底用8根竹条")
    assert f.provides(q, h, text)
    assert not f.provides(q, h, text.replace("8根", "8厘米长的"))


def test_numbered_collection_keeps_its_introduction_but_no_other_exercises():
    from guanlan.web import zh_directory as di
    from guanlan.web import zh_focus as f

    outline = "准备几张大小相同的硬纸片和一只纸盒，大家坐在桌子两侧，老师做一次示范，然后由孩子自己试着完成。"
    first = "按次序抽取卡片，依次翻开下一张，遇到相同图案就收起这两张，没找到就把卡片翻回去。"
    html = f"""<main>
    <p>一、翻翻乐</p><p>这是个安静的活动。{outline}</p><p>游戏玩法：</p>
    <p>{first}</p><p>游戏价值：</p><p>对注意力有帮助。</p>
    <p>二、绕圈跑</p><p>游戏玩法：</p><p>围着大树跑一圈。{outline}</p>
    <p>第三部分　活动展示</p><p>结束语。{outline}</p></main>"""
    soup = di._parse(html)
    assert soup
    spec = di.Site("/games", "", "", "main", chapters="numbered")
    cs = di._sections(soup, spec)
    assert set(cs) == {"一、翻翻乐", "二、绕圈跑"}
    assert "结束语" not in cs["二、绕圈跑"]
    assert "大树" not in cs["一、翻翻乐"]
    assert f.window("翻翻乐怎么玩", "一、翻翻乐", cs["一、翻翻乐"])[1].endswith(first)
    assert outline in f._section_text("翻翻乐需要准备什么", cs["一、翻翻乐"], ())
    duplicate = di._parse(html.replace("二、绕圈跑", "二、翻翻乐"))
    assert duplicate and di._sections(duplicate, spec) == {}


def test_origin_deadline_includes_headers_and_body(monkeypatch):
    import time
    from contextlib import nullcontext
    from types import SimpleNamespace

    url = "https://example.org/news/lesson"
    deadline = time.monotonic() + 1
    requests = []

    def opener(req, *, timeout, network_mode):
        assert 0 < timeout <= 1 and network_mode == "current"
        assert req.guanlan_no_redirect and req.guanlan_deadline == deadline
        requests.append(req.full_url)
        return nullcontext(
            SimpleNamespace(
                status=200,
                geturl=lambda: url,
                headers={"Content-Type": "text/html"},
                read=lambda n: b"content",
            )
        )

    monkeypatch.setattr(china, "validate_public_url", lambda u: None)
    monkeypatch.setattr(china, "_network", lambda: SimpleNamespace(_open_url_with_network=opener))
    assert china._read_origin(url, deadline, limit=64) == (b"content", "text/html")
    for forbidden in [
        "https://m.toutiao.com/a123",
        "https://b23.tv/a",
        "https://m.bilibili.com/read/a",
    ]:
        with pytest.raises(ValueError, match="excluded"):
            china._read_origin(forbidden, deadline, limit=64)
    with pytest.raises(TimeoutError):
        china._read_origin(url, time.monotonic() - 1, limit=64)
    assert requests == [url]


def test_tools_and_goal_are_independent_terms():
    from guanlan.web import zh_focus as f

    q = "怎么用彩纸和毛线做风铃"
    assert {"彩纸", "毛线", "风铃"} <= set(f.words(q))
    assert f.anchors(q)[0] == "风铃"
    assert "围巾" in f.anchors("如何用毛线编围巾")
    assert not f._instrument("怎么用凉水洗衣服不掉色")
    assert not f._instrument("怎么用相机拍星空要多少秒")


def test_separate_labeled_instructions_from_other_sections():
    from guanlan.web import zh_focus as f

    a = "短抛动作要领：放松肩部，前臂带动手腕向前送出。"
    b = "接球要领：身体略微前倾，双臂打开，提前准备。"
    c = "长抛动作要领：双脚分开，先向后摆臂，再向前甩出。"
    raw = "\n".join((a, b, c))
    assert f._instruction_lines("抛接球的“抛”怎么练", raw) == a + " … " + c
    assert f._instruction_lines("接球如何练习", raw) == b
    assert not f._instruction_lines("短抛怎么练", raw.replace("放松肩部", "参照同上"))
    assert not f._instruction_lines("短抛怎么练", raw + "\n" + a)
    assert not f._instruction_lines("短抛怎么练", raw.replace("短抛", "短抬"))


def test_title_prefix_matches_between_listing_and_article():
    from guanlan.web import zh_directory as di

    root = "https://www.shufazi.cn/blog/?cate=4&page=8"
    page = (
        '<h3><a href="?id=1">如何学习书法入门</a></h3><h3><a href="?id=2">每日一字，楷书</a></h3>'
    )
    (item,) = di.entries(root, page)
    assert item.title == "如何学习书法入门"
    body = (
        '<h2 class="article-title">如何学习书法入门</h2><div class="article-content">'
        + "文字示例。" * 32
        + "</div>"
    )
    assert di.article(item, body)[0]
    assert not di.article(item, body.replace("如何学习书法入门", "临帖的注意事项"))[0]


def test_action_number_and_units_bind_to_the_correct_clause():
    from guanlan.web import zh_focus as f

    body = (
        "道具有三枚骰子和八根木棍，袋里有12个标记。\n"
        "抽到「12」时，玩家拿走红色木棍。\n"
        "抽到「2」时，立刻把蓝色木棍交给下一位玩家。\n"
        "再抽到「12」时，红色木棍也交回去。"
    )
    _, snippet = f.window("木棍游戏抽到2怎么办", "木棍游戏", body)
    assert snippet.startswith("抽到「2」时")
    assert not f._event_number("抽到2").search("抽到12")
    assert not f._event_number("抽到2").search("抽到20")
    assert not f._event_number("2米长的桌子怎么布置")


def test_match_measurement_to_stage_not_the_most_frequent_label():
    from guanlan.web import zh_focus as f

    body = (
        "面团发酵温度为示例值23度，要根据配方调整。\n"
        "面团烘烤温度为示例值185度。面团烘烤温度跟大小有关。"
    )
    for stage, value in (("发酵", "23度"), ("烘烤", "185度")):
        _, excerpt = f.window("面团" + stage + "温度多少", "面团制作", body)
        assert value in excerpt.split("。")[0]
    assert not f.conditions_met(
        "自行车收纳箱多大", "自行车收纳方法", "从海拔200米骑到海拔300米，还可以在景区骑车。"
    )


def test_known_literal_data_catalog_is_bounded_and_never_evaluated():
    from guanlan.web import zh_directory as di

    url = "https://rule.zhibinai.cn/assets/js/bga-index.js"
    payload = (
        '// example\nwindow.BGA_GAMES = [{"id":"north","name":"北方探险"},'
        '{"id":"north","name":"另一个版本"},'
        '{"id":"evil","name":"北方探险","href":"https://example.org/game/"},'
        '{"id":"../admin","name":"北方探险"},'
        '{"id":"south","name":"South"}];'
    )
    (entry,) = di.entries(url, payload)
    assert entry.url == "https://rule.zhibinai.cn/games/bga/north.html"
    assert di.matches_named_guide("北方探险怎么玩", entry)
    assert not di.matches_named_guide("南方探险怎么玩", entry)
    assert not list(di.entries(url + "?callback=oops", payload))
    assert not list(di.entries(url, payload + " run()"))
    assert not list(di.entries(url, "window.BGA_GAMES = wrap([]);"))
    assert not list(di.entries(url, "window.BGA_GAMES = [" + "[" * 1500))


def test_promotions_do_not_enter_article_previews():
    from guanlan.web import zh_directory as di

    url = "https://www.vso.com.cn/richang/ceping/2024-02-10/300000.html"
    html = (
        '<h1>如何选玩具</h1><div class="entry-content"><p>先选择合适尺寸。</p>'
        '<div class="vso-hot-link xbt">今日其他推荐</div><p>'
        + "再考虑清洁是否方便。" * 8
        + "</p></div>"
    )
    (item,) = di.entries(url, html)
    text, _, _ = di.article(item, html)
    assert "先选择" in text and "再考虑" in text
    assert "今日其他推荐" not in text + item.description


def test_automatic_fallback_overlaps_remaining_slow_indexes():
    order = ["quark", "yahoo_jp", "so360", "baidu", "bing", "duckduckgo"]

    def run(query, mode="auto", first="so360"):
        return china.prefetch(
            order,
            dict.fromkeys(order, query),
            lambda name, *_a, **_kw: name,
            first=first,
            remaining=80,
            limit=80,
            network_mode=mode,
            profile="china",
            paused={"bing"},
        )

    jobs = run("怎么辨认陶器")
    assert [job.result() for job, _ in jobs.values()] == ["so360", "baidu", "duckduckgo"]
    assert list(run("怎么辨认陶器", "current")) == ["so360", "baidu"]
    assert list(run("site:example.org 陶器")) == ["so360", "baidu"]
    assert list(run("如何辨认陶器", first="quark")) == ["quark", "yahoo_jp"]


def test_enumerations_must_follow_the_label_for_the_requested_activity():
    from guanlan.web import zh_focus as f

    text = (
        "版画雕刻时做工具需要哪些知识？这和个人的经验有关。"
        "\n雕刻工具通常包括平口刀、圆刀、三角刀，先了解用途再动手。"
        "\n测量工具包括直尺、卷尺、角尺。版画雕刻高手也会专门制作工具。"
    )
    _, snippet = f.window("版画雕刻需要哪些工具", "版画入门", text)
    assert "平口刀" in snippet[:30]
    assert f._inventory_score("工具", "工具要怎么选？先说刷子、木板、滚轮。", ()) == 0


def test_choose_a_value_not_a_repeated_question():
    from guanlan.web import zh_focus as f

    intro = "日落慢门拍摄需要用什么模式？有许多摄影爱好者对这个问题感兴趣。" * 5
    answer = "在晴天的日落慢门拍摄中，我选择光圈优先模式，然后设定感光度。"
    assert (
        "光圈优先模式"
        in f.window("日落慢门拍摄用什么模式", "日落慢门拍摄", intro + "\n" + answer)[1][:85]
    )
    assert f._selection_score("模式", "应当使用合适的模式。") <= 0


def test_compounds_after_an_imperative_need_vocabulary_support(monkeypatch):
    from guanlan.web import zh_phrases as p

    monkeypatch.setattr(p, "learned", lambda text: frozenset({"手鼓", "手艺", "拍照"}))
    assert "手鼓" in p.segment("新手做手鼓需要哪些材料")
    assert "手鼓" in p.segment("拍手鼓应该用哪种灯光")
    assert "拍照" in p.segment("拍照时怎样摆放道具")


def test_score_constraints_preserve_order_and_do_not_match_ranges():
    from guanlan.web import zh_focus as f

    title = "羽毛球双打发球规则"
    q = "羽毛球双打二十比十九在哪一边发球"
    example = "20-19从右发球区发球，另一方从对应接发球区接发球。"
    assert f.provides(q, title, example)
    assert not f.provides(q, title, example.replace("20-19", "19-20"))
    assert not f.conditions_met(q, title, example.replace("20-19", "20-18"))
    assert f._scoreline("羽毛球双打发球每天练1-2组") is None
    assert f._scoreline("滑雪训练1-2组") is None
    assert f._scoreline("插画一比一怎么打印") is None


def test_counted_movement_retains_instruction_without_explicit_training_verb():
    from guanlan.web import zh_focus as f

    intro = "欢迎阅读本篇关于街舞手臂Wave怎么练的介绍，以下由小编整理，欢迎大家学习。"
    drill = (
        "手臂Wave\n1-2拍：右手向上抬起，手指依次弯曲，带动手腕。\n3-4拍：向上抬起右手肘，放下手腕。"
    )
    title = "街舞手臂Wave教程"
    q = "街舞手臂wave怎么练"
    _, text = f.window(q, title, intro + "\n" + drill)
    assert "手指依次弯曲" in text[:100] and "欢迎阅读" not in text
    assert f.provides(q, title, text)
    assert not f._drill("街舞教练分享手臂训练课表，1-2组：初级组，下午报到。")


def test_article_selector_and_footer_exclude_related_content_on_both_readers(monkeypatch):
    from guanlan.web import zh_directory as di

    pet = "https://www.chongwunet.com/cwn/hpyw/wd/110000"
    question = "刚到家的鹦鹉怎么训练"
    item = di.Entry(pet, question, "宠物", pet.rsplit("/", 1)[0])
    page = (
        '<h1 class="content-title">'
        + question
        + '</h1><div class="content-detail"><p>'
        + "先在安静的环境中熟悉周围。" * 9
        + "</p></div>"
        + '<div class="content-detail">宠友还在看，其他话题</div>'
    )
    url = "https://www.yjbys.com/edu/yumaoqiu/155555.html"
    title = "羽毛球双打发球规则"
    article = di.Entry(url, title, "", url)
    guide = (
        '<div class="article"><div class="content"><p>'
        + "双方交替训练发球。" * 14
        + "</p><p>【基础课】相关文章：</p><p>无关正文</p>"
        + '<a href="155556.html">其他无关话题</a></div></div>'
    )
    page = f"<title>{question}</title>" + page
    guide = f"<title>{title}</title>" + guide
    padding = "<!--" + (" " * 4500) + "-->"
    for _ in range(2):
        body, _, _ = di.article(item, page + padding)
        assert "安静的环境" in body and "其他话题" not in body
        body, _, links = di.article(article, guide + padding)
        assert "交替训练" in body and "无关正文" not in body and not links
        monkeypatch.setattr(di, "_single_block", lambda *args: None)


def test_known_measure_subheading_beats_other_products_repeated_terms():
    from guanlan.web import zh_focus as f

    title = "珍珠泥烘烤温度及工艺"
    text = (
        "珍珠泥试制注意事项。\n烘烤温度怎么定？\n"
        "先将箱内温度逐步升至78度，并保持这个温度十分钟。\n"
        "另一款陶泥是另外配的，烘烤温度为98度，温度太高会影响硬度。"
    )
    _, excerpt = f.window("珍珠泥烘烤温度是多少", title, text)
    assert "78度" in excerpt
    assert "98度" not in excerpt


def test_do_not_apply_storage_label_to_working_temperature():
    from guanlan.web import zh_focus as f

    q = "干燥箱工作温度多少"
    title = "干燥箱温度说明"
    text = (
        "干燥箱储存温度建议在15℃左右，此时应当关闭电源。\n"
        "干燥箱工作温度为45℃。将温度调节旋钮旋转到所需位置并等待指示灯亮起。"
    )
    _, excerpt = f.window(q, title, text)
    assert "45℃" in excerpt[:75]
    assert "15℃" not in excerpt[:75]


def test_unknown_chains_require_evidence_and_a_grammatical_boundary():
    from guanlan.web import zh_phrases as p

    words = frozenset({"盖板", "泥点", "单板", "滑雪"})
    assert p._parts("盖板上沾了泥点", words) == ("盖板", "泥点")
    assert p._parts("盖板上沾了泥点", frozenset({"盖板"})) == ("盖板上沾了泥点",)
    assert p._parts("单板滑雪", words) == ("单板滑雪",)
    assert p._parts("盖板上没泥点", words) == ("盖板上没泥点",)


def test_known_compound_ending_just_before_a_state(monkeypatch):
    from guanlan.web import zh_phrases as p

    monkeypatch.setattr(p, "learned", lambda text: frozenset({"胡桃木"}))
    monkeypatch.setattr(p.zh_terms, "index_words", lambda text: ("胡桃", "木还带着", "树皮"))
    assert p.segment("胡桃木还带着树皮") == ("胡桃木", "树皮")


@pytest.mark.parametrize(
    ("q", "options"),
    [
        ("如何收纳木工工具", {"site": "example.org"}),
        ("如何收纳木工工具", {"scope": "news"}),
        ("2025年5月木工工具的收纳方法", {}),
    ],
)
def test_scoped_or_dated_queries_do_not_use_undated_article_indexes(monkeypatch, q, options):
    from guanlan.web import _impl
    from guanlan.web import _legacy_web_impl as web

    _impl._sync_legacy_overrides()
    called = []

    def capture(name, *_args, **_kwargs):
        called.append(name)
        return [SearchResult("木工工具的收纳方法", "https://example.org/a", source=name)], []

    order = ["zh_handbooks", "zh_reference", "zh_articles", "bing"]
    monkeypatch.setattr(web, "backend_order", lambda *a, **kw: list(order))
    monkeypatch.setattr(web, "_search_backend_with_network", capture)
    web.search_web(q, use_cache=False, profile="china", recovery_mode="off", **options)
    assert called and set(called) == {"bing"}


def test_loose_keyword_body_overlap_does_not_schedule_two_origin_fetches(monkeypatch):
    from guanlan.web import zh_articles as articles
    from guanlan.web import zh_directory as directory

    entry = directory.Entry("https://example.org/x", "竹艺入门", "竹艺", "https://example.org/")
    match = articles.Candidate(entry, 13, frozenset({"入门", "工艺"}))
    monkeypatch.setattr(articles, "candidates", lambda *a, **kw: [match])
    monkeypatch.setattr(articles, "_section", lambda *a, **kw: "")
    assert not articles.route("手工艺木器入门")
    assert articles.route("竹艺入门")
    assert articles.route("手工艺木器怎么入门", instructional=True)
