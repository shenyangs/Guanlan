"""Installer wire protocol tests. No public network or host proxy required."""

from __future__ import annotations

import hashlib
import http.client
import io
import ssl
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from urllib.error import URLError
from urllib.request import Request

import pytest

from guanlan.indexes import download

BODY = bytes(range(256)) * 1025
ITEM = dict(name="asset.xz", size=len(BODY), sha256=hashlib.sha256(BODY).hexdigest())


class Mirror(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        server = self.server
        header = self.headers.get("Range")
        server.requests.append((self.path, header, self.headers.get("Accept-Encoding")))
        action = server.steps.pop(0) if server.steps else "ok"
        if action == "redirect":
            self.send_response(302)
            self.send_header("Location", "/temporary")
            self.end_headers()
            return
        if isinstance(action, int) and action < 0:
            self.send_error(-action)
            return
        start = int(header[6:-1]) if header and action != "ignore" else 0
        content = BODY[start:]
        code = 206 if start or action == "unsolicited" else 200
        self.send_response(code)
        if code == 206 and action != "missing":
            self.send_header(
                "Content-Range",
                f"bytes {start + (action == 'shift')}-{len(BODY) - 1}/{len(BODY) + (action == 'total')}",
            )
        if action == "encoded":
            self.send_header("Content-Encoding", "gzip")
        if action == "corrupt":
            content = bytes([content[0] ^ 1]) + content[1:]
        if action == "extra":
            content += b"!"
        else:
            self.send_header("Content-Length", str(len(content) + (action == "length")))
        self.end_headers()
        try:
            self.wfile.write(content[:action] if isinstance(action, int) else content)
        except OSError:
            pass  # An invalid response should be closed before its body is read.


@pytest.fixture(scope="module")
def server():
    with ThreadingHTTPServer(("127.0.0.1", 0), Mirror) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        yield server
        server.shutdown()
        thread.join()


@pytest.fixture()
def fetch(server, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    waits = []
    monkeypatch.setattr(download, "time", SimpleNamespace(sleep=waits.append))
    server.requests = []
    cache = tmp_path / "cache"
    cache.mkdir()

    def run(*steps):
        server.steps = list(steps)
        return download.receive(f"http://127.0.0.1:{server.server_port}/asset.xz", ITEM, cache)

    run.calls = server.requests
    run.waits = waits
    run.partial = cache / (ITEM["sha256"] + ".part")
    return run


def test_https_overrides_urllib_close_only_for_installer(monkeypatch):
    seen = []

    def record(self, method, url, body, headers, **kwargs):
        seen.append(headers)

    monkeypatch.setattr(http.client.HTTPSConnection, "request", record)
    conn = download._AssetConnection("example.invalid")
    conn.request("GET", "/", headers={"Connection": "close", "Range": "bytes=9-"})
    assert seen == [{"Connection": "keep-alive", "Range": "bytes=9-"}]


def test_retry_from_multiple_cuts_with_redirect(fetch):
    assert fetch(1, "redirect", 65535, 65537).read_bytes() == BODY
    assert fetch.calls == [
        ("/asset.xz", None, "identity"),
        ("/asset.xz", "bytes=1-", "identity"),
        ("/temporary", "bytes=1-", "identity"),
        ("/asset.xz", "bytes=65536-", "identity"),
        ("/asset.xz", "bytes=131073-", "identity"),
    ]


def test_cuts_across_block_boundaries(fetch):
    for length in [1, len(BODY) - 1, 65535, 65536, 65537, *(i * 2039 for i in range(1, 129))]:
        fetch.partial.write_bytes(b"")
        assert fetch(length).read_bytes() == BODY
        assert fetch.calls[-1][1] == f"bytes={length}-"


def test_offline_restart_reuses_every_verified_byte(fetch):
    with pytest.raises(OSError, match="重新运行同一安装器"):
        fetch(1613, -503, -429, -408, -502)
    assert fetch.partial.read_bytes() == BODY[:1613]
    assert fetch.waits == [0.3, 0.6, 1.2, 2.4]
    assert fetch().read_bytes() == BODY
    assert fetch.calls[-1][1] == "bytes=1613-"
    assert fetch(-404).read_bytes() == BODY
    assert len(fetch.calls) == 6


@pytest.mark.parametrize("step", ["ignore", -416])
def test_range_unsupported_replaces_previous_bytes(fetch, step):
    fetch.partial.write_bytes(b"wrong prefix")
    assert fetch(step).read_bytes() == BODY
    assert fetch.calls[0][1] == "bytes=12-"
    assert len(fetch.calls) == (2 if step == -416 else 1)


@pytest.mark.parametrize("step", ["missing", "shift", "total", "encoded", "length"])
def test_malformed_range_does_not_append(fetch, step):
    fetch.partial.write_bytes(BODY[:77])
    with pytest.raises(ValueError):
        fetch(step)
    assert fetch.partial.read_bytes() == BODY[:77]


@pytest.mark.parametrize("step", ["extra", "corrupt", "unsolicited", "length", "encoded", -404])
def test_permanent_failure_does_not_install(fetch, step):
    with pytest.raises(ValueError):
        fetch(step)
    assert len(fetch.calls) == 1
    assert not fetch.waits
    assert fetch().read_bytes() == BODY


@pytest.mark.parametrize("size", [1, 65537, len(BODY), len(BODY) + 1])
def test_bad_cache_redownloads_whole_file(fetch, size):
    fetch.partial.write_bytes(b"!" * size)
    assert fetch().read_bytes() == BODY
    assert fetch.calls[-1][1] is None


def test_bad_resume_cannot_poison_cache(fetch):
    fetch.partial.write_bytes(BODY[:13])
    with pytest.raises(ValueError, match="SHA-256"):
        fetch("corrupt", "corrupt")
    assert fetch.partial.read_bytes() == b""
    assert fetch.calls[-1][1] is None


def test_unsafe_cache_paths_rejected(fetch, tmp_path):
    other = tmp_path / "file"
    other.write_bytes(b"untouched")
    fetch.partial.symlink_to(other)
    with pytest.raises(ValueError):
        fetch()
    assert other.read_bytes() == b"untouched"
    assert not fetch.calls


@pytest.mark.parametrize(
    "target",
    ["file:///tmp/file", "http://example.org", "http://127.0.0.1", "https://account@example.org/"],
)
def test_no_unsafe_redirect(target):
    source = Request("https://example.org/file")
    with pytest.raises(ValueError, match="unsafe redirect"):
        download._Redirects().redirect_request(source, io.BytesIO(), 302, "", {}, target)


def test_tls_verification_failure_is_terminal(monkeypatch, fetch):
    def fail(*args, **kwargs):
        raise URLError(ssl.SSLCertVerificationError("failure"))

    monkeypatch.setattr(download, "build_opener", lambda *args: SimpleNamespace(open=fail))
    with pytest.raises(ValueError, match="证书"):
        fetch()
    assert not fetch.waits
