"""Check individual public operations using fixed, reproducible samples."""

from __future__ import annotations

import json
import os
import re
import shutil
import ssl
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from http.client import IncompleteRead
from pathlib import Path
from typing import Callable

from guanlan import __version__
from guanlan.channels import get_all_channels
from guanlan.channels.v2ex import V2EXChannel
from guanlan.channels.xueqiu import XueqiuChannel, XueqiuSessionRequired
from guanlan.feeds import fetch_feed_source
from guanlan.grounded_search import citable
from guanlan.hotnews import YOUTUBE_AI_CHANNELS, fetch_hotnews, fetch_vvhan
from guanlan.network_execution import diagnose_network_error, read_url_payload
from guanlan.project_releases import GitHubError, project_diff, project_info, search_projects
from guanlan.public_video import VideoError, bilibili_info, search_bilibili, youtube_subtitles
from guanlan.stockdata import quote_stock
from guanlan.web.read import read_url_with_trace

REPO = "https://github.com/Panniantong/Agent-Reach"
NO_README = "https://github.com/octocat/octocat.github.io"
BVID = "BV1rpWjevEip"
VIDEO_ID = "rfscVS0vtbw"
YOUTUBE_FEED = "https://www.youtube.com/feeds/videos.xml?channel_id=" + YOUTUBE_AI_CHANNELS[0][1]


@dataclass(frozen=True)
class FeedSample:
    count: int
    provider: str
    primary_status: str
    account: str


@dataclass(frozen=True)
class Action:
    name: str
    sample: str
    probe: Callable[[], int | FeedSample] | None = None
    reason: str = ""

    @property
    def channel(self):
        return self.name.split(".", 1)[0]


def _count(rows, *, feed=False, prefix=""):
    count = 0
    for row in rows:
        status = row.get("feed_status") or {}
        provider = (row.get("metrics") or {}).get("provider_status", "")
        url = row.get("url") or ""
        if feed and (status.get("status") != "fresh" or status.get("error") or status.get("stale")):
            continue
        if provider.startswith(("stale", "cache")) or any(
            "stale" in tag for tag in row.get("risk_tags") or []
        ):
            continue
        if (
            row.get("error")
            or not str(row.get("title") or "").strip()
            or not url.startswith(("https://", "http://"))
        ):
            continue
        if url.lower().startswith(prefix.lower()):
            count += 1
    return count


def _read(url, marker):
    result = read_url_with_trace(
        url, backend="direct", use_cache=False, fallback_search=False, max_chars=24000
    )
    return int(citable(result) and marker.casefold() in result["content"].casefold())


def _diff():
    result = project_diff(REPO, from_tag="v1.6.1", to_tag="v1.6.2")
    return int(
        result["status"] == "compared"
        and all(result[key]["quotes"] for key in ("before_only", "after_only"))
    )


def _github_search():
    result = search_projects("Agent-Reach in:name")
    return sum(item["url"].lower() == REPO.lower() for item in result["items"])


def _quote():
    data = quote_stock("920001")
    return int(
        data.get("symbol") == "bj920001"
        and data.get("source_role") == "market_quote"
        and data.get("price") not in (None, "", "--")
        and bool(data.get("name"))
    )


def _xueqiu():
    data = XueqiuChannel().get_stock_quote("920001", public_only=True)
    return int(
        data.get("symbol") == "BJ920001"
        and re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", str(data.get("current")))
        and bool(data.get("name"))
    )


class FeedUnavailable(Exception):
    pass


def _feed(channel, source, prefix=""):
    def probe():
        rows = fetch_feed_source(source, limit=80)
        count = _count(rows, feed=True, prefix=prefix)
        state = (rows[0].get("feed_status") or {}) if rows else {}
        if source == "wechat-rss" and rows:
            return FeedSample(
                count,
                state.get("provider", ""),
                state.get("primary_status", state.get("status", "")),
                state.get("account", ""),
            )
        if rows and not count:
            if state.get("status") in {"error", "stale_cache"}:
                category = (state.get("network_diagnostic") or {}).get("category")
                if category in {"blocked", "rate_limited", "auth_required"}:
                    raise FeedUnavailable("blocked")
                raise FeedUnavailable(state["status"])
        return count

    return Action(channel, source, probe)


