"""Public GitHub release documents. Dates refer to publication, lines to API body."""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import zlib
from collections import Counter
from datetime import datetime, timezone
from http.client import HTTPException

from guanlan.feeds import github_repository_url
from guanlan.network_execution import read_url_payload
from guanlan.url_policy import URLPolicyError

API = "https://api.github.com"
WINDOW = 80
MAX_BYTES = 8 * 1024 * 1024
CATEGORIES = {
    "breaking": r"breaking changes?|incompatible|不兼容|破坏性|停止支持|移除支持",
    "compatibility": r"compatib|deprecat|requires? |minimum |兼容|弃用|最低版本|不再支持|迁移",
    "fix": r"\bfix(?:ed|es)?\b|修复|修好|修正|改正",
    "feature": r"\b(?:added|new|introducing|features?)\b|新增|新功能|新支持|加入",
}
LABELS = {
    "breaking": "不兼容",
    "compatibility": "兼容提示",
    "fix": "修复",
    "feature": "新增",
    "other": "其他",
}


def repository(url: str) -> str:
    repo = github_repository_url(url)
    if not repo:
        raise ValueError("请提供 https://github.com/所有者/仓库 形式的公开地址")
    return repo


def _endpoint(repo):
    return "/repos/" + repo.removeprefix("https://github.com/")


class GitHubError(ValueError):
    """Safe error for anonymous requests, with no raw response or URL."""

    def __init__(self, reason, attempts=1):
        self.reason = reason
        self.attempts = attempts
        super().__init__(f"GitHub {reason}")


def _get(path):
    req = urllib.request.Request(
        API + path,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Guanlan-public-projects",
            "Accept-Encoding": "gzip",
        },
    )
    for attempt in (1, 2):
        try:
            data = read_url_payload(
                req, timeout=15, max_bytes=MAX_BYTES + 1, public_url_policy=True
            ).body
            if len(data) <= MAX_BYTES and data.startswith(b"\x1f\x8b"):
                with gzip.GzipFile(fileobj=io.BytesIO(data)) as compressed:
                    data = compressed.read(MAX_BYTES + 1)
            if len(data) > MAX_BYTES:
                raise GitHubError("response_too_large", attempt)
            return json.loads(data)
        except urllib.error.HTTPError as exc:
            raise GitHubError(f"http_{exc.code}", attempt) from None
        except URLPolicyError:
            raise GitHubError("url_policy", attempt) from None
        except (OSError, HTTPException, EOFError, zlib.error, json.JSONDecodeError, UnicodeError):
            if attempt == 2:
                raise GitHubError("transport_or_invalid_json", attempt) from None


def _check(condition):
    if not condition:
        raise ValueError("GitHub 返回的数据不完整或与目标仓库不符")


def _metadata(row, repo=""):
    _check(isinstance(row, dict) and isinstance(row.get("full_name"), str))
    url = github_repository_url(str(row.get("html_url")))
    _check(url and url == "https://github.com/" + row["full_name"])
    _check(not repo or repo.lower() == url.lower())
    return {
        "url": url,
        "evidence_kind": "github_repository_api",
        **{
            k: row.get(k)
            for k in ("full_name", "description", "default_branch", "pushed_at", "archived")
        },
    }


def project_info(url):
    repo = repository(url)
    return _metadata(_get(_endpoint(repo)), repo)


def search_projects(query):
    if not query.strip():
        raise ValueError("请提供仓库搜索词")
    data = _get(
        "/search/repositories?" + urllib.parse.urlencode({"q": query.strip(), "per_page": WINDOW})
    )
    _check(isinstance(data, dict) and isinstance(data.get("items"), list))
    return {
        "items": [_metadata(row) for row in data["items"]],
        "incomplete": bool(data.get("incomplete_results")),
    }


def _utc(value):
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        _check(dt.tzinfo is not None)
        return dt.astimezone(timezone.utc).isoformat(timespec="microseconds")
    except (ValueError, OverflowError):
        raise ValueError("GitHub 发布时间无效") from None


def releases(url, *, include_prereleases=False):
    repo = repository(url)
    path = _endpoint(repo) + f"/releases?per_page={WINDOW}"
    rows = _get(path)
    _check(isinstance(rows, list))
    results, seen = [], set()
    for row in rows:
        _check(
            isinstance(row, dict)
            and isinstance(row.get("draft"), bool)
            and isinstance(row.get("prerelease"), bool)
        )
        if row.get("draft") or (row.get("prerelease") and not include_prereleases):
            continue
        tag, link, body = row.get("tag_name"), row.get("html_url"), row.get("body")
        _check(isinstance(tag, str) and tag and tag not in seen and isinstance(link, str))
        prefix = repo + "/releases/tag/"
        _check(
            link[: len(prefix)].lower() == prefix.lower()
            and urllib.parse.unquote(link[len(prefix) :]) == tag
        )
        _check(not any(c in link for c in "?#\r\n\t ") and (body is None or isinstance(body, str)))
        body = body or ""
        seen.add(tag)
        results.append(
            {
                "tag": tag,
                "published_at": _utc(row.get("published_at")),
                "url": link,
                "prerelease": bool(row.get("prerelease")),
                "body": body,
                "sha256": hashlib.sha256(body.encode()).hexdigest(),
                "source": API + path,
                "evidence_kind": "github_release_api",
            }
        )
    return sorted(results, key=lambda r: r["published_at"], reverse=True)


