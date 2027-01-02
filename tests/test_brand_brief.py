"""Offline evidence checks for the standalone communications Skill."""

import json
import subprocess
import sys

import pytest

from guanlan.grounded_search import passages
from guanlan.skill_assets import skill_source

CHECK = skill_source("brand-guanlan") / "scripts/brief_check.py"


def item(n=1, **changes):
    return {
        "url": f"https://news.example/post?pid={n}",
        "title": f"公告 {n}",
        "published_at": "2026-05-01T16:30:00+08:00",
        "freshness": "today",
        "freshness_in_window": True,
        "source_tier": "A",
        **changes,
    }


def read(row):
    record = {
        "usable": True,
        "url": row["url"],
        "content": "Markdown Content:\n| 套餐 | 退订 |\n| --- | --- |\n| 基础 | 不可退订 |",
        "extract_contract": {"can_cite_as_page_body": True, "extract": "article"},
    }
    packet = {"url": row["url"], "read_evidence": record, "content": record["content"]}
    packet["question_evidence"] = passages(packet, "退订")
    return packet


def audit(tmp_path, rows, *reads, expected=1, options=(), **changes):
    report = {
        "schema_version": "daily_report_v1",
        "items": rows,
        "generated_at": "2026-05-01T10:00:00+00:00",
        "time_window": "24h",
        "editorial_health": {"status": "ok"},
        **changes,
    }
    args = [sys.executable, "-I", "-S", str(CHECK), "--strict", *options]
    for n, packet in enumerate(reads):
        path = tmp_path / f"{n}.json"
        path.write_text(json.dumps(packet))
        args.extend(["--read", str(path)])
    run = subprocess.run(
        args, cwd=tmp_path, text=True, input=json.dumps(report), capture_output=True
    )
    assert run.returncode == expected, (run.stdout, run.stderr)
    if "markdown" in options:
        return run.stdout
    return json.loads(run.stdout) if expected != 2 else None


def test_real_question_passages_and_product_ids_are_preserved(tmp_path):
    a, b = item(), item(2, source_tier="B")
    result = audit(tmp_path, [a, b], read(a), read(b))
    assert result["issues"] == ["same_host_check_independence"]
    assert result["for_manual_review"] == [1, 2]
    assert result["rows"][0]["lines"] == [4]


@pytest.mark.parametrize(
    "bad",
    [
        "line",
        "quote",
        "url",
        "table_header",
        "other_table",
        "missing_header",
        "fallback",
        "unusable",
        "error",
        "mismatch",
        "outer",
        "missing",
    ],
)
def test_body_and_quote_must_belong_to_same_page(tmp_path, bad):
    packet = read(item())
    if bad in {"line", "quote", "url", "table_header"}:
        packet["question_evidence"][0][bad] = 1 if bad == "line" else "错误"
    elif bad == "missing_header":
        packet["question_evidence"][0].pop("table_header")
    elif bad == "other_table":
        packet["content"] += "\n| 新套餐 | 取消 |\n| --- | --- |\n| 基础 | 不可退订 |"
        packet["read_evidence"]["content"] = packet["content"]
        packet["question_evidence"][0]["line"] = 7
    elif bad == "fallback":
        packet["read_evidence"]["extract_contract"]["can_cite_as_page_body"] = False
    elif bad == "outer":
        packet["extract_contract"] = {"can_cite_as_page_body": False}
    elif bad == "unusable":
        packet["read_evidence"]["usable"] = False
    elif bad == "mismatch":
        packet["content"] = "不同的原文"
    elif bad == "missing":
        packet["read_evidence"]["content"] = packet["content"] = ""
    else:
        packet["error"] = "blocked"
    result = audit(tmp_path, [item()], packet)
    assert result["for_manual_review"] == []
    assert "no_citable_body" in result["rows"][0]["flags"]


