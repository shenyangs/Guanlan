"""Field/heading recovery from multi-topic guides. No online dependencies."""

import pytest

from guanlan.web import zh_articles as reader
from guanlan.web import zh_directory as catalog
from guanlan.web import zh_focus as focus
from guanlan.web import zh_fresh as fresh
from scripts import build_zh_articles as builder


def test_independent_spans_must_share_a_body_region_without_reusing_chars():
    first = (0, "小猫", "猫咪")
    last = (6, "猫抓", "抓板")
    zones = {"小猫": 3, "猫咪": 2, "猫抓": 6, "抓板": 2}
    assert reader._near_names([first, last], zones) == 2
    assert reader._near_names([first, (5, "小猫", "猫咪")], zones) == 1
    assert reader._near_names([first, (2, "猫抓", "抓板")], zones) == 1
    assert reader._near_names([first, last], {**zones, "抓板": 4}) == 1
    assert reader._near_names([first, last], {}) == 0


def test_mobile_and_desktop_copies_take_one_slot(monkeypatch):
    def copy(origin, path, name):
        row = catalog.Entry(origin + path, name, "", origin)
        return reader.Candidate(row, 10, frozenset())

    first = copy("https://m.example.org", "/page", "一种做法")
    second = copy("https://www.example.org", "/page", "一种做法")
    third = copy("https://www.example.org", "/other", "另一种做法")
    monkeypatch.setattr(reader, "_base", lambda *_: (first, second, third))
    assert reader.candidates("做法有哪些", limit=2) == [first, third]


def test_short_named_records_do_not_borrow_another_rounds_rule():
    title = "棋类比赛规则"
    first = "小组赛\n获胜条件：先得到五个积分即可进入下一轮比赛。\n技巧：优先争夺场地中间的蓝色棋子，把绿色留给队友。"
    second = "决赛\n获胜条件：在第八轮后比对手多拿三个积分\n技巧：尽力躲开对方的拦截并保留一张防守牌"
    q = "棋类比赛决赛获胜的条件是什么"
    for rows in ((first, second), (second, first)):
        _, passage = focus.window(q, title, "\n".join(rows))
        assert passage.startswith("决赛 获胜条件")
        assert "三个积分" in passage and "五个积分" not in passage
        assert focus.conditions_met(q, title, passage)
    for suffix in ("小组赛和决赛获胜条件的区别", "决赛五个积分"):
        q = "棋类比赛" + suffix
        assert not focus._parallel_entry(q, first + "\n" + second, focus.words(q), title)


def test_leading_name_cannot_be_lost_to_a_category_or_material():
    q = "暗夜棋卡牌怎么拿到积分"
    hits = {"卡牌", "积分", "拿到"}
    assert not focus.subject_visible(q, hits, "积分规则")
    assert not focus.relevant(q, hits)
    assert focus.subject_visible(q, hits | {"暗夜", "夜棋"}, "赛事报道")
    assert not focus.subject_visible(q, {"暗夜", "夜棋", "卡牌", "棋卡"}, "旅行日记")
    assert not focus._leading_object("穿大袖汉服吃饭怎么系袖子")
    assert not focus._leading_object("如果有条件，室内怎么照顾植物")


@pytest.mark.parametrize("padding", [0, 4520])
def test_both_parsers_convert_only_readable_fields(padding, monkeypatch):
    monkeypatch.setitem(
        catalog.SITES, "example.org", catalog._traditional(r"/post/[a-z-]+", ".post-content")
    )
    url = "https://example.org/post/test-bird"
    page = (
        "<h1>寵物玩具的步驟與保養</h1><main><div class='post-content'>"
        "<p>鸚鵡的棲木應該配合體型，選擇不同材質以及粗細，放在鳥籠裡。</p>"
        "<p>在使用過程中要每天清潔，保護站架，清理殘餘物及飲用水。</p>"
        "<p>避免將玩具擺放在飼料盆的正上方，並且仔細檢查尖銳的邊緣。</p>"
        "</div></main><aside>不應該出現</aside>" + " " * padding
    )
    (entry,) = catalog.entries(url, page)
    assert entry.url == entry.origin == url
    assert entry.title == "宠物玩具的步骤与保养"
    assert not entry.topic
    text, _, links = catalog.article(entry, page)
    assert entry.description == text and "鹦鹉的栖木" in text
    assert "不应该" not in text and not links
    assert not catalog.article(entry, page.replace("寵物玩具", "其他標題"))[0]
    assert not list(catalog.entries(url + "?next=other", page))