def _hot(channel, source):
    return Action(
        channel, source, lambda: _count(fetch_hotnews(source, limit=80, backend="native"))
    )


class ProbeBlocked(Exception):
    """Known non-sensitive reason a public probe could not run."""


def _mcp_search(*, exa):
    if not shutil.which("mcporter"):
        raise ProbeBlocked("mcporter_unavailable")
    if exa:
        selector = ["https://mcp.exa.ai/mcp.web_search_exa"]
        args = {"query": "Agent-Reach Panniantong GitHub", "numResults": 80}
    else:
        if not shutil.which("open-websearch"):
            raise ProbeBlocked("open_websearch_unavailable")
        selector = ["--stdio", "open-websearch", "--tool", "search"]
        args = {
            "query": "GitHub Agent-Reach Panniantong",
            "limit": 50,
            "engines": ["baidu", "bing"],
            "searchMode": "request",
        }
    # Do not import configured servers, local credentials, browser or project settings.
    with tempfile.TemporaryDirectory(prefix="guanlan-public-") as home:
        proc = subprocess.run(
            [
                "mcporter",
                "call",
                *selector,
                "--args",
                json.dumps(args),
                "--timeout",
                "25000",
                "--output",
                "text",
            ],
            env={"PATH": os.environ.get("PATH", ""), "HOME": home, "USERPROFILE": home},
            cwd=home,
            capture_output=True,
            timeout=35,
            stdin=subprocess.DEVNULL,
        )
    if proc.returncode:
        return 0
    output = proc.stdout.decode("utf-8", errors="replace")
    if exa:
        # Parse complete result headers only. A hit in snippets is insufficient.
        urls = re.findall(r"^Title: [^\r\n]*\S\r?\nURL: (https://\S+)\r?$", output, re.MULTILINE)
    else:
        data = json.loads(output)
        urls = [
            r["url"]
            for r in data.get("results", [])
            if isinstance(r, dict) and r.get("url") and r.get("title")
        ]
        if not urls and data.get("partialFailures"):
            failures = data["partialFailures"]
            if all(
                isinstance(f, dict)
                and "dns lookup" in str(f.get("message")).lower()
                and "private ip" in str(f.get("message")).lower()
                for f in failures
            ):
                raise ProbeBlocked("search_dns_policy")
            raise ProbeBlocked("search_engine_unavailable")
    return len({u for u in urls if re.fullmatch(re.escape(REPO) + r"(?:/[^\s]*)?", u, re.I)})


class _JobCards(HTMLParser):
    """Only count named Python jobs linked from the same public listing card."""

    def __init__(self):
        super().__init__()
        self.ids = set()
        self._reset_card()

    def _reset_card(self):
        self.job_id = None
        self.title = ""
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if tag == "li":
            self._reset_card()
        elif tag == "h3":
            self.in_title = "base-search-card__title" in (attributes.get("class") or "").split()
        elif tag == "a":
            match = re.fullmatch(
                r"https://www\.linkedin\.com/jobs/view/(?:[\w-]+-)?(\d+)/?(?:[?#]\S*)?",
                attributes.get("href") or "",
            )
            if match:
                self.job_id = match[1]

    def handle_data(self, data):
        if self.in_title:
            self.title += data

    def handle_endtag(self, tag):
        if tag == "h3":
            self.in_title = False
        if tag == "li":
            if self.job_id and "python" in self.title.casefold():
                self.ids.add(self.job_id)
            self._reset_card()


