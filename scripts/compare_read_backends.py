#!/usr/bin/env python3
"""Manual, bounded read-backend comparison; no search or browser sessions."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from guanlan import __version__, defuddle_reader
from guanlan.web import _impl, _read_impl

PAGES = {
    "python_zh": "https://docs.python.org/zh-cn/3/tutorial/controlflow.html",
    "mdn_zh": "https://developer.mozilla.org/zh-CN/docs/Web/HTML/Reference/Elements/table",
    "go_tutorial": "https://go.dev/doc/tutorial/getting-started",
    "cloudflare_article": "https://blog.cloudflare.com/introducing-cloudflare-workers/",
    "china_policy": "https://www.gov.cn/zhengce/content/2017-07/20/content_5211996.htm",
    "github_project": "https://github.com/kepano/defuddle",
}


def metrics(text: str, elapsed: float, url: str) -> dict:
    quality = _read_impl.build_read_quality_report(text, url=url)
    return {
        "seconds": round(elapsed, 3),
        "chars": len(text),
        "headings": len(re.findall(r"^#{1,6} ", text, re.M)),
        "fenced_code_blocks": len(re.findall(r"^[ \t]*```", text, re.M)) // 2,
        "table_rows": len(re.findall(r"^[ \t]*\|.+\|\s*$", text, re.M)),
        "markdown_links": len(re.findall(r"\[[^\]\n]+\]\(https?://", text)),
        "quality": {key: quality[key] for key in ("label", "score", "usable", "blocked_markers")},
    }


def compare_page(item: tuple[str, str], output_dir: Path) -> dict:
    name, url = item
    record = {"page": name, "url": url, "same_html": {}, "hosted_jina": {}}
    try:
        defuddle_reader.validate_public_url(url)
        request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; Guanlan/1.0)"})
        with defuddle_reader.public_urlopen(request, timeout=20) as response:
            defuddle_reader.validate_public_response(url, response)
            payload = response.read(defuddle_reader.MAX_HTML_BYTES + 1)
            if len(payload) > defuddle_reader.MAX_HTML_BYTES:
                raise ValueError("HTML input exceeds comparison limit")
            content_type = response.headers.get("content-type", "")
            final_url = response.geturl()
        raw = _impl._decode_response_body(payload, content_type)
        record["input"] = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest(), "final_url": final_url}
        for backend in ("direct", "defuddle"):
            started = time.monotonic()
            if backend == "direct":
                text = _impl._html_to_markdownish(raw, url=final_url)
            else:
                text = defuddle_reader._parse_html(raw, final_url, defuddle_reader._runtime())["content"]
            record["same_html"][backend] = metrics(text, time.monotonic() - started, url)
            (output_dir / f"{name}-{backend}.md").write_text(text, encoding="utf-8")
    except Exception as exc:
        record["same_html"]["error"] = f"{type(exc).__name__}: {exc}"
    try:
        started = time.monotonic()
        packet = _read_impl.read_url_with_trace(url, backend="jina", fallback_search=False, use_cache=False, jina_repair=False)
        text = packet["content"]
        record["hosted_jina"] = metrics(text, time.monotonic() - started, url)
        (output_dir / f"{name}-jina.md").write_text(text, encoding="utf-8")
    except Exception as exc:
        record["hosted_jina"] = {"error": f"{type(exc).__name__}: {exc}"}
        if "timed out" in str(exc).lower():
            # One bounded retry follows Guanlan's timeout policy. Keep its
            # outcome separate so an upstream timeout cannot become a quality
            # or speed comparison between parsers.
            try:
                started = time.monotonic()
                packet = _read_impl.read_url_with_trace(url, backend="jina", fallback_search=False, cache_ttl=3600, jina_repair=False)
                text = packet["content"]
                record["hosted_jina_retry"] = metrics(text, time.monotonic() - started, url)
                (output_dir / f"{name}-jina-retry.md").write_text(text, encoding="utf-8")
            except Exception as retry_exc:
                record["hosted_jina_retry"] = {"error": f"{type(retry_exc).__name__}: {retry_exc}"}
    print(f"Compared {name}", file=sys.stderr, flush=True)
    return record


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, required=True, help="Private local output; includes full public-page bodies")
    args = parser.parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=2) as pool:
        records = list(pool.map(lambda item: compare_page(item, args.output_dir), PAGES.items()))
    report = {
        "schema_version": "read_backend_comparison_v1",
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "guanlan_version": __version__,
        "defuddle_version": defuddle_reader._runtime()[2],
        "method": "direct and Defuddle parse identical downloaded HTML; hosted Jina fetches independently. One run per page; counts do not establish semantic accuracy or a general win rate.",
        "pages": records,
    }
    (args.output_dir / "metrics.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
