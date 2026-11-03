"""Optional, offline Defuddle extraction of Guanlan-fetched public HTML.

The installed npm package supplies the parser, never the HTTP transport.
Only the reviewed 0.19.x API (with the 0.19.6 security fixes) is supported.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

from guanlan.url_policy import validate_public_response, validate_public_url

MAX_HTML_BYTES = 2 * 1024 * 1024
MAX_OUTPUT_BYTES = 4 * 1024 * 1024
EXTRACTION_TIMEOUT_SECONDS = 15
INSTALL_HINT = "Install Node.js and run: npm install -g defuddle@0.19.6"


class _PublicRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Check every hop before urllib opens it, including an intermediate hop
        # that would otherwise redirect back to a public final destination.
        validate_public_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def public_urlopen(request: urllib.request.Request, *, timeout: float):
    return urllib.request.build_opener(_PublicRedirectHandler()).open(request, timeout=timeout)

# A constant program, with page data carried only on stdin. No shell or URL
# fetch is delegated to Node. Supplying both useAsync=false and a denied fetch
# keeps site-specific extractors from making supplementary HTTP requests.
_RUNNER = r"""
const {createRequire} = require('node:module');
const fs = require('node:fs');
const requireParser = createRequire(process.argv[1]);
const denyFetch = async () => { throw new Error('Supplementary fetch disabled'); };
globalThis.fetch = denyFetch;
// The reviewed npm build exposes ./node only for ESM import, while its
// dist/node.js is CommonJS. Resolve within the already verified package.
const {Defuddle} = requireParser('./dist/node.js');
const input = JSON.parse(fs.readFileSync(0, 'utf8'));
(async () => {
  const result = await Defuddle(input.html, input.url, {
    markdown: true,
    useAsync: false,
    fetch: denyFetch,
    includeReplies: false,
  });
  const output = JSON.stringify({
    content: result.content,
    title: result.title,
    author: result.author,
    published: result.published,
    site: result.site,
  });
  if (Buffer.byteLength(output, 'utf8') > input.maxOutputBytes) {
    throw new Error('Extraction output exceeds limit');
  }
  process.stdout.write(output);
})().catch(() => { process.exitCode = 1; });
"""


def _runtime() -> tuple[str, Path, str]:
    node = shutil.which("node")
    executable = shutil.which("defuddle")
    if not node or not executable:
        raise RuntimeError(f"Defuddle is an optional read backend. {INSTALL_HINT}")
    binary = Path(executable).resolve()
    # Unix npm links point at dist/cli.js; Windows npm shims are next to
    # node_modules (global) or inside node_modules/.bin (local).
    candidates = [
        binary.parent.parent / "package.json",
        binary.parent / "node_modules" / "defuddle" / "package.json",
        binary.parent.parent / "defuddle" / "package.json",
    ]
    for manifest in candidates:
        try:
            package = json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(package, dict) or package.get("name") != "defuddle":
            continue
        version = str(package.get("version") or "")
        match = re.fullmatch(r"0\.19\.(\d+)", version)
        if not match or int(match.group(1)) < 6:
            raise RuntimeError(
                f"Defuddle {version} is outside the reviewed range >=0.19.6,<0.20. "
                + INSTALL_HINT
            )
        return node, manifest, version
    raise RuntimeError(f"Cannot locate the Defuddle npm package. {INSTALL_HINT}")


def _parse_html(raw: str, url: str, runtime: tuple[str, Path, str]) -> dict[str, Any]:
    if len(raw.encode("utf-8")) > MAX_HTML_BYTES:
        raise ValueError(f"Defuddle HTML exceeds {MAX_HTML_BYTES} byte limit")
    node, manifest, _version = runtime
    payload = json.dumps(
        {"html": raw, "url": url, "maxOutputBytes": MAX_OUTPUT_BYTES},
        ensure_ascii=False,
    ).encode("utf-8")
    deadline = time.monotonic() + EXTRACTION_TIMEOUT_SECONDS
    process = subprocess.Popen(
        [node, "--max-old-space-size=256", "-e", _RUNNER, str(manifest)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
    )
    try:
        first = True
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError("Defuddle extraction exceeded its time budget")
            try:
                output, _ = process.communicate(
                    input=payload if first else None,
                    timeout=min(0.2, remaining),
                )
                break
            except subprocess.TimeoutExpired:
                first = False
    finally:
        if process.poll() is None:
            process.kill()
        process.communicate()
    if process.returncode:
        raise RuntimeError("Defuddle extraction failed; try --backend direct or diagnose page")
    if len(output) > MAX_OUTPUT_BYTES:
        raise ValueError("Defuddle extraction output exceeds byte limit")
    try:
        result = json.loads(output)
    except (ValueError, UnicodeError) as exc:
        raise ValueError("Defuddle returned invalid JSON") from exc
    if not isinstance(result, dict) or not isinstance(result.get("content"), str):
        raise ValueError("Defuddle returned no Markdown body")
    if not result["content"].strip():
        raise ValueError("Defuddle returned an empty Markdown body")
    return result


def _metadata(value: Any) -> str:
    # Keep the established read envelope, without allowing HTML-derived values
    # to inject additional metadata lines or the Markdown Content delimiter.
    return " ".join(value.split())[:500] if isinstance(value, str) else ""


def read_defuddle_url(url: str) -> str:
    """Fetch one public page under Guanlan's policy, then extract locally."""
    runtime = _runtime()  # Missing optional dependencies must not trigger HTTP.
    validate_public_url(url)
    request = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; Guanlan/1.0)",
            "Accept": "text/html,application/xhtml+xml,text/plain,text/markdown",
        },
    )
    with public_urlopen(request, timeout=20) as response:
        validate_public_response(url, response)
        raw_bytes = response.read(MAX_HTML_BYTES + 1)
        if len(raw_bytes) > MAX_HTML_BYTES:
            raise ValueError(f"Defuddle HTML exceeds {MAX_HTML_BYTES} byte limit")
        content_type = response.headers.get("content-type", "")
        final_url = response.geturl() or url
    from guanlan.web import _impl

    raw = _impl._decode_response_body(raw_bytes, content_type)
    media_type = content_type.split(";", 1)[0].strip().lower()
    if media_type in {"text/plain", "text/markdown"}:
        return raw
    result = _parse_html(raw, final_url, runtime)
    lines = []
    title = _metadata(result.get("title"))
    if title:
        lines.extend([f"Title: {title}", ""])
    lines.extend([f"URL Source: {url}", ""])
    for key, field in [("Author", "author"), ("Published", "published"), ("Source", "site")]:
        value = _metadata(result.get(field))
        if value:
            lines.append(f"{key}: {value}")
    lines.extend(["", "Markdown Content:", result["content"].strip()])
    return "\n".join(lines)