def test_typed_quantity_does_not_use_unspecified_field():
    query = "兰花生长的环境温度多少合适"
    title = "兰花室内栽培"
    text = "适合的温度：约摄氏24到29度，冷天应适度提高环境温度。"
    assert focus._field_value(query, title, text)
    assert focus.conditions_met(query, title, text)
    assert focus.provides(query, title, text)
    assert not focus._field_value(query, "桂花", text)
    assert not focus._field_value("冬季" + query, title, text)
    assert not focus._field_value(query, title, "环境温度不能过热，浇水的温度为20度。")
    assert not focus._field_value(query, title, "环境温度：20厘米，温度随季节波动。")
    assert not focus._field_value(query, title, "环境温度：20天以后再测。")
    assert not focus._field_value("兰花生长的空气湿度多少合适", title, text)
    assert not focus._field_value(query, title, "环境温度不能太高。浇水适合的温度为20度。")


@pytest.mark.parametrize("amount", ["1：1.5", "1 ∶ 3", "1比2", "一比二", "40%"])
def test_ratio_prefers_label_with_quantity_over_unrelated_detail(amount):
    query, title = "水泥砂浆配比是多少", "水泥砂浆配比与施工步骤"
    body = ("水泥砂浆配比需要结合实际情况选择，搅拌前先做好材料和工具准备。\n" * 7
            + f"水泥砂浆的试验配比为{amount}，搅拌后应重新测量并记录情况。")
    _, excerpt = focus.window(query, title, body)
    assert amount in excerpt[:150]
    assert focus.conditions_met(query, title, excerpt)


@pytest.mark.parametrize("other", [
    "研磨时每次称取20克。", "研磨演示时间为12:00。",
    "此时比分是1:2。", "还没定，湿度在60%左右。", "并没有说明。干湿比为2:1。",
])
def test_ratio_question_with_no_visible_answer(other):
    query, title = "面团粉水比是多少", "面团粉水比"
    preview = "新手需要先弄清楚制作面团的粉水比，" + other
    assert not focus.conditions_met(query, title, preview)
    assert not focus.provides(query, title, preview)


def test_ratio_in_a_counterexample_is_not_the_recommended_mix():
    query, title = "面团粉水比是多少", "面团制作的粉水比与用料"
    question = "面团的粉水比能小于1:2吗？具体还需要按照面粉的吸水性调整。"
    assert not focus.conditions_met(query, title, question)
    rule = "本款面团制作时，传统的粉水比通常在2:1左右，搅拌后需要观察干湿程度。"
    _, excerpt = focus.window(query, title, question * 6 + "\n" + rule)
    assert "2:1" in excerpt[:150]


def test_list_requires_requested_object_and_visible_items_together():
    q, title = "户外帐篷的种类有哪些", "户外运动的帐篷选购方法"
    keys = ("户外", "帐篷", "种类")
    text = "帐篷的种类有很多，包括隧道帐、圆顶帐、金字塔帐等。"
    assert focus._listed_categories(q, title, text, keys)
    assert not focus._listed_categories(q, "露营", text, keys)
    assert not focus._listed_categories(q, title, text.replace("帐篷", "天幕"), keys)
    assert not focus._listed_categories(q, title, "帐篷的种类有很多，要仔细选购。", keys)
    assert not focus._listed_categories(q, title, "帐篷的种类有很多。食材包括苹果、梨、橘子。", keys)
    assert not focus._listed_categories("四人用的" + q, title, text, keys)


def test_short_glossary_entry_and_next_sibling_are_not_mixed():
    first = "ABCD\n这是第一个舞步的动作介绍，先交替抬起双手，再慢慢移到面前。"
    other = "EFGH\n另一种舞步有完全不同的动作。跟随节奏先转身，双手贴近身体再转回来。"
    body = first + "\n" + other * 2
    assert focus._parallel_entry("舞步abcd是什么", body, ("舞步", "abcd")) == first
    assert not focus._parallel_entry("舞步abcd和efgh什么区别", body, ("abcd", "efgh"))
    assert not focus._parallel_entry("舞步abc是什么", body, ("舞步", "abc"))


def test_numbered_activity_only_returns_its_own_rules():
    games = [
        f"{i}、{word}接力\n玩法：把桌面上的{word}放在指定位置，按小组依次拿起来，"
        "每个人完成后都要坐下来，然后下一组开始。"
        for i, word in enumerate(["卡片", "积木", "沙包"], 1)
    ]
    body = "\n".join(games)
    assert focus._parallel_entry("积木怎么玩", body, ("积木",)) == games[1]
    assert not focus._parallel_entry("棉球怎么玩", body, ("棉球",))
    assert not focus._parallel_entry("沙包怎么玩", body, ("沙包", "卡片"))


def test_spare_capacity_preserves_core_and_skips_promotional_extras():
    rows = [
        catalog.Entry(
            f"https://www.aihanfu.com/wen/{n}/",
            f"春日织物展览活动回顾第{n}期" if n % 2 else f"棉布湿度调整的常见错误第{n}期",
            "汉服",
            "https://www.aihanfu.com/zhishi/zhizuo/",
        )
        for n in range(100, 1400)
    ]
    original = builder.body_candidates(rows, 420)
    expanded = builder.body_candidates(reversed(rows), 500)
    assert expanded[:len(original)] == original
    assert len(original) < len(expanded) <= 500
    assert len(set(expanded)) == len(expanded)
    assert builder.body_candidates(rows, 500) == expanded


