"""Read, navigate and search an immutable copy of a public HTML page or PDF."""

from __future__ import annotations

import base64
import io
import math
import re
import threading
from urllib.parse import urldefrag, urlsplit

from guanlan.explore import net, store

_PDF_LOCK = threading.Lock()  # PDFium does not support concurrent calls, even across documents.
MAX_PAGES = 300
MAX_CHARS = 4_000_000
MAX_LINKS = 3000


def _text_lines(text: str) -> list[str]:
    return [line for line in (" ".join(v.split()) for v in text.splitlines()) if line]


def _html(url: str, data: bytes, kind: str) -> dict:
    from bs4 import BeautifulSoup, UnicodeDammit

    from guanlan.web._read_impl import assess_read_quality
    from guanlan.web.zh_evidence import remove_invisible, structured_body

    if len(data) > 6_000_000:
        raise ValueError("HTML 超过 6 MB 上限")
    charset = re.search(r"charset=['\"]?([\w-]+)", kind, re.I)
    encoding = charset[1] if charset else ""
    if encoding.lower() in {"gb2312", "gbk"}:
        encoding = "gb18030"
    text = UnicodeDammit(data, [encoding] if encoding else [], is_html=True).unicode_markup
    if text is None:
        raise ValueError("无法识别网页编码")
    if kind.lower().startswith("text/plain"):
        lines = _text_lines(text)
        return dict(
            title=urlsplit(url).hostname,
            lines=lines,
            links=[],
            images=[],
            quality=assess_read_quality(text),
        )
    soup = BeautifulSoup(text, "html.parser")
    remove_invisible(soup, text)
    structured = structured_body(soup)
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    base_tag = soup.select_one("base[href]")
    base = (net.public_link(url, str(base_tag["href"])) if base_tag else "") or url
    for node in soup.select(
        "script,style,noscript,template,svg,iframe,[hidden],[aria-hidden=true]"
    ):
        node.decompose()
    images: list[dict] = []
    seen: set[str] = set()
    for node in soup.select('meta[property="og:image"], img'):
        src = next(
            (
                str(node.get(k))
                for k in ("content", "data-src", "data-original", "data-lazy-src", "src")
                if node.get(k)
            ),
            "",
        )
        src = net.public_link(base, src)
        if not src or src in seen:
            continue
        seen.add(src)
        images.append(
            dict(
                url=src,
                source_url=url,
                title=str(node.get("alt") or node.get("title") or title)[:300],
                license=None,
            )
        )
        if len(images) >= 500:
            break
    links: list[dict] = []
    seen.clear()
    for node in soup.select("a[href]"):
        href = net.public_link(base, str(node["href"]))
        if not href or href in seen or urldefrag(href).url == urldefrag(url).url:
            continue
        seen.add(href)
        label = node.get_text(" ", strip=True) or str(node.get("title") or href)
        links.append(dict(id=len(links) + 1, url=href, text=label[:240]))
        if len(links) >= MAX_LINKS:
            break
    body = soup.select_one(
        "#UCAP-CONTENT, .TRS_Editor, #article_content, .article-content.content-box, .post_body"
    )
    body = body or soup.select_one("[role=main], main")
    if not body:
        articles = soup.select("article")
        body = articles[0] if len(articles) == 1 else soup.body or soup
    for row in body.select("tr"):
        cells = [c.get_text(" ", strip=True) for c in row.select("td,th")]
        if cells:
            row.replace_with("\n| " + " | ".join(cells) + " |\n")
    for element in body.select(
        "p,li,br,h1,h2,h3,h4,h5,h6,div,section,article,hr,blockquote,pre,dt,dd,figcaption"
    ):
        element.insert_before("\n")
        element.insert_after("\n")
    lines = _text_lines(body.get_text())
    if len(structured) > len("\n".join(lines)) * 1.4 and "<table" not in text.lower():
        lines = _text_lines(structured)
    quality = assess_read_quality("\n".join(lines))
    return dict(title=title[:500], lines=lines, images=images, links=links, quality=quality)


def _pdf(raw: bytes) -> dict:
    import pypdfium2 as pdfium

    lines: list[str] = []
    pages: list[int] = []
    size = 0
    with _PDF_LOCK, pdfium.PdfDocument(raw) as pdf:
        if not 1 <= len(pdf) <= MAX_PAGES:
            raise ValueError(f"仅支持 1–{MAX_PAGES} 页 PDF")
        title = (pdf.get_metadata_dict().get("Title") or "")[:500]
        for index in range(len(pdf)):
            page = pdf[index]
            try:
                text = page.get_textpage()
                try:
                    if text.count_chars() > 500_000:
                        raise ValueError("PDF 单页文本过大")
                    chunk = _text_lines(text.get_text_bounded())
                finally:
                    text.close()
            finally:
                page.close()
            size += sum(map(len, chunk))
            if size > MAX_CHARS:
                raise ValueError("PDF 文本超出上限")
            lines.extend(chunk)
            pages.extend([index + 1] * len(chunk))
        return dict(
            title=title,
            lines=lines,
            pages=pages,
            page_count=len(pdf),
            links=[],
            images=[],
            quality={"label": "text" if lines else "image_only", "weak": not lines},
        )


