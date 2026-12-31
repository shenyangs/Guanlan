"""Synthetic fixtures for signed-off article layouts, links and answer passages."""

import pytest

from guanlan.source_seeds import direct_source_seeds
from guanlan.web import zh_directory as directory
from guanlan.web import zh_focus as focus
from guanlan.web import zh_handbooks as books
from guanlan.web import zh_qualifiers as qualifiers
from scripts.build_zh_articles import extract


def test_change_of_state_needs_a_repeated_noun_in_a_remedy_chapter():
    args = ("画框发霉了怎么处理", ("画框", "发霉"))
    chapter = "装裱 · 画框的霉斑怎么处理"
    text = "画框出现霉点先隔离，让专业人员检查霉斑范围。"
    assert books._chapter_alias(*args, chapter, text) == "发霉"
    assert not books._chapter_alias(*args, "装裱 · 画框怎样防霉", text)
    assert not books._chapter_alias(*args, "装裱 · 画布的霉斑怎么处理", text)
    assert not books._chapter_alias(*args, chapter, "画框出现霉点先隔离。")
    assert not books._chapter_alias("画框发霉是什么意思", args[1], chapter, text)
    assert not books._chapter_alias(*args, chapter, text.replace("画框", "画布"))


def test_two_locations_do_not_identify_the_object_being_placed():
    args = ("机箱的风扇放前面还是后面", ("机箱", "风扇", "前面", "后面"), "机箱")
    assert books._chapter_fit(*args, "电源放前面还是后面", "电源一般放后面。") is None
    assert books._chapter_fit(*args, "进风", "风扇可以装在前面进风。") is not None
    assert books._chapter_fit(
        "机箱放左边还是右边", ("机箱", "左边", "右边"), "机箱", "摆放", "留好散热空间。"
    ) is not None


def test_identification_verb_is_not_a_subject():
    args = ("怎么判断木材的纹理", ("判断", "木材", "纹理"))
    heading = "木材 · 纹理的走向"
    good = "观察纹理方向。"
    assert books._context_hit(*args, heading, good)
    assert not books._context_hit(*args, heading, "确认树种。")
    assert books._chapter_fit(*args, "木材", "纹理的走向", good) > books._chapter_fit(
        *args, "木材", "判断颜色", "观察颜色。"
    )
    args = ("怎么挑一张合适的桌子", ("一张", "桌子"))
    assert books._chapter_fit(*args, "桌子", "尺寸", "看桌腿。") == 0
    args = ("家具怎么挑一张合适的桌子", ("家具", "一张", "桌子"), "家具")
    assert books._chapter_fit(*args, "桌子尺寸", "要看大小。") > books._chapter_fit(
        *args, "桌子日常维护", "擦拭桌面。"
    )


def test_leading_role_is_not_a_second_request():
    words = ("业余", "摄影", "对焦")
    question = "业余摄影如何对焦"
    section = "风光摄影 · 手动对焦"
    body = "风光摄影可放大预览画面，转动对焦环直到目标清晰。"
    assert books._context_hit(question, words, section, body)
    assert books._addresses_task(question, words, section, body)
    assert not books._addresses_task(question, words, "风光摄影 · 业余摄影", "摄影的历史。")
    assert not books._context_hit(question, words, "风光摄影 · 手动曝光", body)
    assert not books._context_hit(question, words, "风光摄影 · 手动对焦", "拍摄前打开预览。")
    assert not books._context_hit(
        "水下摄影如何对焦", ("水下", "摄影", "对焦"), section, body
    )


def test_yes_no_auxiliaries_cannot_prove_a_material_property():
    words = ("紫砂", "茶壶", "的壶", "不会", "漏水")
    args = ("紫砂茶壶的壶嘴会不会漏水", words, "紫砂茶壶 · 壶嘴的设计")
    assert not books._addresses_task(*args, "茶壶的壶嘴不会影响盖子的外形。")
    assert books._addresses_task(*args, "有裂缝的壶嘴可能漏水。")


