"""Offline checks for isolation before fallback quality gates and diagnostics."""

import pytest

from guanlan.web import _impl
from guanlan.web import _legacy_web_impl as web
from guanlan.web.search_types import SearchResult


@pytest.fixture
def candidates(monkeypatch):
    # A previous search may have copied temporary backend overrides into the runtime.
    _impl._sync_legacy_overrides()
    monkeypatch.setenv("GUANLAN_WEB_DISABLE_TT_BILI", "1")
    monkeypatch.setattr(web, "_configured_proxy_url", lambda: "")
    monkeypatch.setattr(web, "_record_network_health", lambda *args: None)
    rows = [
        SearchResult("甲", "https://m.toutiao.com/a/123"),
        SearchResult("乙", "https://www.bilibili.com/video/BV123/"),
        SearchResult("丙", "https://example.org/article"),
    ]
    monkeypatch.setattr(web, "_call_search_backend_once", lambda *args, **kwargs: list(rows))
    return rows


def test_platform_switch_changes_network_counts(monkeypatch, candidates):
    def search():
        return web._search_backend_with_network(
            "bing", "示例", limit=5, network_mode="current", profile=None
        )

    rows, attempts = search()
    assert rows == candidates[2:]
    assert attempts[0]["result_count"] == 1
    monkeypatch.delenv("GUANLAN_WEB_DISABLE_TT_BILI")
    rows, attempts = search()
    assert rows == candidates
    assert attempts[0]["result_count"] == 3


def test_rejected_fallback_samples_exclude_platforms(monkeypatch, candidates):
    monkeypatch.setattr(
        web, "_assess_backend_batch_quality", lambda *args: {"usable": False, "note": "弱相关"}
    )
    results, diagnostics, errors = [], [], []
    web._run_duckduckgo_recovery_attempt(
        results,
        diagnostics=diagnostics,
        errors=errors,
        backend_name="duckduckgo:open_fallback",
        query="示例",
        original_query="示例",
        quality={},
        limit=5,
        note="",
    )
    batch, _, trace = web._try_bing_generic_recovery(
        "示例", limit=5, network_mode="current", profile=None, quality={}
    )
    assert not errors and not results and not batch
    for record in (diagnostics[0], trace):
        assert record["result_count"] == 1
        assert [s["url"] for s in record["rejected_samples"]] == [candidates[2].url]


def test_bing_variants_continue_after_excluded_only_batch(monkeypatch, candidates):
    monkeypatch.setattr(web, "_bing_cjk_query_variants", lambda *a, **kw: ["第一轮", "第二轮"])
    monkeypatch.setattr(web, "_assess_backend_batch_quality", lambda *args: {"usable": True})
    batches = iter([candidates[:2], candidates])
    monkeypatch.setattr(web, "_call_search_backend_once", lambda *a, **kw: next(batches))
    rows, attempts, trace = web._try_bing_cjk_variant_recovery(
        "示例", limit=5, network_mode="current", profile=None, quality={}
    )
    assert rows == candidates[2:]
    assert trace["selected_query"] == "第二轮"
    assert [a["result_count"] for a in attempts] == [0, 1]
