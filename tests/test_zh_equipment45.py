"""A section of a product manual cannot silently turn into generic advice."""

import pytest

from guanlan.web import zh_handbooks as manuals

HEADING = "摄影 · 【型号 Opto R-20】相机的电池充电"
BODY = "按说明装入电池，连接充电线。"


@pytest.mark.parametrize("name", ("Opto R-20", "opto r 20", "OPTO R20", "Opto R–20"))
def test_scoped_guide_accepts_typographic_model_variations(name):
    query = f"{name} 相机的电池充电"
    assert manuals._applies(query, HEADING, BODY, manuals._words(query))


@pytest.mark.parametrize(
    "name",
    (
        "",
        "R-20",
        "Opto",
        "Opto R-2",
        "Opto R-200",
        "Opto R-20S",
        "Opto R-20 Pro",
        "Opto R-20+",
        "Opto R-20 II",
        "ZOpto R-20",
        "Opto R-20-5",
        "Opto R-20 2",
    ),
)
def test_inexact_model_is_not_evidence(name):
    query = f"{name} 相机电池充电"
    assert not manuals._applies(query, HEADING, BODY, manuals._words(query))


def test_same_product_different_question():
    query = "Opto R-20 相机怎么换镜头"
    assert not manuals._applies(query, HEADING, BODY, manuals._words(query))
    assert manuals._applies(query, "摄影 · 更换镜头", "参考说明书", manuals._words(query))


def test_archived_model_is_also_indexed_without_hyphen():
    assert "r20" in manuals.tokens(HEADING)


def test_implicit_child_game_at_a_specific_age():
    words = manuals._words("两岁半在家玩拼图游戏")
    assert "拼图" in words and "玩拼" not in words and "半在" not in words
    assert manuals._age_context(
        "两岁半在家玩拼图游戏", "两岁半宝宝的拼图游戏", "和家人一起在家玩。"
    )
    assert not manuals._age_context("两岁半在家玩拼图游戏", "两岁半宝宝的听力游戏", "在家玩。")


def test_shared_part_does_not_override_wrong_action():
    query = "Opto R-20 相机电池怎么拆卸"
    assert not manuals._applies(query, HEADING, BODY, manuals._words(query))


def test_yes_no_requires_the_short_verb():
    query = "金属笔尖平时要磨吗"
    assert manuals._requested_field(query, "清洁笔尖", "按说明清洗即可。") < 0
    assert manuals._requested_field(query, "打磨笔尖", "通常无须打磨。") > 0


def test_child_game_needs_the_requested_material_even_without_age():
    q = "小朋友用积木玩搭桥游戏"
    assert not manuals._age_context(q, "亲子游戏 · 搭桥游戏", "孩子用纸片搭桥。")
    assert manuals._age_context(q, "亲子游戏 · 搭桥游戏", "孩子用积木搭桥。")


def test_paired_component_and_procedure():
    plan = manuals.zh_intent.analyze("婴儿奶瓶的螺纹和盖子怎么刷洗")
    assert plan and not plan.compatible("奶瓶放进带盖子的篮子")
    assert not plan.compatible("奶瓶表面用水刷洗")
    assert plan.compatible("用小刷子刷洗奶瓶盖子")
    assert plan.compatible("奶瓶的螺纹和盖子都要洗净")
