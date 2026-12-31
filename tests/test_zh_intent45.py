"""Chinese clauses, protected constraints and extractive evidence."""

import pytest

from guanlan.web import zh_focus, zh_intent, zh_phrases, zh_qualifiers


def test_instrument_and_requested_verb_need_evidence_in_the_same_excerpt():
    plan = zh_intent.analyze("小提琴排练时，独奏和合奏怎么用脚切换")
    assert plan and plan.requested == ("切换",)
    title = "小提琴 · 上台如何切换音色"
    passage = "把两个音色分别存为预设，演出时用脚踏开关切换，手可以继续演奏。"
    assert plan.evidence(title, passage)
    assert not plan.evidence(title, passage.replace("用脚踏开关", "用手拨动开关"))
    assert not plan.evidence(title, "演出时留心指挥手里的节拍，注意切换。")
    assert not plan.evidence("电钢琴 · 上台如何切换音色", passage)


def test_scope_and_definition_must_both_survive_the_general_quality_gate():
    from types import SimpleNamespace

    from guanlan.search_quality import assess_backend_batch_quality

    def accepted(snippet, query="摄影里移轴是什么意思", host="example.org"):
        item = SimpleNamespace(
            url=f"https://{host}/article",
            title="移轴是什么意思？来看看这篇解释",
            snippet=snippet,
            source="zh_articles",
        )
        return assess_backend_batch_quality(query, [item])["usable"]

    exact = "在建筑摄影中，“移轴”特指通过移动镜头光轴控制透视的技术。"
    assert accepted(exact)
    assert not accepted("在摄影中可尝试移轴。景深是指能够清晰成像的范围。")
    assert not accepted(exact.replace("建筑摄影", "机械行业"))
    assert not accepted(exact, query="摄影移轴镜头如何保养")
    assert not accepted(exact, host="zdic.net")


@pytest.mark.parametrize(
    "q", ["摄影圈说的移轴是什么意思", "摄影什么叫移轴", "摄影里说的移轴是指什么"]
)
def test_definition_is_bound_to_the_requested_word(q):
    title = "摄影基础"
    mention = "常用的有移轴、微距和变焦镜头。景深是指能清晰成像的范围。"
    answer = "移轴：通过移动镜头光轴来控制透视。"
    assert zh_focus.words(q) == ("摄影", "移轴")
    assert not zh_focus.provides(q, title, mention)
    assert not zh_focus.provides(q, title, "移轴是否适合自己，应当根据实际情况决定。")
    assert not zh_focus.provides(q, title, "移轴镜头是最常用的建筑摄影镜头之一。")
    assert zh_focus.provides(q, title, answer)
    assert not zh_intent.trigger_clause(q, "12、" + title, "开始时不要停，" + answer)
    assert zh_intent.gloss(q, title, mention + "\n" + answer) == answer
    direct = "在这里，“移轴”特指通过移动镜头光轴控制透视的技术。"
    assert zh_intent.gloss(q, title, mention + "\n" + direct) == direct


def test_name_origin_and_compounds_are_not_lookups():
    assert not zh_qualifiers.asks_definition("黑白摄影为什么叫黑白摄影")
    assert "小说" in zh_qualifiers.compact_query("推理小说的叙诡是什么意思")


CASES = [
    [
        "新买的陶瓷花盆底部没有孔，怎么种多肉才不容易积水",
        "无孔花盆栽种多肉",
        "陶瓷花盆底部没有排水孔时，可以把多肉种在带孔的内盆里，浇水后倒掉外盆积水。",
    ],
    [
        "机身上的镜头对焦一直在来回拉风箱，拍夜景怎样解决",
        "镜头对焦技巧",
        "拍夜景时反差不足，镜头容易拉风箱，切换手动模式再放大对焦。",
    ],
    [
        "怎么用油性彩铅在深色卡纸上画出玻璃杯的高光",
        "深色卡纸绘画",
        "油性彩铅在深色卡纸上绘画时，先留出玻璃杯的高光，再用白色补亮边缘。",
    ],
    [
        "走线用的机械键盘按键发涩，空格键怎么保养",
        "钢琴保养",
        "钢琴键盘按键发涩，应该检查键架是否变形，再清洗表面。",
    ],
    ["我只想买一把ATX700吉他，怎么更换琴弦", "换弦", "先把吉他的琴弦松开，再逐根更换。"],
    [
        "小提琴弓毛有点脏，怎么清理松香留下来的粉末",
        "小提琴维护",
        "小提琴收纳前用柔软干布擦拭松香粉末，注意不要碰到弓毛。",
    ],
]


