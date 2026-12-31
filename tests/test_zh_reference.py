"""Offline tests for the packaged passage index and feed article allowlist."""

from __future__ import annotations

import socket

import pytest

from guanlan.web import china, zh_reference


def test_reference_is_self_contained(monkeypatch):
    def offline(*args, **kwargs):
        pytest.fail("local index must not connect")

    monkeypatch.setattr(socket, "getaddrinfo", offline)
    for noun in ["光合作用", "扦插"]:
        result = zh_reference.search(f"{noun}是什么意思？", 1)
        assert len(result) == 1
        row = result[0]
        assert row.title.startswith(noun) and noun in row.snippet
        assert row.url.startswith("https://zh.wikipedia.org/wiki/")
        assert row.trace["definition_match"]
        assert row.trace["snapshot"] in row.title
        assert row.trace["license"].endswith("/by-sa/3.0/")
    results = zh_reference.search("相机光圈怎么影响景深", 5)
    assert 1 <= len(results) <= 2
    assert all("景深" in r.snippet and "光圈" in r.snippet for r in results)


def test_reference_respects_scope():
    assert "zh_reference" in china.public_sources("什么是光合作用", None)
    assert "zh_reference" not in china.public_sources("什么是光合作用", "example.com")
    for query in [
        "最新光合作用新闻",
        "光合作用 2025",
        "site:x.cn 光合作用",
        "扦插的价格",
        "脂肪和蛋白质有什么区别",
        "相机光圈怎么影响景深 ZXNP",
        "光圈景深 59381",
    ]:
        assert not zh_reference.search(query, 2)
    assert not zh_reference.search("扦插", 0)


def test_unavailable_reference_falls_back(monkeypatch, tmp_path):
    path = tmp_path / "mock.bin"
    monkeypatch.setattr(zh_reference, "_DATA", path)
    zh_reference._index.cache_clear()
    try:
        assert zh_reference.search("扦插", 1) == []
        path.write_bytes(b"GLR1")
        assert "zh_reference" not in china.public_sources("扦插是什么意思", None)
    finally:
        zh_reference._index.cache_clear()


@pytest.mark.parametrize(
    "path",
    [
        "www.qbitai.com/2025/04/12345.html",
        "www.ithome.com/1/123/456.htm",
        "www.gcores.com/articles/12345",
        "www.solidot.org/story?sid=1234",
        "sspai.com/post/12345",
    ],
)
def test_feed_detail_allowlist(path):
    assert china._article_target("https://" + path)
    for other in (
        "http://" + path,
        "https://x." + path,
        "https://" + path + "?foo=1",
        "https://" + path + "#url",
    ):
        assert not china._article_target(other)


def test_related_archive_cannot_end_live_recall():
    assert not zh_reference._coherent("介绍河流的起源。另一段介绍沿海潮汐。", ["河流", "潮汐"])
    assert zh_reference._coherent("潮汐会影响河流的水位。", ["河流", "潮汐"])
    rows = zh_reference.search("相机光圈怎么影响景深", 2)
    assert rows and not china.enough_evidence("相机光圈怎么影响景深", rows, 1, final=True)
