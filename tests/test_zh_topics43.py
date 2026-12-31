"""Regression coverage for contextual index reads and evidence selection."""

from guanlan.web import china, zh_indexes, zh_reference
from guanlan.web.search_types import SearchResult


def test_contextual_definition_and_name_collision():
    (row,) = zh_reference.search("摄影里的「曝光补偿」是什么意思？", 1)
    assert row.trace["definition_match"]
    assert "摄影" in row.snippet and "曝光补偿" in row.snippet
    assert not zh_reference.search("摄影里的音阶是什么意思", 1)
    ambiguous = zh_reference.search("调色盘是什么", 2)
    assert len({x.title for x in ambiguous}) == 2
    assert len({x.url for x in ambiguous}) == 2


def test_non_lead_passage_has_a_single_verifiable_source():
    (row,) = zh_reference.search("水彩画的湿画法", 1)
    assert row.trace["section_excerpt"]
    assert "湿画法" in row.snippet[:150] and "渗透" in row.snippet[:150]
    assert "¶" not in row.snippet
    assert row.trace["snapshot"] == "2023-11"
    assert row.trace["snippet_origin"] == "reference_excerpt"
    assert not zh_reference.search("调音器如何使用", 2)
    assert not zh_reference.search("水彩画的湿画法 2095", 1)


def test_index_respects_line_boundaries_and_source_type():
    answer = "设置页里打开自动换行开关，选择按列宽换行后即可显示完整内容。"
    indexed = zh_indexes._clean("说明\r\r" + answer + "\n\n", paragraphs=True)
    assert indexed == "说明\n" + answer
    q = "怎么打开自动换行"
    row = SearchResult(
        "自动换行", "https://example.org/post", "本文将介绍怎么打开自动换行。", source="csdn_web"
    )
    teaser = china.topical_bonus(q, row)
    china._index_passages(q, [row], {row.url: indexed})
    assert answer in row.snippet and row.trace["snippet_origin"] == "search_excerpt"
    assert china.topical_bonus(q, row) > teaser


def test_directory_scope_and_fast_pool_do_not_change_direct_requests():
    assert "zh_tutorials" in china.public_sources("Python 字典怎么遍历", None)
    assert "zh_tutorials" not in china.public_sources("Python 字典怎么遍历", "example.org")
    assert not china._AUTO_POOL.get()
    assert not china.search_public(
        "zh_tutorials", "Python 字典怎么遍历", network_mode="direct", limit=2
    )


def test_focus_on_late_detail_without_dropping_context():
    start = "来历。" + "描述这件器物的造型和设计背景。" * 10
    end = "上釉时先把表面清理干净，然后再把坯体缓慢浸入釉浆中。"
    assert zh_reference._focus_excerpt(start + end, ["上釉", "釉浆"]) == end
    assert zh_reference._focus_excerpt(start + end, ["来历", "釉浆"]) == start + end
