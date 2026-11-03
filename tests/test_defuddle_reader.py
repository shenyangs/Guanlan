"""Optional parser integration, evidence quality, and transport boundaries."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from guanlan import defuddle_reader as reader
from guanlan.web import _read_impl

ARTICLE = Path(__file__).parent / "fixtures" / "defuddle_article.html"
URL = "https://example.com/docs/tutorial/"


@pytest.fixture
def runtime():
    try:
        return reader._runtime()
    except RuntimeError as exc:
        pytest.skip(str(exc))


def test_real_parser_preserves_chinese_code_table_links_and_removes_chrome(runtime):
    result = reader._parse_html(ARTICLE.read_text(), URL, runtime)
    body = result["content"]
    assert result["title"] == "公开接口读取指南"
    assert "## 一、准备请求" in body
    assert "```python\ndef read_version(client):\n    response =" in body
    assert '    if response.ok:\n        return response.json()["version"]' in body
    assert "[接口文档](https://example.com/docs/reference?lang=zh)" in body
    assert "| 字段 | 含义 |" in body
    assert "当前版本" in body
    assert "1. " in body
    for noise in ["导航噪声标记", "脚本噪声标记", "订阅推荐噪声标记", "页脚噪声标记", "javascript:"]:
        assert noise not in body
    assert result["author"] == "文档团队"
    assert result["published"].startswith("2026-11-03")


def test_real_parser_does_not_supplement_from_youtube(runtime):
    # A site-specific extractor could otherwise fetch captions/metadata.
    payload = '<html><title>Video</title><body><article><p>' + "本地公开说明。" * 100 + "</p></article></body></html>"
    result = reader._parse_html(payload, "https://www.youtube.com/watch?v=example", runtime)
    assert result["content"] == "![](https://www.youtube.com/watch?v=example)"
    # Offline video embeds are clues, not transcript evidence.
    packet = _read_impl.build_read_quality_report(result["content"], url=URL)
    assert packet["usable"] is False


def test_missing_runtime_stops_before_network(monkeypatch):
    monkeypatch.setattr(reader.shutil, "which", lambda _name: None)
    monkeypatch.setattr(reader, "public_urlopen", lambda *_a, **_k: pytest.fail("unexpected HTTP"))
    with pytest.raises(RuntimeError, match="npm install -g defuddle@0.19.6"):
        reader.read_defuddle_url(URL)


@pytest.mark.parametrize("version", ["0.19.5", "0.20.0", "0.19.6-beta.1"])
def test_runtime_rejects_unreviewed_versions(tmp_path, monkeypatch, version):
    package = tmp_path / "node_modules" / "defuddle"
    (package / "dist").mkdir(parents=True)
    cli = package / "dist" / "cli.js"
    cli.touch()
    (package / "package.json").write_text(json.dumps({"name": "defuddle", "version": version}))
    monkeypatch.setattr(reader.shutil, "which", lambda name: str(cli) if name == "defuddle" else "/usr/bin/node")
    with pytest.raises(RuntimeError, match="outside the reviewed range"):
        reader._runtime()


class PublicResponse(io.BytesIO):
    def __init__(self, data, content_type="text/html; charset=utf-8"):
        super().__init__(data)
        self.headers = {"content-type": content_type}

    def geturl(self):
        return "https://example.com/final/tutorial/"


def public_fetch(monkeypatch, response):
    monkeypatch.setattr(reader, "_runtime", lambda: ("node", Path("package.json"), "0.19.6"))
    monkeypatch.setattr(reader, "validate_public_url", lambda url: {"url": url})
    monkeypatch.setattr(reader, "validate_public_response", lambda *_a: None)
    monkeypatch.setattr(reader, "public_urlopen", lambda *_a, **_kw: response)


def test_fetch_decodes_charset_resolves_final_url_and_keeps_metadata(monkeypatch):
    public_fetch(monkeypatch, PublicResponse("<p>中文正文</p>".encode("gb18030"), "text/html; charset=gb18030"))
    calls = []

    def parse(raw, url, runtime):
        calls.append((raw, url))
        return {"content": "## 正文\n内容", "title": "标题\n换行", "author": "作者", "published": "2026-11-03"}

    monkeypatch.setattr(reader, "_parse_html", parse)
    body = reader.read_defuddle_url(URL)
    assert calls == [("<p>中文正文</p>", "https://example.com/final/tutorial/")]
    assert "Title: 标题 换行" in body
    assert f"URL Source: {URL}" in body
    assert "Published: 2026-11-03" in body
    assert "Markdown Content:\n## 正文\n内容" in body


def test_fetch_rejects_oversized_page(monkeypatch):
    public_fetch(monkeypatch, PublicResponse(b"x" * 101))
    monkeypatch.setattr(reader, "MAX_HTML_BYTES", 100)
    monkeypatch.setattr(reader, "_parse_html", lambda *_a: pytest.fail("must reject before parsing"))
    with pytest.raises(ValueError, match="byte limit"):
        reader.read_defuddle_url(URL)


def test_fetch_does_not_send_private_target_to_parser(monkeypatch):
    monkeypatch.setattr(reader, "_runtime", lambda: ("node", Path("package.json"), "0.19.6"))
    monkeypatch.setattr(reader, "public_urlopen", lambda *_a, **_k: pytest.fail("unexpected HTTP"))
    with pytest.raises(ValueError):
        reader.read_defuddle_url("http://127.0.0.1/admin")


@pytest.mark.parametrize("media_type", ["text/plain", "text/markdown"])
def test_plain_text_is_returned_without_html_parsing(monkeypatch, media_type):
    public_fetch(monkeypatch, PublicResponse("公开文本".encode(), media_type))
    monkeypatch.setattr(reader, "_parse_html", lambda *_a: pytest.fail("unexpected HTML parsing"))
    assert reader.read_defuddle_url(URL) == "公开文本"


@pytest.mark.parametrize("content,can_cite", [("# 正文\n" + "这是公开页面中有意义的完整说明。" * 80, True), ("Please enable JavaScript to continue", False)])
def test_explicit_backend_keeps_evidence_boundary(monkeypatch, content, can_cite):
    monkeypatch.setattr(_read_impl, "validate_public_url", lambda _url: {})
    monkeypatch.setattr(reader, "read_defuddle_url", lambda _url: content)
    packet = _read_impl.read_url_with_trace(URL, backend="defuddle", max_chars=900)
    assert packet["trace"]["selected_backend"] == "defuddle"
    assert len(packet["trace"]["attempts"]) == 1
    assert packet["extract_contract"]["can_cite_as_page_body"] is can_cite
    assert packet["backend_capability"]["provider_class"] == "reader"
    assert packet["extract_contract"]["truncation"]["content_truncated"] is can_cite


def test_explicit_backend_error_never_changes_to_other_reader(monkeypatch):
    monkeypatch.setattr(_read_impl, "validate_public_url", lambda _url: {})

    def missing(_url):
        raise RuntimeError("missing optional parser")

    monkeypatch.setattr(reader, "read_defuddle_url", missing)
    monkeypatch.setattr(_read_impl, "_call_read_jina", lambda *_a, **_k: pytest.fail("unexpected Jina"))
    with pytest.raises(RuntimeError, match="missing optional parser"):
        _read_impl.read_url_with_trace(URL, backend="defuddle", fallback_search=True)


@pytest.mark.parametrize("extract", ["text", "metadata", "links"])
def test_backend_rejects_unsupported_extract_mode(monkeypatch, extract):
    monkeypatch.setattr(_read_impl, "validate_public_url", lambda _url: {})
    with pytest.raises(ValueError, match="article only"):
        _read_impl.read_url_with_trace(URL, backend="defuddle", extract=extract)


def test_parser_timeout_reaps_child(monkeypatch):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js not installed")
    monkeypatch.setattr(reader, "_RUNNER", "setTimeout(() => {}, 60000)")
    monkeypatch.setattr(reader, "EXTRACTION_TIMEOUT_SECONDS", 0.05)
    processes = []
    real_popen = subprocess.Popen

    def spawn(*args, **kwargs):
        process = real_popen(*args, **kwargs)
        processes.append(process)
        return process

    monkeypatch.setattr(reader.subprocess, "Popen", spawn)
    with pytest.raises(TimeoutError, match="time budget"):
        reader._parse_html("<p>hello</p>", URL, (node, Path("/unused/package.json"), "0.19.6"))
    assert processes[0].poll() is not None


def test_interrupt_reaps_parser(monkeypatch):
    class InterruptedProcess:
        killed = False

        def communicate(self, **kwargs):
            if not self.killed:
                raise KeyboardInterrupt
            return b"", None

        def poll(self):
            return -9 if self.killed else None

        def kill(self):
            self.killed = True

    process = InterruptedProcess()
    monkeypatch.setattr(reader.subprocess, "Popen", lambda *_a, **_k: process)
    with pytest.raises(KeyboardInterrupt):
        reader._parse_html("<p>hello</p>", URL, ("node", Path("/unused/package.json"), "0.19.6"))
    assert process.killed


def test_redirect_policy_rejects_private_hop_before_following():
    request = reader.urllib.request.Request(URL)
    with pytest.raises(ValueError, match="public URL rejected"):
        reader._PublicRedirectHandler().redirect_request(
            request, None, 302, "Found", {}, "http://127.0.0.1/admin"
        )


def test_cli_mcp_and_http_preserve_backend_and_evidence_contract(monkeypatch, capsys):
    from guanlan.cli import main
    from guanlan.integrations.mcp_server import _run_tool
    from guanlan.serve import dispatch_request

    content = "# 接口说明\n" + "这是公开页面中有意义的完整说明。" * 80
    calls = []

    def extract(url):
        calls.append(url)
        return content

    monkeypatch.setattr(_read_impl, "validate_public_url", lambda _url: {})
    monkeypatch.setattr(reader, "read_defuddle_url", extract)
    monkeypatch.setattr("sys.argv", ["guanlan", "read", URL, "--backend", "defuddle", "--format", "json"])
    main()
    cli_packet = json.loads(capsys.readouterr().out)
    mcp_packet = _run_tool("guanlan_read", {"url": URL, "backend": "defuddle", "format": "json"})
    status, http_packet = dispatch_request("POST", "/read", {"url": URL, "backend": "defuddle"})

    assert status == 200
    assert calls == [URL] * 3
    for packet in [cli_packet, mcp_packet, http_packet]:
        assert packet["content"] == content
        assert packet["trace"]["selected_backend"] == "defuddle"
        assert packet["extract_contract"]["can_cite_as_page_body"] is True
        assert packet["backend_capability"]["provider_class"] == "reader"


def test_site_map_representative_read_uses_requested_backend(monkeypatch):
    from guanlan.site_map import build_site_map

    monkeypatch.setattr("guanlan.site_map._fetch_text", lambda *_a, **_k: '<a href="/docs/api">Docs API</a>')
    monkeypatch.setattr(_read_impl, "validate_public_url", lambda _url: {})
    calls = []

    def extract(url):
        calls.append(url)
        return "# 接口说明\n" + "这是公开页面中有意义的完整说明。" * 80

    monkeypatch.setattr(reader, "read_defuddle_url", extract)
    packet = build_site_map("https://example.com/", sitemap="skip", query="docs", read_top=1, read_backend="defuddle")

    assert calls == ["https://example.com/docs/api"]
    assert packet["read_backend"] == "defuddle"
    assert packet["read_pack"]["usable_count"] == 1
    assert packet["readings"][0]["usable"] is True
