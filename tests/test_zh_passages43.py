"""Selected evidence must stay a contiguous part of the given document."""

from guanlan.web import china, zh_passages


def test_short_definition_after_editorial_boilerplate():
    query = "什么是跳切"
    intro = "本文将详细介绍什么是跳切，带你了解剪辑基础知识。"
    answer = "跳切是指在同一镜头里删去中间的画面。"
    body = f"{intro}\n作者：小明\n{answer}"
    assert china._passage(query, "跳切", body, intro) == answer


def test_instructions_after_repeated_headline():
    query = "针线盒怎么收纳"
    answer = "先将线轴按颜色分组，然后把每一组装入独立的透明小袋即可。"
    assert china._passage(query, query, query + "\n" + answer, "") == answer


def test_long_guide_with_conditions():
    query = "南京图书馆周日几点开门"
    intro = "今天带大家看看南京图书馆不同日期的开门时间。"
    body = intro + "\n" + "南京图书馆东门服务台可以查询借阅记录。\n" * 240
    answer = "南京图书馆周日开放时间为上午9:00至下午5:00。"
    body += answer
    assert china._passage(query, "南京图书馆", body, intro) == answer
    assert len(zh_passages.starts(query, body, "")) <= 14


def test_does_not_splice_between_windows_or_cut_a_decimal():
    query = "木板如何钻孔"
    intro = "很多人不知道木板如何钻孔，今天小编带大家了解木工。"
    answer = "木板钻孔先用直径1.5毫米的钻头打定位孔，再换大钻头。"
    body = intro + "\n" + answer
    assert china._passage(query, "木板钻孔", body, intro) == answer
    assert zh_passages.starts(query, answer, "") == [0]


def test_keep_direct_card_when_body_is_only_an_introduction():
    query = "毛笔为什么分叉"
    card = "毛笔分叉的原因是笔根结墨，导致笔毫无法聚拢。"
    teaser = "本文将详细介绍毛笔为什么分叉，接下来一起看看分叉的原因是什么。"
    assert china._passage(query, query, teaser, card) == card


def test_explanation_wins_over_a_promise_to_explain():
    query = "玻璃杯为什么起雾"
    intro = "接下来给大家介绍玻璃杯为什么起雾，文末还有更多相关知识。"
    answer = "玻璃杯起雾是因为空气里的水蒸气在冷的杯壁上凝结成小水滴。"
    assert china._passage(query, "玻璃杯起雾", intro + answer, intro) == answer
