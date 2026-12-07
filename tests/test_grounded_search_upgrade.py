import pytest

from guanlan import feeds, site_map, webtools
from guanlan.claim_ledger import build_claim_ledger
from guanlan.directory_coverage import check_directory
from guanlan.grounded_search import arxiv_query, lexical_fit, passages
from guanlan.watch_facts import check_watch_pages
from scripts.benchmark_grounded_search import evaluate


def page(url, body, title="Pricing", truncated=False):
    return {
        "url": url,
        "content": body,
        "usable": True,
        "structured": {"title": title},
        "extract_contract": {
            "can_cite_as_page_body": True,
            "truncation": {"content_truncated": truncated},
        },
    }


def test_replayed_search():
    report = evaluate()
    assert report["queries"] == report["hit_at_5"] == report["read_answer_at_2"]


def test_dictionary_and_preprint_relevance(monkeypatch, tmp_path):
    url = "https://www.merriam-webster.com/dictionary/the%20Web"
    assert lexical_fit("agentic web search benchmark retrieval", "The Web", "", url) < 0
    assert lexical_fit("web meaning", "The Web", "", url) > 0
    assert arxiv_query("cat:cs.IR AND ti:retrieval") == "cat:cs.IR AND ti:retrieval"
    payload = b"<feed><entry><title>Neutrino oscillations</title><id>https://arxiv.org/abs/1</id></entry><entry><title>Web search benchmarks for agents</title><id>https://arxiv.org/abs/2</id></entry></feed>"
    monkeypatch.setattr(feeds, "_read_bytes", lambda url: payload)
    monkeypatch.setattr(feeds, "_feed_cache_set", lambda *args: None)
    assert [r["rank"] for r in feeds.fetch_arxiv("agentic web search benchmark retrieval")] == [1]
    assert len(feeds.fetch_arxiv("stars", sort_by="submittedDate")) == 2


def test_table_scope_and_citation_boundary():
    text = webtools._extract_article_text(
        "<article><table><tr><th>套餐</th><th>月付</th><th>生效日期</th></tr>"
        "<tr><td>Basic</td><td>￥10</td><td>2026-12-01</td></tr>"
        "<tr><td>Pro</td><td>￥20</td><td>2026-12-01</td></tr></table></article>"
    )
    one = page("https://example.org/one", text)
    two = page("https://example.org/two", text.replace("￥20", "￥22"))
    results = [{"url": "https://example.org/result", "title": "企业版", "snippet": "￥99"}]
    ledger = build_claim_ledger({"results": results, "readings": [one, two]})
    assert ledger["conflict_count"] == 1
    assert set(ledger["conflict_sets"][0]["values"]) == {"¥20", "¥22"}
    basic = next(c for c in ledger["claims"] if c["value"] == "¥10")
    assert (basic["scope"]["tier"], basic["scope"]["billing"], basic["scope"]["effective"]) == (
        "basic",
        "month",
        "2026-12-01",
    )
    assert basic["passage"]["table_header"] == ["套餐", "月付", "生效日期"]
    assert basic["passage"]["quote"] == text.splitlines()[basic["passage"]["line"] - 1]
    assert not ledger["claims"][-1]["citable"] and ledger["claims"][-1]["passage"] is None
    excerpt = passages(one, "Pro 月付")[0]
    assert "￥20" in excerpt["quote"] and "月付" in excerpt["table_header"]
    degraded = {**one, "extract_contract": {"can_cite_as_page_body": False}}
    assert (
        not passages(degraded, "Basic")
        and not build_claim_ledger({"readings": [degraded]})["claims"]
    )