@pytest.mark.parametrize("query,title,body", CASES[:3] + CASES[5:])
def test_visible_procedure_in_long_article(query, title, body):
    plan = zh_intent.analyze(query)
    assert plan and plan.evidence(title, body)
    intro = "先清理常用工具，保持桌面干净整洁。" * 16
    source = intro + body + "最后将工具归位。" * 14
    assert not plan.evidence(title, source)
    _, window = zh_intent.window(plan, title, source)
    assert window in source and body in window[:150]
    assert plan.evidence(title, window)


@pytest.mark.parametrize("query,title,body", CASES[3:5])
def test_no_cross_product_match(query, title, body):
    plan = zh_intent.analyze(query)
    assert plan and not plan.evidence(title, body)


@pytest.mark.parametrize(
    "query",
    (
        "如何给我的两个孩子讲睡前故事更容易听懂",
        "不用裁刀怎样把硬纸盒剪成好看的小收纳箱",
        "只有一根针怎么织出毛衣领口的弹性罗纹",
        "背包容量必须超过30L，徒步两天需要什么装备",
    ),
)
def test_shortening_never_drops_requirements(query):
    assert not zh_intent.keywords(query)


@pytest.mark.parametrize(
    "query",
    (
        "site:example.com 手工材料包如何安装配件",
        "现居杭州如何网上预约办理身份证换领",
        "2027年冬天北京地铁末班车几点开",
        "怎么调音",
        "如何" + "安装" * 60,
    ),
)
def test_no_rewriting_scoped_or_time_sensitive_inputs(query):
    assert zh_intent.analyze(query) is None


def test_index_optional(monkeypatch, tmp_path):
    monkeypatch.setattr(zh_phrases, "_DATA", tmp_path / "absent")
    assert zh_phrases._statistics("测试一个不存在的离线索引") == (frozenset(), {})
    assert not (tmp_path / "absent").exists()


def test_preposition_is_not_part_of_the_name():
    from guanlan.web import zh_qualifiers as modifiers

    assert modifiers.compact_query("如何给小提琴换弦") == "小提琴换弦"
    assert modifiers.compact_query("怎么给出修改意见") == "给出修改意见"
    assert modifiers.compact_query("怎样给水管道选型") == "给水管道选型"
    assert (
        modifiers.adjustment("怎么给月季花松土", "月季花松土", "用小耙子轻轻翻松花盆表面的土。")
        >= 0
    )


def test_qualifying_a_topic_requires_a_live_tag_and_a_named_action():
    from guanlan.web import zh_directory as directory

    row = directory.Entry(
        "https://example.org/a", "相机 · 对焦基础", "相机", "https://example.org/"
    )
    head = '<meta content="对焦,微单相机,相机" name="keywords">'
    badge = '<span class="tag">微单相机</span>'
    content = "选择单次自动对焦，半按快门至合焦提示出现。"
    words = ("微单相机", "对焦")

    def with_page(page, body=content):
        return directory.tagged_title(row, page, body, words)

    assert with_page(head + badge) == "微单相机 · 对焦基础"
    assert with_page(head) == with_page(badge) == row.title
    assert with_page(head + "<script>" + badge + "</script>") == row.title
    assert with_page(head + "<!--" + badge + "-->") == row.title
    assert with_page(head + badge, "活动介绍") == row.title
    assert with_page(head.replace("对焦,微单相机,相机", "快门,微单相机") + badge) == row.title
    assert directory.tagged_title(row, head + badge, content, ("单反相机", "对焦")) == row.title


