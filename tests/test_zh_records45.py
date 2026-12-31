"""Article row selection must be justified by the actual visible quote."""

import pytest

from guanlan.web import zh_records as records

TITLE = "安装相机背带"
ACTION = "装相机背带，肩托怎么调，扣带要往哪个方向拉"
ROW = "1.肩托：先把肩托翻到背面，拉住扣带向右拉，然后向下推到卡口处固定。"
OTHER = "2.腰托：先把扣带固定在相机上，稍微用力按下左侧的固定按钮。"


def test_labeled_article_row():
    assert records.select(ACTION, TITLE, ROW + "\n" + OTHER) == ROW
    assert records.supported(ACTION, TITLE, ROW)
    assert not records.supported(ACTION, TITLE, OTHER)
    assert not records.select(ACTION, TITLE, ROW.replace("扣带", "皮圈") + "\n" + OTHER)
    assert not records.select(ACTION, TITLE, ROW + "\n" + ROW.replace("向右", "向左"))
    assert not records.select(ACTION, TITLE, "下面是错误示范\n" + ROW)
    assert not records.select(ACTION, "错误示例：" + TITLE, ROW)
    assert not records.select(ACTION, TITLE, ROW + "这是错误做法。")
    assert not records.select(ACTION, TITLE, ROW.replace("肩托：", "介绍："))


def test_labeled_row_scope():
    question = "穿着外套上车，防风搭扣应该松开还是扣紧"
    body = "防风搭扣：没穿外套时可以扣紧搭扣，穿外套的时候调松搭扣，确保还能自由活动。"
    assert records.select(question, "背带使用方法", body) == body
    assert not records.select(question, "背带使用方法", body.replace("穿外套的时候", "其他时候"))
    assert not records.supported(question, "背带使用方法", body.replace("，", "很好" * 90, 1))
    assert not records.select(question, "背带使用方法", body.replace("外套", "毛衣"))


@pytest.mark.parametrize(
    "missing",
    [
        "广州",
        "纽约",
        "儿童",
        "三岁",
        "成人",
        "两百元以下",
        "Z6II 型",
        "2026年的",
        "不带卡口的",
        "红色",
        "不需要翻转的话，",
        "15公斤",
        "需要戴眼镜的时候，",
        "江苏省",
    ],
)
def test_no_named_row_bonus_with_unproved_condition(missing):
    assert not records.select(missing + ACTION, TITLE, ROW)
