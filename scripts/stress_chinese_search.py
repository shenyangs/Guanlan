"""Local deterministic stress test. Run with the installed tool's Python, without Internet."""

from __future__ import annotations

import argparse
import json
import math
import socket
import statistics
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.parse import urlencode

import guanlan
from guanlan.web import _impl as web
from guanlan.web import china
from guanlan.web.search_types import SearchResult
from guanlan.web.zh_pages import PAGES, parse_page

PROVIDERS = tuple(PAGES)
TOPICS = ("校区图书馆", "交通展览馆", "自然教育中心", "博物院", "海洋科普馆", "艺术空间")
INTENTS = ("开放时间", "营业时间", "预约流程", "门票价格", "申请条件", "收费标准")


def query(i):
    return f"城市{i + 10000}{TOPICS[i % len(TOPICS)]}{INTENTS[(i // len(TOPICS)) % len(INTENTS)]}"


def parse_case(i):
    source = PROVIDERS[i % len(PROVIDERS)]
    q = query(i)
    link = f"https://example.org/articles/{i}"
    bad = "http://127.0.0.1/"
    target = link
    if source == "toutiao":
        item = '<div class="l-view natural-card-common"><a href="{}">' + q + "</a></div>"
        link, bad = ("/search/jump?" + urlencode({"url": url}) for url in (link, bad))
    elif source in ("sina_news", "csdn_web"):
        if source == "sina_news":
            target = f"https://news.sina.com.cn/c/{i}.shtml"
            card = {"title": q, "url": target, "docType": "news"}
        else:
            target = f"https://blog.csdn.net/test/article/details/{i}"
            card = {"title": q, "url": target, "type": "blog"}
        items = [
            {**card, "title": "广告", "isAd": 1},
            {**card, "url": bad},
            card,
            card,
        ]
        payload = {"data": {"list": items}} if source == "sina_news" else {"result_vos": items}
    elif source == "sogou_web":
        item = '<div class="vrwrap"><h3><a href="{}">' + q + "</a></h3></div>"
    elif source == "ddg_cn":
        item = '<tr><td><a class="result-link" href="{}">' + q + "</a></td></tr>"
    elif source == "chinanews":
        target = link = f"https://www.chinanews.com.cn/s/{i}.shtml"
        card = {"title": [q], "url": target}
        items = [{**card, "title": ["广告"], "isAd": 1}, {**card, "url": bad}, card, card]
    elif source == "cctv_web":
        target = link = f"https://news.cctv.com/local/{i}.shtml"
        item = (
            '<div class="tright"><h3 class="tit"><a lanmu1="{}" lanmu3="web_normal">'
            + q
            + "</a></h3></div>"
        )
    elif source == "netease_web":
        target = link = f"https://www.163.com/dy/article/{i}.html"
        item = '<div class="keyword_new"><h3><a href="{}">' + q + "</a></h3></div>"
    elif source == "news360":
        item = (
            '<li class="full-txt res-list"><a href="{}"><h3 class="g-title">' + q + "</h3></a></li>"
        )
    elif source == "mobile360":
        item = (
            '<div class="res-list mso" data-pcurl="{}"><h3 class="res-title">'
            + q
            + '</h3><p class="summary">开放安排与参观说明</p></div>'
        )
    elif source == "wenda360":
        item = (
            '<ul class="qa-list"><li class="item"><h3><a class="item__title" href="{}">'
            + q
            + "</a></h3></li></ul>"
        )
        link = f"/q/{i}"
        target = "https://wenda.so.com" + link
    elif source == "bili_web":
        item = (
            '<div class="bili-video-card__info--right"><a href="{}"><h3 class="bili-video-card__info--tit">'
            + q
            + "</h3></a></div>"
        )
        link = f"//www.bilibili.com/video/BV{i}/"
        target = "https:" + link
    elif source == "yahoo_jp":
        item = '<div id="web"><ol><li><a href="{}">' + q + "</a></li></ol></div>"
    else:
        item = (
            """<div class="sc" data-tpl="structure_template_normal" data-reco='{{}}'><a href="{}"><div class="qk-title">"""
            + q
            + "</div></a></div>"
        )
    if source == "chinanews":
        page = "var docArr = " + json.dumps(items, ensure_ascii=False) + ";"
    elif source in ("sina_news", "csdn_web"):
        page = json.dumps(payload, ensure_ascii=False)
    else:
        block = item.format(link)
        ad = item.format(link.replace(str(i) + "/", str(i + 100000) + "/")).replace(
            q, "<i data-ad>广告</i>"
        )
        page = "<aside>干扰词</aside>" + ad + item.format(bad) + block * 2
    rows = parse_page(page, source)
    if len(rows) != 1 or rows[0].url != target or rows[0].title != q:
        raise ValueError("bad extraction: " + source)
    result = rows[0]
    drift = SearchResult("其他机构", "https://example.net/other", "无关内容", source="bing", rank=1)
    if china.filter_drift(q, [drift, result]) != rows or china.enough_evidence(q, rows * 2, 80):
        raise ValueError("drift or false quorum")
    if china.topical_bonus(q, result) <= china.topical_bonus(q, drift):
        raise ValueError("incorrect score")
    return source