@pytest.mark.parametrize(
    ("intent", "prefix", "question", "lookup"),
    [
        ("entertainment", "ent:", "课间游戏怎么分组", "怎么查电影票房排名"),
        ("finance_quote", "finance:", "相机可以实时预览吗", "怎么查看股票行情"),
        ("weather_disaster", "weather:", "夏天气温高怎么保存黄油", "气象台预警等级怎么看"),
        ("local", "policy:", "坐公交怎么转车", "怎么查政府补贴政策"),
    ],
)
def test_directory_fallback_requires_lookup_signal(intent, prefix, question, lookup):
    def includes_entry(query):
        rows = direct_source_seeds(query, intents=[intent], scopes=["local_official"] if intent == "local" else [])
        return any(seed["seed_id"].startswith(prefix) for seed in rows)

    assert not includes_entry(question)
    assert includes_entry(lookup)

TEXT = (
    "检查时先把物品平放在桌面上，沿着接缝检查表面有没有破损。"
    "接着用软布擦去灰尘，再把各部分分开放进盒子中，保持干燥。如果发现裂缝，不要继续使用，记得联系售后人员安排维修。"
)
CASES = [
    (
        "www.chen-xiang.com/zhishi/index_2.html",
        "/zhishi/47.html",
        "如何清理香炉",
        '<ul class="articleCon"><li><h2><a {a}>{t}</a></h2></li></ul>',
        '<div class="art_area">{b}</div>',
    ),
    (
        "www.shufawang.cn/ybjx/",
        "/ybjx/" + "a" * 32 + ".html",
        "如何保养笔尖",
        '<a rel="bookmark" {a}>{t}</a>',
        '<article id="content">{b}</article>',
    ),
    (
        "www.turtle-sir.com/technology/0-3.html",
        "/technology/siyang/456.html",
        "如何搭建晒台",
        '<div class="news"><h4><a {a}>{t}</a></h4></div>',
        '<div class="content_text">{b}</div>',
    ),
    (
        "www.imuyi.com/ciwei/",
        "/c/234567.html",
        "迷你刺猬的用品收纳方法",
        '<ul class="muyi-list"><li><h2><a {a}>{t}</a></h2></li></ul>',
        '<div class="muyi-article">{b}</div>',
    ),
    (
        "www.youjiao.com/sejy/jtjy/",
        "/e/20230101/b31ca3a32d1a2.shtml",
        "幼儿园游戏器具摆放方法",
        '<div class="bk-item"><div class="ft16"><a {a}>{t}</a></div></div>',
        '<div class="content">{b}<p>相关推荐</p><p>其他文章不计入正文</p></div>',
    ),
    (
        "www.zhibojiaoshi.com/guides",
        "/guides/case-101",
        "吉他琴盒的日常保养",
        '<a class="article-card" {a}><h2>{t}</h2></a>',
        '<div class="prose-custom">{b}</div>',
    ),
    (
        "i.lvshiminglu.com/archives/",
        "/blog/3671.html",
        "怎样保养自己的球拍",
        '<div class="archives-group"><article><a {a}>{t}</a></article></div>',
        '<section class="article-content">{b}</section>',
    ),
    (
        "www.joiebaby.com.cn/knowledge/yingertuiche/",
        "/knowledge/how-to-pack-stroller/",
        "婴儿推车如何收纳",
        '<h3 class="entry-title"><a {a}>{t}</a></h3>',
        '<div class="td-post-content">{b}</div>',
    ),
]


