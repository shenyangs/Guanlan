"""Named long-form sections. No cross-section evidence or silent fallback."""

from dataclasses import replace

import pytest

from guanlan.web import zh_directory as directory
from scripts import build_zh_articles as builder

URL = "https://lessons.example.org/classes/physics"
P1 = "当天没有下雨。将容器固定在架子上，让它保持水平，取出标尺，放到旁边进行测量。" * 2
P2 = "在阴影处等候十分钟，确认两只容器的温度相同，再用相同的方法读数并做好记录。" * 2
DOC = f"""<h1>野外观察实验</h1>
<article>
<h2>准备器材</h2><p>{P1}</p><h3>读数</h3><p>这是一段说明。</p>
<aside><h2>其他读物</h2><p>{P2}</p></aside>
<h2>温度对照</h2><p>{P2}</p><div hidden><p>{P1}</p></div>
<h1>第二部分</h1><p>{P1}</p></article>"""


@pytest.fixture()
def lesson(monkeypatch):
    spec = directory.Site(
        "/classes/[a-z]+",
        "",
        "",
        "article",
        "野外观察",
        chapters="guide",
        discover_related=False,
        page_heading="h1",
    )
    monkeypatch.setitem(directory.SITES, "lessons.example.org", spec)
    return directory.Entry(URL, "野外观察实验", "野外观察", URL)


def test_child_slice_and_revisit_match_builder(lesson):
    entries = list(directory.entries(URL, DOC))
    assert len(entries) == 1
    root = entries[0]
    assert root == lesson
    parts = builder.extract(root, DOC)
    assert list(parts) == ["野外观察 · 准备器材", "野外观察 · 温度对照"]
    assert "读数" in parts["野外观察 · 准备器材"]
    assert P2 not in parts["野外观察 · 准备器材"]
    assert P1 not in parts["野外观察 · 温度对照"]
    for name, part in parts.items():
        child = replace(root, parent=root.title, title=name)
        assert directory.article(child, DOC)[0] == part
        assert directory.article(child, DOC.replace("野外观察实验", "其他活动"))[0] == ""
    assert (
        directory.article(replace(root, parent=root.title, title="野外观察 · 消失"), DOC)[0] == ""
    )


def test_repeated_labels_are_ambiguous(lesson):
    swapped = DOC.replace("温度对照", "准备器材")
    assert not directory.chapters(lesson, swapped)


def test_original_and_simplified_share_boundaries(lesson, monkeypatch):
    spec = directory.site_for(URL)
    monkeypatch.setitem(directory.SITES, "lessons.example.org", replace(spec, traditional=True))
    html = DOC.replace("温度对照", "溫度對照").replace("两只", "兩隻")
    assert "两只" in directory.chapters(lesson, html)["野外观察 · 温度对照"]


def test_article_heading_is_context_not_an_exact_game_name(lesson, monkeypatch):
    spec = directory.site_for(URL)
    monkeypatch.setitem(directory.SITES, "lessons.example.org", replace(spec, guide_parent_label=True))
    title = "野外观察实验 · 温度对照"
    assert title in directory.chapters(lesson, DOC)
    child = replace(lesson, parent=lesson.title, title=title)
    assert directory.matches_named_guide("野外观察怎么对照温度", child)
