import pytest

from scripts.summarize_chinese_pairs import independent, summarize


def test_summary_takes_best_single_preview_and_counts_empty_questions():
    a = dict(source="abc", grade=3, origin="page_body")
    b = dict(source="abc", grade=4)
    c = dict(source="abc+toutiao", grade=4)
    first = dict(top=[a, b], ms=12)
    later = dict(top=[a, b, c], ms=19)
    empty = dict(top=[], ms=25)
    summary = summarize(
        [dict(id=1, before=first, after=later), dict(id=2, before=empty, after=empty)]
    )
    assert summary["before"]["n"] == 2
    assert summary["before"]["all"] == dict(present=1, clue=1, standalone=1)
    assert summary["before"]["page_body"]["standalone"] == 0
    assert summary["before"]["by_source"]["abc"]["sole_standalone"] == 1
    assert summary["after"]["by_source"]["abc"]["sole_standalone"] == 0
    assert summary["after"]["p50_ms"] == 22
    assert summary["after"]["p95_ms"] == 25
    assert not independent(c)
    assert not independent(dict(source="direct", site="m.bilibili.com"))


def test_summary_requires_review_and_audited_off():
    x = dict(top=[], ms=10)
    y = dict(top=[dict(source="abc")], ms=10)
    with pytest.raises(ValueError, match="graded"):
        summarize([dict(id=1, before=x, after=y)])
    with pytest.raises(ValueError, match="audit"):
        summarize([dict(id=1, before=x, after=x, off=x)])
    with pytest.raises(ValueError, match="Blocked platform"):
        off = dict(top=[dict(source="bili_web", grade=4)], audit={"ok": True}, ms=1)
        summarize([dict(id=1, before=x, after=x, off=off)])
