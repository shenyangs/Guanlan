"""Bounded, anonymous requests for public resources."""

from __future__ import annotations

import json
import os
import ssl
import threading
import time
from urllib.parse import urljoin, urlsplit

import httpx

from guanlan.url_policy import validate_public_url

USER_AGENT = "Guanlan/0.10 (public document reader; https://pypi.org/project/guanlan/)"
MAX_BYTES = 24 * 1024 * 1024


_tls_lock = threading.Lock()
_default_tls: ssl.SSLContext | None = None


def _verify() -> bool | ssl.SSLContext:
    """Reuse only the verified default CA store, never client state or connections."""
    global _default_tls
    # Let httpx reopen custom trust stores, including in-place certificate updates.
    if os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR"):
        return True
    with _tls_lock:
        if _default_tls is None:
            _default_tls = httpx.create_ssl_context(verify=True, trust_env=False)
        return _default_tls


def public_link(base: str, href: str) -> str:
    try:
        if not href or len(href) > 4096 or href.startswith("#"):
            return ""
        target = urljoin(base, href.strip())
        validate_public_url(target, resolve_dns=False)
        return target
    except ValueError:
        return ""


def fetch(
    url: str, *, limit: int = MAX_BYTES, timeout: float = 18, allow_redirects: bool = True
) -> tuple[str, bytes, str]:
    """Check every hop, including redirect targets. Never load browser cookies or netrc."""
    deadline = time.monotonic() + timeout
    with httpx.Client(
        headers={"User-Agent": USER_AGENT}, follow_redirects=False, verify=_verify()
    ) as client:
        for _ in range(6):
            validate_public_url(url)
            left = deadline - time.monotonic()
            if left <= 0:
                raise ValueError("读取超时")
            try:
                client.cookies.clear()
                with client.stream("GET", url, timeout=left) as response:
                    if response.is_redirect and response.headers.get("location"):
                        if not allow_redirects:
                            raise ValueError("跳过重定向页面")
                        url = urljoin(str(response.url), response.headers["location"])
                        continue
                    if response.status_code != 200:
                        raise ValueError(f"{urlsplit(url).hostname} HTTP {response.status_code}")
                    output = bytearray()
                    for chunk in response.iter_bytes(chunk_size=65536):
                        if time.monotonic() >= deadline:
                            raise ValueError("读取超时")
                        if len(output) + len(chunk) > limit:
                            raise ValueError(f"文档超过 {limit} 字节上限")
                        output.extend(chunk)
                    return (
                        str(response.url),
                        bytes(output),
                        response.headers.get("content-type", ""),
                    )
            except httpx.HTTPError as exc:
                raise ValueError(
                    f"{urlsplit(url).hostname} 读取失败 ({type(exc).__name__})"
                ) from exc
    raise ValueError("重定向次数超限")


def public_json(url: str, params: dict) -> dict:
    _, raw, _ = fetch(str(httpx.URL(url, params=params)), limit=5_000_000, timeout=10)
    obj = json.loads(raw)
    if not isinstance(obj, dict) or obj.get("error"):
        raise ValueError("公开检索源暂不可用")
    return obj
