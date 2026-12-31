import gzip
from urllib.parse import unquote

import pytest

from guanlan.web.zh_specialist import SOURCES, routes, search


def test_confined_routes() -> None:
    assert list(routes("木工是什么意思")) == ["zdic"]
    assert list(routes("我家的洗衣机不排水怎么办")) == ["to8to_ask"]
    for query in ("我想旅游", "site:foo.com 瓷砖", "什么是../path", "冰箱&next=bad"):
        assert not list(routes(query))
        for source in SOURCES:
            assert not search(source, query, lambda _: pytest.fail("unexpected request"))
    assert not search("to8to_ask", "刨怎么念", lambda _: pytest.fail("wrong source"))


def test_dictionary_public_entry_only() -> None:
    html = """
    <section class="dict-section" id="xxjs">
    <h2><span class="dict-section__char">扦插</span></h2>
    <span class="xxjs-reading__py">qiān chā</span>
    <div class="xxjs-item__def">截取植物的枝条插入土中繁殖。</div>
    <div hidden class="xxjs-item__def">隐藏释义不可以读到。</div>
    </section>
    <section id="wiki">内容登录会员可见</section>
    <div class="xxjs-item__def">另一条同音词的解释。</div>"""
    seen = []

    def get(url: str) -> bytes:
        seen.append(unquote(url))
        return gzip.compress(html.encode())

    (item,) = search("zdic", "园艺中的扦插是什么意思？", get)
    assert seen == ["https://zdic.net/hans/扦插"]
    assert item.source == "zdic" and unquote(item.url) == seen[0]
    assert item.snippet == "qiān chā 截取植物的枝条插入土中繁殖。"
    assert item.trace["snippet_origin"] == "article_excerpt"
    assert not search("zdic", "什么是嫁接", get)
    assert not search("zdic", "什么是扦插", lambda _: html.replace("截取", "会员可见").encode())


def test_dictionary_multiple_readings() -> None:
    html = """
    <section class="dict-section" id="jbjs"><h2><span class="dict-section__char">刨</span></h2>
    <span class="jbjs-reading__py">páo</span><span class="jbjs-item__def">挖掘。</span>
    <span class="jbjs-reading__py">bào</span><span class="jbjs-item__def">推刮木料。</span>
    </section>"""
    (item,) = search("zdic", "刨怎么读", lambda _: html.encode())
    assert item.snippet == "páo 挖掘。 bào 推刮木料。"


_CARD = """
<article class="ask-idx-item">
  <h3 class="ask-idx-item-title"><a href="/ask/k101.html">水龙头漏水如何处理？</a></h3>
  <p class="ask-idx-item-summary">检查阀芯是否损坏，必要时更换阀芯。</p>
  <span class="ask-idx-item-meta">2个回答</span>
  <a class="ask-idx-item-more" href="/ask/k101.html">查看回答</a>
</article>"""


def _answers(cards: str) -> bytes:
    return f"""<div class="ask-idx-main">
    <h2 class="ask-idx-list-heading">“水龙头漏水”的搜索结果</h2>
    <div class="ask-idx-list">{cards}</div></div>""".encode()


def test_repair_answer_is_paired_with_question() -> None:
    targets = []

    def get(url: str) -> bytes:
        targets.append(unquote(url))
        return _answers(_CARD + _CARD)

    (item,) = search("to8to_ask", "水龙头漏水怎么办", get)
    assert targets == ["https://www.to8to.com/ask/?keyword=水龙头漏水"]
    assert item.url == "https://www.to8to.com/ask/k101.html"
    assert item.source == "to8to_ask"
    assert item.trace["snippet_origin"] == "answer_excerpt"
    assert "更换阀芯" in item.snippet


@pytest.mark.parametrize(
    "card",
    [
        _CARD.replace("/ask/k101.html", "//external.example/ask/k101.html"),
        _CARD.replace("k101", "k102", 1),
        _CARD.replace("2个回答", "0个回答"),
        _CARD.replace("<article", "<article hidden"),
        _CARD.replace("<article", "<article data-ad"),
        _CARD.replace("漏水", "选购"),
        _CARD.replace("检查", "登录后查看"),
    ],
)
def test_no_unrelated_or_unsafe_answers(card: str) -> None:
    assert not search("to8to_ask", "水龙头漏水怎么办", lambda _: _answers(card))


def test_pet_search_confines_species_and_visible_sources() -> None:
    card = """<div class="enc-box-li all-search">
    <div class="title-box">
      <h2 class="name"><a class="search-click-log" articleid="21" href="https://www.isdpp.com/xq-21.html">猫咪换粮怎么过渡？</a></h2>
      <div class="cont-box"><a class="search-click-log" articleid="21" href="https://www.isdpp.com/xq-21.html">逐渐增加新粮比例，让猫咪适应。</a></div>
      <div class="else-box">宠物健康</div>
    </div></div>"""
    extras = [
        card.replace("猫", "狗"),
        card.replace("xq-21", "xq-99", 1),
        card.replace("宠物健康", "科普视频"),
        card.replace("换粮", "洗澡"),
        card.replace("<div", "<div hidden", 1),
    ]

    def get(url: str) -> bytes:
        assert unquote(url) == "https://www.isdpp.com/search?wd=猫换粮"
        return f'<title>搜索“猫换粮”</title><div class="demo-list"><div class="enc-box-ul">{card}{"".join(extras)}</div></div>'.encode()

    assert list(routes("猫怎么换粮")) == ["isdpp_pet"]
    (item,) = search("isdpp_pet", "猫怎么换粮", get)
    assert item.url == "https://www.isdpp.com/xq-21.html"
    assert item.trace["snippet_origin"] == "search_excerpt"
    assert "新粮比例" in item.snippet
