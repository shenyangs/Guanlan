"""Operation evidence must come from actual content. Never probe credentials."""

import gzip
import json
import urllib.error
from http.client import IncompleteRead
from types import SimpleNamespace

import pytest

from guanlan import action_checks as ac
from guanlan import project_releases as pr
from guanlan import public_video as video
from guanlan.channels import bilibili, get_all_channels, xueqiu
from guanlan.channels.youtube import YouTubeChannel
from guanlan.cli import main


def test_every_channel_is_accounted_for():
    actions = ac.actions()
    assert len(actions) == len({a.name for a in actions})
    assert {c.name for c in get_all_channels()} <= {a.channel for a in actions}
    assert all(a.sample and (a.reason or a.probe) for a in actions)


@pytest.mark.parametrize(
    "patch",
    [
        {"title": " "},
        {"url": ""},
        {"error": "error"},
        {"feed_status": {"status": "stale_cache"}},
        {"feed_status": {"status": "fresh", "stale": True}},
        {"feed_status": {"status": "error"}},
        {"risk_tags": ["stale_external_snapshot"]},
        {"metrics": {"provider_status": "stale_cache"}},
    ],
)
def test_non_evidence_is_not_a_pass(patch):
    row = {"title": "project", "url": "https://example.com/a", "feed_status": {"status": "fresh"}}
    assert ac._count([row], feed=True) == 1
    assert ac._count([{**row, **patch}], feed=True) == 0


def test_read_rejects_discovery_only(monkeypatch):
    payload = {
        "content": "Agent Reach",
        "read_evidence": {"usable": True, "extract_contract": {"can_cite_as_page_body": False}},
    }

    def read(url, **kwargs):
        assert (
            not kwargs["fallback_search"]
            and not kwargs["use_cache"]
            and kwargs["backend"] == "direct"
        )
        return payload

    monkeypatch.setattr(ac, "read_url_with_trace", read)
    assert ac._read(ac.REPO, "Agent Reach") == 0
    payload["read_evidence"]["extract_contract"]["can_cite_as_page_body"] = True
    assert ac._read(ac.REPO, "Agent Reach") == 1
    assert ac._read(ac.REPO, "missing") == 0


def test_feed_failure_retry_and_block(monkeypatch):
    calls = []
    state = {"status": "stale_cache"}

    def fetch(*args, **kwargs):
        calls.append(1)
        return [{"feed_status": state}]

    monkeypatch.setattr(ac, "fetch_feed_source", fetch)
    result = ac._execute(ac._feed("rss.read", "sample"))
    assert len(calls) == 2 and result["reason"] == "feed_stale_cache"
    state["network_diagnostic"] = {"category": "blocked"}
    assert ac._execute(ac._feed("rss.read", "sample"))["status"] == "blocked"
    assert len(calls) == 3


def test_checks_are_scoped_and_history_explicit(tmp_path, monkeypatch):
    def fail():
        raise RuntimeError("private-marker")

    def blocked():
        raise video.VideoError("login_required")

    checks = [
        ac.Action("test.ok", "one", lambda: 2),
        ac.Action("test.empty", "two", lambda: 0),
        ac.Action("test.error", "three", fail),
        ac.Action("other.blocked", "four", blocked),
        ac.Action("other.skip", "five", reason="skipped"),
    ]
    monkeypatch.setattr(ac, "actions", lambda: checks)
    path = tmp_path / "actions.jsonl"
    report = ac.run_actions(selected=["test.ok"], history_path=path)
    assert report["all_passed"] and not path.exists()
    assert len(ac.run_actions(channels=["test"])["checks"]) == 3
    result = ac.run_actions(record=True, history_path=path)
    assert result["counts"] == {"pass": 1, "fail": 2, "blocked": 1, "skipped": 1}
    assert not result["all_passed"] and "private-marker" not in path.read_text()
    assert json.loads(path.read_text()) == result
    for opts in ({"channels": ["absent"]}, {"channels": ["other"], "selected": ["test.ok"]}):
        with pytest.raises(ValueError):
            ac.run_actions(**opts)


def test_strict_cli_for_skips(monkeypatch, capsys):
    monkeypatch.setattr(
        "sys.argv", ["guanlan", "quality", "actions", "--channel", "twitter", "--strict", "--json"]
    )
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code == 1
    assert json.loads(capsys.readouterr().out)["counts"]["skipped"] == 1


