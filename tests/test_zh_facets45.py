"""An otherwise strongly matched title must not select an unrelated introduction."""

import pytest

from guanlan.web import zh_focus as focus


@pytest.mark.parametrize(
    "question",
    ["围棋应该怎么做活", "水草能不能活", "吃什么会掉色", "小狗不能吃什么", "哪些场合不适合穿什么"],
)
def test_exclusions_are_not_recommendations(question):
    assert focus._property_pattern(question) is None


def test_food_names_do_not_need_to_repeat_the_page_title():
    ask = focus._property_pattern("观赏鱼可以喂什么")
    assert ask and ask.search("活饵部分可以选择水蚤等。")
    assert not ask.search("定期检查主食是否过期，留意喂食时间。")


@pytest.mark.parametrize(
    ("subject", "ask", "lead", "answer", "detail"),
    [
        (
            "斑马鱼",
            "吃什么",
            "喂食频率和时间可按具体情况调整。",
            "饵料可选择水蚤、丰年虾和颗粒饲料。",
            "水蚤",
        ),
        (
            "凤蝶幼虫",
            "平时吃什么",
            "昼夜观察要避免惊扰幼虫。",
            "幼虫以寄主植物的叶片为食，随龄期调整食量。",
            "叶片",
        ),
        ("乌龟", "喂什么食物", "喂食时不要污染水质。", "食物：小鱼、虾及配合饲料。", "小鱼"),
        (
            "攀岩",
            "穿什么",
            "第一次体验必须做好安全准备。",
            "着装建议：可穿宽松透气的运动服和专用鞋。",
            "运动服",
        ),
        (
            "金丝雀",
            "能活几年",
            "雏鸟出生后头三个月需细心照料。",
            "寿命一般为八到十岁，个体差异较大。",
            "十岁",
        ),
    ],
)
def test_field_after_an_unrelated_introduction(subject, ask, lead, answer, detail):
    title = subject + "新手指南"
    body = (
        title
        + "。关于"
        + subject
        + "的常见问题。"
        + lead
        + "留意周围环境的变化，必要时做记录。" * 16
        + "\n"
        + answer
        + "本文只作示例，实际做法请先了解具体情况。"
    )
    _, text = focus.window(subject + ask, title, body)
    assert detail in text[:150]
