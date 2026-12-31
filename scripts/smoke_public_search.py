"""Live seven-operation smoke for an installed wheel. Use a NEW empty output directory."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import struct
import subprocess
import time
from pathlib import Path
from urllib.parse import urlsplit


def check(condition, reason):
    if not condition:
        raise RuntimeError(reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bin", default="guanlan")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    executable = shutil.which(args.bin)
    check(executable, "Install the wheel first")
    executable = os.path.abspath(executable)
    out = args.output.absolute()
    out.mkdir(parents=True, exist_ok=False)
    home = out / "home"
    home.mkdir(mode=0o700)
    env = {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "PATH": os.defpath,
        "LANG": "en_US.UTF-8",
        "PYTHONUTF8": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "GUANLAN_TELEMETRY": "0",
        "GUANLAN_UPDATE_CHECK": "0",
    }
    if os.name == "nt":
        env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]

    def run(*parts):
        t = time.monotonic()
        proc = subprocess.run(
            [executable, *parts],
            cwd=out,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=True,
        )
        print(parts[0], round(time.monotonic() - t, 2), "s", flush=True)
        return proc.stdout

    summary = {"version": run("version").strip()}

    def get(*parts):
        return json.loads(run(*parts, "--json"))

    rows = get(
        "search",
        "国务院 关于深入实施 人工智能+ 行动的意见",
        "--site",
        "gov.cn",
        "--no-cache",
        "--trace",
    )
    check(
        rows and all((urlsplit(r["url"]).hostname or "").endswith(".gov.cn") for r in rows),
        "site constraint",
    )
    check("anysearch" not in rows[0]["trace"]["backend_order"], "paid/optional backend")
    check("人工智能" in rows[0]["title"] and "行动的意见" in rows[0]["title"], "policy title")
    summary["search"] = {
        "n": len(rows),
        "title": rows[0]["title"],
        "source": rows[0]["source"],
        "url": rows[0]["url"],
        "backends": rows[0]["trace"]["backend_order"],
        "blocked": rows[0]["trace"]["backend_summary"].get("blocked", []),
    }
    doc = get("open", rows[0]["url"], "--limit", "1")
    check(
        doc["line_count"] > 10 and doc["link_count"] > 0 and not doc["quality"]["weak"],
        "policy document",
    )
    summary["open"] = {k: doc[k] for k in ["line_count", "link_count", "image_count", "url"]}
    ref = doc["ref_id"]
    found = get("find", ref, "2035年")
    check(found["match_count"] > 0 and found["matches"][0]["lineno"] > 1, "full document search")
    line = found["matches"][0]["lineno"]
    check(
        get("open", ref, "--lineno", str(line), "--limit", "1")["lines"][0]["text"]
        == found["matches"][0]["text"],
        "line replay",
    )
    summary["find"] = {"count": found["match_count"], "line": line}
    # An official publication can be hosted by any ministry. Look for an actual
    # same-site document in the snapshot, including later pages of link IDs.
    links = list(doc["links"])
    while links and len(links) < doc["link_count"]:
        more = get("open", ref, "--link-offset", str(len(links)), "--limit", "1")["links"]
        check(more and more[0]["id"] > links[-1]["id"], "link pagination")
        links.extend(more)
    candidates = [
        item
        for item in links
        if (target := urlsplit(item["url"])).scheme == "https"
        and target.hostname == urlsplit(doc["url"]).hostname
        and target.path not in {"", "/", urlsplit(doc["url"]).path}
        and not target.query
        and not target.fragment
    ]
    check(candidates, "no same-site HTTPS link in policy document")
    link = min(candidates, key=lambda item: (item["text"] != "网站声明", item["id"]))
    clicked = get("click", ref, str(link["id"]))
    check(
        clicked["parent_ref"] == ref
        and clicked["url"] == link["url"]
        and clicked["line_count"] > 1
        and not clicked["quality"]["weak"],
        "link follow",
    )
    summary["click"] = {
        "id": link["id"],
        "url": clicked["url"],
        "title": clicked["title"],
        "line_count": clicked["line_count"],
    }
    photos = get("images", "西湖", "--limit", "5")
    licensed = [
        r
        for r in photos["results"]
        if r.get("source_url") and r.get("url") and r.get("license") and r.get("author")
    ]
    check(licensed, "no licensed photos with attribution metadata")
    summary["images"] = {
        "n": len(photos["results"]),
        "licensed": len(licensed),
        "sample": {k: licensed[0][k] for k in ["title", "source_url", "license"]},
    }
    if doc["image_count"]:
        check(get("images", "--url", ref)["results"], "extract page images")
    papers = get("literature", "Attention Is All You Need", "--limit", "1", "--full-text", "4000")
    check(papers["results"], "literature empty")
    paper = papers["results"][0]
    check(
        paper["title"].casefold() == "attention is all you need"
        and "1706.03762" in paper.get("pdf_url", ""),
        "paper identity",
    )
    search = paper["full_text"]
    check(search["status"] == "checked" and search["match_count"] >= 1, "PDF text match")
    page = search["matches"][0]["page"]
    summary["literature"] = {
        "title": paper["title"],
        "pdf": paper["pdf_url"],
        "doi": paper.get("doi"),
        "sources": papers["sources"],
        "pages": search["page_count"],
        "hits": search["match_count"],
        "page": page,
    }
    pdfref = search["ref_id"]
    check(get("find", pdfref, "4000")["matches"][0]["page"] == page, "PDF page replay")
    check(get("open", pdfref, "--limit", "1")["kind"] == "pdf", "open PDF")
    png = out / f"page-{page}.png"
    screenshot = get("screenshot", pdfref, "--page", str(page), "--output", str(png))
    raw = png.read_bytes()
    check(
        raw[:8] == b"\x89PNG\r\n\x1a\n"
        and struct.unpack(">II", raw[16:24]) == (screenshot["width"], screenshot["height"]),
        "invalid PNG",
    )
    summary["screenshot"] = {k: screenshot[k] for k in ["page", "width", "height"]}
    (out / "summary.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print("PASS", out / "summary.json")


if __name__ == "__main__":
    main()
