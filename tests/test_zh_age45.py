"""Match an explicit developmental age before ranking passages."""

import pytest

from guanlan.web import zh_focus as focus
from guanlan.web import zh_handbooks as manuals


@pytest.mark.parametrize(
    "age,months",
    [
        ("半岁的孩子", 6),
        ("宝宝一岁半", 18),
        ("2岁 3个月", 27),
        ("两周岁零五个月的孩子", 29),
        ("宝宝1岁零十一个月", 23),
        ("孩子三岁，画画学了五个月", 36),
        ("宝宝6个月大的时候", 6),
        ("两岁宝宝半个月没出门", 24),
    ],
)
def test_a_compound_age_is_one_value(age, months):
    assert focus._age_months(age) == (months, months)


def test_partial_year_bounds_and_different_units():
    assert focus._matches_age("20个月大的宝宝", "一岁半至2岁")
    assert not focus._matches_age("16个月大的宝宝", "一岁半至2岁")
    assert focus._matches_age("半岁的小朋友", "6个月起")
    assert not focus._matches_age("半岁的小朋友", "7个月起")
    assert focus._matches_age("宝宝一岁半", "18个月")
    assert not focus._matches_age("宝宝一岁半", "12个月")
    assert not focus._matches_age("宝宝满2岁半", "2岁以下")
    assert focus._matches_age("孩子两岁半", "一岁半至两岁半")
    assert not focus._matches_age("孩子两岁半", "一岁至两岁")
    assert focus._matches_age("1岁半", "半岁到一岁半的亲子游戏")
    assert not focus._matches_age("2岁", "半岁到一岁半的亲子游戏")


def test_age_context_preserves_independent_constraints():
    assert "在家" in manuals._words("一岁半的孩子在家能玩什么游戏")
    assert "户外" in manuals._words("半岁的宝宝户外亲子活动")
    assert "能玩" not in manuals._words("半岁的宝宝在家能玩什么亲子游戏")
    assert "半岁的" not in manuals._words("半岁的宝宝户外亲子活动")


def test_implicit_child_subject_does_not_disappear_with_age():
    # Dropping the age and subject before FTS leaves only an everyday verb.
    assert all("鹦鹉" not in item.title for item in manuals.search("半岁宝宝外出怎么玩", 4))
    assert not manuals._age_context("一岁小朋友出门", "猫 · 出门", "给猫用猫箱。")
    assert manuals._age_context("半岁宝宝出门", "旅行 · 出门", "带幼儿一起出门。")
    assert not manuals._age_context("三岁孩子亲子活动", "六岁亲子活动", "亲子阅读。")
    assert manuals._age_context("一岁半宝宝亲子活动", "18个月宝宝亲子活动", "积木。")


def test_activity_still_requires_requested_location_and_detail():
    found = manuals.search("两岁孩子在家玩分类游戏", 4)
    assert found
    assert all("分类" in a.title + a.snippet for a in found)
    assert "家务" in found[0].title
    assert not manuals._age_context("三岁小朋友户外游戏", "三岁的亲子游戏", "室内舞蹈。")
    assert manuals._age_context("三岁小朋友户外游戏", "三岁的亲子游戏", "去公园踢球。")


def test_two_short_actions_around_a_subject():
    assert manuals._implicit_field("搬花盆要怎么托", "花盆", "搬运", "搬花盆时，用两手托住盆底。")
    assert not manuals._implicit_field(
        "搬花盆要怎么托", "花盆", "搬运", "搬花盆时，先看看托盘里的积水。"
    )
    assert not manuals._implicit_field("搬花盆要怎么托", "花盆", "浇水", "新苗用木片托住。")


def test_one_character_before_an_object_can_distinguish_two_games():
    for verb in ("收", "藏"):
        result = manuals.search("一岁宝宝" + verb + "玩具的亲子游戏", 3)
        assert verb + "玩具" in result[0].title