def _linkedin_jobs():
    request = urllib.request.Request(
        "https://www.linkedin.com/jobs/search/?keywords=Python&location=United%20States"
    )
    body = read_url_payload(request, timeout=15, max_bytes=2_000_000, public_url_policy=True).body
    parser = _JobCards()
    parser.feed(body.decode("utf-8", errors="replace"))
    parser.close()
    return len(parser.ids)


def actions():
    checks = [
        Action("github.search", "Agent-Reach in:name", _github_search),
        Action(
            "github.info", NO_README, lambda: int(bool(project_info(NO_README)["default_branch"]))
        ),
        _feed("github.releases", REPO, REPO + "/releases/tag/"),
        Action("github.read", REPO, lambda: _read(REPO, "Agent Reach")),
        Action(
            "github.release_body",
            REPO + "/releases/tag/v1.6.2",
            lambda: _read(REPO + "/releases/tag/v1.6.2", "V2EX"),
        ),
        Action("github.diff", "Agent-Reach v1.6.1 → v1.6.2", _diff),
        Action(
            "bilibili.search",
            "python",
            lambda: _count(
                [item for item in search_bilibili("python") if "python" in item["title"].lower()]
            ),
        ),
        Action("bilibili.info", BVID, lambda: int(bool(bilibili_info(BVID)["title"]))),
        _hot("bilibili.popular", "bilibili"),
        _hot("bilibili.hotwords", "bilibili-hot-search"),
        _feed("youtube.feed", YOUTUBE_FEED),
        Action(
            "youtube.subtitles",
            VIDEO_ID + " · en",
            lambda: len(youtube_subtitles(VIDEO_ID)["lines"]),
        ),
        _feed("reddit.feed", "https://www.reddit.com/r/python/.rss"),
        _feed("wechat.feed", "wechat-rss"),
        Action(
            "douyin.hotboard",
            "vvhan:douyin",
            lambda: _count(fetch_vvhan("douyin", limit=80, use_cache=False)),
        ),
        _hot("weibo.hot", "weibo"),
        _hot("v2ex.hot", "v2ex"),
        Action(
            "v2ex.node", "python", lambda: _count(V2EXChannel().get_node_topics("python", limit=80))
        ),
        Action("xueqiu.quote", "920001 · BJ920001", _xueqiu),
        _feed("rss.read", "https://github.blog/feed/"),
        _hot("hotnews.baidu", "baidu"),
        Action(
            "web.read",
            "https://docs.python.org/3/tutorial/",
            lambda: _read("https://docs.python.org/3/tutorial/", "Python Tutorial"),
        ),
        Action("stock.quote", "920001 · bj920001", _quote),
        Action("twitter.search", "登录搜索", reason="需要单独授权登录"),
        Action("xiaohongshu.search", "笔记搜索", reason="需要 xhs 与登录授权"),
        Action("linkedin.jobs", "Python · United States · 公开职位", _linkedin_jobs),
        Action("xiaoyuzhou.transcribe", "音频转写", reason="需要外部转写服务及授权"),
        Action("zsxq.read", "星球内容", reason="需要独立登录授权"),
        Action(
            "exa_search.search",
            "Agent-Reach Panniantong GitHub · Exa",
            lambda: _mcp_search(exa=True),
        ),
        Action(
            "open_websearch.search",
            "GitHub Agent-Reach Panniantong · Baidu/Bing",
            lambda: _mcp_search(exa=False),
        ),
    ]
    covered = {a.channel for a in checks}
    return checks + [
        Action(f"{ch.name}.unverified", ch.name, reason="尚无公开实测样本")
        for ch in get_all_channels()
        if ch.name not in covered
    ]


