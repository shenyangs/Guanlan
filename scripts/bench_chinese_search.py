"""Compare two installed CLIs with fresh homes and no provider configuration.

One line per public query. Keep only a few public search fields, no headers, traces,
credentials, HTML or query strings from result URLs. Grade relevance separately.
With --with-platforms-off, compare the candidate a second time in its own home.
Audit counts cover Python urllib requests and host checks, not OS-level packets.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import statistics
import subprocess
import tempfile
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

TT_DOMAINS = (
    "toutiao.com",
    "toutiao.cn",
    "toutiaoapi.com",
    "toutiaocdn.com",
    "ixigua.com",
    "365yg.com",
    "toutiaovod.com",
    "snssdk.com",
)
BILI_DOMAINS = (
    "bilibili.com",
    "bilibili.tv",
    "biliapi.net",
    "biliapi.com",
    "bilivideo.com",
    "hdslb.com",
    "b23.tv",
    "bili2233.cn",
    "bilibili.cn",
    "bilivideo.cn",
)


def host_pattern(domains: tuple[str, ...]) -> re.Pattern:
    return re.compile(r"(?:^|\.)(?:" + "|".join(map(re.escape, domains)) + r")\.*$", re.I)


TT = host_pattern(TT_DOMAINS)
BLOCKED = host_pattern(TT_DOMAINS + BILI_DOMAINS)

# Off processes only. Write anonymous event flags immediately so a killed child
# cannot discard evidence. HTTP, DNS and connection events overlap, so only
# urllib.Request contributes to the logical request count.
HOOK = r"""
import atexit
import os
import re
import sys
from urllib.parse import urlsplit