def test_watch_dry_run_and_evidence(tmp_path):
    store = tmp_path / "watch.json"
    urls = ["https://example.org/pricing", "https://example.org/mirror"]
    intent = {"id": "a", "query": "pricing", "site": "example.org"}

    def check(price, cutoff, version, record=False, usable=True):
        def read(url, **kwargs):
            assert (
                kwargs["backend"] == "direct"
                and not kwargs["use_cache"]
                and not kwargs["fallback_search"]
            )
            result = page(
                url,
                f"Pro 月付 ￥{price}\n报名截止 {cutoff}\n当前版本 v{version}",
                title="【转载】价目表" if url.endswith("mirror") else "价目表",
            )
            result["usable"] = usable
            return result

        return check_watch_pages(intent, urls, record=record, store_path=store, read=read)

    first = check(20, "2026年12月2日", "1.2")
    assert first["changes"] == [] and first["repost_candidates"] == [urls]
    assert not list(tmp_path.iterdir())
    check(20, "2026年12月2日", "1.2", record=True)
    check(999, "2027年1月1日", "9.9", record=True, usable=False)
    changed = check(22, "2026年12月8日", "1.3")
    assert len(changed["changes"]) == 6
    assert {c["category"] for c in changed["changes"]} == {"price", "date", "software_version"}
    price = next(c for c in changed["changes"] if c["category"] == "price")
    assert price["before"]["quote"] == "Pro 月付 ￥20"
    assert price["after"]["quote"] == "Pro 月付 ￥22"
    assert len(check(22, "2026年12月8日", "1.3", record=True)["changes"]) == 6
    assert not check(22, "2026年12月8日", "1.3")["changes"]


def test_directory_checks_resume_and_open_world(monkeypatch):
    html = '<a href="/dept/a">A</a><a href="/dept/b">B</a><a href="/else">C</a>'
    monkeypatch.setattr(site_map, "_fetch_text", lambda *args, **kwargs: html)

    def check(expected=2, offset=0, previous=None, truncated=False):
        return check_directory(
            "example.org",
            "声学",
            include_patterns=["/dept/*"],
            exclude_patterns=[],
            expected_count=expected,
            offset=offset,
            read_top=1,
            previous=previous,
            read=lambda url, **kwargs: page(
                url, "声学" if url.endswith("/a") else "数学", truncated=truncated
            ),
        )

    first = check()
    assert first["counts"] == {"found": 1, "unchecked": 1} and not first["complete"]
    assert check(offset=1, previous=first, truncated=True)["counts"].get("partial_read") == 1
    final = check(offset=1, previous=first)
    assert final["complete"] and final["counts"] == {"found": 1, "checked_no_match": 1}
    assert check(None)["scope"] == check(5)["scope"] == "open"
    with pytest.raises(ValueError):
        check(5, previous=first)
    html += '<a href="/dept/d">D</a>'
    with pytest.raises(ValueError):
        check(previous=first)


def test_spanned_table_labels_and_grouped_prices():
    text = webtools._extract_article_text(
        '<article><table><tr><th rowspan="2">套餐</th><th colspan="2">收费</th></tr>'
        '<tr><th>月付</th><th>年付</th></tr><tr><td rowspan="2">Pro</td><td>￥99</td><td>￥999</td></tr>'
        "<tr><td>￥129</td><td>￥1,299</td></tr></table></article>"
    )
    ledger = build_claim_ledger({"readings": [page("https://example.org/tiers", text)]})
    item = next(c for c in ledger["claims"] if c["value"] == "¥1299")
    assert (item["scope"]["row"], item["scope"]["column"], item["scope"]["billing"]) == (
        "Pro",
        "收费 / 年付",
        "year",
    )
    assert item["passage"]["raw"] == "￥1,299"


def test_watch_multiple_changes_in_same_clause(tmp_path):
    url = "https://example.org/pricing"

    def check(price, effective, record):
        return check_watch_pages(
            {"id": "w"},
            [url],
            record=record,
            store_path=tmp_path / "intent.json",
            read=lambda url, **kwargs: page(url, f"Pro 月付 ￥{price}，生效 {effective}。"),
        )

    check("1,299", "2026-12-01", True)
    diff = check("1,399", "2026-12-08", False)
    assert {(x["before"]["value"], x["after"]["value"]) for x in diff["changes"]} == {
        ("¥1299", "¥1399"),
        ("2026-12-01", "2026-12-08"),
    }
    assert diff["new_fields"] == 0


@pytest.mark.parametrize("extract", ["metadata", "links"])
def test_nonarticle_extract_never_supplies_a_fact(extract):
    result = page("https://example.org/meta", "description: 套餐 ￥999")
    result["extract_contract"]["extract"] = extract
    assert not passages(result, "套餐价格")
    assert not build_claim_ledger({"readings": [result]})["claims"]