def _execute(action):
    start = time.monotonic()
    row = {
        "action": action.name,
        "channel": action.channel,
        "sample": action.sample,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "count": 0,
        "reason": action.reason,
        "status": "skipped",
    }
    if action.probe:
        try:
            for attempt in (1, 2):
                try:
                    count = action.probe()
                    break
                except (
                    IncompleteRead,
                    ssl.SSLError,
                    ConnectionError,
                    TimeoutError,
                    FeedUnavailable,
                ) as exc:
                    if attempt == 2 or (isinstance(exc, FeedUnavailable) and str(exc) == "blocked"):
                        raise
                    row["retried"] = True
            if isinstance(count, FeedSample):
                row.update(
                    provider=count.provider,
                    primary_status=count.primary_status,
                    account=count.account,
                )
                count = count.count
            if count > 0:
                row.update(status="pass", count=count)
            else:
                row.update(status="fail", reason="no_verified_content")
        except XueqiuSessionRequired:
            row.update(status="blocked", reason="xueqiu_login_required_400016")
        except ProbeBlocked as exc:
            row.update(status="blocked", reason=str(exc))
        except subprocess.TimeoutExpired:
            row.update(status="fail", reason="tool_timeout")
        except FeedUnavailable as exc:
            row.update(status="blocked" if str(exc) == "blocked" else "fail", reason=f"feed_{exc}")
        except GitHubError as exc:
            row.update(
                status="blocked" if exc.reason in {"http_401", "http_403", "http_429"} else "fail",
                reason=exc.reason,
                retried=exc.attempts > 1,
            )
        except (IncompleteRead, ssl.SSLError, ConnectionError, TimeoutError):
            row.update(status="fail", reason="transport_incomplete")
        except VideoError as exc:
            reason = str(exc)
            row.update(
                status="blocked" if reason in {"login_required", "yt_dlp_unavailable"} else "fail",
                reason=reason,
            )
        except urllib.error.HTTPError as exc:
            row.update(
                status="blocked" if exc.code in (401, 403, 429) else "fail",
                reason=f"http_{exc.code}",
            )
        except Exception as exc:
            # Never put raw provider errors or subprocess output in the history.
            detail = diagnose_network_error(exc, source=action.channel, operation=action.name)
            row.update(status="fail", reason=detail["category"])
    row["elapsed_ms"] = round((time.monotonic() - start) * 1000)
    return row


def select_actions(*, channels=None, selected=None):
    chosen = [
        a
        for a in actions()
        if (not channels or a.channel in channels) and (not selected or a.name in selected)
    ]
    if (
        not chosen
        or set(selected or ()) - {a.name for a in chosen}
        or set(channels or ()) - {a.channel for a in chosen}
    ):
        raise ValueError("未知或冲突的渠道或操作，请使用 quality actions --list")
    return chosen


def run_actions(*, channels=None, selected=None, record=False, history_path=None):
    chosen = select_actions(channels=channels, selected=selected)
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows = list(pool.map(_execute, chosen))
    counts = Counter(r["status"] for r in rows)
    report = {
        "schema": "guanlan.action_checks_v1",
        "version": __version__,
        "checks": rows,
        "counts": {k: counts[k] for k in ("pass", "fail", "blocked", "skipped")},
        "all_passed": counts["pass"] == len(rows),
        "boundary": "仅核验列出的公开操作。跳过、受限、空内容和过期缓存均不计为通过。",
    }
    if record:
        path = Path(history_path or "~/.guanlan/quality/actions.jsonl").expanduser()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(report, ensure_ascii=False) + "\n")
    return report


def format_actions(report):
    lines = [report["boundary"], " · ".join(f"{k} {v}" for k, v in report["counts"].items())]
    for row in report["checks"]:
        detail = ""
        if row.get("provider"):
            detail = (
                f" · {row['provider']} {row.get('account', '')} · 聚合源 {row['primary_status']}"
            )
        lines.append(
            f"- {row['status']} · {row['action']} · {row['sample']} · {row['count']} · "
            f"{row['checked_at']} · {row['elapsed_ms']} ms · {row['reason']}{detail}"
        )
    return "\n".join(lines)
