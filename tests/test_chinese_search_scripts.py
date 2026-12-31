"""Offline checks for two-arm compatibility and three-arm search review."""

import json
import subprocess
import sys
from itertools import permutations
from pathlib import Path

import pytest

from scripts import bench_chinese_search as bench
from scripts import review_chinese_pairs as review


def test_order():
    assert bench.arm_order(1, False) == ("before", "after")
    assert bench.arm_order(2, False) == ("after", "before")
    arms = ("before", "after", "off")
    orders = [bench.arm_order(i, True) for i in range(1, 7)]
    assert set(orders) == set(permutations(arms))
    assert all(set(col) == set(arms) for col in zip(*orders[:3], strict=True))


@pytest.mark.parametrize("domain", bench.TT_DOMAINS + bench.BILI_DOMAINS)
def test_host_boundary(domain):
    assert bench.BLOCKED.search(domain)
    assert bench.BLOCKED.search("sub." + domain.upper() + ".")
    assert not bench.BLOCKED.search("not" + domain)
    assert not bench.BLOCKED.search(domain + ".example")


def test_blind_review():
    def arm(title):
        return {
            "top": [{"title": title, "snippet": "body"}],
            "non_tt_bili": [{"title": "filtered", "snippet": "body"}],
        }

    row = {"id": 3, "before": arm("one"), "after": arm("one")}
    assert set(review.cards(row)) == {("one", "body"), ("filtered", "body")}
    row["off"] = arm("off")
    assert set(review.cards(row)) == {("one", "body"), ("off", "body")}
    review.attach(row, "34")
    assert row["before"]["top"][0]["grade"] == row["after"]["top"][0]["grade"]
    assert "grade" in row["off"]["top"][0]
    assert "grade" not in row["off"]["non_tt_bili"][0]


@pytest.mark.parametrize("case", ["pass", "dns", "request", "result", "diagnostic", "missing"])
def test_live_child_audit_offline(tmp_path, monkeypatch, case):
    import hashlib

    run = subprocess.run

    def substitute_cli(args, **kwargs):
        assert "--no-cache" in args
        code = """
import json, os, sys
assert os.environ["GUANLAN_WEB_DISABLE_TT_BILI"] == "1"
case = sys.argv[1]
host = "cdn.BILIVIDEO.com." if case == "request" else "other.example"
sys.audit("urllib.Request", "https://" + host + "/?unknown=redacted", None, {}, "GET")
if case == "dns":
    sys.audit("socket.getaddrinfo", b"sub.toutiaoapi.com", 443, 0, 0, 0)
rows = [{"title":"item", "url":"https://site.example/?q=redacted", "source":"abc",
         "trace":{"snippet_origin":"excerpt"}, "snippet":"body"} for _ in range(4)]
rows[0]["source"] = "zh_articles"
rows[1]["source"] = "zh_handbooks"
if case == "result":
    rows[-1]["url"] = "https://m.b23.tv./item"
if case == "diagnostic":
    rows[-1]["trace"]["backend_diagnostics"] = [{"rejected_samples":[
        {"url": "https://m.b23.tv./item?x=redacted", "domain": "other.example"},
        {"domain": "m.toutiao.com"}]}]
print(json.dumps(rows))
"""
        flags = ["-S"] if case == "missing" else []
        return run([sys.executable, *flags, "-c", code, case], **kwargs)

    monkeypatch.setattr(subprocess, "run", substitute_cli)
    sample = bench.observe(Path("fake"), tmp_path, "q", off=True)
    assert "redacted" not in json.dumps(sample)
    assert sample["source_counts"] == {"abc": 2, "zh_articles": 1, "zh_handbooks": 1}
    digest = hashlib.sha256(b"https://site.example/?q=redacted").hexdigest()
    assert [r.get("index_url_sha256") for r in sample["top"]] == [digest, digest, None]
    assert sample["snippet_origin_counts"] == {"excerpt": 4}
    assert sum(sample["domain_counts"].values()) == 4
    assert len(sample["non_tt_bili"]) == len(sample["top"]) == 3
    audit = sample["audit"]
    assert audit["checked"] == (case != "missing")
    assert audit["requests"] == int(case != "missing")
    assert audit["blocked_requests"] == int(case == "request")
    assert audit["blocked_hits"] == int(case in {"request", "dns"})
    assert audit["blocked_results"] == int(case == "result")
    assert audit["blocked_diagnostics"] == (2 if case == "diagnostic" else 0)
    assert audit["ok"] == (case == "pass")
    assert sample["status"] == ("ok" if case == "pass" else "audit_failed")


@pytest.mark.parametrize("with_off", [False, True])
def test_main_reports_and_fails_loudly(tmp_path, monkeypatch, with_off):
    queries = tmp_path / "input"
    out = tmp_path / "out"
    queries.write_text("alpha\nbeta\n", encoding="utf-8")
    args = [
        "bench",
        "--queries",
        str(queries),
        "--baseline",
        "old",
        "--candidate",
        "new",
        "--out",
        str(out),
        "--workers",
        "1",
        "--interval",
        "0",
    ]
    if with_off:
        args.append("--with-platforms-off")
    monkeypatch.setattr(sys, "argv", args)
    monkeypatch.setattr(subprocess, "check_output", lambda cmd, **kw: Path(cmd[0]).name)
    observed = []

    def fake_search(executable, home, q, *, off):
        assert executable.name == ("old" if home.name == "before" else "new")
        assert off == (home.name == "off")
        assert home.is_dir() and home.parent == out
        observed.append((q, home.name))
        return {"ms": 1, "audit": {"ok": q != "beta"}}

    monkeypatch.setattr(bench, "observe", fake_search)
    if with_off:
        with pytest.raises(RuntimeError, match=r"audit failed for questions \[2\]"):
            bench.main()
    else:
        bench.main()
    versions = json.loads((out / "versions.json").read_text("utf-8"))
    assert versions == {"before": "old", "after": "new", **({"off": "new"} if with_off else {})}
    for i, q in enumerate(("alpha", "beta"), 1):
        row = json.loads((out / f"{i:03}.json").read_text("utf-8"))
        assert set(row) == {"id", "query", *versions}
        assert [arm for query, arm in observed if query == q] == list(bench.arm_order(i, with_off))
