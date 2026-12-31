"""Regression fixtures for article discovery in server-rendered catalogues."""

from urllib.parse import quote

import pytest

from guanlan.web import zh_directory as catalog


def test_journal_retains_one_article_per_local_canonical_link_and_one_variant():
    origin = "https://www.crazyforsnow.com/ski-journal"
    path = "./ski-journal/滑雪基礎"
    title = "滑雪裝備的挑選"
    link = f'<a href="{path}"><h2>{title}</h2><span>其他廣告</span></a>'
    listing = link * 2 + link.replace(path, "https://elsewhere.invalid/") + link.replace(
        path, path + "?x=1"
    )
    (entry,) = catalog.entries(origin, listing)
    assert entry.url == origin + "/" + quote("滑雪基礎")
    assert entry.title == "滑雪装备的挑选"
    text = "挑選裝備時應先確認合適的大小，再考慮裝備的重量與舒適度。"
    variant = f'<div class="ssr-variant"><p>{text}</p></div>'
    page = (
        f'<div data-framer-name="Hero"><h1>{title}</h1></div>'
        f'<div data-framer-name="Testimonials">{variant * 3}'
        f'<div><p>{"常规文章的其他段落应该保留。" * 3}</p></div></div>'
    )
    body, _, _ = catalog.article(entry, page)
    assert body.count("挑选装备") == 1
    assert "其他段落" in body
    assert not catalog.article(entry, page.replace(title, "滑雪風景遊記"))[0]


@pytest.mark.parametrize("suffix", ["%2F%2E%2E", "?next=1", "/cart", "%00", "%252F", "%E6%4A%82"])
def test_reviewed_topic_paths_reject_extraneous_tokens(suffix):
    url = "https://www.sheygo.com/blogs/" + quote("服饰专题/裙子穿法-基础篇")
    assert catalog.seed_site(url)
    assert catalog.seed_site(url + suffix) is None