blocked = re.compile(PATTERN, re.I)
fd = os.open(os.path.join(os.path.dirname(__file__), "events"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)

def audit(event, args):
    if event in ("guanlan.ready", "guanlan.done"):
        os.write(fd, (event + "\n").encode())
        return
    try:
        if event == "urllib.Request":
            host = urlsplit(args[0]).hostname
        elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
            host = args[0]
        elif event == "http.client.connect":
            host = args[1]
        elif event == "socket.connect" and isinstance(args[1], tuple):
            host = args[1][0]
        else:
            return
        if isinstance(host, bytes):
            host = host.decode("ascii", "replace")
        hit = bool(blocked.search(host or ""))
        os.write(fd, (event + (" hit\n" if hit else " ok\n")).encode())
    except (ValueError, TypeError, IndexError):
        os.write(fd, b"error\n")

sys.addaudithook(audit)
sys.audit("guanlan.ready")
atexit.register(sys.audit, "guanlan.done")
"""


def blocked_diagnostics(obj: object) -> int:
    """Check rejected candidates in every trace without persisting rejected text or URLs."""
    if isinstance(obj, list):
        return sum(blocked_diagnostics(row) for row in obj)
    if not isinstance(obj, dict):
        return 0
    count = 0
    for key, value in obj.items():
        if key == "rejected_samples" and isinstance(value, list):
            for row in value:
                if isinstance(row, dict) and (
                    BLOCKED.search(str(row.get("domain") or ""))
                    or BLOCKED.search(urlsplit(row.get("url") or "").hostname or "")
                ):
                    count += 1
        elif isinstance(value, (list, dict)):
            count += blocked_diagnostics(value)
    return count


def audit_summary(path: Path, sample: dict) -> dict:
    events = path / "events"
    counts = Counter(events.read_text("ascii").splitlines()) if events.is_file() else Counter()
    checked = bool(counts["guanlan.ready"] and counts["guanlan.ready"] == counts["guanlan.done"])
    diagnostics = sample.get("blocked_diagnostics", 0)
    hits = sum(n for event, n in counts.items() if event.endswith(" hit"))
    results = sum(n for host, n in sample["domain_counts"].items() if BLOCKED.search(host))
    sources = sum(
        n
        for source, n in sample["source_counts"].items()
        if {"toutiao", "bili_web"}.intersection(source.split("+"))
    )
    return {
        "checked": checked,
        "requests": counts["urllib.Request ok"] + counts["urllib.Request hit"],
        "dns_lookups": counts["socket.getaddrinfo ok"] + counts["socket.getaddrinfo hit"],
        "connections": counts["socket.connect ok"] + counts["socket.connect hit"],
        "blocked_requests": counts["urllib.Request hit"],
        "blocked_hits": hits,
        "blocked_results": results,
        "blocked_diagnostics": diagnostics,
        "blocked_sources": sources,
        "errors": counts["error"],
        "ok": checked
        and not (hits or results or sources or diagnostics or counts["error"])
        and sample["status"] in ("ok", "empty"),
    }


def environment(home: Path) -> dict[str, str]:
    return {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PATH": os.defpath,
        "LANG": "en_US.UTF-8",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "GUANLAN_TELEMETRY": "0",
        "GUANLAN_UPDATE_CHECK": "0",
        **({"SYSTEMROOT": os.environ["SYSTEMROOT"]} if os.name == "nt" else {}),
    }


def observe(executable: Path, home: Path, q: str, *, off: bool = False) -> dict:
    env = environment(home)
    if not off:
        return run_search(executable, home, q, env)
    with tempfile.TemporaryDirectory(prefix="guanlan-audit-") as tmp:
        path = Path(tmp)
        (path / "sitecustomize.py").write_text(f"PATTERN = {BLOCKED.pattern!r}\n" + HOOK, "utf-8")
        env.update(GUANLAN_WEB_DISABLE_TT_BILI="1", PYTHONPATH=tmp)
        sample = run_search(executable, home, q, env)
        sample["audit"] = audit_summary(path, sample)
        if not sample["audit"]["ok"]:
            sample["search_status"] = sample["status"]
            sample["status"] = "audit_failed"
        return sample


def run_search(executable: Path, home: Path, q: str, env: dict[str, str]) -> dict:
    sample: dict = {
        "n": 0,
        "top": [],
        "attempts": [],
        "source_counts": Counter(),
        "channel_counts": Counter(),
        "domain_counts": Counter(),
        "snippet_origin_counts": Counter(),
    }
    start = time.monotonic()
    try:
        proc = subprocess.run(
            [str(executable), "search", q, "--no-cache", "--trace", "--json"],
            cwd=home,
            env=env,
            capture_output=True,
            timeout=40,
        )
        sample["rc"] = proc.returncode
        sample["ms"] = round((time.monotonic() - start) * 1000)
        obj = json.loads(proc.stdout)
        if env.get("GUANLAN_WEB_DISABLE_TT_BILI") == "1":
            sample["blocked_diagnostics"] = blocked_diagnostics(obj)
        results = obj if isinstance(obj, list) else obj["results"]
        trace = (
            results[0].get("trace", {}) if results else obj.get("diagnostics", {}) if obj else {}
        )
        sample["n"] = len(results)
        sample["status"] = "ok" if results else "empty"
        if proc.returncode:
            sample["status"] = "nonzero"
        sample["routes"] = trace.get("backend_order", [])
        sample["attempts"] = [
            [b["backend"], b["status"], b.get("duration_ms")]
            for b in trace.get("backend_diagnostics", [])
        ]
        sample["non_tt"] = []
        sample["non_tt_bili"] = []
        sample["article_read_counts"] = Counter()
        for r in results:
            if state := r.get("trace", {}).get("article_read"):
                sample["article_read_counts"][state] += 1
            u = urlsplit(r["url"])
            entry = {
                "title": r["title"][:120],
                "site": u.hostname,
                "origin": r.get("trace", {}).get("snippet_origin")
                or ("search_excerpt" if r["snippet"] else "title_only"),
                "schedule_format": r.get("trace", {}).get("schedule_format", ""),
                "body_chars": r.get("trace", {}).get("body_chars", 0),
                "path": u.path[:200]
                if u.hostname
                in {"k.sina.com.cn", "www.163.com", "www.bilibili.com", "www.360kuai.com"}
                else "",
                "snippet": r["snippet"][:150],
                "source": r["source"],
            }
            # Link local hits to the exact package inventory across builds. The
            # benchmark never exports the URL, query string or section fragment.
            if r["source"] in {"zh_articles", "zh_handbooks"}:
                entry["index_url_sha256"] = hashlib.sha256(r["url"].encode()).hexdigest()
            host = (u.hostname or "").lower().rstrip(".")
            sample["source_counts"][entry["source"]] += 1
            sample["domain_counts"][host] += 1
            sample["snippet_origin_counts"][entry["origin"]] += 1
            if len(sample["top"]) < 3:
                sample["top"].append(entry)
            channels = r["source"].split("+")
            sample["channel_counts"].update(set(channels))
            if "toutiao" not in channels and not TT.search(host):
                if len(sample["non_tt"]) < 3:
                    sample["non_tt"].append(entry)
                if (
                    "bili_web" not in channels
                    and not BLOCKED.search(host)
                    and len(sample["non_tt_bili"]) < 3
                ):
                    sample["non_tt_bili"].append(entry)
    except (ValueError, KeyError, AttributeError, TypeError, subprocess.TimeoutExpired) as exc:
        sample["ms"] = round((time.monotonic() - start) * 1000)
        sample["status"] = type(exc).__name__
    return sample


def arm_order(i: int, with_platforms_off: bool) -> tuple[str, ...]:
    if not with_platforms_off:
        return ("before", "after") if i % 2 else ("after", "before")
    # Every block of three uses each position once. Six also balance carryover.
    arms = ("before", "after", "off")
    if (i - 1) // 3 % 2:
        arms = arms[::-1]
    shift = (i - 1) % 3
    return arms[shift:] + arms[:shift]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--candidate", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument(
        "--with-platforms-off",
        action="store_true",
        help="Also run the candidate with Toutiao and Bilibili disabled and audited",
    )
    parser.add_argument("--workers", type=int, default=2, help="Concurrent questions")
    parser.add_argument(
        "--interval", type=float, default=3, help="Minimum seconds between starts per arm"
    )
    args = parser.parse_args()
    if args.workers < 1 or not math.isfinite(args.interval) or args.interval < 0:
        parser.error("Expected positive workers and a nonnegative interval")
    queries = [q.strip() for q in args.queries.read_text("utf-8").splitlines() if q.strip()]
    if not queries or len(queries) != len(set(queries)):
        parser.error("Expected unique, nonempty queries")
    out = args.out.absolute()
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    binaries = {"before": args.baseline.absolute(), "after": args.candidate.absolute()}
    if args.with_platforms_off:
        binaries["off"] = binaries["after"]
    versions: dict[str, str] = {}
    for key, binary in binaries.items():
        home = out / key
        home.mkdir(mode=0o700)
        if key == "off":
            versions[key] = versions["after"]
            continue
        versions[key] = subprocess.check_output(
            [str(binary), "version"], cwd=home, env=environment(home), text=True
        ).strip()
    (out / "versions.json").write_text(json.dumps(versions, ensure_ascii=False), encoding="utf-8")
    print(versions, flush=True)
    locks = {k: threading.Lock() for k in binaries}
    previous = {k: 0.0 for k in binaries}

    def pair(record: tuple[int, str]) -> dict:
        i, q = record
        report: dict = {"id": i, "query": q}
        for key in arm_order(i, args.with_platforms_off):
            # One process per version at a time. Avoid a synchronized burst on one slow site.
            with locks[key]:
                time.sleep(max(0, previous[key] + args.interval - time.monotonic()))
                previous[key] = time.monotonic()
                report[key] = observe(binaries[key], out / key, q, off=key == "off")
        (out / f"{i:03}.json").write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
        print(i, *(report[k]["ms"] for k in binaries), flush=True)
        return report

    with ThreadPoolExecutor(max_workers=args.workers) as pool:
        reports = list(pool.map(pair, enumerate(queries, start=1)))
    for key in binaries:
        times = sorted(r[key]["ms"] for r in reports)
        print(key, "p50", statistics.median(times), "p95", times[math.ceil(len(times) * 0.95) - 1])
    if args.with_platforms_off:
        failures = [r["id"] for r in reports if not r["off"]["audit"]["ok"]]
        if failures:
            raise RuntimeError(f"Platforms-off audit failed for questions {failures}")
    if any("anysearch" in r[k].get("routes", []) for r in reports for k in binaries):
        raise RuntimeError("Unexpected opt-in search provider")


if __name__ == "__main__":
    main()
