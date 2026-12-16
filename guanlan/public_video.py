"""Anonymous video lookups. No browser session, signed URLs or media in output."""

from __future__ import annotations

import html
import json
import re
import subprocess
import urllib.parse
import urllib.request
from http.client import HTTPException

from guanlan.network_execution import read_url_payload


class VideoError(ValueError):
    """A user-readable failure without upstream diagnostics or private URLs."""


def _json(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    try:
        payload = read_url_payload(
            req, timeout=12, max_bytes=4 * 1024 * 1024, public_url_policy=True
        )
        result = json.loads(payload.body)
    except (OSError, ValueError, HTTPException):
        raise VideoError("public_request_failed") from None
    if not isinstance(result, dict):
        raise VideoError("invalid_response")
    return result


def _bili(path, **params):
    response = _json(
        "https://api.bilibili.com/x/web-interface/" + path + "?" + urllib.parse.urlencode(params)
    )
    if response.get("code") != 0 or not isinstance(response.get("data"), dict):
        raise VideoError("public_api_unavailable")
    return response["data"]


def _video(row):
    bvid = row.get("bvid")
    if not isinstance(row.get("title"), str):
        return None
    title = html.unescape(re.sub(r"<[^>]*>", "", row.get("title") or "")).strip()
    if not re.fullmatch("BV[a-zA-Z0-9]{10}", str(bvid)) or not title:
        return None
    return {
        "bvid": bvid,
        "title": title,
        "url": "https://www.bilibili.com/video/" + bvid,
        "evidence_kind": "video_metadata",
    }


def search_bilibili(query):
    if not query.strip():
        raise VideoError("请输入搜索词")
    data = _bili("search/all/v2", keyword=query.strip(), page=1)
    results = {}
    for group in data.get("result") or []:
        if isinstance(group, dict) and group.get("result_type") == "video":
            for row in group.get("data") or []:
                item = _video(row) if isinstance(row, dict) else None
                if item:
                    results[item["bvid"]] = item
    return list(results.values())


def bilibili_info(bvid):
    if not re.fullmatch("BV[a-zA-Z0-9]{10}", bvid):
        raise VideoError("请输入完整的 BV 号")
    row = _bili("view", bvid=bvid)
    item = _video(row)
    if not item or item["bvid"] != bvid:
        raise VideoError("missing_video_metadata")
    subtitle = row.get("subtitle") if isinstance(row.get("subtitle"), dict) else {}
    return {
        **item,
        "duration_seconds": row.get("duration"),
        "listed_languages": [
            s["lan"] for s in subtitle.get("list") or [] if isinstance(s, dict) and s.get("lan")
        ],
    }


def _caption_lines(data):
    lines = []
    for event in data.get("events") or []:
        if not isinstance(event, dict) or not isinstance(event.get("tStartMs"), int):
            continue
        text = "".join(
            s["utf8"]
            for s in event.get("segs") or []
            if isinstance(s, dict) and isinstance(s.get("utf8"), str)
        ).strip()
        if text:
            lines.append({"start_ms": event["tStartMs"], "text": text})
    if not lines:
        raise VideoError("empty_subtitles")
    return lines


def youtube_subtitles(video_id, language="en"):
    if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video_id):
        raise VideoError("请输入 11 位 YouTube 视频 ID")
    url = "https://www.youtube.com/watch?v=" + video_id
    try:
        proc = subprocess.run(
            [
                "yt-dlp",
                "--ignore-config",
                "--no-plugin-dirs",
                "--no-cache-dir",
                "--no-playlist",
                "--skip-download",
                "--retries",
                "0",
                "--socket-timeout",
                "10",
                "--print",
                "%(subtitles)j",
                "--print",
                "%(automatic_captions)j",
                url,
            ],
            capture_output=True,
            timeout=35,
        )
    except FileNotFoundError:
        raise VideoError("yt_dlp_unavailable") from None
    except subprocess.TimeoutExpired:
        raise VideoError("timeout") from None
    if proc.returncode:
        if b"sign in" in proc.stderr.lower():
            raise VideoError("login_required")
        raise VideoError("metadata_unavailable")
    for source, raw in zip(("manual", "automatic"), proc.stdout.splitlines()):
        try:
            tracks = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(tracks, dict):
            continue
        for track in tracks.get(language) or []:
            if not isinstance(track, dict) or track.get("ext") != "json3":
                continue
            link = track.get("url", "")
            if not isinstance(link, str) or not link.startswith(
                "https://www.youtube.com/api/timedtext?"
            ):
                continue
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(link).query)
            if params.get("v") != [video_id]:
                continue
            lines = _caption_lines(_json(link))
            return {
                "url": url,
                "language": language,
                "source": source,
                "lines": lines,
                "evidence_kind": "subtitle_text",
            }
    raise VideoError("no_matching_subtitles")
