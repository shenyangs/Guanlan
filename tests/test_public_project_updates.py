"""Public project discovery and evidence boundaries, without network or credentials."""

import pytest

from guanlan import feeds
from guanlan.channels.bilibili import BilibiliChannel
from guanlan.channels.github import GitHubChannel
from guanlan.doctor import check_all
from guanlan.page_diagnosis import diagnose_page
from guanlan.web import _impl
from guanlan.web.read import assess_read_quality, build_read_quality_report, read_url_with_trace

REPO = "https://github.com/Example-Org/My.Project"
ARTICLE = "\n\n".join(
    f"第 {index} 章介绍这次发布的正式功能、支持的平台、安装方式和维护者实际复测的结果。"
    for index in range(18)
)


@pytest.mark.parametrize("suffix", ["", "/", "/releases", "/releases/"])
def test_repository_feed_uses_one_atom_request_and_keeps_discovery_role(monkeypatch, suffix):
    requests = []

    def get_atom(url):
        requests.append(url)
        return f"""<feed xmlns="http://www.w3.org/2005/Atom"><title>Releases</title>
          <entry><title>v2</title><link href="{REPO}/releases/tag/v2" /></entry>
          <entry><title>v1</title><link href="{REPO}/releases/tag/v1" /></entry></feed>""".encode()

    monkeypatch.setattr(feeds, "_read_bytes", get_atom)
    monkeypatch.setattr(feeds, "_feed_cache_set", lambda *args: None)
    # CLI and MCP resolve the source before passing it to the shared fetcher.
    items = feeds.fetch_feed_source(feeds.resolve_feed_source(REPO + suffix), limit=1)
    assert requests == [REPO + "/releases.atom"]
    assert [item["url"] for item in items] == [REPO + "/releases/tag/v2"]
    assert items[0]["evidence_role"] == "reading_signal"
    assert items[0]["feed_status"]["status"] == "fresh"


@pytest.mark.parametrize("url", [
    REPO + "/releases.atom", REPO + "/commits/Main.atom", REPO + "/issues/1",
    REPO + "?tab=readme", REPO + "#section", "https://github.com/orgs/Foo",
    "https://github.com/Org/..", "https://github.com/Org/Repo.atom",
    "https://github.com.example.org/Org/Repo", "https://github.com:8080/Org/Repo",
    "https://someone@github.com/Org/Repo", "https://example.com/Feed.xml?Tag=Project",
])
def test_non_repository_sources_are_not_rewritten(url):
    assert feeds.resolve_feed_source(url) == url


def test_documented_capability_does_not_force_search_fallback(monkeypatch):
    monkeypatch.setattr("guanlan.web._read_impl.validate_public_url", lambda url: {})
    content = ARTICLE + "\n\n内置浏览器、验证码处理和数据导出。\n\nLogin\n运行 tool login 管理授权。"
    monkeypatch.setattr(_impl, "_read_with_jina", lambda *a, **kw: "Access denied")
    monkeypatch.setattr(_impl, "_call_read_direct", lambda *a, **kw: content)
    packet = read_url_with_trace(REPO, strict=True, use_cache=False)
    assert packet["trace"]["selected_backend"] == "direct"
    assert not _impl._is_weak_read(content)
    assert packet["quality_report"]["blocked_markers"] == []
    assert packet["extract_contract"]["can_cite_as_page_body"] is True
    assert packet["read_evidence"]["usable"] is True
    diagnosis = diagnose_page(REPO, fetch=False, content=content)
    assert diagnosis["page_type"] == "readable_article"
    assert diagnosis["browser_assist"]["recommended"] is False


@pytest.mark.parametrize("gate", [
    "请输入验证码", "验证码处理失败，请重试", "请完成安全验证", "403 Forbidden",
    "Access denied", "Verify you are human", "请先登录", "CAPTCHA",
])
def test_access_gates_win_over_long_documentation(gate):
    content = ARTICLE + "\n支持验证码处理和数据导出。\n" + gate
    assert _impl._is_weak_read(content)
    assert assess_read_quality(content)["weak"]
    report = build_read_quality_report(content)
    assert report["blocked_markers"] and not report["usable"]
    assert diagnose_page(REPO, fetch=False, content=content)["page_type"] == "access_gate"