@pytest.mark.parametrize(
    ("query", "words", "heading", "body", "expected"),
    [
        ("水彩调色的步骤", ("水彩", "调色", "步骤"), "水彩 · 装裱步骤", "分步装裱。", False),
        ("水彩调色的步骤", ("水彩", "调色", "步骤"), "水彩 · 调色", "从浅至深。", True),
        ("怎么给长毛兔洗澡", ("长毛兔", "洗澡"), "毛兔护理 · 毛发打结", "长毛兔梳毛要轻。", False),
        ("宠物蜥蜴用什么灯", ("宠物", "蜥蜴", "什么灯"), "宠物鱼 · 鱼缸用什么灯", "搭配灯具。", False),
        ("怎么教侏儒兔子上手", ("侏儒", "兔子", "上手"), "兔子 · 侏儒兔饮食", "要准备牧草。", False),
        ("怎么给长毛兔梳毛", ("长毛兔", "梳毛"), "毛兔护理 · 日常护理", "长毛兔要慢慢梳毛。", True),
    ],
)
def test_manual_needs_evidence_beyond_category(query, words, heading, body, expected):
    assert books._addresses_task(query, words, heading, body) is expected


@pytest.mark.parametrize("site,path,title,link,layout", CASES)
def test_follow_only_listed_articles_and_read_the_right_region(site, path, title, link, layout):
    origin = "https://" + site
    anchor = link.format(t=title, a=f'href="{path}" title="{title}"')
    html = f"<html><body>{anchor}{anchor}</body></html>"
    rows = list(directory.entries(origin, html))
    assert len(rows) == 1
    assert rows[0].title.endswith(title) and rows[0].url.endswith(path)
    article = layout.format(b=f"<p>{TEXT}</p>")
    page = f'<html><head><title>{title}</title></head><body><h1 class="ft20">{title}</h1>{article}<footer>友情链接</footer></body></html>'
    body = directory.article(rows[0], page)[0]
    assert "接缝" in body and "干燥" in body
    assert "友情链接" not in body and "其他文章" not in body


@pytest.mark.parametrize(
    "url,heading,layout",
    [
        ("onj.lccmw.com/abde.html", "", '<div class="content">{b}</div>'),
        (
            "m.airmb.com/xingyue/12345.html",
            "",
            '<div class="article-detail"><div class="content">{b}</div></div>',
        ),
        ("www.starbucks.com.cn/coffee-blog/test/", "", '<section class="body">{b}</section>'),
        (
            "beiyecoffee.com/learning-center/map/sample.html",
            "",
            '<article class="concept-text">{b}</article>',
        ),
        ("i.ifeng.com/c/8Bcdef789XY", "", '<article><div class="articleText">{b}</div></article>'),
        (
            "edu.sdnews.com.cn/subject/123-ab12.html",
            'class="news-name"',
            '<div class="news-detail">{b}</div>',
        ),
        (
            "www.thepaper.cn/newsDetail_forward_12345678",
            'class="title__5eA"',
            '<div class="cententWrap__4bx">{b}</div>',
        ),
    ],
)
def test_edited_article_requires_current_main_region(url, heading, layout):
    source = "https://" + url
    article = layout.format(b=f"<p>{TEXT}</p>")
    page = (
        f"<html><body><h1 {heading}>器具的保管方法</h1>{article}<aside>热搜榜</aside></body></html>"
    )
    (row,) = directory.entries(source, page)
    expected = "咖啡 · " if "coffee" in url else "文玩 · " if "airmb" in url else ""
    assert row.title == expected + "器具的保管方法"
    assert "接缝" in directory.article(row, page)[0]
    assert not directory.article(row, page.replace("器具的保管方法", "每日新闻和访谈"))[0]


def test_short_faq_must_be_an_isolated_complete_answer():
    url = "https://pigeon.cn/faq/qadetail.html?id=1234"
    answer = "请先把外圈轻轻取下来，按顺序摆好。擦干密封面，再对准标记装回去。"
    html = '<div class="content-main"><h2>外圈清理后如何装回？</h2>'
    part = f'<div data-gs-group="">{answer}</div>'
    page = html + part + "</div>"
    (row,) = directory.entries(url, page)
    assert directory.article(row, page)[:2] == (answer, "faq_answer")
    assert not list(directory.entries(url + "&extra=1", page))
    for bad in (
        page.replace("去。", "去"),
        page.replace(part, part * 2),
        page.replace(part, "<h2>可能还有其他问题</h2>" + part),
        page.replace(part, part.replace(answer, "请参阅" + answer)),
        page.replace(answer, f'<a href="/index">{answer}</a>'),
    ):
        assert not list(directory.entries(url, bad))
        assert not directory.article(row, bad)[0]


