"""Exercise real urllib routing with fake connections and a deterministic clock."""

import http.client
import io
import socket
import ssl
import urllib.request
from unittest.mock import Mock

import pytest

from guanlan.web import _legacy_web_impl as web
from guanlan.web import zh_policy

_OK = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok"


@pytest.fixture
def transport(monkeypatch):
    monkeypatch.delenv("GUANLAN_WEB_DISABLE_TT_BILI", raising=False)
    monkeypatch.setattr(socket, "getaddrinfo", lambda *a: pytest.fail("unexpected DNS"))
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: False)
    monkeypatch.setattr(web, "_configured_proxy_url", lambda: "http://proxy.invalid:8080")
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    monkeypatch.setattr(web, "_default_ssl_context", lambda: ctx)
    clock, calls, replies = [10.0], [], []
    monkeypatch.setattr(zh_policy, "monotonic", lambda: clock[0])

    def connect(conn):
        assert conn._context is ctx
        clock[0] += 0.25
        conn.sock = Mock()
        conn.sock.makefile.return_value = io.BytesIO(replies.pop(0) if replies else _OK)
        calls.append((conn.host, conn._tunnel_host, conn.timeout, conn.sock))

    monkeypatch.setattr(http.client.HTTPSConnection, "connect", connect)
    req = urllib.request.Request("https://index.invalid/")
    req.guanlan_deadline = 11.0
    return req, calls, replies


@pytest.mark.parametrize("mode", ["current", "direct", "proxy"])
def test_header_timeout_keeps_route_and_subtracts_setup(transport, mode):
    req, calls, _ = transport
    with web._open_url_with_network(req, network_mode=mode, timeout=1.12) as response:
        assert response.read() == b"ok"
    ((host, tunnel, timeout, sock),) = calls
    assert timeout == 1.0
    sock.settimeout.assert_called_once_with(0.75)
    if mode == "proxy":
        assert (host, tunnel) == ("proxy.invalid", "index.invalid")
    else:
        assert (host, tunnel) == ("index.invalid", None)


def test_expired_deadline_rejects_before_connect_and_after_handshake(transport):
    req, calls, _ = transport
    req.guanlan_deadline = 10.0
    with pytest.raises(TimeoutError):
        web._open_url_with_network(req, network_mode="current", timeout=1.0)
    assert not calls
    req.guanlan_deadline = 10.125
    with pytest.raises(TimeoutError):
        web._open_url_with_network(req, network_mode="current", timeout=1.0)
    calls[0][-1].close.assert_called_once()


def test_redirect_shares_deadline_without_extending_socket_timeout(transport):
    req, calls, replies = transport
    replies.append(b"HTTP/1.1 302 Found\r\nLocation: https://target.invalid/\r\n\r\n")
    with web._open_url_with_network(req, network_mode="current", timeout=0.625) as response:
        assert response.read() == b"ok"
    assert [c[0] for c in calls] == ["index.invalid", "target.invalid"]
    calls[0][-1].settimeout.assert_called_once_with(0.625)
    calls[1][-1].settimeout.assert_called_once_with(0.5)


@pytest.mark.parametrize("isolated", [False, True])
def test_deadline_never_bypasses_redirect_policy(transport, monkeypatch, isolated):
    req, calls, replies = transport
    if isolated:
        monkeypatch.setenv("GUANLAN_WEB_DISABLE_TT_BILI", "1")
        target = "https://m.toutiao.com/a"
    else:
        req.guanlan_no_redirect = True
        target = "https://target.invalid/a"
    replies.append(f"HTTP/1.1 302 Found\r\nLocation: {target}\r\n\r\n".encode())
    with pytest.raises(ValueError, match="outside permitted"):
        web._open_url_with_network(req, network_mode="direct", timeout=1.0)
    assert len(calls) == 1
    calls[0][-1].settimeout.assert_called_once_with(0.75)


def test_deadline_checks_missing_proxy_and_isolated_host_before_connect(transport, monkeypatch):
    req, calls, _ = transport
    monkeypatch.setattr(web, "_configured_proxy_url", lambda: "")
    with pytest.raises(RuntimeError, match="proxy_error"):
        web._open_url_with_network(req, network_mode="proxy", timeout=1.0)
    monkeypatch.setenv("GUANLAN_WEB_DISABLE_TT_BILI", "1")
    req.full_url = "https://www.bilibili.com/"
    with pytest.raises(ValueError, match="excluded web search"):
        web._open_url_with_network(req, network_mode="current", timeout=1.0)
    assert not calls


def test_unmarked_request_keeps_default_urlopen(transport, monkeypatch):
    _, calls, _ = transport
    req = urllib.request.Request("https://index.invalid/")
    opener = Mock()
    monkeypatch.setattr(urllib.request, "urlopen", opener)
    web._open_url_with_network(req, network_mode="current", timeout=3.0)
    opener.assert_called_once_with(req, timeout=3.0, context=web._default_ssl_context())
    assert not calls
