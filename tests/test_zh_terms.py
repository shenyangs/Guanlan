from urllib.parse import urlencode

from guanlan.web import china, zh_terms
from guanlan.web.search_types import SearchResult
from guanlan.web.zh_pages import INDEPENDENT, parse_page


def test_dictionary_phrases_and_unknown_suffix():
    assert zh_terms.terms("图像居中裁切") == ("图像", "居中", "裁切")
    assert "静音轴" in zh_terms.terms("机械键盘静音轴怎么选")
    assert zh_terms.discovery("16毫米胶片怎么数码化", 1) == "胶片"
    assert "焦距" in zh_terms.terms("镜头焦距和光圈有什么区别")
    assert zh_terms.terms("英文" * 100) == ()


def test_syntax_and_constraint_retention():
    for query in ("site:example.org 泳池", "室内 OR 户外", '"教程" -视频', "C++ 迭代"):
        assert zh_terms.keywords(query, 2) == query
        assert zh_terms.discovery(query) == query
    assert "没有延音踏板" in zh_terms.keywords("电钢琴没有延音踏板怎么练习", 2)
    assert "16毫米" in zh_terms.keywords("16毫米胶片怎么数码化", 2)
    assert "DaVinci" in zh_terms.keywords("后期剪辑如何用DaVinci处理素材", 2)


def test_reordered_long_query_needs_heading_anchor_and_detail_in_body():
    q = "新手相机风光摄影应该怎么调整曝光"
    assert zh_terms.support(q, "相机指南", "曝光调整适合风光摄影") > 0.7
    assert not zh_terms.support(q, "图库", "相机曝光调整适合风光摄影")
    assert not zh_terms.support(q, "相机指南", "相机的价格和介绍")
    assert not zh_terms.support(q, "相机风光摄影", "")
    assert zh_terms.affinity(q, "相机", "调整曝光。") > zh_terms.affinity(
        q, "图库", "相机调整曝光。"
    )


def test_literal_indexes_and_operators_are_separate(monkeypatch):
    monkeypatch.setattr(china, "_blocked", lambda *args, **kw: False)
    q = "电钢琴没有延音踏板怎么练习"
    assert {"kepuchina", "douban_note", "csdn_web"} <= set(china.public_sources(q, None))
    assert china._index_terms(q, "kepuchina", None) == "电钢琴"
    assert "没有" in china._index_terms(q, "toutiao", None)
    assert "douban_book" in china.public_sources("新手如何选择摄影教材", None)
    assert "zhwiki_search" in china.public_sources("光学变焦是什么意思", None)
    for query, host in [
        (q, "example.org"),
        ("site:example.org " + q, None),
        ("杭州地铁末班车几点", None),
    ]:
        assert not set(INDEPENDENT).intersection(china.public_sources(query, host))


def test_repeated_answer_title_is_not_an_excerpt():
    href = "/search/jump?" + urlencode({"url": "https://example.org/guide"})
    page = f'<div class="natural-card-common"><a href="{href}">零基础怎么学习绘画</a><a href="{href}">[回答]零基础怎么学习绘画</a></div>'
    assert parse_page(page, "toutiao")[0].snippet == ""


def test_only_specific_subject_can_recover_a_reordered_candidate():
    q = "新手相机风光摄影应该怎么调整曝光"
    good = SearchResult(
        "相机技巧", "https://example.org/a", "曝光调整结合风光", source="douban_note"
    )
    bad = SearchResult("展览", "https://example.org/b", "曝光调整结合风光", source="douban_note")
    assert china._candidate_fit(q, good)[1] > china._candidate_fit(q, bad)[1]
    assert china.filter_drift(q, [good, bad]) == [good]


def test_focus_prefers_specialist_nouns_over_sentence_frames():
    q = "想在室内没有阳光养石斛能开花吗"
    assert "石斛" in zh_terms.focus(q)
    assert "开花" in zh_terms.focus(q)
    assert "想在" not in zh_terms.focus(q)
    assert "没有" in china._index_terms(q, "toutiao", None)
    assert not zh_terms.joint_fit(q, "石斛百科", "今天只聊石斛")
    assert zh_terms.joint_fit(q, "石斛百科", "请注意开花所需的日照") > 0.45
    for q in ('"烤箱" -广告', "site:example.com 茶艺 指南", "夏天 OR 冬季"):
        assert zh_terms.focus(q) == q


def test_mobile_articles_use_only_canonical_hosts_without_redirects():
    link = "https://m.sohu.com/a/7891234_12345/"
    assert china._canonical_article(link) == "https://www.sohu.com/a/7891234_12345"
    link2 = "http://m.163.com/dy/article/ABCD123456789.html"
    assert china._canonical_article(link2) == "https://www.163.com/dy/article/ABCD123456789.html"
    for url in (link + "?user=1", link.replace("sohu.com", "sohu.com.example.org"), link + "../"):
        assert not china._article_target(china._canonical_article(url))


def test_body_prioritizes_instructions_over_article_teaser():
    from guanlan.web import zh_local

    q = "点心脱模后开裂怎么办"
    intro = "本文详细介绍点心脱模后开裂的常见原因和解决办法，今天带大家一起了解。"
    detail = "点心脱模后开裂，可以先将模具放凉，然后再从边缘轻轻推开。"
    assert zh_local.passage_signal(q, intro) < 0 < zh_local.passage_signal(q, detail)
    assert "可以先" in china._passage(q, q, intro + "\n" + detail * 3, intro)


def test_natural_question_preserves_restrictions():
    query = "请问如何在不用水的情况下清洁两块镜片？"
    assert china._question_text(query) == query[2:-1]
    phrase = china._index_terms(query, "toutiao", None)
    assert all(s in phrase for s in ("不用水", "清洁", "两块镜片"))


def test_near_tied_cross_source_preview():
    query = "镜头焦距和光圈有什么区别"
    rows = [
        SearchResult(query, f"https://example.org/{i}", "本文简单介绍相关知识", source="csdn_web")
        for i in range(3)
    ]
    other = SearchResult(
        query,
        "https://example.org/b",
        "镜头焦距影响取景范围，光圈控制通光量，光圈大小也会影响景深。",
        source="wenda360",
    )
    assert china.diversify_previews(query, rows + [other]) == rows[:2] + [other, rows[2]]
    other.title = "树木生长"
    other.snippet = "生长环境一般要求湿润肥沃，种植后要根据实际土壤情况进行浇灌。"
    assert china.diversify_previews(query, rows + [other]) == rows + [other]
