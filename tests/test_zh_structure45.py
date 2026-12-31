"""A presentational shortcut must not cross an article's evidence boundaries."""

import zlib

import pytest

from guanlan.web import zh_intent as intent
from guanlan.web import zh_phrases, zh_structure
from guanlan.web.zh_directory import BODY, TITLE


def test_distinct_variants_require_explicit_subject_and_order():
    q = "双层滤纸怎么折"
    title = "双层滤纸与单层滤纸的折法"
    intro = "两种滤纸的形式不同，各有自己的特点。"
    yes = "双层滤纸折的时候要先将两条短边依次对齐，再压平重叠的边，留下细长的尖角。"
    no = "单层滤纸折的时候要先将尖角向上对齐，然后用力压平重叠的部分。"

    def excerpt(*lines):
        return zh_structure.preferred(q, title, "\n".join((intro, *lines)), intro, None)

    assert excerpt(no, yes) == excerpt(yes, no) == yes
    assert not excerpt(no)
    assert not excerpt(yes, yes.replace("短边", "长边"))
    assert not excerpt("错误示范：", yes)
    assert not excerpt(yes.replace("，再", "，"))
    assert not excerpt(yes.replace("。", "？"))
    assert not excerpt(yes[:-1])


def test_attested_operands_keep_lexical_boundaries(monkeypatch):
    learned = frozenset({"花盆", "木架", "剪刀", "搬运", "画板"})
    monkeypatch.setattr(
        zh_phrases.zh_terms, "_entry", lambda w: (3, "n") if w == "装饰品" else (0, "")
    )
    split = zh_phrases._boundary_words
    assert split("装木架把花盆放稳", ("装木架", "花盆"), learned) == ("木架", "花盆")
    assert split("木架在室内", ("木架在", "室内"), learned) == ("木架", "室内")
    assert split("剪刀把", ("剪刀把",), learned) == ("剪刀把",)
    assert split("装饰品", ("装饰品",), learned | {"饰品"}) == ("装饰品",)


def test_rare_title_masks_have_exact_bounded_length():
    title = bytes((TITLE, 0, 0, 0))
    body = bytes((BODY, 0, 0, 0))
    packed = zlib.compress(16 * body + title)
    assert zh_phrases._appears_in_title(1, title)
    assert zh_phrases._appears_in_title(17, packed)
    assert not zh_phrases._appears_in_title(17, zlib.compress(17 * body))
    for bad in (packed[:-2], packed + b"junk", zlib.compress(title * 150), b"x"):
        assert not zh_phrases._appears_in_title(17, bad)
    assert not zh_phrases._appears_in_title(101, zlib.compress(101 * title))
    assert not zh_phrases._appears_in_title(1, title[:3])


def test_three_independent_headings_have_visible_omissions():
    q = "夜间人像常见的构图错误有哪些"
    body = (
        "夜间人像的构图错误主要有以下三种：\n"
        "一、头部贴近边缘\n取景时不要只看中心。\n"
        "二、背景灯光太亮\n灯牌会抢走观众的注意力。\n"
        "三、水平线倾斜\n留意画面里的参考线。"
    )
    shown = zh_structure.preferred(q, "夜间人像构图", body, body[:36], intent.analyze(q))
    assert "一、头部贴近边缘 … 二、背景灯光太亮 … 三、水平线倾斜" in shown
    for piece, substitute in [
        ("主要有以下三种", "主要有以下四种"),
        ("三、", "四、"),
        ("二、", "2."),
        ("取景时", "警告：取景时"),
        ("灯牌", "问：幼儿组要注意什么？\n灯牌"),
        ("水平线倾斜", "注意事项"),
    ]:
        assert not zh_structure._outline(q, body.replace(piece, substitute).splitlines())


def test_restore_exact_header_not_adjacent_similar_entry():
    q = "相机出现闪烁的红灯表示什么意思"
    body = (
        "绿灯 (Green)\n特点：连续点亮。\n含义：写入完成，可以检查图片。\n"
        "红灯 (Red)\n特点：每隔一秒闪烁一次。\n含义：相机正在录像，请检查录像计时。"
    )
    excerpt = zh_structure.preferred(q, "相机面板指示", body, "", intent.analyze(q))
    assert excerpt.startswith("红灯 (Red)") and "相机正在录像" in excerpt
    assert "写入完成" not in excerpt
    assert not zh_structure._caption(q, (body + "\n" + body).splitlines())


def test_parallel_first_sentences_are_not_substring_matches():
    q = "制作窗帘用棉布和麻布有什么区别"
    title = "制作窗帘：棉布和麻布"
    body = (
        "麻布表面的纹理明显，布面比较挺括。选购时看宽度。\n"
        "挑选窗帘时还要留意窗框尺寸。\n"
        "棉布通常柔软一些，垂下时容易形成褶皱。"
    )
    plan = intent.analyze(q)
    assert plan and plan.pairs
    result = zh_structure.preferred(q, title, body, "", plan)
    assert result == "麻布表面的纹理明显，布面比较挺括。 … 棉布通常柔软一些，垂下时容易形成褶皱。"
    for change in ("警告：", "问：", "儿童组"):
        assert not zh_structure.preferred(q, title, body.replace("挑选", change), "", plan)
    assert not zh_structure.preferred(q, title, body.replace("麻布", "棉麻布"), "", plan)


_STEPS = "1.先取出一束棉线作为书签的流苏。2.用手按住中间后固定在书签上。3.然后把末端的棉线修剪整齐。"
_TITLE = "手工制作棉线书签流苏"
_QUERY = "在家怎么用棉线手工制作书签的流苏"


def test_recover_only_the_steps_that_produced_the_current_fragment():
    plan = intent.analyze(_QUERY)
    assert plan
    shown = _STEPS[_STEPS.index("2.") :]
    recovered = intent.complete_steps(plan, _TITLE, _STEPS + "\n第二种：\n另取工具。", shown)
    assert recovered.startswith("1.先取出") and " 3.然后" in recovered
    assert "第二种" not in recovered


@pytest.mark.parametrize(
    "body",
    [
        "警告：" + _STEPS,
        _STEPS.replace("然后把", "严禁把"),
        _STEPS.replace("然后把", "儿童组把"),
        _STEPS.replace("2.", "4."),
        _STEPS.replace("1.", "1.5"),
        _STEPS + "操作细节。" * 36,
        _STEPS.replace("用手按住", "先取另一种材料"),
    ],
)
def test_no_step_reconstruction_across_gaps_or_different_methods(body):
    plan = intent.analyze(_QUERY)
    assert plan
    assert not intent.complete_steps(plan, _TITLE, body, _STEPS[_STEPS.index("2.") :])
