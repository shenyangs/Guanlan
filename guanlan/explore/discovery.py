"""Image and literature discovery without an account, browser, or API key."""

from __future__ import annotations

import html
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import quote, unquote, urlsplit

from guanlan.explore import net
from guanlan.explore.documents import _resolve

_COMMONS = "https://commons.wikimedia.org/w/api.php"


def _plain(value: str) -> str:
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", value or "")).split())


def _commons(params: dict) -> list[dict]:
    data = net.public_json(
        _COMMONS,
        {
            "action": "query",
            "prop": "imageinfo",
            "iiprop": "url|size|extmetadata",
            "iiextmetadatafilter": "LicenseShortName|LicenseUrl|Artist|AttributionRequired",
            "iiurlwidth": 320,
            "format": "json",
            "formatversion": 2,
            **params,
        },
    )
    results = []
    for item in sorted(data.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        for info in item.get("imageinfo", []):
            src = net.public_link(_COMMONS, info.get("url", ""))
            if not src or not re.search(
                r"\.(?:jpe?g|png|webp|gif|svg|tiff?)$", urlsplit(src).path, re.I
            ):
                continue
            meta = info.get("extmetadata") or {}

            def field(key: str) -> str:
                return _plain(meta.get(key, {}).get("value", ""))[:500]

            results.append(
                {
                    "url": src,
                    "title": item.get("title", "").removeprefix("File:"),
                    "thumbnail": net.public_link(_COMMONS, info.get("thumburl", "")),
                    "source_url": net.public_link(_COMMONS, info.get("descriptionurl", "")),
                    "width": info.get("width"),
                    "height": info.get("height"),
                    "license": field("LicenseShortName") or None,
                    "license_url": net.public_link(_COMMONS, field("LicenseUrl")),
                    "author": field("Artist"),
                    "source": "commons",
                }
            )
    return results


def _article_images(query: str, limit: int) -> list[dict]:
    from bs4 import BeautifulSoup

    lang = "zh" if re.search(r"[\u3400-\u9fff]", query) else "en"
    url = f"https://{lang}.wikipedia.org/wiki/" + quote(query.strip().replace(" ", "_"), safe="()")
    _, body, _ = net.fetch(url, limit=6_000_000, timeout=10)
    soup = BeautifulSoup(body, "html.parser")
    files: dict[str, str] = {}
    for node in soup.select("img[src]"):
        src = net.public_link(url, str(node["src"]))
        match = re.search(
            r"^https://(?:upload|thumb)\.wikimedia\.org/wikipedia/commons/(?:thumb/)?[a-f0-9]/[a-f0-9]{2}/([^/?#]+)",
            src,
        )
        if not match or not re.search(r"\.(?:jpe?g|webp|png)$", match[1], re.I):
            continue
        width = str(node.get("width", "0"))
        if width.isdigit() and int(width) >= 150:
            files[unquote(match[1]).replace("_", " ")] = src
        if len(files) >= min(30, limit + 5):
            break
    if not files:
        return []
    try:
        rows = _commons({"titles": "|".join(f"File:{name}" for name in files)})
    except ValueError:
        rows = []
    if rows:
        rows.sort(
            key=lambda r: list(files).index(r["title"]) if r["title"] in files else len(files)
        )
        for row in rows:
            row["article_url"] = url
        return rows
    return [
        dict(title=name, url=src, thumbnail=src, source_url=url, source="wikipedia", license=None)
        for name, src in files.items()
    ]


def images(query: str = "", target: str = "", limit: int = 10) -> dict:
    if target:
        ref, doc, _ = _resolve(target)
        items = [
            item
            for item in doc["images"]
            if not query or query.casefold() in item["title"].casefold()
        ]
        return {
            "ref_id": ref,
            "source_url": doc["url"],
            "results": items[:limit],
            "total": len(items),
        }
    if not query:
        raise ValueError("请输入图片关键词或提供 --url")
    diagnostics: list[dict] = []
    results = []
    for source, fetch in [
        (
            "commons",
            lambda: _commons(
                {
                    "generator": "search",
                    "gsrnamespace": 6,
                    "gsrsearch": query,
                    "gsrlimit": min(limit * 2, 50),
                }
            ),
        ),
        ("wikipedia", lambda: _article_images(query, limit)),
    ]:
        try:
            results = fetch()
            diagnostics.append({"source": source, "count": len(results)})
        except ValueError as exc:
            diagnostics.append({"source": source, "error": str(exc)})
        if results:
            break
    return {"query": query, "results": results[:limit], "sources": diagnostics}


def _arxiv(query: str, limit: int) -> list[dict]:
    from guanlan.feeds import fetch_arxiv

    if not re.search(r"\w+:", query) and len(query.split()) >= 5:
        query = 'ti:"' + query.strip('"') + '"'
    rows = []
    feed = fetch_arxiv(query, limit=80)
    for item in feed:
        match = re.match(r"^https?://arxiv\.org/abs/([\w./-]+)", item.get("url", ""))
        if not match:
            continue
        rows.append(
            {
                "title": item["title"],
                "url": "https://arxiv.org/abs/" + match[1],
                "pdf_url": "https://arxiv.org/pdf/" + match[1],
                "author": item.get("author", ""),
                "published": item.get("published_at", "")[:10],
                "abstract": item.get("summary", ""),
                "source": "arxiv",
                "stale": bool(item.get("stale") or item.get("fetch_status") == "stale_cache"),
            }
        )
    if not rows and any(
        item.get("error") or item.get("fetch_status") == "api_unavailable" for item in feed
    ):
        raise ValueError("arXiv 暂不可用")
    return rows[:limit]


def _crossref(query: str, limit: int) -> list[dict]:
    message = net.public_json(
        "https://api.crossref.org/works", {"query.title": query, "rows": limit}
    )["message"]
    rows = []
    for work in message["items"]:
        if not work.get("title") or not work.get("DOI"):
            continue
        doi = work["DOI"]
        parts = work.get("published", {}).get("date-parts", [[]])[0]
        rows.append(
            {
                "title": _plain(work["title"][0]),
                "url": "https://doi.org/" + quote(doi),
                "doi": doi,
                "source": "crossref",
                "abstract": _plain(work.get("abstract", ""))[:1200],
                "published": "-".join(str(i) for i in parts),
                "author": ", ".join(
                    a.get("family", a.get("name", "")) for a in work.get("author", [])[:5]
                ),
            }
        )
    return rows


def _europe(query: str, limit: int) -> list[dict]:
    data = net.public_json(
        "https://www.ebi.ac.uk/europepmc/webservices/rest/search",
        {"query": query, "format": "json", "pageSize": limit, "resultType": "core"},
    )
    rows = []
    for item in data["resultList"]["result"]:
        if not item.get("title"):
            continue
        pdf = next(
            (
                net.public_link("https://europepmc.org", u.get("url", ""))
                for u in item.get("fullTextUrlList", {}).get("fullTextUrl", [])
                if u.get("documentStyle") == "pdf"
                and u.get("availability") in {"Open access", "Free"}
            ),
            "",
        )
        rows.append(
            {
                "source": "europepmc",
                "title": _plain(item["title"]),
                "url": f"https://europepmc.org/article/{item['source']}/{item['id']}",
                "doi": item.get("doi"),
                "author": item.get("authorString", "")[:500],
                "published": item.get("firstPublicationDate", ""),
                "pdf_url": pdf,
                "abstract": _plain(item.get("abstractText", ""))[:1200],
            }
        )
    return rows


def _same_paper(left: dict, right: dict) -> bool:
    """A shared title alone is not enough to transfer a DOI or PDF."""
    if left.get("doi") and right.get("doi"):
        return left["doi"].casefold() == right["doi"].casefold()
    if left.get("url") and left["url"] == right.get("url"):
        return True

    def identity(row: dict) -> tuple[str, str, str]:
        title = re.sub(r"\W", "", row["title"].casefold())
        first = (row.get("author") or "").split(",")[0].casefold().split()
        # Crossref records list family names, Europe PMC uses family + initials.
        family = first[0 if row.get("source") == "europepmc" else -1] if first else ""
        return title, family, (row.get("published") or "")[:4]

    key = identity(left)
    return all(key) and key == identity(right)


def literature(query: str, limit: int = 10, source: str = "all", full_text: str = "") -> dict:
    from guanlan.grounded_search import coverage, terms

    providers = {"arxiv": _arxiv, "crossref": _crossref, "europepmc": _europe}
    diagnostics: list[dict] = []
    rows: list[dict] = []
    tokens = terms(query)
    text = re.sub(r"\W", "", query.casefold())
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = {
            key: pool.submit(provider, query, limit)
            for key, provider in providers.items()
            if source in ("all", key)
        }
        for key, future in jobs.items():
            try:
                batch = future.result()
            except (ValueError, KeyError, TypeError, IndexError, OSError) as exc:
                diagnostics.append({"source": key, "error": type(exc).__name__})
                continue
            diagnostics.append({"source": key, "count": len(batch)})
            for row in batch:
                title = row["title"]
                exact = re.sub(r"\W", "", title.casefold()) == text
                row["fit"] = round(
                    3 * exact
                    + 2 * coverage(tokens, title)
                    + coverage(tokens, row.get("abstract", "")),
                    3,
                )
                row["evidence_role"] = "metadata"
                if not tokens or row["fit"] > 0 or source != "all":
                    rows.append(row)
    rows.sort(key=lambda r: -r["fit"])
    unique: list[dict] = []
    for row in rows:
        existing = next((prior for prior in unique if _same_paper(prior, row)), None)
        if existing:
            for field in ("pdf_url", "doi", "abstract"):
                if row.get(field) and not existing.get(field):
                    existing[field] = row[field]
            existing.setdefault("other_records", []).append(row["url"])
        else:
            unique.append(row)
    results = unique[:limit]
    response: dict = {"query": query, "results": results, "sources": diagnostics}
    if full_text:
        from guanlan.explore.documents import find

        attempted = 0
        for item in results:
            if not item.get("pdf_url") or attempted >= 3:
                item["full_text"] = {"status": "no_pdf" if not item.get("pdf_url") else "limit"}
                continue
            attempted += 1
            try:
                found = find(item["pdf_url"], full_text, limit=3, context=1)
                if found["kind"] != "pdf" or found["quality"].get("weak"):
                    item["full_text"] = {"status": "no_pdf_text"}
                else:
                    item["full_text"] = {"status": "checked", **found}
            except Exception as exc:
                item["full_text"] = {"status": "unavailable", "error": type(exc).__name__}
        response["full_text_search"] = {"pattern": full_text, "attempted": attempted, "max_pdfs": 3}
    return response