def test_anonymous_bili_search_and_video(monkeypatch):
    calls = []
    row = {
        "bvid": ac.BVID,
        "title": "<em>Python</em> &amp; test",
        "duration": 55,
        "subtitle": {"list": [{"lan": "zh", "subtitle_url": "hidden"}]},
    }

    def get(url):
        calls.append(url)
        return {
            "code": 0,
            "data": {
                "result": [
                    {"result_type": "ads", "data": [{}]},
                    {
                        "result_type": "video",
                        "data": [{}, row, row, {"bvid": "../", "title": "bad"}],
                    },
                ]
            }
            if "search" in url
            else row,
        }

    monkeypatch.setattr(video, "_json", get)
    items = video.search_bilibili("Python &")
    assert len(items) == 1 and items[0]["title"] == "Python & test"
    assert "keyword=Python+%26" in calls[0]
    data = video.bilibili_info(ac.BVID)
    assert data["listed_languages"] == ["zh"] and "hidden" not in str(data)
    assert data["evidence_kind"] == "video_metadata"
    with pytest.raises(video.VideoError):
        video.bilibili_info("https://b23.tv/bad")
    assert len(calls) == 2


def test_bili_doctor_does_not_disable_public_search_without_ytdlp(monkeypatch):
    monkeypatch.setattr(bilibili.shutil, "which", lambda name: None)
    monkeypatch.setattr(bilibili, "_search_api_ok", lambda: True)
    status, msg = bilibili.BilibiliChannel().check()
    assert status == "warn" and "video search/info" in msg


@pytest.mark.parametrize("code", [None, -101, 400])
def test_bili_errors(monkeypatch, code):
    monkeypatch.setattr(video, "_json", lambda _: {"code": code, "data": {}})
    with pytest.raises(video.VideoError):
        video.search_bilibili("python")


def test_yt_tracks_sanitized_and_text_required(monkeypatch):
    link = "https://www.youtube.com/api/timedtext?v=" + ac.VIDEO_ID + "&sig=hidden"
    track = {"ext": "json3", "url": link}
    data = {"events": [{"tStartMs": 110, "segs": [{"utf8": "Hello "}, {"utf8": "world"}]}]}

    def run(cmd, **kwargs):
        assert "--ignore-config" in cmd and "--skip-download" in cmd and "--no-plugin-dirs" in cmd
        assert not any("cookie" in part for part in cmd)
        return SimpleNamespace(returncode=0, stdout=b"{}\n" + json.dumps({"en": [track]}).encode())

    monkeypatch.setattr(video.subprocess, "run", run)
    monkeypatch.setattr(video, "_json", lambda url: data)
    result = video.youtube_subtitles(ac.VIDEO_ID)
    assert result["source"] == "automatic" and "hidden" not in str(result)
    assert result["lines"] == [{"start_ms": 110, "text": "Hello world"}]
    data["events"] = [{"tStartMs": 0, "segs": [{"utf8": "\n"}]}]
    with pytest.raises(video.VideoError, match="empty_subtitles"):
        video.youtube_subtitles(ac.VIDEO_ID)
    monkeypatch.setattr(video, "_json", lambda _: pytest.fail("unexpected url"))
    for bad in (
        link.replace("www.youtube.com", "www.youtube.com.example"),
        link.replace(ac.VIDEO_ID, "example"),
    ):
        track["url"] = bad
        with pytest.raises(video.VideoError, match="no_matching"):
            video.youtube_subtitles(ac.VIDEO_ID)
    assert not YouTubeChannel().can_handle("https://notyoutube.com/watch")


def test_yt_login_and_illegal_input(monkeypatch):
    monkeypatch.setattr(
        video.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(returncode=1, stderr=b"Sign in secret"),
    )
    with pytest.raises(video.VideoError, match="^login_required$"):
        video.youtube_subtitles(ac.VIDEO_ID)
    with pytest.raises(video.VideoError, match="ID"):
        video.youtube_subtitles("../../private")


def test_xueqiu_public_only_does_not_use_session(monkeypatch):
    monkeypatch.setattr(xueqiu, "_ensure_cookies", lambda: pytest.fail("session attempted"))
    quote = {"symbol": "BJ920001", "name": "example", "current": "2"}

    def fake(req, **kwargs):
        assert req.full_url.endswith("symbol=BJ920001") and req.get_header("Cookie") is None
        return SimpleNamespace(body=json.dumps({"data": {"items": [{"quote": quote}]}}).encode())

    monkeypatch.setattr("guanlan.network_execution.read_url_payload", fake)
    assert ac._xueqiu() == 1
    quote.clear()
    with pytest.raises(ValueError):
        ac._xueqiu()