def test_forum_original_post_not_replies_or_schema_fallback():
    url = "https://bbs.newwise.com/thread-987654-1-1.html"

    def post(k, link, body):
        return f"""<div id="post_{k}"><div class="pi"><strong><a href="{link}">第{k}楼</a></strong></div>
            <table><tr><td class="t_f">{body}</td></tr></table></div>"""

    first = post(1, "thread-987654-1-1.html", TEXT)
    reply = post(2, "redirect.php?goto=8", "回帖人的见解" * 24)
    page = f"""<html><body><span id="thread_subject">模型的保存方法</span>
        <div id="postlist">{first}{reply}</div></body></html>"""
    (row,) = directory.entries(url, page)
    body = directory.article(row, page)[0]
    assert "接缝" in body and "回帖" not in body
    assert not directory.article(row, page.replace(first, ""))[0]
    assert not directory.site_for(url.replace("-1-1", "-2-1"))


def test_named_game_questions_do_not_lend_each_other_answers():
    url = "https://cunlema.cn/game/a-board-game"
    page = f"""<html><body><main class="read"><h1>星星棋</h1>
        <details><summary>纸棋盘如何保管？</summary><p>{TEXT}</p></details>
        <details><summary>开局时应该由谁先走棋？</summary><p>由玩家事先约定顺序，决定由谁先走，并根据此顺序出牌。第一轮结束后，顺序不变，在整个游戏结束后再调整。</p></details>
        </main></body></html>"""
    (row,) = directory.entries(url, page)
    parts = extract(row, page)
    assert isinstance(parts, dict) and len(parts) == 2
    assert all("星星棋" in t for t in parts)
    assert all("走棋" not in q or "接缝" not in b for q, b in parts.items())


def test_sibling_links_are_same_origin_instructional_and_meet_the_section_filter():
    site, path, title, _, layout = next(case for case in CASES if case[0].startswith("www.turtle-sir.com/"))
    origin = "https://" + site
    url = "https://www.turtle-sir.com" + path
    item = directory.Entry(url, title, "养龟", origin)
    links = "".join(
        f'<a href="{href}">{name}</a>'
        for href, name in [
            ("609.html", "养殖设备展览如何参观"),
            ("610.html", "拍摄小技巧"),
            ("611.html", "新手饲养常见问题"),
            ("https://example.org/u", "喂食方法"),
            ("612.html", "饲养用品优惠活动"),
            ("613.html", "养殖行业新闻"),
        ]
    )
    body = layout.format(b=f"<p>{TEXT}</p>")
    page = f"<html><head><title>{title}</title></head><body><h1>{title}</h1>{body}{links}</body></html>"
    assert [r.title for r in directory.article(item, page)[2]] == ["新手饲养常见问题"]


def test_grammatical_bridges_in_headings_do_not_waive_negative_or_quantity():
    title = "盆栽生长期间湿度怎样维持"
    terms = ("盆栽生长湿度", "维持")
    assert qualifiers._phrase_fit(terms, title, "")[1]
    assert not qualifiers._phrase_fit(terms, "盆栽生长慢，温湿度如何维持", "")[1]
    assert not qualifiers._phrase_fit(terms, "盆栽生长期间湿度", "")[1]
    assert not focus.conditions_met("盆栽生长湿度不用喷水怎么维持", title, "要经常喷水。")
    assert not focus.conditions_met("盆栽生长湿度怎么维持50%", title, "建议把湿度维持在90%。")
    assert focus.conditions_met("盆栽生长湿度怎么维持50%", title, "建议把湿度维持在50%。")