@pytest.mark.parametrize(
    "fields,flag",
    [
        ({"freshness": "unknown"}, "date_unknown"),
        ({"freshness": "background"}, "background"),
        ({"published_at": "2026-05-01"}, "time_or_zone_unknown"),
        ({"published_at": "2026-05-01T20:00:00+08:00"}, "future"),
        ({"published_at": "2026-04-30T09:59:59Z"}, "outside_or_uncertain"),
        ({"freshness_in_window": False}, "outside_or_uncertain"),
        ({"source_tier": "C"}, "lead_only"),
        ({"source_tier": "D"}, "lead_only"),
        ({"url": ""}, "missing_url"),
    ],
)
def test_dates_and_source_roles(tmp_path, fields, flag):
    row = item(**fields)
    result = audit(tmp_path, [row], read(row))
    assert result["for_manual_review"] == []
    assert flag in result["rows"][0]["flags"]


def test_dedup_and_reprint_suspicion(tmp_path):
    a = item()
    b = item(2, url=a["url"] + "&utm_source=feed#section")
    c = item(3, title="公告1")
    result = audit(tmp_path, [a, b, c], read(a), read(c))
    assert result["for_manual_review"] == [1]
    assert result["rows"][1]["flags"] == ["duplicate_url:1"]
    assert result["rows"][2]["flags"] == ["check_reprint:1"]


def test_missing_channels_and_block_are_explicit(tmp_path):
    result = audit(
        tmp_path,
        [item()],
        read(item()),
        read(item(2)),
        editorial_health={"status": "block"},
        diagnostics={"search": {"status": "error"}},
    )
    assert not result["for_manual_review"]
    assert {"search:error", "editorial_health:block", "read_2:not_in_selection"} <= set(
        result["issues"]
    )
    assert "empty_selection" in audit(tmp_path, [])["issues"]
    audit(tmp_path, [], schema_version="unrelated", expected=2)


def test_daily_body_without_question_still_needs_passage(tmp_path):
    result = audit(tmp_path, [item()], read_evidence=[read(item())["read_evidence"]])
    assert result["rows"][0]["flags"] == ["locate_passage"]
    assert result["for_manual_review"] == []


def test_rolling_day_crosses_midnight_and_checks_instant(tmp_path):
    recent = item(published_at="2026-04-30T19:30:00Z", freshness="recent_3d")
    outside = item(2, published_at="2026-04-30T09:59:59Z", freshness="recent_3d")
    result = audit(
        tmp_path,
        [recent, outside],
        read(recent),
        read(outside),
        time_window="3d",
        options=("--rolling-24h",),
    )
    assert result["window"] == "24h"
    assert result["for_manual_review"] == [1]
    assert result["rows"][1]["flags"] == ["outside_or_uncertain"]
    recent["freshness_in_window"] = False
    result = audit(tmp_path, [recent], read(recent))
    assert result["rows"][0]["flags"] == ["cross_midnight_recheck"]
    assert not result["for_manual_review"]


def test_two_hosts_may_have_identical_bodies(tmp_path):
    a, b = item(), item(2, source_tier="B", url="https://media.example/report")
    x, y = read(a), read(b)
    assert audit(tmp_path, [a, b], x, y, expected=0)["for_manual_review"] == [1, 2]
    for packet, text in ((x, "同文"), (y, "同 文 ")):
        packet["content"] += "\n" + text * 64
        packet["read_evidence"]["content"] = packet["content"]
    result = audit(tmp_path, [a, b], x, y)
    assert result["for_manual_review"] == [1]
    assert result["rows"][1]["flags"] == ["same_body:1"]


def test_markdown_keeps_untrusted_titles_inside_table(tmp_path):
    row = item(title="A|B`\n![X](https://example.org)")
    output = audit(tmp_path, [row], read(row), options=("--format", "markdown"))
    assert "待人工查阅原文 1 条" in output
    assert "`A｜Bˋ ![X](https://example.org)`" in output
    assert "| 4 | 回读原文" in output


def test_mismatched_versions_cannot_mix_line_numbers(tmp_path):
    row = item()
    previous, current = read(row), read(row)
    current["content"] += "\n更正说明"
    current["read_evidence"]["content"] = current["content"]
    result = audit(tmp_path, [row], previous, current)
    assert not result["for_manual_review"]
    assert result["rows"][0]["flags"] == ["body_changed"]
    assert not result["rows"][0]["lines"]


def test_old_title_does_not_hide_better_source(tmp_path):
    prior = item(freshness="background")
    current = item(2, title=prior["title"])
    result = audit(tmp_path, [prior, current], read(prior), read(current))
    assert result["for_manual_review"] == [2]
