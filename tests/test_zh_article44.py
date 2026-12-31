"""Offline tests for paragraph containers and question pages with several replies."""

import json

import pytest
from bs4 import BeautifulSoup

from guanlan.web.zh_evidence import article_evidence, prefer_article, read_article, structured_body

TITLE = "折叠纸盒如何压出整齐的折痕？"
STEPS = "制作折叠纸盒时先把纸铺平，在两边标记相同的距离。对齐标记后，用尺背轻轻划出折痕，再顺着压痕折叠。"
OTHER = "折叠纸盒的用纸厚度决定了盒子能承受的重量，如果要装有一定重量的东西，最好先试一下不同厚度的卡纸。"
LEAD = "之前试过几次制作纸盒，每次对齐两边都很不容易，纸张经常弯曲，折痕也总是歪歪扭扭的，有什么好办法吗？"
ARTICLE = (
    f"<title>{TITLE}</title><div><header><h1>{TITLE}</h1><p>{LEAD}</p></header>"
    '<div class="par-content"><p>准备工作</p><div>推荐内容</div>'
    f'<p>{STEPS}<span hidden>隐藏</span></p><p class="ad">广告</p></div></div>'
)


def test_scope_paragraphs_to_the_heading():
    expected = f"准备工作\n{STEPS}"
    assert article_evidence(ARTICLE) == (expected, "page_body")
    assert read_article(ARTICLE) == prefer_article(ARTICLE, "加载中") == expected


@pytest.mark.parametrize(
    "raw",
    [
        ARTICLE.replace("<p>准备工作</p>", ""),
        ARTICLE.replace(TITLE, "另一篇文章", 1),
        ARTICLE.replace("<header>", "</div><header><div>").replace(
            "</header>", "</div></header><div>"
        ),
        ARTICLE.replace("par-content", "par-content comments"),
        ARTICLE.replace("par-content", 'par-content" data-ad="1'),
        ARTICLE.replace("<h1>", '<h1><a href="/">').replace("</h1>", "</a></h1>"),
        ARTICLE.replace(STEPS, "过短"),
        ARTICLE + '<div class="par-content"></div>',
        ARTICLE + '<div class="paywall"></div>',
        ARTICLE + "<style>.par-content {display:none}</style>",
    ],
)
def test_unverified_paragraphs(raw):
    assert article_evidence(raw) == ("", "")


def qa(*, answers=(STEPS, OTHER), accepted=LEAD, question=None, page=None):
    def record(text):
        return {"@type": "Answer", "text": text}

    q = {
        "@type": "Question",
        "name": TITLE,
        "text": TITLE,
        "answerCount": str(len(answers)),
        "acceptedAnswer": record(accepted),
        "suggestedAnswer": [record(a) for a in answers],
        **(question or {}),
    }
    graph = [{"@type": "QAPage", "mainEntity": q, **(page or {})}, {"@type": "BreadcrumbList"}]
    schema = json.dumps({"@graph": graph})
    replies = "".join(
        '<article itemscope itemtype="https://schema.org/Answer">'
        f'<div>作者介绍</div><section itemprop="text"><span>{text}</span></section></article>'
        for text in answers
    )
    return (
        f'<title>{TITLE} - 手工问答</title><script type="application/ld+json">{schema}</script>'
        f"<h2>{TITLE}</h2><div>{LEAD}</div>{replies}<aside>其他问题</aside>"
    )


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        (qa(), STEPS),
        (qa(accepted=OTHER), OTHER),
        (qa(answers=(STEPS,), question={"answerCount": 1}), STEPS),
        (qa(answers=(LEAD, STEPS)), STEPS),
        (qa().replace("先把纸铺平", "先把纸铺歪"), OTHER),
        (qa(answers=(STEPS + "\n" + OTHER,)), STEPS + "\n" + OTHER),
    ],
)
def test_only_one_visible_schema_answer(raw, expected):
    assert article_evidence(raw) == (expected, "page_body")
    assert read_article(raw) == prefer_article(raw, "加载中") == expected
    assert structured_body(BeautifulSoup(raw, "html.parser")) == expected


@pytest.mark.parametrize(
    "raw",
    [
        qa(page={"isAccessibleForFree": False}),
        qa(question={"needLogin": True}),
        qa(question={"name": "另外一个问题"}),
        qa(question={"answerCount": True}),
        qa(question={"answerCount": "3"}),
        qa(question={"suggestedAnswer": [{}]}),
        qa(question={"suggestedAnswer": [{"@type": "Answer", "text": STEPS, "isPaid": True}]}),
        qa(answers=(LEAD,)),
        qa(answers=(STEPS,) * 25),
        qa().replace(TITLE, "其他问题", 1),
        qa().replace("<h2>", '<h2><a href="/">').replace("</h2>", "</a></h2>"),
        qa().replace("schema.org/Answer", "schema.org/Article", 1),
        qa().replace("itemscope", "hidden", 1),
        qa().replace("<section", '<section aria-hidden="true"', 1),
        qa().replace("<section", '<section class="ad"', 1),
        qa().replace("<section", '<section style="display:none"', 1),
        qa().replace("<section", '<section class="quiet"', 1)
        + "<style>.quiet{display:none}</style>",
        qa().replace("<script ", '<script src="external.js" '),
        qa().replace("</script>", ";alert(1)</script>"),
        qa() + '<script type="application/ld+json">{}</script>',
        qa() + '<meta name="description" content="摘要"/><article>其他文章</article>',
        qa() + "登录后查看全文",
        qa() + '<form action="/captcha"></form>',
    ],
)
def test_ambiguous_or_restricted_answers(raw):
    assert article_evidence(raw) == ("", "")
    assert not read_article(raw)


def test_single_question_with_independent_publisher_metadata():
    def schema(kind):
        return '<script type="application/ld+json">' + json.dumps({"@type": kind}) + "</script>"

    page = qa(answers=(STEPS,), question={"suggestedAnswer": {"@type": "Answer", "text": STEPS}})
    assert article_evidence(schema("Organization") + page + schema("BreadcrumbList")) == (
        STEPS,
        "page_body",
    )
    for extra in ("QAPage", "Article", "NewsArticle", ["WebSite"]):
        assert article_evidence(page + schema(extra)) == ("", "")
    assert article_evidence(page + schema("Organization") * 6) == ("", "")
