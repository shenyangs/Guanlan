import json
import ssl

import pytest

from guanlan.explore import net
from guanlan.web.zh_evidence import article_evidence, read_article

_BODY = "这是本期报道的主要内容，正文段落需要完整保留。" * 3
_SLOT = '<div id="content_area" class="content_area"></div>'
_PAGE = f"<h1>报道</h1><script>var contentdate = '<p>{_BODY}</p>'</script>{_SLOT}"


def test_public_article_slot() -> None:
    assert article_evidence(_PAGE) == (_BODY, "page_body")
    assert read_article(_PAGE) == _BODY
    page = f'<div class="left_zw"><p>{_BODY}</p><div class="adEditor">编辑</div></div>'
    assert article_evidence(page) == (_BODY, "page_body")
    assert not read_article(page * 2)


@pytest.mark.parametrize("format_name", ["slot", "ld", "state", "flight"])
def test_embedded_article_inherits_page_styles(format_name: str) -> None:
    css = "<style>.other,.suppressed {display:none!important}</style>"
    title = "城市观察专栏"
    hidden = '<p class="suppressed">未展示内容</p>'
    part = f"<p>{_BODY}</p>{hidden}"
    record = {"article": {"title": title, "content": part}}
    if format_name == "slot":
        page = _PAGE.replace(f"<p>{_BODY}</p>", part)
    elif format_name == "ld":
        data = json.dumps({"@type": "Article", "headline": title, "articleBody": part})
        page = f'<script type="application/ld+json">{data}</script>'
    elif format_name == "state":
        page = f'<script type="application/json">{json.dumps(record)}</script>'
    else:
        payload = json.dumps([1, "1:" + json.dumps(record)])
        page = f"<script>self.__next_f.push({payload})</script>"
    page = f"<title>{title}</title>{page}"
    assert article_evidence(css + page) == (_BODY, "page_body")
    assert read_article(css + page) == _BODY
    assert "未展示内容" in read_article(page)


def test_hidden_slot_is_not_evidence() -> None:
    page = "<style>.muted {visibility:hidden}</style>" + _PAGE.replace("<p>", '<p class="muted">')
    assert article_evidence(page) == ("", "")


@pytest.mark.parametrize(
    "page",
    [
        _PAGE.replace("</script>", " + other;</script>"),
        _PAGE.replace("</script>", "; extra()</script>"),
        _PAGE.replace("<p>", "<p hidden>"),
        _PAGE.replace("<p>", "<p>登录后阅读全文"),
        _PAGE.replace(_SLOT, ""),
        _PAGE.replace(_SLOT, _SLOT * 2),
        _PAGE.replace("</script>", "</script><hr>"),
        _PAGE.replace("<script>", '<script src="extra.js">'),
        _PAGE.replace(_BODY, "字" * 300001),
        _PAGE + "<h1>其他报道</h1>",
    ],
)
def test_untrusted_article_slot(page: str) -> None:
    assert not read_article(page)


def test_default_ca_store_is_verified_and_custom_ca_is_delegated(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(net, "_default_tls", None)
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    context = net._verify()
    assert isinstance(context, ssl.SSLContext)
    assert context is net._verify()
    assert context.check_hostname and context.verify_mode == ssl.CERT_REQUIRED
    monkeypatch.setenv("SSL_CERT_FILE", "/custom.pem")
    assert net._verify() is True