def _resolve(target: str, with_pdf: bool = False) -> tuple[str, dict, bytes]:
    if target.startswith("ref_"):
        doc, pdf = store.load(target, include_pdf=with_pdf)
        return target, doc, pdf
    url, raw, kind = net.fetch(target)
    is_pdf = raw[:1024].lstrip().startswith(b"%PDF-")
    if is_pdf:
        if b"%%EOF" not in raw[-4096:]:
            raise ValueError("PDF 下载不完整")
        doc = _pdf(raw)
    else:
        if not raw or not (
            kind.lower().startswith(("text/", "application/xhtml")) or raw.lstrip().startswith(b"<")
        ):
            raise ValueError("仅支持公开 PDF、HTML 或文本")
        doc = _html(url, raw, kind)
        if not doc["lines"] and not doc["images"]:
            raise ValueError("未取得静态内容，页面可能需要登录或 JavaScript")
    doc.update(url=url, kind="pdf" if is_pdf else "web")
    pdf = raw if is_pdf else b""
    return store.save(doc, pdf), doc, pdf


def _line(doc: dict, i: int, focus: int = 0) -> dict:
    raw = doc["lines"][i]
    start = max(0, min(focus - 512, len(raw) - 2048))
    line = {"lineno": i + 1, "text": raw[start : start + 2048]}
    if len(raw) > 2048:
        line.update(truncated=True, start_column=start + 1, line_length=len(raw))
    if "pages" in doc:
        line["page"] = doc["pages"][i]
    return line


def _info(ref: str, doc: dict) -> dict:
    return dict(
        ref_id=ref,
        url=doc["url"],
        title=doc["title"],
        kind=doc["kind"],
        line_count=len(doc["lines"]),
        page_count=doc.get("page_count"),
        quality=doc["quality"],
        evidence_role="navigation",
        can_cite_as_page_body=False,
    )


def open_document(target: str, lineno: int = 1, limit: int = 40, link_offset: int = 0) -> dict:
    ref, doc, _ = _resolve(target)
    if lineno > max(len(doc["lines"]), 1):
        raise ValueError("行号超出范围")
    lines = [_line(doc, i) for i in range(lineno - 1, min(lineno - 1 + limit, len(doc["lines"])))]
    return {
        **_info(ref, doc),
        "lines": lines,
        "links": doc["links"][link_offset : link_offset + 100],
        "link_count": len(doc["links"]),
        "image_count": len(doc["images"]),
    }


def find(target: str, pattern: str, limit: int = 20, offset: int = 0, context: int = 1) -> dict:
    ref, doc, _ = _resolve(target)
    matches: list[dict] = []
    count = 0
    needle = re.compile(re.escape(pattern), re.IGNORECASE)
    for index, text in enumerate(doc["lines"]):
        for match in needle.finditer(text):
            count += 1
            if offset < count <= offset + limit:
                first, end = max(index - context, 0), min(index + context + 1, len(doc["lines"]))
                around = [
                    _line(doc, i, match.start() if i == index else 0)
                    for i in range(first, end)
                    if "pages" not in doc or doc["pages"][i] == doc["pages"][index]
                ]
                matches.append(
                    {
                        **_line(doc, index, match.start()),
                        "column": match.start() + 1,
                        "context": around,
                    }
                )
    return {
        **_info(ref, doc),
        "pattern": pattern,
        "offset": offset,
        "match_count": count,
        "matches": matches,
        "has_more": count > offset + len(matches),
    }


def click(target: str, id: int, limit: int = 40) -> dict:
    if not target.startswith("ref_"):
        raise ValueError("click 需要 open 返回的 ref_id 和链接编号")
    doc, _ = store.load(target)
    if not 1 <= id <= len(doc["links"]):
        raise ValueError("该快照中没有这个链接编号")
    result = open_document(doc["links"][id - 1]["url"], limit=limit)
    return {**result, "parent_ref": target, "link_id": id}


def screenshot(target: str, page: int = 1) -> dict:
    import pypdfium2 as pdfium

    ref, doc, raw = _resolve(target, with_pdf=True)
    if not raw or not 1 <= page <= doc["page_count"]:
        raise ValueError("请提供有效 PDF 和从 1 开始的页码")
    with _PDF_LOCK, pdfium.PdfDocument(raw) as pdf:
        sheet = pdf[page - 1]
        try:
            width, height = sheet.get_size()
            if not all(math.isfinite(v) and 0 < v <= 50000 for v in (width, height)):
                raise ValueError("PDF 页尺寸无效")
            bitmap = sheet.render(scale=min(1.5, 2304 / max(width, height)))
            try:
                image = bitmap.to_pil()
                buf = io.BytesIO()
                image.save(buf, format="PNG")
                dims = image.size
            finally:
                bitmap.close()
        finally:
            sheet.close()
    return {
        "ref_id": ref,
        "url": doc["url"],
        "page": page,
        "mime_type": "image/png",
        "width": dims[0],
        "height": dims[1],
        "png_base64": base64.b64encode(buf.getvalue()).decode("ascii"),
    }