def _category(text, default="other"):
    return next(
        (key for key, pattern in CATEGORIES.items() if re.search(pattern, text, re.I)), default
    )


def _lines(doc):
    lines = {}
    section = "other"
    for number, raw in enumerate(doc["body"].splitlines(), 1):
        line = raw.strip()
        if not line or re.fullmatch(r"[-=*_\s]+", line):
            continue
        if re.match(r"^#{1,6}\s", line) or re.fullmatch(r".{1,35}[:：]", line):
            section = _category(line)
            continue
        lines.setdefault(
            line,
            {
                "line": number,
                "quote": raw[:800],
                "truncated": len(raw) > 800,
                "category": _category(line, section),
                "url": doc["url"],
            },
        )
    return lines


def summary(doc):
    return {k: v for k, v in doc.items() if k != "body"}


def compare_documents(before, after):
    old, new = _lines(before), _lines(after)
    result = {
        "status": "compared" if old and new else "missing_notes",
        "before": summary(before),
        "after": summary(after),
        "boundary": "仅比较两份发布说明。行号从 API body 第 1 行起算，分类为关键词提示，旧版独有行不能证明功能已移除。",
    }
    if old and new:
        for key, a, b in (("before_only", old, new), ("after_only", new, old)):
            quotes = [value for line, value in a.items() if line not in b]
            result[key] = {
                "quotes": quotes[:80],
                "count": len(quotes),
                "truncated": len(quotes) > 80,
                "categories": dict(Counter(q["category"] for q in quotes)),
            }
    return result


def _activity(repo):
    path = _endpoint(repo) + "/commits?per_page=1"
    try:
        rows = _get(path)
    except GitHubError as exc:
        if exc.reason == "http_409":
            return None
        raise
    _check(isinstance(rows, list))
    if not rows:
        return None
    row = rows[0]
    _check(isinstance(row, dict) and re.fullmatch("[0-9a-f]{40}", str(row.get("sha"))))
    return {
        "sha": row["sha"],
        "url": repo + "/commit/" + row["sha"],
        "evidence_kind": "default_branch_activity",
    }


def project_diff(url, *, from_tag="", to_tag="", include_prereleases=False):
    repo = repository(url)
    docs = releases(repo, include_prereleases=include_prereleases)
    tags = [d["tag"] for d in docs]
    if any(tag and tag not in tags for tag in (from_tag, to_tag)):
        raise ValueError("所选版本不在本次发布窗口中，请检查标签或 --include-prereleases")
    base = {
        "repo": repo,
        "window": WINDOW,
        "eligible_count": len(docs),
        "include_prereleases": include_prereleases,
    }
    if not docs:
        return {**base, "status": "no_eligible_release", "activity": _activity(repo)}
    end = tags.index(to_tag) if to_tag else 0
    start = tags.index(from_tag) if from_tag else end + 1
    if start <= end or (
        start < len(docs) and docs[start]["published_at"] == docs[end]["published_at"]
    ):
        raise ValueError("--from-tag 必须早于 --to-tag")
    if start == len(docs):
        return {**base, "status": "no_previous_release", "after": summary(docs[end])}
    return {
        **base,
        "intermediate_tags": tags[end + 1 : start],
        **compare_documents(docs[start], docs[end]),
    }


def format_diff(data):
    lines = [f"## {data.get('repo', '')} · {data['status']}"]
    if data.get("activity"):
        lines.append("默认分支活动（仅供参考） " + data["activity"]["url"])
    if data.get("boundary"):
        lines.append(data["boundary"])
    if data.get("intermediate_tags"):
        lines.append("未参与比较的中间版本 " + ", ".join(data["intermediate_tags"]))
    for side, label in (("before", "前版"), ("after", "后版")):
        if side in data:
            doc = data[side]
            lines.append(f"\n### {label} {doc['tag']} · {doc['published_at']} · {doc['url']}")
            changes = data.get(side + "_only", {})
            for q in changes.get("quotes", []):
                lines.append(
                    f"- L{q['line']} [{LABELS[q['category']]}] {q['quote']}"
                    + ("…" if q["truncated"] else "")
                )
            if changes.get("truncated"):
                lines.append(f"仅显示前 80 行，共 {changes['count']} 行差异")
    return "\n".join(lines)
