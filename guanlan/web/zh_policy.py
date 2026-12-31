"""Optional isolation of video and news platforms throughout public web search."""

from __future__ import annotations

import http.client
import os
import urllib.request
from time import monotonic
from urllib.parse import urlsplit

PLATFORMS = frozenset({"toutiao", "bili_web"})
_DOMAINS = frozenset(
    "toutiao.com toutiao.cn toutiaoapi.com toutiaocdn.com ixigua.com 365yg.com "
    "toutiaovod.com snssdk.com bilibili.com bilibili.tv biliapi.net biliapi.com "
    "bilivideo.com hdslb.com b23.tv bili2233.cn bilibili.cn bilivideo.cn".split()
)


def isolated() -> bool:
    return os.environ.get("GUANLAN_WEB_DISABLE_TT_BILI", "").casefold() in {"1", "true", "yes"}


def excluded(url: str) -> bool:
    try:
        host = (urlsplit(url).hostname or "").rstrip(".").encode("idna").decode("ascii")
    except (ValueError, UnicodeError):
        return True
    return not host or ".".join(host.split(".")[-2:]) in _DOMAINS


class SearchRedirect(urllib.request.HTTPRedirectHandler):
    """Check redirects before issuing another request, also for indirect index hits."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if getattr(req, "guanlan_no_redirect", False) or excluded(newurl):
            raise ValueError("web search redirect outside permitted sources")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _remaining(deadline: float, timeout: float) -> float:
    left = deadline - monotonic()
    if left <= 0:
        raise TimeoutError("public index header deadline")
    return min(left, timeout)


class _IndexConnection(http.client.HTTPSConnection):
    def __init__(self, host, *, deadline, timeout, context):
        self.deadline = deadline
        super().__init__(host, timeout=_remaining(deadline, timeout), context=context)

    def getresponse(self):
        # urllib otherwise gives the first byte a fresh socket timeout after
        # proxy setup, TCP and TLS. The body reader continues the same budget.
        if self.sock is not None:
            # __init__ here always supplies a finite timeout, unlike the base class.
            self.sock.settimeout(_remaining(self.deadline, self.timeout))  # type: ignore[arg-type]
        return super().getresponse()


class _IndexHandler(urllib.request.HTTPSHandler):
    def __init__(self, context, deadline):
        super().__init__(context=context)
        # Redirects create a new Request but reuse the same per-call opener.
        self.deadline = deadline

    def https_open(self, req):
        # Like HTTPSHandler.https_open, provide TLS options through do_open's
        # **http_conn_args. Typeshed models only the base HTTP constructor.
        return self.do_open(_IndexConnection, req, context=self._context, deadline=self.deadline)  # type: ignore[arg-type,attr-defined]


def https_handler(req, context):
    deadline = getattr(req, "guanlan_deadline", None)
    if deadline is None:
        return urllib.request.HTTPSHandler(context=context)
    return _IndexHandler(context, deadline)


def restricted_open(req, *, timeout: float, context, proxies):
    if isolated() and excluded(req.full_url):
        raise ValueError("excluded web search platform")
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler(proxies),
        SearchRedirect(),
        https_handler(req, context),
    )
    return opener.open(req, timeout=timeout)
