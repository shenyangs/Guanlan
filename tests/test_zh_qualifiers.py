"""Local regression checks for Chinese modifiers, independent of the source mix."""

import pytest

from guanlan.web.zh_qualifiers import adjustment, compact_query


def test_compact_preserves_the_subject_action_and_all_conditions():
    q = "大家好，请问一下，在没有电钻的情况下，24厘米的置物架怎么固定不打孔呢？谢谢大家！"
    assert compact_query(q) == "没有电钻 24厘米 置物架 固定不打孔"
    assert compact_query("请教一下，陶艺的拉坯怎么保持同心呢？") == "陶艺 拉坯 保持同心"
    assert compact_query("请问如何修复我的世界？") == "修复我的世界"
    assert compact_query("请问乐谱中的 rit. 是啥意思？") == "乐谱 rit. 意思"


@pytest.mark.parametrize(
    "q",
    [
        "site:example.org 怎么选择滤纸",
        "“瓷器的开片”是什么意思",
        "瓷器 OR 陶器 怎么选择",
        "陶瓷 -地砖 怎么清洁",
        "C++ 里的移动语义是什么",
        "海水缸的盐度怎么调" * 100,
        "What is a running stitch?",
        "",
    ],
)
def test_sensitive_query_syntax_and_unbounded_input_pass_through(q):
    assert compact_query(q) == q
    assert adjustment(q, q, "") == 0.0


def test_compound_topic_beats_a_homonym_or_terms_scattered_across_sentences():
    q = "围棋里的定式怎么记"
    coherent = adjustment(q, "围棋定式记忆指南", "")
    scattered = adjustment(q, "围棋", "健身入门。如何走出思维定式？")
    homonym = adjustment(q, "如何走出思维定式", "记住思维定式的作用")
    assert coherent > scattered > homonym


def test_definition_intent_needs_explanatory_language():
    q = "篆刻里冲刀是什么意思"
    assert adjustment(q, "篆刻冲刀", "冲刀是指刀锋向前推进的刀法") > adjustment(q, q, "")


def test_negation_applies_to_the_named_action_not_to_other_words():
    q = "画框怎么固定不打孔"
    good = adjustment(q, "免打孔固定画框", "用无痕贴固定画框")
    neutral = adjustment(q, "固定画框", "")
    opposite = adjustment(q, "固定画框", "不用胶水，先打孔再安装")
    assert good > neutral > opposite
    assert adjustment("不锈钢", "不锈钢", "") == 0.0
    assert adjustment("无线耳机", "有线耳机", "") == 0.0


def test_multi_condition_match_requires_both_dimensions():
    q = "没有电钻怎么固定24厘米的置物架"
    exact = adjustment(q, "固定置物架", "不用电钻，适用长度240mm")
    assert exact > adjustment(q, "固定置物架", "不用电钻，适用长度24mm")
    assert exact > adjustment(q, "固定置物架", "用电钻，适用长度240mm")
    assert exact > adjustment(q, "固定置物架", "不用电钻，适用长度124厘米")
    assert adjustment(q, "无关器材", "不用电钻，适用长度240mm") <= 0


def test_decimal_quantities_normalize_without_erasing_boundaries():
    q = "１．５厘米的木板怎么打磨"
    exact = adjustment(q, "木板打磨", "适合 15 mm 厚度")
    assert exact == adjustment(q, "木板打磨", "适合1.50厘米厚度")
    assert exact > adjustment(q, "木板打磨", "适合15厘米厚度")
    assert exact > adjustment(q, "木板打磨", "适合1.5公斤重量")


def test_limits_and_requested_units():
    q = "不超过500元的无线耳机怎么选"
    assert adjustment(q, "无线耳机", "400元") > adjustment(q, "无线耳机", "600元")
    assert adjustment(q, "无线耳机", "500元以内") > adjustment(q, "无线耳机", "500元以上")
    q = "印花布料需要几米"
    assert adjustment(q, "印花布料", "需要两块共3.5米") > adjustment(q, "印花布料", "3.5克")


def test_common_word_alone_and_numbers_without_a_subject_get_no_boost():
    assert adjustment("安装", "安装", "安装步骤") == 0
    assert adjustment("500元", "500元", "500元") == 0


def test_absence_and_no_requirement_are_not_rewritten_as_requirements():
    q = "如何不需要电钻安装挂钩"
    assert "不需要电钻" in compact_query(q)
    assert adjustment(q, "安装挂钩", "无需电钻") > adjustment(q, "安装挂钩", "需要电钻")
    q = "请问在没有电钻的情况下如何安装不打孔挂钩？"
    assert adjustment(q, "免打孔挂钩", "无需电钻") > adjustment(q, "安装挂钩", "用电钻打孔")


def test_two_numeric_constraints_are_scored_independently_of_order():
    q = "10mm和15mm钢板怎么选"
    assert adjustment(q, "钢板 1.5厘米与1厘米", "") > adjustment(q, "10mm钢板", "")
    q = "至少 24厘米的支架怎么选"
    assert adjustment(q, "支架", "25厘米") > adjustment(q, "支架", "20厘米")


def test_unsegmented_compound_does_not_reward_an_unrelated_suffix():
    q = "珠宝镶嵌工艺包边怎么做"
    assert adjustment(q, "珠宝镶嵌工艺包边", "") > adjustment(q, "服装包边", "")
    assert adjustment(q, "珠宝商城的包装纸包边", "") <= 0.0