def test_distinguish_lengths_and_read_han_numerals():
    body = (
        "成鱼的体长约十二厘米，水深要根据品种决定，不能照搬其他品种的经验。"
        "如果在室内饲养，需要注意通风和光照。准备好放置的地方后，再平稳放置鱼缸。"
        * 3
        + "\n放养前先确认环境。水深一般在二十厘米到二十五厘米之间，还应该留出高度。"
    )
    _, snippet = focus.window("观赏鱼水深多少合适", "观赏鱼的体长和饲养水深", body)
    assert "二十厘米" in snippet[:150]


def test_introductions_do_not_displace_steps():
    intro = "名称：台灯如何保养 作者：照明协会 今天我们跟大家讲一下台灯保养这个问题。"
    _, text = focus.window(
        "台灯怎么保养", "台灯怎么保养", intro * 5 + "\n保养台灯应注意以下事项。" + TEXT
    )
    assert "接缝" in text[:150] and "讲一下" not in text[:80]

@pytest.mark.parametrize(
    ("question", "name", "method", "noise"),
    [
        ("模型木屑应该磨多粗", "模型木屑", "使用偏粗的颗粒，大小接近海盐。", "仔细检查"),
        ("手工布偶的填充物要多软", "手工布偶", "填充物选用偏软的材料，按压之后应能弹起。", "反复检查"),
        ("扎染布料的绑绳松紧怎么选", "扎染布料", "绑绳要松紧适中，以免染液完全渗不进去。", "放松心情"),
    ],
)
def test_descriptive_scale_instead_of_repeated_subject(question, name, method, noise):
    generic = f"{name}的处理可分成好几个阶段。大家要{noise}，新手往往会忘了这一步。"
    body = generic * 6 + "\n" + method + "如果不确定，可以找一些边角料试验。"
    assert method in focus.window(question, name + "制作方法", body)[1]



def test_numbered_variants_keep_the_instruction_instead_of_the_outline():
    body = (
        "1\n横推。把木块放平，慢慢朝着对面平推，直到木块贴紧挡板，手指离开桌面。\n"
        "2\n斜推。让木块转一个角度，然后沿着左边的凹槽把木块推到轨道末端，动作尽量连贯。\n"
        "3\n直推。把木块对准缺口后，从缺口中央推出去，保持方向不变。\n"
        "4\n今天练习的是三种手法。1.横推。2.斜推。3.直推。"
    )
    assert "沿着左边" in focus._enumerated_definition("木块斜推怎么练", body)
    assert "直推" not in focus._enumerated_definition("木块斜推怎么练", body)
    assert not focus._enumerated_definition("木块斜推和直推怎么练", body)
    assert not focus._enumerated_definition("木块斜推怎么练", body.split("\n4")[0])


def test_explicit_procedure_does_not_mix_parallel_methods():
    steps = (
        "步骤1：取出一个正方形的纸盒。\n"
        "步骤2：用一条丝带围住这个纸盒。\n"
        "步骤3：最后在上面打一个活结。"
    )
    topic = "用丝带包装纸盒"
    keys = ("丝带", "纸盒")
    assert focus._procedure_scores("纸盒怎么用丝带包装", steps, keys, topic)
    assert not focus._procedure_scores("纸盒怎么用丝带包装", steps + "\n" + steps, keys, topic)
    assert not focus._procedure_scores("包装纸盒第二步怎么做", steps, keys, topic)
    assert not focus._procedure_scores("纸盒怎么用丝带包装", steps, keys, "包装纸箱")



def test_bilingual_gloss_keeps_field_and_full_explanation():
    title = "挑选材料的小知识"
    question = "织物中的GSM是什么意思"
    definition = "每平方米克重（GSM）是指一平方米布料所具有的质量，用克表示。"
    context = "这是一种织物的规格，表示布料按面积计量时的厚重程度。"
    body = context + "织物的标注方式还取决于地区。" * 14 + definition
    passage = focus.window(question, title, body)[1]
    assert passage == context + " … " + definition
    assert focus.conditions_met(question, title, passage)
    assert focus.window(question, "织物说明", body)[1] == definition