def test_public_project_retry(monkeypatch):
    attempts = []

    def get(*a, **kw):
        attempts.append(1)
        if len(attempts) == 1:
            raise IncompleteRead(b"partial")
        return SimpleNamespace(body=gzip.compress(b'{"items":[]}'))

    monkeypatch.setattr(pr, "read_url_payload", get)
    assert pr.search_projects("test")["items"] == []
    assert len(attempts) == 2

    def limit(*args, **kwargs):
        attempts.append(1)
        raise urllib.error.HTTPError("", 429, "private-marker", {}, None)

    monkeypatch.setattr(pr, "read_url_payload", limit)
    result = ac._execute(ac.Action("github.search", "sample", ac._github_search))
    assert (
        len(attempts) == 3 and result["status"] == "blocked" and "private-marker" not in str(result)
    )


def test_vvhan_live_check_bypasses_cache(monkeypatch):
    from guanlan import hotnews

    monkeypatch.setattr(hotnews, "_fetch_external_with_cache", lambda *a: pytest.fail("cache used"))
    monkeypatch.setattr(hotnews, "_read_json", lambda *a: {"data": []})
    assert ac.select_actions(selected=["douyin.hotboard"])[0].probe() == 0


def test_filtered_offline_list(monkeypatch, capsys):
    monkeypatch.setattr(
        "sys.argv", ["guanlan", "quality", "actions", "--channel", "github", "--list", "--json"]
    )
    main()
    names = json.loads(capsys.readouterr().out)
    assert "github.diff" in names and all(name.startswith("github.") for name in names)


def test_mcp_checks_use_only_public_targets(monkeypatch):
    monkeypatch.setattr(ac.shutil, "which", lambda name: name)
    monkeypatch.setenv("EXA_API_KEY", "private-marker")

    def run(argv, **options):
        assert "EXA_API_KEY" not in options["env"]
        assert options["cwd"] == options["env"]["HOME"]
        args = json.loads(argv[argv.index("--args") + 1])
        if "--stdio" in argv:
            assert args["searchMode"] == "request" and args["limit"] == 50
            rows = [{"title": "match", "url": ac.REPO + "/releases"}, {"url": ac.REPO}]
            return SimpleNamespace(stdout=json.dumps({"results": rows}).encode(), returncode=0)
        assert args["numResults"] == 80
        body = f"Title: Project\nURL: {ac.REPO}\nTitle: Unrelated\nURL: {ac.REPO}-other\nHighlights:\n{ac.REPO}/other\n"
        return SimpleNamespace(stdout=body.encode(), returncode=0)

    monkeypatch.setattr(ac.subprocess, "run", run)
    assert ac._mcp_search(exa=True) == ac._mcp_search(exa=False) == 1


def test_mcp_unavailable_and_provider_error(monkeypatch):
    action = ac.select_actions(selected=["open_websearch.search"])[0]
    monkeypatch.setattr(ac.shutil, "which", lambda name: None)
    assert ac._execute(action)["reason"] == "mcporter_unavailable"
    monkeypatch.setattr(ac.shutil, "which", lambda name: name)
    monkeypatch.setattr(
        ac.subprocess,
        "run",
        lambda *a, **kw: SimpleNamespace(
            returncode=0, stdout=b'{"results":[],"partialFailures":["private-marker"]}'
        ),
    )
    row = ac._execute(action)
    assert row["status"] == "blocked" and "private-marker" not in json.dumps(row)


@pytest.mark.parametrize(
    "code,expected,reason",
    [
        ("400016", "blocked", "xueqiu_login_required_400016"),
        (400016, "blocked", "xueqiu_login_required_400016"),
        (400001, "fail", "http_400"),
        (None, "fail", "http_400"),
    ],
)
def test_quote_400_is_not_always_a_login_error(monkeypatch, code, expected, reason):
    from io import BytesIO

    def reject(req, **kwargs):
        error = {"error_code": code, "error_description": "sensitive-message"}
        body = json.dumps(error).encode() if code else b"not json"
        raise urllib.error.HTTPError(req.full_url, 400, "error", {}, BytesIO(body))

    monkeypatch.setattr("guanlan.network_execution.read_url_payload", reject)
    result = ac._execute(ac.select_actions(selected=["xueqiu.quote"])[0])
    assert (result["status"], result["reason"]) == (expected, reason)
    assert "sensitive-message" not in json.dumps(result)