@pytest.mark.parametrize(
    "q, title, body, wanted",
    [
        (
            "打香篆前怎么铺灰压灰",
            "香道体验",
            "制作香篆的第一步，也是整个过程中最重要的一步——铺灰。铺底香灰后将灰面压平。",
            True,
        ),
        (
            "刚孵化的小鬃狮蜥怎么布置晒背点",
            "地图龟饲养水深、温度和环境布置介绍",
            "对于刚孵化的小地图龟，建议一头用石头布置晒背点。",
            False,
        ),
        (
            "怎么判断面团已经揉到扩展阶段",
            "吉他效果器高级调整",
            "首先判断在哪个阶段扩展音色，失真吉他的压缩不要加太多。",
            False,
        ),
        (
            "收纳说的二八原则是什么意思",
            "婴儿手推车的选购技巧分享",
            "在选购婴儿车时，收纳轻便是家长选购产品的原则之一。",
            False,
        ),
    ],
)
def test_shared_setting_and_actions_do_not_identify_subject(q, title, body, wanted):
    assert zh_intent.plausible(q, title, body) == wanted


STUDIO = "摄影棚拍人像时，快门速度不变，光圈和感光度怎么调"
OPENING = "在摄影棚里用大光圈拍摄人像可以让背景更加虚化。"
ENDING = "感光度可以从低档开始逐步提高，直到曝光正常为止。"


def test_two_coordinated_statements_are_complete_and_in_order():
    plan = zh_intent.analyze(STUDIO)
    assert plan and plan.fixed == (("变", "快门速度"),)
    assert not zh_intent.keywords(STUDIO)
    for a, b in [(OPENING, ENDING), (ENDING, OPENING)]:
        document = a + "拍摄对象的位置很重要。" * 18 + b
        _, result = zh_intent.coordinated(plan, "摄影棚拍摄人像", document, a)
        assert result == a + " … " + b
        assert len(result) <= 150
        assert not zh_intent.coordinated(plan, "摄影棚拍摄人像", document, result)[1]
    assert plan.evidence("摄影棚拍摄人像", OPENING + ENDING)
    assert not plan.evidence("摄影棚拍摄人像", OPENING + "请先调慢快门速度。" + ENDING)


@pytest.mark.parametrize(
    "gap",
    [
        "\n问：其他设备怎么办？\n",
        "但这不适用以下情形。",
        "注意：这是错误做法。",
        "\n进阶组\n",
        "推荐阅读：",
        "不同设备。" * 300,
    ],
)
def test_no_bridging_warning_topic_or_distant_sections(gap):
    plan = zh_intent.analyze(STUDIO)
    assert plan
    assert not zh_intent.coordinated(plan, "摄影棚拍摄人像", OPENING + gap + ENDING, OPENING)[1]


def test_isolated_verb_keeps_the_object_in_a_how_question():
    plan = zh_intent.analyze("使用照相机拍摄时怎么调色温比较合适")
    assert plan and "色温" in plan.ranked and "调色" not in plan.ranked


def test_absent_choices_do_not_match_a_general_article_on_the_topic():
    plan = zh_intent.analyze("我的水培植物换水还是加水更合适")
    assert plan and not plan.compatible("水培植物怎样增加光照")
    assert plan.compatible("水培植物的液面降低时可以先加水")


