"""The public exploration surface must work on a base install and without credentials."""

import argparse
import base64
import io
import json

import httpx
import pytest
from PIL import Image

from guanlan.commands import explore
from guanlan.explore import discovery, documents, net, service, store
from guanlan.integrations.mcp_server import _run_tool_inner, _tool_definitions
from guanlan.serve import dispatch_request

URL = "https://example.org/news/"
HTML = """<html><title>诗词</title><body><article><h1>第一篇</h1><p>前文</p>
<a href="../next">下一页</a><a href="http://127.0.0.1:4444/">隐藏链接</a>
<img data-src="/photo.jpg" alt="断桥"></article>
<article><p>西湖 水光潋滟 西湖</p><p>尾声</p><script>西湖</script>
<table><tr><td>年份</td><td>2026</td></tr></table></article></body></html>"""


@pytest.fixture(autouse=True)
def isolate(monkeypatch, tmp_path, request):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GUANLAN_TELEMETRY", "0")

    def no_network(*args, **kwargs):
        pytest.fail("unexpected network access")

    if request.node.name != "test_rejects_private_redirect_and_large_payload":
        monkeypatch.setattr(httpx.Client, "send", no_network)


@pytest.fixture
def doc(monkeypatch):
    def serve(url, **kwargs):
        if url == URL:
            return url, HTML.encode("gb18030"), "text/html; charset=gb2312"
        assert url == "https://example.org/next"
        return url, "下一页正文".encode(), "text/plain; charset=utf-8"

    monkeypatch.setattr(net, "fetch", serve)
    return documents.open_document(URL, limit=1)


@pytest.fixture
def pdf(monkeypatch):
    stream = io.BytesIO()
    Image.new("RGB", (64, 110), "red").save(
        stream, format="PDF", save_all=True, append_images=[Image.new("RGB", (100, 70), "blue")]
    )
    monkeypatch.setattr(net, "fetch", lambda u: (u, stream.getvalue(), "application/pdf"))
    return documents.open_document(URL + "paper.pdf")


def test_snapshot_scope_non_utf8_links_navigation_and_cache(doc, monkeypatch):
    ref = doc["ref_id"]
    assert len(doc["lines"]) == 1 and doc["line_count"] > 4
    assert not doc["can_cite_as_page_body"]
    assert doc["links"] == [{"id": 1, "url": "https://example.org/next", "text": "下一页"}]
    got = documents.click(ref, 1)
    assert (
        got["parent_ref"] == ref and got["link_id"] == 1 and got["lines"][0]["text"] == "下一页正文"
    )
    monkeypatch.setattr(net, "fetch", lambda u: pytest.fail("snapshot must not refetch"))
    found = documents.find(ref, "西湖", limit=1)
    assert found["match_count"] == 2 and found["has_more"]
    second = documents.find(ref, "西湖", offset=1, limit=1)
    assert second["matches"][0]["column"] > found["matches"][0]["column"]
    assert found["matches"][0]["context"][-1]["text"] == "尾声"
    line = found["matches"][0]["lineno"]
    assert documents.open_document(ref, lineno=line, limit=1)["lines"][0]["text"].startswith("西湖")
    assert documents.find(ref, "年份 | 2026")["match_count"] == 1
    assert documents.find(ref, ".*")["match_count"] == 0
    image = discovery.images(target=ref, query="断桥")["results"][0]
    assert image["url"] == "https://example.org/photo.jpg" and image["license"] is None
    with pytest.raises(ValueError):
        documents.click(ref, 2)
    with pytest.raises(ValueError):
        documents.click(URL, 1)


def test_ref_binds_links_even_at_same_url_and_expires(doc, monkeypatch):
    ref = doc["ref_id"]
    initial, _ = store.load(ref)
    initial["links"][0]["url"] = "https://example.org/other"
    other = store.save(initial)
    assert other != ref and store.load(ref)[0]["links"][0]["url"] == "https://example.org/next"
    now = store.time.time()
    monkeypatch.setattr(store.time, "time", lambda: now + store.TTL + 1)
    with pytest.raises(ValueError, match="过期"):
        store.load(ref)


def test_long_line_hits_centered_and_bounded(monkeypatch):
    monkeypatch.setattr(net, "fetch", lambda u: (u, b"a" * 100_000 + b"Needle!", "text/plain"))
    hit = documents.find(URL, "needle")["matches"][0]
    assert hit["truncated"] and len(hit["text"]) <= 2048
    assert hit["column"] == 100001 and "Needle" in hit["text"]


def test_pdf_pagination_and_non_overwriting_cli(pdf, tmp_path, capsys):
    assert pdf["page_count"] == 2 and pdf["quality"]["label"] == "image_only"
    ref = pdf["ref_id"]
    shot = documents.screenshot(ref, page=2)
    with Image.open(io.BytesIO(base64.b64decode(shot["png_base64"]))) as im:
        assert im.format == "PNG" and im.width > im.height and im.getpixel((10, 10))[2] > 230
    with pytest.raises(ValueError):
        documents.screenshot(ref, page=3)
    path = tmp_path / "sample.png"
    parser = argparse.ArgumentParser()
    explore.register(parser.add_subparsers())
    args = parser.parse_args(["screenshot", ref, "--page", "2", "--output", str(path), "--json"])
    explore.run(args)
    assert json.loads(capsys.readouterr().out)["output"] == str(path)
    data = path.read_bytes()
    with pytest.raises(SystemExit):
        explore.run(args)
    assert path.read_bytes() == data