def test_dns_policy_summary_does_not_expose_addresses(monkeypatch):
    monkeypatch.setattr(ac.shutil, "which", lambda name: name)
    failure = {"message": "DNS lookup 192.0.2.1 is not allowed. Because, It is private IP address."}
    response = json.dumps({"results": [], "partialFailures": [failure, failure]}).encode()
    monkeypatch.setattr(
        ac.subprocess, "run", lambda *a, **kw: SimpleNamespace(returncode=0, stdout=response)
    )
    row = ac._execute(ac.select_actions(selected=["open_websearch.search"])[0])
    assert row["reason"] == "search_dns_policy" and "192.0.2.1" not in json.dumps(row)


def test_public_linkedin_requires_matching_title_and_job_link(monkeypatch):
    card = '<li><a href="https://www.linkedin.com/jobs/view/job-123/?ref=1"></a><h3 class="base-search-card__title">Python</h3></li>'

    def fetch(req, **kwargs):
        assert kwargs["public_url_policy"] and not req.get_header("Cookie")
        return SimpleNamespace(body=body.encode())

    monkeypatch.setattr(ac, "read_url_payload", fetch)
    body = card.replace("linkedin.com", "linkedin.com.fake") + card.replace("Python", "Java")
    assert ac._linkedin_jobs() == 0
    body += card * 2
    assert ac._linkedin_jobs() == 1


def test_wechat_compression_size_and_integrity(monkeypatch):
    from guanlan import feeds

    def read(req, **kwargs):
        assert req.get_header("Accept-encoding") == "gzip"
        assert kwargs["max_bytes"] == 65
        return data

    monkeypatch.setattr(feeds, "_WECHAT_MAX_BYTES", 64)
    monkeypatch.setattr(feeds, "read_url_bytes", read)
    data = gzip.compress(b"valid")
    assert feeds._read_bytes(feeds.AISHORT_WECHAT_RSS_URL) == b"valid"
    data = data[:-1]
    with pytest.raises(EOFError):
        feeds._read_bytes(feeds.WECHAT_ACCOUNT_URL)
    for data in (gzip.compress(b"a" * 65), b"a" * 65):
        with pytest.raises(ValueError):
            feeds._read_bytes(feeds.WECHAT_ACCOUNT_URL)


def test_wechat_source_scope_cache_and_article_validation(monkeypatch, tmp_path):
    from datetime import datetime, timedelta, timezone

    from guanlan import feeds

    monkeypatch.setenv("HOME", str(tmp_path))
    now = datetime.now(timezone.utc)

    def rss(days=0, url="https://mp.weixin.qq.com/s/abc"):
        date = (now - timedelta(days=days)).isoformat() if days is not None else ""
        return f"<rss><channel><item><title>article</title><link>{url}</link><pubDate>{date}</pubDate></item></channel></rss>".encode()

    samples = {feeds.AISHORT_WECHAT_RSS_URL: rss(9), feeds.WECHAT_ACCOUNT_URL: rss(1)}
    monkeypatch.setattr(feeds, "_read_bytes", lambda url: samples[url])
    rows = feeds.fetch_wechat_rss()
    assert rows[0]["feed_status"]["primary_status"] == "stale_source"
    assert "single_account_sample" in rows[0]["risk_tags"]
    assert "极客公园" in feeds.format_feed_items_markdown(rows)
    assert "极客公园" in feeds.format_feed_items_context(rows)
    action = ac.select_actions(selected=["wechat.feed"])[0]
    checked = ac._execute(action)
    assert checked["status"] == "pass" and checked["provider"] == "wechat2rss"
    for bad in (
        rss(None),
        rss(-2),
        rss(8),
        rss(url="https://mp.weixin.qq.com.fake/s/a"),
        rss()[:-10],
    ):
        samples[feeds.WECHAT_ACCOUNT_URL] = bad
        result = ac._execute(action)
        assert result["status"] == "fail" and result["count"] == 0
    assert "缓存" not in feeds.format_feed_items_context(feeds.fetch_wechat_rss())
    samples[feeds.AISHORT_WECHAT_RSS_URL] = rss()
    assert ac._execute(action)["provider"] == "wasi"
    samples[feeds.AISHORT_WECHAT_RSS_URL] = rss()[:-10]
    checked = ac._execute(action)
    assert checked["status"] == "fail" and checked["primary_status"] == "stale_cache"