def test_article_quantity_and_direction_may_be_body_only(monkeypatch):
    from types import SimpleNamespace

    from guanlan.web import zh_articles as articles

    page = SimpleNamespace(entry=SimpleNamespace(title="木质家具", topic="养护"))
    monkeypatch.setattr(articles, "candidates", lambda *a, **kw: [page])
    monkeypatch.setattr(articles, "_section", lambda *a: False)
    assert articles.route("木质家具刷保护漆间隔几小时")
    assert articles.route("木质家具打蜡先擦哪一面")
    assert not articles.route("木质家具近几年国内外销售情况")
    monkeypatch.setattr(articles, "candidates", lambda *a, **kw: [])
    assert not articles.route("木质家具刷保护漆间隔几小时")


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("怎么练字", ("练字",)),
        ("怎么教写字", ("写字",)),
        ("怎么学编程", ("编程",)),
        ("学前教育", ("学前教育",)),
        ("孩子怎么学收衣服", ("收衣服",)),
        ("孩子怎么在家练拼音", ("在家", "拼音")),
    ],
)
def test_manual_learning_verbs_and_locatives(query, expected):
    from guanlan.web import zh_handbooks

    assert zh_handbooks._words(query) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("马蹄莲会开花", ("马蹄莲", "开花")),
        ("西兰花能冷冻", ("西兰花", "冷冻")),
        ("抹布要消毒", ("抹布", "消毒")),
    ],
)
def test_modal_does_not_truncate_noun(text, expected):
    assert zh_phrases.segment(text) == expected


@pytest.mark.parametrize(
    "text", ["运动会开幕式", "太阳能电池", "绿植不会开花", "故障需要检查", "节能灯不能闪"]
)
def test_modal_preserves_dictionary_compounds(text):
    assert zh_phrases._modal_boundaries(text) == text


def test_frequent_predicate_does_not_swallow_species(monkeypatch):
    monkeypatch.setattr(
        zh_phrases,
        "learned",
        lambda _: frozenset(("孔雀鱼", "孔雀鱼会跳缸", "会跳缸", "跳缸")),
    )
    assert zh_phrases.segment("孔雀鱼会跳缸") == ("孔雀鱼", "跳缸")


def test_preserve_noun_suffix_after_temporal_and_spatial_setting():
    # 室内 / 冬天 alone do not establish which object is in question.
    plan = zh_intent.analyze("冬天室内温度低如何给赤道仪调平")
    assert plan and "赤道仪" in plan.subjects
    assert not plan.matches("冬天室内旅行看赤道附近的景色时，温度变化很明显。")


def test_glossary_scope_follows_header_and_labels_only():
    q, title = "服装里缝份是什么意思", "工艺手册"
    intro = "服装名词解释\n收省：缝合多余的布量，以形成曲线。\n"
    term = "缝份：缝线到裁片边缘之间预留的距离。"
    assert zh_focus.words(q) == ("服装", "缝份")
    assert zh_intent.gloss(q, title, intro + term) == "服装名词解释 … " + term
    for gap in ("下一章\n", "警告：以下为错误示范。\n", "\n"):
        assert not zh_intent.gloss(q, title, intro + gap + term)
    assert "公里" in zh_qualifiers.compact_query("跑步五公里配速是什么意思")


def test_definition_in_body_survives_a_competing_title_match():
    from types import SimpleNamespace

    from guanlan.web import china

    query = "摄影里移轴是什么意思"

    def row(title, snippet):
        return SimpleNamespace(
            title=title,
            url="https://example.org/gloss",
            snippet=snippet,
            trace={"snippet_origin": "page_body"},
            source="zh_articles",
        )

    echo = row(query, "看看这些作品就明白了。")
    correct = row("基础术语笔记", "在摄影中，移轴特指通过移动镜头光轴控制透视的技术。")
    mixed = row("基础术语笔记", "摄影中常用移轴。景深是指能清晰成像的范围。")
    result = china.filter_drift(query, [echo, correct, mixed])
    assert correct in result
    assert mixed not in result


def test_field_markers_require_an_actual_term():
    assert zh_focus.words("摄影术语移轴什么意思") == ("摄影", "移轴")
    assert "术语" in zh_focus.words("摄影术语是什么意思")
    assert "术语" in zh_focus.words("摄影术语有哪些")


