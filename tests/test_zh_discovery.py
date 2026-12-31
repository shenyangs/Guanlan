"""Offline fixtures for direct reference entries and public editorial cards."""

from urllib.parse import quote

import pytest

from guanlan.web.zh_discovery import PAGES, parse_page

_WIKI = """
<h1 class="firstHeading">边际成本</h1>
<div id="bodyContent" class="main_content">
  <p>边际成本 (Marginal Cost)</p>
  <p hidden>边际成本是隐藏的错误信息。</p>
  <p>边际成本：与产量密切相关的经济学概念。</p>
  <p>社会边际成本并非同一条目的定义。</p>
  <p><b>边际成本</b>是额外生产一单位产品所增加的总成本。</p>
  <div><p>边际成本讨论区，不应出现在摘要。</p></div>
</div>
"""
_LINK = "https://dcdv.zol.com.cn/123/1234567.html"


def test_reference_uses_visible_article_lead():
    [row] = parse_page("mba_wiki", _WIKI)
    assert row.title == "边际成本"
    assert row.url == PAGES["mba_wiki"] + quote(row.title)
    assert row.snippet == "是额外生产一单位产品所增加的总成本。"
    assert row.source == "mba_wiki"
    assert row.rank == row.trace["organic_rank"] == 1


@pytest.mark.parametrize("bad", ["../编辑", "特殊:登录", "检索?参数", ""])
def test_reference_rejects_non_articles(bad):
    assert parse_page("mba_wiki", _WIKI.replace("边际成本", bad)) == []


def _item(url: str, desc: str = "镜头可以通过对焦环手动调节焦点。", extra: str = "") -> str:
    return f"""
    <li class="result-item" {extra}>
      <div class="item-header"><h3 class="item-title">
        <a href="{url}">手动<span>对焦</span>指南 · 数码评测</a>
      </h3></div>
      <div class="news-abstract clearfix">
        <p>{desc}</p>
        <div class="abstract-source"><a href="{url}">原文</a>
        <span class="time-tag">2024-02-29</span></div>
      </div>
    </li>
    """


def test_only_distinct_editorial_cards_with_their_own_evidence():
    page = (
        '<ul class="search-result-list">'
        + "".join(
            [
                _item(_LINK, extra="data-ad"),
                _item(_LINK, extra="hidden"),
                _item(_LINK).replace("数码评测", "数码导购"),
                _item(_LINK, desc="手动对焦指南"),
                _item(_LINK.replace(".html", ".html?target=other")),
                _item(_LINK.replace("dcdv", "user@dcdv")),
                _item(_LINK.replace(".cn/", ".cn.example.org/")),
                _item(_LINK).replace("1234567", "7654321", 1),
                _item(_LINK),
                _item(_LINK),
            ]
        )
        + "</ul>"
    )
    [row] = parse_page("zol_article", page)
    assert row.title == "手动对焦指南"
    assert row.snippet == "镜头可以通过对焦环手动调节焦点。"
    assert row.url == _LINK
    assert row.source == "zol_article"
    assert row.published_at == "2024-02-29"
    assert row.trace["organic_rank"] == row.rank == 1


def test_empty_results_and_unrelated_markup():
    assert parse_page("zol_article", _item(_LINK)) == []
    assert parse_page("mba_wiki", "<h1>未找到词条</h1>") == []
    assert parse_page("unknown", _WIKI) == []