@pytest.mark.parametrize("gap", ["\nQ：其它织物呢？\n", "严禁直接接触织物。", "织物分类" * 620])
def test_do_not_bridge_unrelated_glosses(gap):
    from guanlan.web import zh_intent

    question = "织物中的GSM是什么意思"
    title = "材料选择"
    context = "这是一种织物的规格，表示布料按面积计量时的厚重程度。"
    definition = "每平方米克重（GSM）是指一平方米布料所具有的质量，用克表示。"
    assert not zh_intent.gloss(question, title, context + gap + definition)
    assert not zh_intent.gloss(question, title, definition)
    assert not zh_intent.gloss(question, "织物", definition.replace("GSM", "GSM2"))



def test_guitar_lessons_preserve_credit_and_provenance():
    from scripts.build_zh_handbook_index import _guitar
    from scripts.build_zh_manuals import guitar_guides

    lessons = list(guitar_guides())
    assert lessons
    for row in lessons:
        url = row["url"]
        assert _guitar(url, row)
        assert not _guitar(url + ".invalid", row)
        for field in ("source", "license", "original_html_sha256"):
            assert not _guitar(url, dict(row, **{field: ""}))
        label = books._credit(url, row["source"], row["license"])
        assert row["source"] in label and "简体节选" in label


def test_included_handbook_offline_returns_attributed_lesson():
    cards = books.search("电吉他怎么练右手闷音", 3)
    assert any(
        "盧家宏" in card.title
        and card.url.startswith("https://www.guitarlu.net/lesson-")
        and "手掌" in card.snippet
        for card in cards
    )



def test_only_practical_columns_count_and_citations_are_not_answers():
    origin = "https://chanshi123.com/yingwu/page/2"
    article = "https://chanshi123.com/yingwu/12567"
    title = "如何布置鹦鹉的玩具"
    anchor = '<article><h2 class="entry-title"><a rel="bookmark" href="{}">{}</a></h2></article>'
    page = anchor.format(article, title) + anchor.format(article + "9", "鹦鹉价格行情")
    (row,) = directory.entries(origin, page)
    assert row.url == article
    html = (
        f'<h1 class="page-title">{title}</h1><div class="entry-content">'
        f"<p>准备工作可以参考资料中的示意图。</p><p>{TEXT}</p>"
        "<p>引用来源：</p><ul><li>饲料购买指南</li></ul></div>"
    )
    body = directory.article(row, html)[0]
    assert "参考资料" in body and "接缝" in body and "购买指南" not in body
    assert not directory.site_for(article + "?page=2")



def test_running_step_labels_start_at_first_action_and_respect_qualifiers():
    title = "清理画笔的方法"
    steps = (
        "第一步是清理画笔。\n将画笔放入清水里，先把笔尖上的颜色轻轻洗去。\n"
        "吸干水分是第二步。\n用软布沿笔毛方向轻按，再平放晾干。"
    )
    article = "使用过的画笔要经常清洗，保管也很重要。\n" + steps
    words = ("清理", "画笔")
    scores = focus._procedure_scores("怎么清理画笔", article, words, title)
    assert list(scores) == [article.index("第一步")]
    assert not focus._procedure_scores("清理画笔第二步怎么做", article, words, title)
    assert not focus._procedure_scores("怎么清理画笔", article + "\n" + steps, words, title)
    assert not focus._procedure_scores("怎么清理画笔", article, words, "调色板的方法")


