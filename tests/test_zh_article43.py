"""Article scoping on server-rendered technical pages."""

import pytest

from guanlan.web.zh_evidence import article_evidence, prefer_article, read_article

TITLE = "长度测量方法"
BODY = "测量前先校准仪器，确认量程与样品的预期长度相符，并记录当前温度和湿度。每次测量都应从同一个参考面开始。"
LOGO = '<div class="col logo"><h1><a href="/">实验手册</a></h1></div>'
TUTORIAL = (
    f"<title>{TITLE} | 实验手册</title>{LOGO}"
    f'<div class="article"><div class="article-body"><div><h1>{TITLE}(Length)</h1>'
    f'<p>{BODY}</p></div></div><div id="postcomments">读者评论</div></div>'
)
MARKDOWN = (
    f'<title>{TITLE} - 资料</title><div class="mod-article-content">'
    f'<header><h1>{TITLE}</h1></header><div class="mod-content__markdown">'
    f'<p>{BODY}</p><div class="md-code-toolbar">复制</div>'
    '<div class="post-comments">讨论</div><p hidden>隐藏</p><script>ignored()</script>'
    "<pre>step = 2</pre></div><div>其他推荐</div></div>"
)


def test_linked_masthead_and_translated_heading():
    assert article_evidence(TUTORIAL) == (f"{TITLE}(Length)\n{BODY}", "page_body")
    assert read_article(TUTORIAL.replace("(Length)", "")) == f"{TITLE}\n{BODY}"


@pytest.mark.parametrize(
    "page",
    [
        TUTORIAL.replace('href="/"', 'href="/another"'),
        TUTORIAL.replace("col logo", "other"),
        TUTORIAL.replace(TITLE, "无关目录", 1),
        TUTORIAL + "<h1>另一篇文章</h1>",
        TUTORIAL.replace(LOGO, "").replace(
            '<div class="article-body">', '<div class="article-body">' + LOGO
        ),
        TUTORIAL.replace("(Length)", "(误匹配)"),
        TUTORIAL + '<div data-paywall="true"></div>',
        MARKDOWN.replace("mod-article-content", "mod-feed"),
        MARKDOWN.replace("mod-content__markdown", "mod-content__markdown forum-reply"),
        MARKDOWN.replace(TITLE, "其他实验", 1),
        MARKDOWN + '<div class="mod-content__markdown"></div>',
        MARKDOWN.replace("mod-article-content", "mod-article-content comments"),
        MARKDOWN + "登录后查看全文",
        MARKDOWN.replace(BODY, "过短"),
    ],
)
def test_ambiguous_or_restricted_pages(page):
    assert article_evidence(page) == ("", "")


@pytest.mark.parametrize("renderer", ["mod-content__markdown", "markdown-body", "markdown-content"])
def test_public_markdown_ignores_replies_and_controls(renderer):
    page = MARKDOWN.replace("mod-content__markdown", renderer)
    expected = BODY + "\nstep = 2"
    assert article_evidence(page) == (expected, "page_body")
    assert read_article(page) == prefer_article(page, "加载中") == expected


@pytest.mark.parametrize("attr", ["data-article-body", 'role="main"', 'itemprop="articleBody"'])
def test_indexed_attribute_roots_retain_uniqueness(attr):
    page = f"<div {attr}><p>{BODY}</p></div>"
    assert read_article(page) == BODY
    assert not read_article(page + page)


@pytest.mark.parametrize(
    "path",
    [
        "www.runoob.com/python3/python3-list.html",
        "www.runoob.com/data-structures/dsa-linear-data-structures.html",
        "cloud.tencent.com/developer/article/1234567",
    ],
)
def test_technical_article_paths(path):
    from guanlan.web import china

    url = "https://" + path
    assert china._article_target(url)
    for bad in (
        "http://" + path,
        "https://other." + path,
        "https://reader@" + path,
        url.replace(".com/", ".com.invalid/"),
        url.replace(".com/", ".com:8443/"),
        url + "/",
        url + "?redirect=another",
        url + "#preview",
        url.replace(".com/", ".com/../"),
        url.replace(".com/", ".com/%2f"),
    ):
        assert not china._article_target(bad)
    assert not china._article_target(china._canonical_article(url + "?token=private"))


def test_article_tracking_fields_are_discarded_only_for_canonical_tencent():
    from guanlan.web import china

    page = "https://cloud.tencent.com/developer/article/1234567"
    tracking = "?from=web&frompage=index&areaSource=card&policyId=1234&traceId=abc-x"
    assert china._canonical_article(page + tracking) == page
    for bad in (
        page + tracking + "&to=elsewhere",
        page + "?from=https://example.com",
        page + "?policyId=abc#fragment",
        page + "?traceId=%20",
        "https://cloud.tencent.com/product/libradb",
        "https://cloud.tencent.com/developer/article/1234",
        "https://www.runoob.com/python3/python3-list.html" + tracking,
        "https://www.runoob.com/python3/index.html",
    ):
        assert not china._article_target(china._canonical_article(bad))


def test_search_to_article_with_restricted_hosts(monkeypatch):
    import io

    from guanlan.explore import net
    from guanlan.web import china
    from guanlan.web.search_types import SearchResult

    root = "https://cloud.tencent.com/developer/article/1234567"
    rows = [
        SearchResult(TITLE, "https://www.sohu.com/a/12345_12345", "", "yahoo_jp"),
        SearchResult(TITLE, root + "?policyId=10&traceId=", "", "yahoo_jp"),
    ]
    monkeypatch.setattr(china, "_blocked", lambda *a, **kw: False)
    monkeypatch.setattr(china, "parse_page", lambda *a, **kw: rows)
    monkeypatch.setattr(
        china._network(), "_open_url_with_network", lambda *a, **kw: io.BytesIO(b"index")
    )
    targets = []

    def fetch(url, *, allow_redirects, **kwargs):
        targets.append(url)
        assert not allow_redirects
        return None, MARKDOWN.encode(), "text/html; charset=utf-8"

    monkeypatch.setattr(net, "fetch", fetch)
    china.search_public("yahoo_jp", TITLE, limit=3, network_mode="current")
    assert targets == [root]
