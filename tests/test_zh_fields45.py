"""A matching subject alone is not an answer to a precise field request."""

import pytest

from guanlan.web import zh_fields


@pytest.mark.parametrize(
    ("question", "irrelevant", "useful"),
    [
        ("木器漆涂完几天可以装箱", "每次涂完等待3米的距离。", "建议等待48小时。"),
        ("录音允许延迟多少毫秒", "采样率48千赫兹。", "延迟一般约0.1秒。"),
        ("打印一页要花多少钱", "最多打印100页。", "黑白单面一张约0.2元。"),
        ("展览单人票价多少", "展馆有12层。", "对所有观众免费。"),
        ("进球算几分", "一局比赛持续五分钟。", "每次按2分计。"),
        ("清代造纸技术有哪些变化", "明代主要使用竹纸。", "清代竹纸应用更加广泛。"),
        ("如何看水里的锌离子浓度", "表上只有钠离子和钾离子。", "锌离子浓度见第三列。"),
        ("快递被拒收后怎么处理", "包裹已签字。", "发生拒收应当核实原因。"),
    ],
)
def test_expected_attribute(question, irrelevant, useful):
    assert not zh_fields.relevant_value(question, "", irrelevant)
    assert zh_fields.relevant_value(question, "", useful)


def test_input_and_output_are_separate_fields():
    query = "设为75度需要等待几分钟"
    assert not zh_fields.relevant_value(query, "", "静置25分钟。")
    assert not zh_fields.relevant_value(query, "", "175度，静置25分钟。")
    assert zh_fields.relevant_value(query, "", "控制在70到80℃，静置25分钟。")
    assert not zh_fields.has_qualifiers(query, "70到80℃，静置片刻。")
    assert zh_fields.has_qualifiers(query, "70到80℃，静置25分钟。")


def test_time_as_context_is_not_the_question():
    for query in ("这几天为什么一直断线", "几天前更新后连不上网怎么办"):
        assert zh_fields.relevant_value(query, "连接问题", "先检查驱动程序是否正常。")
    assert not zh_fields.relevant_value("每隔几天运行一次", "维护", "点击菜单运行。")


def test_missing_event_must_not_promote_general_instructions():
    assert not zh_fields.has_qualifiers("快递被拒收后怎么处理", "快件由收件人签字。")
    assert zh_fields.has_qualifiers("快递被拒收后怎么处理", "快件拒收后会通知发件人。")


def test_alternate_units_or_indeterminate_values_can_help_but_are_not_exact_answers():
    for text in ("因人而异。", "需要三周。"):
        assert zh_fields.relevant_value("训练几天", "", text)
        assert not zh_fields.has_qualifiers("训练几天", text)