def test_catalog_merchandise_is_not_article_text():
    url = "https://www.maigoo.com/goomai/7654321.html"
    title = "水彩画笔怎么清理"
    item = directory.Entry(url, title, "", "https://www.maigoo.com/goomai/list_111.html")
    page = f"""<html><head><title>{title}</title></head><body><h1>{title}</h1><div class="articlecont">
    <p>画完画之后要及时清洗，不能让颜料在毛笔里面干掉。</p>
    <ul class="md_product"><li>热门商品 画笔 月销一万</li></ul>
    <div class="dpro_title">加载更多</div>
    <p>先将画笔放入清水，轻轻摆动洗去颜色，再用软布包住笔尖吸干水分。</p>
    </div></body></html>"""
    body = directory.article(item, page)[0]
    assert "轻轻摆动" in body and "及时清洗" in body
    assert "月销" not in body and "加载更多" not in body



def test_sewing_directory_keeps_method_outside_tags_and_other_posts():
    origin = "https://www.hanfuge.com/category/%e6%89%8b%e4%bd%9c%e5%ad%a6%e9%99%a2"
    (article,) = directory.entries(origin, """
        <posts><h2 class="item-heading"><a href="/320.html">汉服手作增补教程</a></h2>
        <div class="item-excerpt">缝制入门</div></posts>
        <a href="/321.html">其他推荐</a>
    """)
    assert article.description == "缝制入门"
    content = "将布条顺着布边铺平，沿边缘向内折好，用固定针别住两端，然后从一侧开始缝制，完成后再抽出固定针。"
    text = directory.article(article, f"""
        <h1 class="article-title">汉服手作增补教程</h1>
        <div class="article-content"><div class="wp-posts-content"><p>{content * 3}</p></div>
        <div class="article-tags">#标签：缝制入门</div></div>
    """)[0]
    assert content in text and "标签" not in text


def test_named_stage_finds_one_specific_operation_and_avoids_sibling():
    query = "木刻版画怎么上墨"
    title = "木刻版画制作教程，刻版上墨与拓印"
    body = (
        "木刻版画的上墨有很多讲究，动手之前我们先说一说制作的由来。\n"
        + "准备好合适的桌子及各式工具。\n" * 9
        + "第 1 步：刻版\n把图案转移到木板上，按图样刻出空白的位置。\n"
        + "第 2 步：上墨\n把油墨摊开，用胶辊在平板上滚匀，然后在刻好的版面上均匀滚动。\n"
        + "第 3 步：拓印\n把纸铺在版面上，轻轻压住纸张的一角再操作。"
    )
    assert focus.window(query, title, body)[1].startswith("第 2 步：上墨")
    keys = focus.words(query)
    assert not focus._named_stages(query, body.replace("第 3 步", "第 1 步"), keys, title)
    assert not focus._named_stages(query, body.replace("拓印", "上墨"), keys, title)
    assert not focus._named_stages(query, body, keys, "油画颜料选购")


def test_named_label_needs_actionable_directions_after_it():
    query = "机械表怎么看日期窗口"
    header = "机械表表盘入门"
    prefix = "表盘有很多类型，每一种都有不同的用途。\n" * 11
    section = "日期窗口：识别方法\n将表盘向上，先把表冠转到右边，找到数字三旁边的小方窗。"
    keys = focus.words(query)
    assert focus._named_stages(query, prefix + section, keys, header)
    assert not focus._named_stages(query, prefix + section.splitlines()[0], keys, header)
    assert not focus._named_stages(query, prefix + section + "\n" + section, keys, header)



@pytest.mark.parametrize(
    ("question", "answer"),
    [("相机能用几年", "十几年"), ("相机保修期是几年", "保修期为一年")],
)
def test_duration_has_to_describe_the_requested_attribute(question, answer):
    body = (
        "这款相机发布于2020年5月，保修期为一年，购买凭证需要妥善保管。\n"
        + "购买时可选择不同的机身颜色，并注意配件是否齐全。" * 12
        + "\n正常使用和保养的情况下，相机的使用寿命可以达到十几年，不同环境下有一定差异。"
    )
    _, passage = focus.window(question, "相机产品说明书", body)
    assert answer in passage[:150]
    assert not focus._YEARS_VALUE.search("发表于2024年3月")
