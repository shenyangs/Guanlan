import pytest

from scripts.audit_zh_recall import audit


def test_match_by_query_and_do_not_attribute_mixed_cards_as_exclusive():
    doc = dict(source="manual", title="工具", snippet="打开菜单")
    one = dict(top=[dict(doc, grade=4)], channel_counts={"manual": 1}, ms=2)
    mixed = dict(one, top=[dict(doc, source="manual+web", grade=4)])
    other = dict(top=[], channel_counts={}, ms=2)
    first = dict(id=1, query="甲", before=other, after=mixed, off=dict(one, audit={"ok": True}))
    last = dict(id=2, query="乙", before=one, after=other, off=dict(other, audit={"ok": True}))
    offline = [dict(query="乙", top=[], ms=1), dict(query="甲", top=[doc], ms=3)]
    stats = audit([first, last], offline, "manual")
    assert stats["standalone_in_both"] == stats["offline_hits"] == 1
    assert stats["after"]["same_preview_as_offline"] == 1
    assert stats["after"]["sole_standalone"] == 0
    assert stats["off"]["sole_standalone"] == 1
    assert stats["after"]["no_baseline_answer"] == 1
    assert stats["offline_p50_ms"] == 2
    with pytest.raises(ValueError, match="one offline"):
        audit([first, last], offline * 2, "manual")
    with pytest.raises(ValueError, match="match source"):
        audit([first, last], offline, "other")
    with pytest.raises(ValueError, match="audit"):
        audit([dict(first, off=other)], offline[1:], "manual")
