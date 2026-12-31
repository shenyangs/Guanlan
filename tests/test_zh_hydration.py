"""Offline publication, identity, and visibility checks for modern article formats."""

import json

import pytest

from guanlan.web.zh_evidence import article_evidence, prefer_article, read_article

TITLE = "湿地植物观测记录"
TEXT = "调查人员本周在湿地东北角标记了三个样方，每天早晨测量水深。记录员还会核对当天的温度、降雨和植物萌发情况。"


def route_page(*, text=TEXT, **overrides):
    blocks = [
        {"type": "unstyled", "text": text},
        {"type": "atomic", "text": "图片资源"},
        {"type": "unstyled", "text": "下次观测安排在周五。"},
    ]
    attrs = {
        "title": TITLE,
        "is-free": True,
        "is-published": 1,
        "is-require-privilege": False,
        "content": json.dumps({"blocks": blocks}),
        **overrides,
    }
    data = {"type": "articles", "id": "314", "attributes": attrs}
    item = ["articles/314?include=author", {"data": data, "included": [{"text": "相关条目"}]}]
    return (
        f'<title>{TITLE} | 观察</title><link rel="canonical" href="https://example.org/articles/314">'
        f'<script type="application/json" id="route-responses">{json.dumps([item])}</script>'
    )


def test_public_draft_blocks_only():
    page = route_page()
    expected = TEXT + "\n下次观测安排在周五。"
    assert article_evidence(page) == (expected, "page_body")
    assert read_article(page) == prefer_article(page, "加载中") == expected
    assert not read_article(route_page(text=TEXT + "登录后查看全文"))
    assert not read_article(page.replace("example.org/articles/314", "example.org/articles/315"))
    assert not read_article(page.replace("articles/314?", "articles/315?"))
    assert not read_article(page.replace("route-responses", "recommendations"))
    assert not read_article(page.replace("</script>", ";run()</script>"))
    assert not read_article(page + '<script id="route-responses">[]</script>')


@pytest.mark.parametrize(
    "attrs",
    [
        {"title": "另一篇文章"},
        {"is-free": False},
        {"is-published": 0},
        {"is-require-privilege": True},
        {"work-is-protected": True},
        {"is-program-preview": True},
        {"is-limited-free": True},
        {"isPrivate": True},
        {"content": "not JSON"},
        {"content": "a" * 300001},
        {"content": json.dumps({"blocks": [{"type": "unstyled", "isLocked": True, "text": TEXT}]})},
    ],
)
def test_route_rejects_restricted_or_unattributed_documents(attrs):
    assert article_evidence(route_page(**attrs)) == ("", "")


def test_public_editor_documents_exclude_related_and_hidden_data():
    def page(body):
        data = {"article": {"title": TITLE, "body": body}}
        return (
            f"<title>{TITLE}</title><style>.quiet{{display:none}}</style>"
            f'<script id="__NEXT_DATA__">{json.dumps(data)}</script>'
        )

    paragraph = {"type": "paragraph", "data": {"text": f'<p>{TEXT}</p><p class="quiet">隐藏</p>'}}
    card = {"type": "linkTool", "data": {"text": "推荐" * 70}}
    assert read_article(page({"blocks": [paragraph, card]})) == TEXT
    span = {"type": "text", "text": TEXT}
    doc = {"type": "doc", "content": [{"type": "paragraph", "content": [span]}]}
    assert read_article(page(doc)) == TEXT
    assert not read_article(page(dict(doc, isPaid=True)))
    assert not read_article(page(dict(doc, attrs={"hidden": True})))
    span["marks"] = [{"type": "hidden"}]
    assert not read_article(page(doc))


@pytest.mark.parametrize("kind", ["entry-content", "post_content", "article-body", "post-body"])
def test_standalone_post_needs_matching_unique_title(kind):
    title = f"<title>{TITLE} | 观察</title><h1>{TITLE}</h1>"
    post = f'<div class="{kind}"><p>{TEXT}</p><div class="comments">评论</div></div>'
    assert article_evidence(title + post) == (TEXT, "page_body")
    assert not read_article(title + post * 2)
    assert not read_article(title.replace(TITLE, "其他园区", 1) + post)
    assert not read_article(title + f"<aside>{post}</aside>")
    assert not read_article(title + post.replace(kind, kind + " recommend"))
    assert not read_article(title + post + '<div class="paywall"></div>')


def test_article_div_only_accepts_body_paragraphs_and_scoped_heading():
    title = f"<title>{TITLE}</title>"
    body = (
        f'<div class="article"><h1>{TITLE}</h1><div>作者信息</div><p>{TEXT}</p><p>结束。</p></div>'
    )
    assert read_article(title + body) == TEXT + "\n结束。"
    section = body.replace("<p>结束。", "<h1>分区标题</h1><p>结束。")
    assert not read_article(title + section)
    assert (
        read_article(title + '<meta property="og:type" content="article">' + section)
        == TEXT + "\n结束。"
    )
    assert not read_article(title + body + body)
    assert not read_article(title + body.replace("<p>结束。</p>", ""))
    story = (
        f'<div><h2>{TITLE}</h2><div class="p_mainnew">{TEXT}<br>https://example.org/</div></div>'
    )
    assert read_article(title + story) == TEXT