def test_same_host_cannot_crowd_out_second_guide(monkeypatch):
    from types import SimpleNamespace

    def article(host, n, body_hits=2):
        link = f"https://{host}/article/{n}"
        return SimpleNamespace(
            entry=SimpleNamespace(url=link), score=30, body_hits=body_hits
        )

    items = [article("example.org", n) for n in range(17)]
    items.extend([article("other.org", 1, 1), article("example.net", 1), article("last.org", 1)])
    visits = []
    monkeypatch.setattr(fresh, "snapshot", lambda: ([], set(), set()))
    monkeypatch.setattr(reader, "candidates", lambda *args, **kwargs: items[:kwargs["limit"]])
    monkeypatch.setattr(reader, "_visit", lambda q, item, end: visits.append(item.entry.url))
    assert not reader.search("风筝骨架怎么选", 2)
    assert sorted(visits) == ["https://example.net/article/1", "https://example.org/article/0"]


def test_compound_at_modifier_boundary_requires_attested_noun(monkeypatch):
    tokenizer = focus.zh_phrases
    monkeypatch.setattr(tokenizer, "learned", lambda _: {"马面裙"})
    monkeypatch.setattr(tokenizer, "_lexemes", lambda _: (set(), {"织金", "马面裙"}))
    assert tokenizer.segment("织金马面裙") == ("织金", "马面裙")
    monkeypatch.setattr(tokenizer, "_lexemes", lambda _: (set(), {"马面裙"}))
    assert tokenizer.segment("织金马面裙") != ("织金", "马面裙")


def test_what_part_and_purpose_are_prompts_not_extra_subjects():
    assert focus.words("音响的网罩是指机箱的哪一部分") == ("音响", "网罩", "机箱")
    assert focus.words("帆船上的龙骨是干什么用的") == ("帆船", "龙骨")


def test_a_passing_analogy_cannot_supply_the_subject_of_a_procedure():
    query = "三角梅需要多久浇水"
    text = "浇水方法类似于以前的三角梅养护方式，春季每三天浇一次。"
    assert not focus.conditions_met(query, "盆栽浇水", text)
    assert not focus._analogy_only(query, "三角梅", text)
    assert not focus._analogy_only(query, "盆栽浇水", text + "三角梅春天需要控水。")
    assert not focus._analogy_only("三角梅和兰花浇水区别", "盆栽浇水", text)


@pytest.mark.parametrize("query", ["粗砂细砂打磨效果区别", "粗砂和细砂打磨有什么区别"])
def test_contrast_prefers_two_attributed_properties_to_names_in_a_list(query):
    title = "粗砂、细砂及其他砂纸"
    intro = "打磨效果区别在哪里？粗砂、细砂、水砂纸和各种打磨工具，要看实际情况选择。"
    detail = "打磨时粗砂便于快速去掉突起，细砂则能把前一道工序留下的划痕磨平。"
    body = intro * 6 + "\n" + detail
    excerpt = focus.window(query, title, body)[1]
    assert detail in excerpt[:150]
    assert focus.provides(query, title, detail)
    assert not focus.provides(query, title, intro)


def test_contrast_needs_two_descriptions_in_the_actual_preview():
    title = "选购软毛和硬毛画笔"
    query = "软毛和硬毛画笔的区别"
    assert not focus.provides(query, title, "软毛画笔一般更适合薄涂和晕染，选择时还要考虑颜料的流动性和纸张的吸水性。" * 5 + "硬毛更适合表现纹理。")
    assert focus.provides(query, title, "软毛画笔适合薄涂和晕染；硬毛画笔能留下鲜明笔触，也能刷开更厚的颜料。")


def test_conditional_alternatives_are_visible_and_not_a_third_item_analogy():
    query = "粗砂细砂打磨效果区别"
    title = "粗砂、细砂的打磨效果"
    decoy = "中间型号打磨效果接近粗砂，残留的痕迹类似细砂。"
    answer = "要磨掉大块突起选粗砂；想消除表面划痕选细砂。"
    assert not focus.provides(query, title, decoy)
    excerpt = focus.window(query, title, decoy * 8 + answer)[1]
    assert answer in excerpt[:150]
    assert focus.provides(query, title, excerpt)


def test_two_table_cells_on_one_line_each_explain_a_choice():
    assert focus.provides(
        "粗砂和细砂打磨效果区别",
        "打磨时砂纸粗细的选择",
        "粗砂：适合快速去掉大块突起 细砂：适合消除表面划痕",
    )