def test_labelled_tables_keep_context_and_refuse_layout_guesses():
    from bs4 import BeautifulSoup

    from guanlan.web import zh_directory

    html = """<article><table><caption>曝光</caption>
        <tr><th>情形</th><th>补偿</th><th>建议</th></tr>
        <tr><th>白雪</th><td>+1 EV</td><td><p>检查直方图</p></td></tr>
        <tr><th>暗部</th><td></td><td>检查细节</td></tr></table></article>"""

    def body(markup):
        tree = BeautifulSoup(markup, "html.parser")
        return zh_directory._lines([tree.article])

    assert body(html).splitlines() == [
        "曝光",
        "情形：白雪；补偿：+1 EV；建议：检查直方图",
        "情形：暗部；建议：检查细节",
    ]
    assert "补偿：+1" not in body(html.replace("<td>", '<td colspan="2">', 1))
    assert "补偿：+1" not in body(html.replace("<td></td>", ""))
    assert "检查细节" in body(html.replace("<td></td>", ""))


@pytest.mark.parametrize("query", ["鱼缸多久换一次水", "鱼缸水多长时间换一次", "鱼缸水多久换一次"])
def test_recurring_task_requires_its_own_unit_and_operation(query):
    assert zh_focus.words(query) == ("鱼缸", "换水")
    assert zh_focus.provides(
        query, "鱼缸换水参考", "例如这一组在正常运行后，每两周换水一次，并记录读数。"
    )
    assert not zh_focus.provides(query, "鱼缸换水参考", "先准备两个水桶，操作时最好使用一根软管。")
    assert not zh_focus.provides(query, "鱼缸清洁", "每隔两周擦一次玻璃，用软毛刷刷掉表面的藻。")
    assert not zh_qualifiers.interval_action("玻璃多久擦一次")
    assert not zh_qualifiers.interval_action("鱼缸不换水多久洗一次")


def test_attributed_table_contains_both_columns_and_their_actions():
    from guanlan.web import zh_handbooks

    results = zh_handbooks.search("乐队里两把吉他怎么分工", 3)
    assert results
    excerpt = results[0].snippet[:150]
    assert "吉他 1" in excerpt and "吉他 2" in excerpt
    assert "低把位" in excerpt and "高音三条弦" in excerpt
    assert "盧家宏" in results[0].title


def test_trigger_must_bind_activity_condition_and_action():
    q = "击鼓传花游戏中什么时候停止传花"
    title = "击鼓传花的玩法"
    answer = "当铃声响起时，大家立即停止传花。"
    assert zh_intent.trigger_clause(q, title, answer + "下一轮重复上面的步骤。") == answer
    assert zh_focus.provides(q, title, answer)
    assert zh_intent.trigger_clause(q, "12、" + title, "开始时不要停，" + answer) == answer
    assert zh_intent.trigger_clause(
        "跳房子什么时候开始追人", "跳房子", "当铃声响起时，守门人开始追我们。"
    )
    assert not zh_intent.trigger_clause(q, "接力游戏", answer)
    assert not zh_intent.trigger_clause(q, "击鼓传花与其他游戏合集", answer)
    for other in (
        "当铃声响起时，大家开始传花。",
        "当铃声响起时，大家立即停止击鼓。",
        "当铃声响起时，大家立刻起身。稍后停止传花。",
        "当铃声响起时，大家不要停止传花。",
        "当铃声响起时，大家还在停止传花吗？",
    ):
        assert not zh_intent.trigger_clause(q, title, other)
    assert not zh_intent.trigger_clause("击鼓传花什么时候不能停止传花", title, answer)


def test_comparatives_are_not_cardinalities():
    assert not zh_focus._counts("绑得紧一点会不会好一点，高一点还是低一点儿，这一分算谁赢")
    assert zh_focus._counts("约在下午一点集合，一分半跑完，提前一点钟到") == {
        ("1", "点"),
        ("1", "分"),
    }
    assert zh_focus._counts("长一点五米，低1分") == {("1", "点"), ("5", "米"), ("1", "分")}


