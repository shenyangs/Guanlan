"""Resumable downloads for the standard-library installer, under the update lock."""

from __future__ import annotations

import hashlib
import http.client
import os
import re
import ssl
import stat
import time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, HTTPSHandler, Request, build_opener

_ATTEMPTS = 5
_BLOCK = 64 * 1024


class _AssetConnection(http.client.HTTPSConnection):
    def request(self, method, url, body=None, headers=None, **kwargs):
        # urllib's do_open forces "Connection: close" *after* processing Request
        # headers. Some network paths truncate that response just before EOF.
        # Change only the wire header. urllib still owns and closes each socket.
        headers = {k: v for k, v in (headers or {}).items() if k.lower() != "connection"}
        headers["Connection"] = "keep-alive"
        super().request(method, url, body, headers, **kwargs)


class _Assets(HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_AssetConnection, req)


def _allowed(url: str) -> bool:
    parsed = urlsplit(url)
    return (
        bool(parsed.hostname)
        and parsed.username is None
        and (
            parsed.scheme == "https"
            or (parsed.scheme == "http" and parsed.hostname in {"::1", "127.0.0.1", "localhost"})
        )
    )


class _Redirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not _allowed(newurl) or (req.type == "https" and urlsplit(newurl).scheme != "https"):
            fp.close()
            raise ValueError("unsafe redirect")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _Retry(Exception):
    """A transient transport failure, never a local filesystem failure."""


def _open(opener, url: str, offset: int):
    headers = {"Accept-Encoding": "identity"}
    if offset:
        headers["Range"] = f"bytes={offset}-"
    try:
        return opener.open(Request(url, headers=headers), timeout=30)
    except HTTPError as exc:
        exc.close()
        if exc.code == 416 and offset:
            return None
        if exc.code in (408, 429) or 500 <= exc.code < 600:
            raise _Retry(f"HTTP {exc.code}") from None
        raise ValueError(f"HTTP {exc.code}") from None
    except (OSError, http.client.HTTPException) as exc:
        reason = exc.reason if isinstance(exc, URLError) else exc
        if isinstance(reason, ssl.SSLCertVerificationError):
            raise ValueError("HTTPS 证书校验失败") from None
        raise _Retry(type(reason).__name__) from None


def _transfer(response, out, offset: int, size: int):
    headers = response.headers
    if headers.get("Content-Encoding", "identity").lower() != "identity":
        raise ValueError("下载内容编码不符")
    if response.status == 206:
        if not offset or headers.get("Content-Range") != f"bytes {offset}-{size - 1}/{size}":
            raise ValueError("续传区间不符")
    elif response.status == 200 and "Content-Range" not in headers:
        # A server may ignore Range. Never append a full response to a prefix.
        offset = 0
    else:
        raise ValueError("下载响应不符")
    remaining = size - offset
    if "Content-Length" in headers and int(headers["Content-Length"]) != remaining:
        raise ValueError("下载长度不符")
    out.seek(offset)
    out.truncate()
    while True:
        try:
            chunk = response.read(min(_BLOCK, remaining + 1))
        except (OSError, http.client.HTTPException) as exc:
            raise _Retry(type(exc).__name__) from None
        if not chunk:
            if remaining:
                raise _Retry("连接提前结束")
            return
        if len(chunk) > remaining:
            raise ValueError("下载长度超限")
        out.write(chunk)
        remaining -= len(chunk)


def _matches(out, digest: str) -> bool:
    out.seek(0)
    actual = hashlib.sha256()
    for chunk in iter(lambda: out.read(1024 * 1024), b""):
        actual.update(chunk)
    return actual.hexdigest() == digest


def receive(url: str, item: dict, cache: Path) -> Path:
    """Resume only by the pinned digest. Never persist expiring redirect URLs."""
    if not _allowed(url):
        raise ValueError("HTTPS required")
    name, size, digest = item["name"], item["size"], item["sha256"]
    if not re.fullmatch("[a-f0-9]{64}", digest) or size <= 0:
        raise ValueError("下载清单无效")
    cache.mkdir(mode=0o700, exist_ok=True)
    path = cache / (digest + ".part")
    if cache.is_symlink() or path.is_symlink():
        raise ValueError("下载缓存路径无效")
    opener = build_opener(_Assets(), _Redirects())
    with path.open("a+b") as out:
        info = os.fstat(out.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("下载缓存文件无效")
        if info.st_size > size:
            out.truncate(0)
        for attempt in range(_ATTEMPTS):
            offset = out.seek(0, os.SEEK_END)
            try:
                if offset < size:
                    response = _open(opener, url, offset)
                    if response is None:
                        out.truncate(0)
                        raise _Retry("服务端拒绝续传")
                    with response:
                        _transfer(response, out, offset, size)
                if _matches(out, digest):
                    return path
                out.truncate(0)
                if not offset:
                    raise ValueError(f"{name} SHA-256 不符")
                raise _Retry("续传校验不符，重新下载")
            except _Retry as exc:
                progress = out.seek(0, os.SEEK_END)
                if attempt + 1 == _ATTEMPTS:
                    raise OSError(
                        f"{name} {exc}，已保存 {progress}/{size} 字节，重新运行同一安装器可继续"
                    ) from None
                print(
                    f"{name} {exc}，已收 {progress}/{size} 字节，重试 {attempt + 1}/{_ATTEMPTS - 1}",
                    flush=True,
                )
                time.sleep(0.3 * 2**attempt)
    raise AssertionError("unreachable")
