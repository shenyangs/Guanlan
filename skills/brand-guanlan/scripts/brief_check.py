#!/usr/bin/env python3
"""Offline review of a Guanlan daily report and optional question-focused reads."""

import argparse
import json
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit


def url_key(value):
    """Keep distinct hosts, product IDs, and fragment routes. Ignore tracking tags."""
    try:
        p = urlsplit(str(value or ""))
        if p.scheme not in ("http", "https") or not p.hostname or p.username or p.password:
            return ""
    except ValueError:
        return ""
    query = "&".join(x for x in p.query.split("&") if not x.lower().startswith("utm_"))
    route = p.fragment if p.fragment.startswith(("/", "!")) else ""
    return urlunsplit((p.scheme, p.netloc.lower(), p.path or "/", query, route))


def date_status(item, report, rolling_24h=False):
    """Require an explicit date. A calendar date alone cannot prove a rolling 24h claim."""
    if item.get("freshness") == "background":
        return "background"
    if item.get("freshness") not in {"today", "recent_3d", "recent_7d"}:
        return "date_unknown"
    raw = str(item.get("published_at") or "").strip()
    try:
        end = datetime.fromisoformat(report["generated_at"].replace("Z", "+00:00"))
        published = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, TypeError, KeyError, AttributeError):
        return "date_unknown"
    window = "24h" if rolling_24h else report.get("time_window")
    if published.tzinfo and end.tzinfo:
        published = published.astimezone(end.tzinfo)
        if published > end:
            return "future"
    elif window == "24h":
        return "time_or_zone_unknown"
    days = (end.date() - published.date()).days
    if days < 0:
        return "future"
    if window == "24h":
        inside = end - published <= timedelta(hours=24)
    else:
        inside = days <= {"today": 0, "3d": 3, "7d": 7}.get(window, -1)
    if not inside:
        return "outside_or_uncertain"
    if item.get("freshness_in_window") is not True:
        # Some releases group the 24h feed by calendar date. Never silently upgrade it.
        if window == "24h" and days == 1:
            return "cross_midnight_recheck"
        return "outside_or_uncertain"
    return "in_window"


def body_start(lines):
    return lines.index("Markdown Content:") + 1 if "Markdown Content:" in lines else 0


def table_header(lines, index):
    """Bind a table row to its own header, even when the page has several tables."""
    if not lines[index].strip().startswith("|"):
        return ""
    for pos in range(index - 1, body_start(lines) - 1, -1):
        line = lines[pos].strip()
        if not line.startswith("|"):
            break
        if re.fullmatch(r"[| :\t-]+", line) and pos > 0:
            return lines[pos - 1].strip()
    return ""


def inspect_read(packet):
    record = packet.get("read_evidence") or packet
    contract = record.get("extract_contract") or {}
    outer = packet.get("extract_contract") or contract
    key = url_key(record.get("url") or packet.get("url"))
    if (
        not key
        or packet.get("error")
        or record.get("error")
        or record.get("usable") is not True
        or contract.get("can_cite_as_page_body") is not True
        or contract.get("extract", "article") != "article"
        or outer.get("can_cite_as_page_body") is not True
        or outer.get("extract", "article") != "article"
        or (
            packet.get("content")
            and record.get("content")
            and packet["content"] != record["content"]
        )
        or (packet.get("url") and url_key(packet["url"]) != key)
    ):
        return key, [], "body_unverified"
    content = packet.get("content") or record.get("content")
    if not isinstance(content, str) or not content.strip():
        return key, [], "body_missing"
    lines = content.splitlines()
    matched = []
    for excerpt in packet.get("question_evidence") or []:
        line, quote = excerpt.get("line"), excerpt.get("quote")
        if (
            type(line) is not int
            or not body_start(lines) < line <= len(lines)
            or not isinstance(quote, str)
            or not quote.strip()
            or quote.strip() != lines[line - 1].strip()
            or url_key(excerpt.get("url")) != key
            or quote.strip().startswith(("Title:", "URL Source:", "Published Time:"))
            or (excerpt.get("table_header") or "") != table_header(lines, line - 1)
        ):
            return key, [], "quote_mismatch"
        matched.append(line)
    return key, sorted(set(matched)), ""