def mock_backend(name, q, **kwargs):
    # The ID in every request simulates one repeatable failure mode and also
    # detects any cross-request contamination in the concurrent pipeline.
    idx = int(q[2:7]) - 10000
    stage = idx % 4
    if stage == 1 and name == "toutiao":
        raise RuntimeError("captcha_or_verification: synthetic")
    if stage == 2 and name != "yahoo_jp":
        return [], []
    if stage == 3 and name != "bing":
        return [], []
    if stage <= 1 and name not in ("toutiao", "shenma", "news360", "wenda360"):
        return [], []
    return [
        SearchResult(
            query(idx),
            f"https://{name}.example.org/{idx}",
            "参观须知及服务细则",
            source=name,
            rank=1,
        )
    ], []


def pipeline_case(i):
    q = query(i)
    rows = web.search_web(q, limit=80, use_cache=False, trace=True, recovery_mode="off")
    if not rows or any(r["title"] != q or not r["url"].endswith("/" + str(i)) for r in rows):
        raise ValueError("missing or mixed responses")
    trace = rows[0]["trace"]
    if "anysearch" in trace["backend_order"]:
        raise ValueError("opt-in route")
    states = {x["backend"]: x["status"] for x in trace["backend_diagnostics"]}
    if i % 4 <= 1:
        # Long questions now overlap Yahoo with the primary Chinese web indexes.
        if not any(
            item["backend"] == "yahoo_jp"
            and item.get("parallel")
            and item["status"] == "no_results"
            for item in trace["backend_diagnostics"]
        ):
            raise ValueError("missing parallel index")
        if any(states.get(name) != "skipped" for name in ("baidu", "bing", "duckduckgo")):
            raise ValueError("unnecessary fallback")
    if i % 4 == 1 and states.get("toutiao") != "blocked":
        raise ValueError("missing block")
    if i % 4 >= 2 and rows[0]["source"] != ("yahoo_jp" if i % 4 == 2 else "bing"):
        raise ValueError("wrong fallback")
    return ("primary", "one_blocked", "secondary", "legacy_fallback")[i % 4]


def exercise(fn, total, workers):
    def run(i):
        start = time.monotonic()
        try:
            status = fn(i)
        except Exception as exc:
            status = (
                "error:" + type(exc).__name__ + ("/" + str(exc) if type(exc) is ValueError else "")
            )
        return status, (time.monotonic() - start) * 1000

    start = time.monotonic()
    with ThreadPoolExecutor(max_workers=workers) as pool:
        data = list(pool.map(run, range(total)))
    seconds = time.monotonic() - start
    times = sorted(t for _, t in data)
    return {
        "runs": total,
        "workers": workers,
        "seconds": round(seconds, 3),
        "p50_ms": round(statistics.median(times), 2),
        "p95_ms": round(times[math.ceil(total * 0.95) - 1], 2),
        "cases": dict(Counter(name for name, _ in data)),
        "errors": sum(name.startswith("error:") for name, _ in data),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cards", type=int, default=14000)
    parser.add_argument("--pipelines", type=int, default=640)
    opts = parser.parse_args()
    if min(opts.cards, opts.pipelines) < 1:
        parser.error("positive counts only")
    with (
        patch.object(
            socket.socket, "connect", side_effect=AssertionError("unexpected socket")
        ) as conn,
        patch.object(socket, "getaddrinfo", side_effect=AssertionError("unexpected DNS")) as dns,
        patch.object(web, "_search_backend_with_network", mock_backend),
    ):
        report = {
            "version": guanlan.__version__,
            "synthetic": True,
            "parsing_and_scoring": exercise(parse_case, opts.cards, 16),
            "search_with_simulated_sources": exercise(pipeline_case, opts.pipelines, 8),
            "network_attempts": conn.call_count + dns.call_count,
        }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if report["network_attempts"] or any(
        v.get("errors") for v in report.values() if isinstance(v, dict)
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
