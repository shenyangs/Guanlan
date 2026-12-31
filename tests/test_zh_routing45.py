"""Distinguish a time-bound or located request from incidental context."""

import pytest

from guanlan import webtools
from guanlan.web import zh_local
from guanlan.web.china import public_sources


@pytest.mark.parametrize(
    "query",
    [
        "攀岩练习时怎么做动态热身",
        "动态规划如何从递推公式写出代码",
        "离汽车东站最近的地铁口是哪个",
        "哪趟公交到图书馆最近",
        "我刚刚学骑车，怎么练平衡",
        "毛衣最近总是起静电怎么处理",
        "最近刚买了口铸铁锅，应该如何开锅",
        "怎么查看最近三条记录",
    ],
)
def test_incidental_time_nearness_and_technical_term(query):
    assert not webtools.detect_recency_intent(query)["enabled"]


@pytest.mark.parametrize(
    "query",
    [
        "最近刚开始生效的交通规定有哪些",
        "最近刚刚买了车，补贴新政策要怎么申请",
        "最近一周我在学烘焙，怎么处理面团",
        "最近怎么申请旅游补贴",
        "行业动态怎么看",
        "刚刚发布的预警是怎么回事",
        "最近离火车站最近的地铁站关闭了吗",
        "动态链接库最新版本是什么",
        "最近三次降息",
    ],
)
def test_temporal_intent_still_wins(query):
    assert webtools.detect_recency_intent(query)["enabled"]


def test_hiking_gear_with_and_without_a_route():
    personal = "徒步回来背包肩带太紧怎么调"
    assert not zh_local.analyze(personal)
    assert "zh_handbooks" in public_sources(personal, None)
    assert zh_local.analyze("徒步去山顶的路线，背包该怎么选")
    assert zh_local.analyze("从成都出发徒步带多大的背包合适")
