"""Match a dimension to its own value and a contest to its rule text."""

import pytest

from guanlan.web import zh_handbooks as books


@pytest.mark.parametrize(
    ("question", "subject", "label"),
    [
        ("窗台一般要多高", "窗台", "高度"),
        ("门框有多宽？", "门框", "宽度"),
        ("纸板最厚多厚", "纸板", "厚度"),
        ("水槽多深合适", "水槽", "深度"),
        ("吊桥最长有多长", "吊桥", "长度"),
        ("网球有多重", "网球", "重量"),
    ],
)
def test_measurement_does_not_get_attached_to_the_subject(question, subject, label):
    assert books._words(question) == (subject, label)


@pytest.mark.parametrize(
    ("question", "absent"),
    [
        ("手机多重曝光", "重量"),
        ("水温有多高", "高度"),
        ("湿度多高", "高度"),
        ("音乐会多长时间", "长度"),
        ("工作效率有多高", "高度"),
    ],
)
def test_other_meanings(question, absent):
    assert absent not in books._words(question)


def test_same_unit_does_not_license_a_different_dimension():
    title = "收纳筐 · 长度和高度"
    assert books._requested_field("收纳筐有多高", title, "筐内高度约40厘米。") > 0
    for other in ("高度可调，长度为40厘米。", "高度小于40，重量为10克。", "内高约50毫米。"):
        assert books._requested_field("收纳筐多长", title, other) == (
            1 if "长度为" in other else -1
        )
    assert books._requested_field("收纳筐多高", title, "高度可调，长度为40厘米。") < 0
    assert books._requested_field("收纳筐多宽", title, "高度为40厘米。") < 0


@pytest.mark.parametrize(
    "value",
    ["40号", "39码", "2平方米", "0.3m²", "6立方米", "1m3", "20公里/小时", "4克"],
)
def test_size_codes_areas_volumes_and_rates_are_not_linear_measurements(value):
    assert books._requested_field("雨棚多长", "雨棚的长度", f"参考规格标注为{value}。") < 0


@pytest.mark.parametrize("value", ["1.35米", "45cm", "三英寸", "560毫米"])
def test_linear_measurements(value):
    assert books._requested_field("纸带多宽", "纸带的宽度", f"宽约{value}。") > 0


def test_contest_suffix_requires_rules_and_a_matching_section():
    query = "排球比赛什么时候是犯规"
    words = ("排球比赛", "犯规")
    heading = "排球 · 犯规的判定（竞赛规则）"
    text = "裁判在下列情况鸣哨。"
    assert books._context_hit(query, words, heading, text)
    assert not books._context_hit(query, words, heading.replace("竞赛规则", "日常训练"), text)
    assert not books._context_hit(query, words, heading.replace("犯规的判定", "发球方法"), text)
    assert not books._context_hit(query, words, heading.replace("排球", "沙滩排球"), text)


def test_rare_join_is_not_a_required_noun_in_the_complete_index():
    steps = books.search("打羽毛球怎么练交叉步", 3)
    assert any("交叉步" in x.snippet for x in steps)
    measurements = books.search("羽毛球比赛球拍最长多长", 3)
    assert measurements and "680毫米" in measurements[0].snippet
    assert not books.search("羽毛球网多宽", 3)


def test_sport_points_are_not_a_mention_of_another_round():
    for q in ("羽毛球一局打多少分", "羽毛球14比14后打到几分"):
        results = books.search(q, 3)
        assert results and "领先2分" in results[0].snippet
        assert "2027年1月4日" in results[0].snippet


def test_distinguish_score_from_duration_and_different_pairs():
    assert "得分" not in books._words("排球一局打多少分钟")
    assert "得分" not in books._words("你给这首歌打多少分")
    example = "每局11分，10平后领先2分才赢。"
    for context in ("8比8", "8平", "0比10"):
        assert books._requested_field(f"某运动{context}后打到几分", "", example) < 0
    assert books._requested_field("某运动10比10后打到几分", "", example) > 0