def test_rejects_private_redirect_and_large_payload(monkeypatch):
    client = httpx.Client
    seen = []

    def send(r):
        seen.append(str(r.url))
        if r.url.path == "/jump":
            return httpx.Response(302, headers={"Location": "http://127.0.0.1/x"})
        return httpx.Response(200, content=b"abc")

    monkeypatch.setattr(
        net.httpx, "Client", lambda **kw: client(transport=httpx.MockTransport(send), **kw)
    )
    with pytest.raises(ValueError, match="rejected"):
        net.fetch("https://1.1.1.1/jump")
    assert seen == ["https://1.1.1.1/jump"]
    with pytest.raises(ValueError, match="上限"):
        net.fetch("https://1.1.1.1/long", limit=2)


@pytest.mark.parametrize("host", ["thumb", "upload"])
def test_wikimedia_fallback_source_and_license(monkeypatch, host):
    img = f'<img width="240" src="https://{host}.wikimedia.org/wikipedia/commons/thumb/a/ab/West_Lake.jpg/240px-West_Lake.jpg">'
    monkeypatch.setattr(net, "fetch", lambda url, **kw: (url, img.encode(), "text/html"))

    def api(url, params):
        if params.get("generator"):
            raise ValueError("unavailable")
        assert params["titles"] == "File:West Lake.jpg"
        return {
            "query": {
                "pages": [
                    {
                        "title": "File:West Lake.jpg",
                        "imageinfo": [
                            {
                                "url": "https://upload.wikimedia.org/West_Lake.jpg?example=1",
                                "descriptionurl": "https://commons.wikimedia.org/wiki/File:West_Lake.jpg",
                                "extmetadata": {
                                    "LicenseShortName": {"value": "CC BY 4.0"},
                                    "Artist": {"value": "<b>Example</b>"},
                                },
                            }
                        ],
                    }
                ]
            }
        }

    monkeypatch.setattr(net, "public_json", api)
    row = discovery.images("西湖")["results"][0]
    assert (
        row["author"] == "Example"
        and row["license"] == "CC BY 4.0"
        and row["article_url"].startswith("https://zh.")
    )


def test_same_title_cannot_assign_an_unrelated_doi_or_pdf():
    a = {"title": "Attention Is All You Need", "author": "A Vaswani", "published": "2017"}
    b = {**a, "author": "Someone Else", "doi": "10.1/b"}
    assert not discovery._same_paper(a, b)
    assert not discovery._same_paper(a, {**b, "author": ""})
    assert not discovery._same_paper(a, {**a, "published": "2024"})
    assert not discovery._same_paper({**a, "doi": "10.1/a"}, {**a, "doi": "10.1/b"})
    assert discovery._same_paper({**a, "doi": "10.1/B"}, b)


def test_literature_merging_outages_and_full_text(monkeypatch):
    def records(query, limit):
        return [
            {
                "title": "A Test",
                "pdf_url": URL + "a.pdf",
                "url": URL + "a",
                "source": "arxiv",
                "author": "A Smith",
                "published": "2020-03-04",
            }
        ]

    monkeypatch.setattr(discovery, "_arxiv", records)
    monkeypatch.setattr(
        discovery,
        "_crossref",
        lambda q, n: [
            {
                "title": "A Test.",
                "doi": "10.1/a",
                "url": URL + "doi",
                "source": "crossref",
                "author": "Smith",
                "published": "2020",
            }
        ],
    )

    def down(*a):
        raise ValueError("down")

    monkeypatch.setattr(discovery, "_europe", down)
    monkeypatch.setattr(
        documents,
        "find",
        lambda *a, **kw: {"kind": "pdf", "quality": {}, "match_count": 1, "matches": [{"page": 7}]},
    )
    got = discovery.literature("A Test", full_text="body")
    assert len(got["results"]) == 1 and got["results"][0]["doi"] == "10.1/a"
    assert got["sources"][-1]["error"] == "ValueError"
    assert got["results"][0]["full_text"]["matches"][0]["page"] == 7


@pytest.mark.parametrize(
    "name,params",
    [
        ("screenshot", {"target": "ref_x", "output": "/tmp/x"}),
        ("open", {"target": URL, "limit": True}),
        ("click", {"target": "ref_x", "id": 0}),
        ("find", {"target": URL, "pattern": ""}),
        ("images", {}),
        ("literature", {"query": "abc", "source": "paid"}),
    ],
)
def test_invalid_inputs_rejected_by_http_and_mcp(name, params):
    with pytest.raises(ValueError):
        _run_tool_inner("guanlan_" + name, params)
    assert dispatch_request("POST", "/" + name, params)[0] == 400


@pytest.mark.parametrize("name", list(service.DESCRIPTIONS))
def test_same_contract_in_all_surfaces(name, monkeypatch):
    params = {
        "open": {"target": URL},
        "click": {"target": "ref_x", "id": 2},
        "find": {"target": URL, "pattern": "a"},
        "literature": {"query": "abc", "full_text": "def"},
        "images": {"query": "xyz"},
        "screenshot": {"target": URL, "page": 2},
    }[name]
    module = discovery if name in {"literature", "images"} else documents
    monkeypatch.setattr(
        module, "open_document" if name == "open" else name, lambda **kw: {"received": kw}
    )
    expected = service.execute(name, params)
    spec = next(t for t in _tool_definitions() if t["name"] == "guanlan_" + name)
    assert spec["inputSchema"]["properties"].keys() == service.schema(name)["properties"].keys()
    assert _run_tool_inner("guanlan_" + name, params) == expected
    assert dispatch_request("POST", "/" + name, params) == (200, expected)
