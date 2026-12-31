"""Public result shape fixtures. No live traffic or stored page data."""

import json
from urllib.parse import quote

import pytest

from guanlan.web.zh_independent import articles, is_article_url

_KEPU = "https://www.kepuchina.cn/article/articleinfo?business_type=100&classify=0&ar_id=123"
_NOTE = "https://www.douban.com/note/456/"
_BOOK = "https://book.douban.com/subject/789/"


def _science_card(url: str, kind: str = "图文", extra: str = "") -> str:
    return f"""
    <div class="sl_item clearfix" {extra}>
      <div class="sli_img"><span class="st_type">{kind}</span></div>
      <div class="sli_text">
        <h2 class="st_name"><a href="{url.replace("&", "&amp;")}">秋季<em>观星</em>入门</a></h2>
        <div class="desc ell">在少云的夜晚<em>观星</em>，要远离强光。</div>
        <div class="il_keyword">标签不属于文章摘要</div>
        <span class="st_time">2024-02-29</span>
      </div>
    </div>
    """


def test_science_cards_only_keep_canonical_visible_articles():
    page = (
        '<div class="sl_list clearfix">'
        + "".join(
            [
                _science_card(_KEPU + "1", "视频"),
                _science_card(_KEPU + "2", extra='style="display: none"'),
                _science_card(_KEPU + "3", extra='data-ad="true"'),
                _science_card(_KEPU + "&ar_id=4"),
                _science_card(_KEPU),
                _science_card(_KEPU),
            ]
        )
        + "</div>"
    )
    [row] = articles(page, "kepuchina")
    assert row.title == "秋季观星入门"
    assert row.snippet == "在少云的夜晚观星，要远离强光。"
    assert row.url == _KEPU
    assert row.published_at == "2024-02-29"
    assert row.rank == row.trace["organic_rank"] == 1


def _douban_card(href: str, text: str = "第一章介绍了冲泡时水温的选择。") -> str:
    return f"""
    <div class="result">
      <div class="content">
        <div class="title">
          <h3><a href="{href}">手冲<em>咖啡</em></a></h3>
          <div class="info">获赞与作者信息</div>
        </div>
        <p>{text}</p>
      </div>
    </div>
    """


@pytest.mark.parametrize(
    ("source", "target", "other"),
    [
        ("douban_book", _BOOK, _NOTE),
        ("douban_note", _NOTE, _BOOK),
    ],
)
def test_douban_extracts_only_the_public_category_and_own_paragraph(source, target, other):
    redirect = "https://www.douban.com/link2/?type=search&amp;url="
    encoded = quote(target, safe="")
    cards = [
        _douban_card(redirect + quote(other, safe="")),
        _douban_card(redirect + encoded + "&amp;url=" + encoded),
        _douban_card("https://elsewhere.example/?url=" + encoded),
        _douban_card(redirect + encoded + "%3Fref%3Dresult"),
        _douban_card(target, "重复的卡片不能取代原文。"),
        _douban_card("https://www.douban.com/group/topic/101/"),
    ]
    page = '<div class="result-list">' + "".join(cards) + "</div>"
    [row] = articles(page, source)
    assert (row.title, row.url, row.source) == ("手冲咖啡", target, source)
    assert row.snippet == "第一章介绍了冲泡时水温的选择。"
    assert not row.published_at


def test_wiki_simplifies_result_text_and_ignores_edit_timestamp():
    record = {
        "ns": 0,
        "title": "鉛筆",
        "snippet": '常見的筆芯含有<span class="searchmatch">石墨</span>與黏土。',
        "pageid": 234,
        "timestamp": "2020-01-02T03:04:05Z",
    }
    records = [
        None,
        {**record, "ns": 1},
        {**record, "pageid": True},
        {**record, "pageid": "123/../"},
        {**record, "snippet": "<script>x</script>"},
        record,
        record,
    ]
    [row] = articles(json.dumps({"query": {"search": records}}), "zhwiki_search")
    assert row.url == "https://zh.wikipedia.org/?curid=234"
    assert row.title == "铅笔"
    assert row.snippet == "常见的笔芯含有石墨与黏土。"
    assert row.published_at == ""


@pytest.mark.parametrize("raw", ["bad", "[]", '{"query": {"search": {}}}', '{"error": {}}'])
def test_unusable_wiki_payloads_are_not_results(raw):
    assert articles(raw, "zhwiki_search") == []


def test_enrichment_allowlist_is_stricter_than_result_urls():
    assert is_article_url(_KEPU) and is_article_url(_NOTE)
    for url in (
        _BOOK,
        _NOTE.replace("https", "http"),
        _NOTE.replace("www.", "evil."),
        _NOTE.replace(".com", ".com:443"),
        _NOTE + "comments",
        _NOTE + "?link=external",
        _NOTE + "#comments",
        _KEPU.replace("classify=0", "classify=2"),
        _KEPU + "&redirect=external",
        _KEPU.replace("www.", "user@www."),
        _KEPU.replace("123", "１２３"),
    ):
        assert not is_article_url(url)


@pytest.mark.parametrize("portable", [True, False])
def test_index_parsers_keep_only_visible_evidence_and_respect_hidden_ancestors(
    monkeypatch, portable
):
    from guanlan.web import zh_independent

    def missing_parser(*args):
        raise ImportError

    if portable:
        monkeypatch.setattr(zh_independent, "_lexbor_cards", missing_parser)
    snippet = (
        "先把相机放稳。"
        '<em hidden><b class="gone">错误建议</b></em>'
        "<script>运行提示</script><noscript>备用说明</noscript>"
        '<span class="gone">隐藏推销</span><span style="display: none">隐藏</span>'
        "接着重新对焦。"
    )
    page = (
        "<style>.gone {visibility:hidden}</style>"
        '<div class="result-list">' + _douban_card(_NOTE, snippet) + "</div>"
    )
    [row] = articles(page, "douban_note")
    assert row.snippet == "先把相机放稳。 接着重新对焦。"
    assert not articles(f"<html hidden><body>{page}</body></html>", "douban_note")
    assert not articles(f'<section aria-hidden="true">{page}</section>', "douban_note")
    assert not articles("<div hidden>" + page + "</div>", "douban_note")

    ad = _science_card(_KEPU + "1").replace("标签", '<span data-ad="1">广告</span>标签')
    other = _science_card(_KEPU + "2").replace("标签", "<video>视频</video>标签")
    [hit] = articles(
        '<div class="sl_list">' + ad + other + _science_card(_KEPU) + "</div>", "kepuchina"
    )
    assert hit.url == _KEPU
    assert hit.published_at == "2024-02-29"