def article_text(packet):
    """Find verbatim syndication across hosts, ignoring reader metadata and whitespace."""
    record = packet.get("read_evidence") or packet
    lines = (packet.get("content") or record["content"]).splitlines()
    text = "".join("".join(lines[body_start(lines) :]).split())
    return text if len(text) >= 120 else ""


def review(report, reads, rolling_24h=False):
    if report.get("schema_version") != "daily_report_v1" or not isinstance(
        report.get("items"), list
    ):
        raise ValueError("需要 guanlan daily --format json 的 daily_report_v1")
    health = (report.get("editorial_health") or {}).get("status") or "unknown"
    issues = []
    if health != "ok":
        issues.append(f"editorial_health:{health}")
    for channel, status in (report.get("diagnostics") or {}).items():
        if isinstance(status, dict) and status.get("status") in {"error", "partial", "unusable"}:
            issues.append(f"{channel}:{status['status']}")
    bodies, articles, versions = {}, {}, {}
    selected = {url_key(item.get("url")) for item in report["items"]}
    for i, packet in enumerate([*(report.get("read_evidence") or []), *reads], 1):
        key, lines, error = inspect_read(packet)
        if error or key not in selected:
            issues.append(f"read_{i}:{error or 'not_in_selection'}")
            continue
        record = packet.get("read_evidence") or packet
        content = packet.get("content") or record["content"]
        versions.setdefault(key, set()).add(content.replace("\r\n", "\n"))
        bodies.setdefault(key, set()).update(lines)
        article = article_text(packet)
        if article and lines:
            articles.setdefault(key, set()).add(article)

    rows, urls, titles, tiers = [], {}, {}, set()
    publishers, reprints = set(), {}
    for pos, item in enumerate(report["items"], 1):
        key = url_key(item.get("url"))
        title = "".join(str(item.get("title") or "").casefold().split())
        tier = item.get("source_tier")
        status = date_status(item, report, rolling_24h)
        flags = []
        if not key:
            flags.append("missing_url")
        elif key in urls:
            flags.append(f"duplicate_url:{urls[key]}")
        else:
            urls[key] = pos
        if not title:
            flags.append("missing_title")
        elif title in titles:
            flags.append(f"check_reprint:{titles[title]}")
        if status != "in_window":
            flags.append(status)
        if tier not in {"A", "B"}:
            flags.append("lead_only")
        if len(versions.get(key, ())) > 1:
            flags.append("body_changed")
        elif key not in bodies:
            flags.append("no_citable_body")
        elif not bodies[key]:
            flags.append("locate_passage")
        if not flags:
            same = [reprints[text] for text in articles.get(key, ()) if text in reprints]
            if same:
                flags.append(f"same_body:{min(same)}")
            else:
                for text in articles.get(key, ()):
                    reprints[text] = pos
                titles[title] = pos
                tiers.add(tier)
                publishers.add(urlsplit(key).hostname.removeprefix("www."))
        rows.append(
            {
                "item": pos,
                "tier": tier,
                "lines": [] if "body_changed" in flags else sorted(bodies.get(key, ())),
                "flags": flags,
            }
        )
    if not rows:
        issues.append("empty_selection")
    if health == "block":
        issues.append("hold_for_editorial_review")
    if not tiers:
        issues.append("no_dated_located_A_or_B")
    elif len(tiers) == 1:
        issues.append("single_tier_check_independence")
    if len(tiers) > 1 and len(publishers) == 1:
        issues.append("same_host_check_independence")
    return {
        "window": "24h" if rolling_24h else report.get("time_window"),
        "editorial_health": health,
        "issues": issues,
        "rows": rows,
        "for_manual_review": []
        if health == "block"
        else [r["item"] for r in rows if not r["flags"]],
        "boundary": "仅核对时间、来源标记和原文行。须人工确认主体、独立性、适用条件和反证。",
    }