def test_thin_pages_and_search_context_stay_out_of_evidence():
    assert build_read_quality_report("支持验证码处理和数据导出。")["blocked_markers"]
    fallback = "# 观澜阅读兜底\n" + ARTICLE + "\n支持验证码处理和数据导出。"
    assert not build_read_quality_report(fallback)["usable"]


@pytest.mark.parametrize(("channel", "url", "matched"), [
    (GitHubChannel, REPO, True),
    (GitHubChannel, "https://API.GitHub.com/repos/foo/bar", True),
    (GitHubChannel, "https://notgithub.com/foo/bar", False),
    (GitHubChannel, "https://github.com.example.org/foo/bar", False),
    (GitHubChannel, "https://github.com@example.org/foo", False),
    (GitHubChannel, "https://[bad", False),
    (BilibiliChannel, "https://m.bilibili.com/video/BV123", True),
    (BilibiliChannel, "https://B23.TV/abc", True),
    (BilibiliChannel, "http://b23.tv/abc", True),
    (BilibiliChannel, "https://sub.b23.tv/abc", False),
    (BilibiliChannel, "https://b23.tv.example.org/abc", False),
    (BilibiliChannel, "https://notbilibili.com/video", False),
    (BilibiliChannel, "file://b23.tv/abc", False),
    (BilibiliChannel, "https://b23.tv@other.example/abc", False),
])
def test_platform_matching(channel, url, matched):
    assert channel().can_handle(url) is matched


def test_bilibili_health_probe_is_not_repeated(monkeypatch):
    probes = []
    monkeypatch.setattr("shutil.which", lambda name: "/bin/yt-dlp" if name == "yt-dlp" else None)
    monkeypatch.setattr("guanlan.channels.bilibili._search_api_ok", lambda: probes.append(1) or False)
    status, message = BilibiliChannel().check()
    assert probes == [1]
    assert status == "warn" and "不可达" in message


@pytest.mark.parametrize("gh", [None, "/bin/gh"])
def test_public_github_does_not_claim_action_verification_from_gh_install(monkeypatch, tmp_path, gh):
    from guanlan.config import Config

    monkeypatch.setattr("shutil.which", lambda _: gh)
    monkeypatch.setattr("guanlan.doctor.get_all_channels", lambda _: [GitHubChannel()])
    result = check_all(Config(config_path=tmp_path / "config.yaml"), skip_sensitive=True)["github"]
    assert result["readiness"] == "backend-ready"
    assert result["verification"] == "unverified"
    assert "无需 gh 登录" in result["message"]
    assert "feeds" in result["message"]


@pytest.mark.parametrize("gate", ["Login", "Title: Login", "Please login to continue", "Login required"])
def test_login_pages_still_call_for_authorized_evidence(gate):
    diagnosis = diagnose_page(REPO, fetch=False, content=gate + "\n" + ARTICLE)
    assert not diagnosis["quality_report"]["usable"]
    assert diagnosis["page_type"] == "access_gate"
    assert not diagnosis["usable_as_evidence"]


def test_mcp_and_http_resolve_the_same_public_feed(monkeypatch):
    from urllib.parse import urlencode

    from guanlan.integrations.mcp_server import _run_tool
    from guanlan.serve import dispatch_request

    calls = []
    monkeypatch.setattr(feeds, "fetch_rss_feed", lambda url, **kw: calls.append(url) or [])
    assert _run_tool("guanlan_feeds", {"source": REPO, "format": "json"}) == []
    status, data = dispatch_request("GET", "/feeds?" + urlencode({"source": REPO}))
    assert status == 200 and data["items"] == []
    assert calls == [REPO + "/releases.atom"] * 2