def test_signal_questions_reach_the_article_reader(monkeypatch):
    from types import SimpleNamespace

    from guanlan.web import zh_articles

    candidate = SimpleNamespace(entry=SimpleNamespace(title="跳房子", topic="游戏"))
    monkeypatch.setattr(zh_articles, "_section", lambda _: "")
    monkeypatch.setattr(zh_articles, "candidates", lambda *args, **kw: [candidate])
    assert zh_articles.route("跳房子听到什么口令才开始跳格子")
    assert zh_articles.route("跳房子的格子是干嘛用的")
    assert not zh_articles.route("跳房子明年全国城市选拔赛报名政策")
    assert not zh_articles.route("跳房子空间场地租赁市场研究")


def test_extraction_uses_directional_verb_and_preserves_negation():
    from guanlan.web import zh_handbooks

    assert zh_handbooks._words("过滤网怎么从壳体拆下来") == ("过滤网", "壳体", "拆下")
    assert zh_handbooks._words("怎样把纸盒拿起来") == ("纸盒", "拿起")
    for q in ("怎样避免把螺丝拧下来", "怎么防止电池弹出来", "拆下来以后怎么装"):
        assert not zh_intent.directional_action(q)


def test_separate_intended_use_from_material_and_keep_long_query_tail():
    from guanlan.web import zh_handbooks

    assert zh_handbooks._words("用棉线代替鱼线行不行") == ("棉线", "鱼线")
    assert zh_handbooks._words("手工课用棉线作为书签行不行") == ("手工课", "棉线", "书签")
    assert "当地" in zh_handbooks._words("如何使用当地材料搭棚")
    words = zh_handbooks._words("镜头、滤镜、相机、背包、支架、快门、曝光、焦距、白平衡、光圈、星空、摄影怎么对焦")
    assert len(words) == 10 and words[0] == "镜头" and words[-1] == "对焦"


def test_short_literal_queries_preserve_the_compound_and_a_second_concept():
    from guanlan.web import china

    q = "电动牙刷刷头用完竖放还是横放"
    assert china._index_terms(q, "chinanews", None) == "电动牙刷 刷头"
    assert china._index_terms(q, "netease_web", None) == "电动牙刷"
    q = "长毛猫家里用木屑当猫砂行不行"
    assert china._index_terms(q, "cctv_web", None) == "长毛猫 木屑"
    assert "行不行" not in china._index_terms(q, "csdn_web", None)
    assert china._question_text(q) == q
    for protected in (q + " site:example.com", f'"{q}"'):
        assert china._index_terms(protected, "cctv_web", None) == protected


def test_two_independent_words_lost_to_a_crossing_pair(monkeypatch):
    # Synthetic cut. The dictionary recognizes only a pair across the boundary.
    text = "木工描线角度"
    monkeypatch.setattr(zh_phrases, "learned", lambda _: frozenset({"木工", "描线"}))
    monkeypatch.setattr(
        zh_phrases, "_lexemes", lambda _: (frozenset(), frozenset({"木工", "描线", "角度"}))
    )
    monkeypatch.setattr(zh_phrases.zh_terms, "index_words", lambda _: ("木工", "线角"))
    assert zh_phrases.segment(text) == ("木工", "描线", "角度")
    monkeypatch.setattr(zh_phrases.zh_terms, "index_words", lambda _: ("木工", "描线角"))
    assert "角度" not in zh_phrases.segment(text)


def test_activity_verb_needs_the_whole_handbook_subject():
    from guanlan.web import zh_handbooks

    join = zh_handbooks._title_compound
    assert join("学插花", "插花 · 斜剪花枝") == "学插"
    assert not join("学插花", "花卉 · 插花造型")
    assert not join("电吉他", "吉他 · 音高")
    assert not join("画画布", "画布 · 裁剪")
