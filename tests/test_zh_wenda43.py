"""Offline checks for repeated maintenance pages from the 360 Q&A index."""

import io
import os

import pytest

from guanlan.web import _impl as web
from guanlan.web import _legacy_web_impl as legacy
from guanlan.web import china

_TITLE = "<title>360问答服务升级</title>"
_NOTICE = _TITLE + "<body><div id='doc'><p>360问答服务正在升级，请耐心等待。</p></div></body>"
_RESULTS = """<ul class="qa-list"><li class="item">
<h3><a class="item__title" href="/q/123">月食的成因</a></h3>
<div class="qa-i-bd">月食发生时地球挡住了太阳光。</div></li></ul>"""


@pytest.fixture
def pages(monkeypatch, tmp_path):
    responses = []
    for module in (web, legacy):
        monkeypatch.setattr(module, "_configured_proxy_url", lambda: "")
        monkeypatch.setattr(module, "_record_network_health", lambda *args: None)
    monkeypatch.setenv("GUANLAN_TEST_ALLOW_BACKEND_HEALTH", "1")
    monkeypatch.setattr(web, "cache_dir", lambda: tmp_path)
    monkeypatch.setattr(
        web, "_open_url_with_network", lambda *a, **kw: io.BytesIO(responses.pop(0).encode())
    )
    return responses


def _query():
    return china.search_public("wenda360", "月食的成因", limit=5, network_mode="current")


def test_notice_distinct_from_no_matches_and_verification(pages):
    pages.extend([_NOTICE, _RESULTS, "<title>安全验证</title>"])
    with pytest.raises(RuntimeError, match="source_maintenance") as exc:
        web._search_backend_with_network(
            "wenda360", "月食的成因", limit=5, network_mode="current", profile="china"
        )
    assert [item["status"] for item in exc.value.attempts] == ["source_maintenance"]
    assert "无法判断" in web._backend_error_note("wenda360", str(exc.value))
    assert "地球挡住" in _query()[0].snippet
    with pytest.raises(RuntimeError, match="captcha_or_verification"):
        _query()
    with pytest.raises(RuntimeError, match="source_cooldown"):
        _query()


@pytest.mark.parametrize("normal", [_TITLE, "<body>没有找到相关问题</body>", _NOTICE + _RESULTS])
def test_only_consecutive_complete_notices_pause_requests(pages, normal, monkeypatch):
    pages.extend([_NOTICE, normal, _NOTICE, _NOTICE, _RESULTS])
    with pytest.raises(RuntimeError, match="service upgrade"):
        _query()
    assert bool(_query()) == (_RESULTS in normal)
    for _ in range(2):
        with pytest.raises(RuntimeError, match="service upgrade"):
            _query()
    with pytest.raises(RuntimeError, match="source_maintenance: wenda360 cooldown") as exc:
        _query()
    assert "4 秒" in web._backend_error_note("wenda360", str(exc.value))
    assert pages == [_RESULTS]
    now = china.time.time()
    monkeypatch.setattr(china.time, "time", lambda: now + 5)
    assert "地球挡住" in _query()[0].snippet


def test_old_notice_does_not_count_as_recent(pages, tmp_path):
    pages.extend([_NOTICE, _NOTICE, _RESULTS])
    with pytest.raises(RuntimeError, match="service upgrade"):
        _query()
    os.utime(tmp_path / "backend_health" / "zh_wenda_notice", (0, 0))
    with pytest.raises(RuntimeError, match="service upgrade"):
        _query()
    assert _query()


def test_unavailable_source_does_not_abort_empty_search(pages):
    pages.append(_NOTICE)
    rows = web.search_web(
        "月食的成因",
        backend="wenda360",
        network_mode="current",
        trace=True,
        use_cache=False,
        recovery_mode="off",
    )
    assert not rows
    (attempt,) = rows.diagnostics["backend_diagnostics"]
    assert attempt["status"] == "source_maintenance"
    assert "无法判断" in attempt["note"]
    assert "wenda360" not in rows.diagnostics["backend_summary"]["zero_results"]
