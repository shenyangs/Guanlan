import gzip
import json
from urllib.parse import parse_qs, urlsplit

import pytest

from guanlan import feeds


def _item(key, published=None):
    return {
        "id": key,
        "links": {"original": f"https://example.org/{key}", "aihot": f"https://aihot.news/items/{key}"},
        "originalTitle": "Original",
        "source": {"name": "Example"},
        "summary": "摘要",
        "category": "opinion",
        "publishedAt": published,
        "discoveredAt": "2026-05-01T02:00:00Z",
    }


def test_keyword_anonymous_gzip(monkeypatch):
    def read(req, *, timeout, max_bytes):
        assert req.full_url.startswith("https://aihot.news/api/v1/items?")
        assert parse_qs(urlsplit(req.full_url).query) == {
            "q": ["模型 & API"], "limit": ["100"], "mode": ["all"], "window": ["24h"]
        }
        assert timeout == 2 and max_bytes == feeds._AIHOT_MAX_BYTES + 1
        assert req.get_header("Accept-encoding") == "gzip"
        assert not req.has_header("Cookie") and not req.has_header("Authorization")
        return gzip.compress(json.dumps({"items": [_item("a")]}).encode())

    monkeypatch.setattr(feeds, "read_url_bytes", read)
    [item] = feeds.search_aihot(" 模型 & API ", limit=120, timeout=2, window="1d")
    assert item["url"] == "https://example.org/a"
    assert item["author"] == "Example"
    assert item["published_at"] == ""
    assert item["title"] == "Original"
    assert item["metrics"]["aihot_url"] == "https://aihot.news/items/a"
    assert item["metrics"]["discovered_at"] == "2026-05-01T02:00:00Z"


@pytest.mark.parametrize("keyword", ["", "a", "中" * 201])
def test_invalid_keywords_do_not_broaden_search(keyword, monkeypatch):
    monkeypatch.setattr(feeds, "_read_json", lambda *a, **kw: pytest.fail("unexpected request"))
    assert feeds.search_aihot(keyword) == []


def test_paging_keeps_query_and_stops_on_repeated_cursor(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    calls = []

    def read(url):
        calls.append(parse_qs(urlsplit(url).query))
        rows = [_item("a")] if len(calls) == 1 else [_item("a"), _item("b")]
        return {"items": rows, "page": {"hasMore": True, "nextCursor": "foo+/="}}

    monkeypatch.setattr(feeds, "_read_json", read)
    rows = feeds.fetch_ai_vertical_signals("大模型", keyword="大模型", limit=4)
    assert [(r["metrics"]["item_id"], r["rank"]) for r in rows] == [("a", 1), ("b", 2)]
    assert len(calls) == 2
    assert "category" not in calls[0]
    assert calls[1] == dict(calls[0], cursor=["foo+/="])


def test_filter_by_publication_and_fallback_permalink(monkeypatch):
    since = "2026-05-01T00:00:00Z"
    url = feeds.build_ai_vertical_items_url(since=since, category="观点")
    assert "category=opinion" in url and "by=published" in url and "since=" not in url
    row = _item("a", since)
    row["links"]["original"] = ""
    rows = [_item("undated"), row, _item("older", "2026-04-30T00:00:00Z")]
    monkeypatch.setattr(feeds, "_read_json", lambda url: {"items": rows})
    [item] = feeds._aihot_pages(url, 5, since)
    assert item["url"] == "https://aihot.news/items/a"
    assert item["published_at"] == since


def test_rss_bounds_expanded_body(monkeypatch):
    url = "https://aihot.news/feed.xml"
    monkeypatch.setattr(feeds, "_AIHOT_MAX_BYTES", 100)
    monkeypatch.setattr(feeds, "read_url_bytes", lambda req, **kw: gzip.compress(b"<rss/>"))
    assert feeds._read_bytes(url) == b"<rss/>"
    monkeypatch.setattr(feeds, "read_url_bytes", lambda req, **kw: gzip.compress(b"x" * 101))
    with pytest.raises(ValueError, match="content too large"):
        feeds._read_bytes(url)


def test_later_page_timeout_keeps_usable_rows(monkeypatch):
    def read(url):
        if "cursor=" in url:
            raise TimeoutError
        return {"items": [_item("a")], "page": {"hasMore": True, "nextCursor": "next"}}

    monkeypatch.setattr(feeds, "_read_json", read)
    [item] = feeds._aihot_pages(feeds.build_ai_vertical_items_url(), 2, None)
    assert item["url"] == "https://example.org/a"


def test_unexpected_body_is_not_an_empty_success(monkeypatch):
    monkeypatch.setattr(feeds, "_read_json", lambda url, **kwargs: {"error": "missing items"})
    with pytest.raises(ValueError, match="Invalid AIHOT"):
        feeds.search_aihot("OpenAI")