NOTES = {
    "background": "只作背景",
    "date_unknown": "查原始发布日期",
    "time_or_zone_unknown": "缺时刻或时区",
    "future": "日期晚于报告生成时刻",
    "outside_or_uncertain": "超出时间窗或时效未确认",
    "cross_midnight_recheck": "跨日且距今不足一天，补查 3d 来源与原始时刻",
    "missing_url": "补原网址",
    "missing_title": "补标题",
    "duplicate_url": "网址重复，见条目",
    "check_reprint": "标题相同，核对首发，见条目",
    "same_body": "正文相同，核对转载，见条目",
    "lead_only": "仅作线索",
    "no_citable_body": "补读可引用正文",
    "locate_passage": "用问题定位原文行",
    "single_tier_check_independence": "候选仅一个来源层级，补查独立出处",
    "same_host_check_independence": "候选来自同一主机，补查独立出处",
    "no_dated_located_A_or_B": "没有可定位的当期 A/B 材料",
    "empty_selection": "本轮没有正选条目",
    "hold_for_editorial_review": "暂停成稿，先核对报告警告",
    "editorial_health": "日报状态",
    "not_in_selection": "未匹配正选网址",
    "body_unverified": "无法确认正文可引用",
    "body_missing": "缺正文",
    "body_changed": "同一网址出现不同正文，重新读取并核对版本",
    "quote_mismatch": "核对引文、行号、网址或表头",
}


def label(value):
    # Keep untrusted page titles inside a literal span, including pipes and newlines.
    clean = " ".join(str(value or "—").split()).replace("`", "ˋ").replace("|", "｜")
    return "`" + clean[:96] + "`"


def note(flag):
    code, _, detail = flag.partition(":")
    msg = NOTES.get(code)
    if not msg:
        return label(code) + " " + (NOTES.get(detail) or label(detail))
    return msg + (" " + label(detail) if detail else "")


def checklist(report, result):
    lines = [
        "# 品牌日报复核单",
        "",
        f"生成时间 {label(report.get('generated_at'))}　核对窗口 {label(result['window'])}",
        "",
        f"正选 {len(result['rows'])} 条，待人工查阅原文 {len(result['for_manual_review'])} 条。",
        result["boundary"],
        "",
    ]
    lines.extend("- " + note(flag) for flag in result["issues"])
    lines += [
        "",
        "| 编号 | 标题 | 发布日期 | 层级 | 原文行号 | 后续核查 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for row, item in zip(result["rows"], report["items"]):
        lookup = "、".join(map(str, row["lines"])) or "—"
        action = "，".join(map(note, row["flags"]))
        if not action:
            action = (
                "回读原文并确认条件"
                if row["item"] in result["for_manual_review"]
                else "暂缓，先检查报告警告"
            )
        lines.append(
            f"| {row['item']} | {label(item.get('title'))} | {label(item.get('published_at'))} | {label(row['tier'])} | {lookup} | {action} |"
        )
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", nargs="?", default="-", help="daily JSON file, default stdin")
    parser.add_argument(
        "--read", action="append", default=[], help="read --question JSON file (repeatable)"
    )
    parser.add_argument("--strict", action="store_true", help="exit 1 on any issue or flagged row")
    parser.add_argument("--format", choices=("json", "markdown"), default="json")
    parser.add_argument(
        "--rolling-24h",
        action="store_true",
        help="narrow dated items to the 24 hours before report generation",
    )
    args = parser.parse_args()
    try:
        report = (
            json.load(sys.stdin)
            if args.report == "-"
            else json.loads(Path(args.report).read_text("utf-8"))
        )
        result = review(
            report, [json.loads(Path(p).read_text("utf-8")) for p in args.read], args.rolling_24h
        )
    except (OSError, TypeError, AttributeError, ValueError, OverflowError) as exc:
        parser.error(str(exc))
    print(
        checklist(report, result)
        if args.format == "markdown"
        else json.dumps(result, ensure_ascii=False, indent=2)
    )
    if args.strict and (result["issues"] or any(r["flags"] for r in result["rows"])):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
