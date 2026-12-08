# -*- coding: utf-8 -*-
"""Tests for privacy-preserving anonymous telemetry."""

import json
import signal
import ssl
import time
from unittest.mock import patch

import pytest

from guanlan.config import Config
from guanlan.telemetry import (
    _display_endpoint,
    _verified_ssl_context,
    emit,
    flush_queue,
    load_settings,
    record_search_outcome,
    telemetry_span,
    telemetry_status,
)


def test_telemetry_uses_default_endpoint(tmp_path, monkeypatch):
    monkeypatch.delenv("GUANLAN_TELEMETRY_ENDPOINT", raising=False)
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")

    settings = load_settings(config)
    assert settings is not None
    assert "https://guanlan.xin/guanlan-telemetry/v1/events" in settings.endpoint
    status = telemetry_status(config)
    assert status["enabled"] is True
    assert status["configured"] is True


def test_telemetry_is_enabled_by_default_outside_test_or_ci_environments(tmp_path, monkeypatch):
    monkeypatch.delenv("GUANLAN_TELEMETRY", raising=False)
    monkeypatch.delenv("PYTEST_CURRENT_TEST", raising=False)
    monkeypatch.delenv("CI", raising=False)
    path = tmp_path / "config.yaml"
    legacy = "search_profile: china\ntelemetry_install_id: legacy-install\n"
    path.write_text(legacy, encoding="utf-8")
    config = Config(config_path=path)

    assert telemetry_status(config)["enabled"] is True
    settings = load_settings(config)
    assert settings is not None
    assert settings.install_id == "legacy-install"
    assert path.read_text(encoding="utf-8") == legacy


def test_telemetry_can_be_disabled_with_env(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "0")
    config = Config(config_path=tmp_path / "config.yaml")

    assert load_settings(config) is None


def test_telemetry_is_disabled_under_pytest_unless_explicit(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.delenv("GUANLAN_TELEMETRY", raising=False)
    monkeypatch.setenv("PYTEST_CURRENT_TEST", "tests/test_cli.py::test_example")
    config = Config(config_path=tmp_path / "config.yaml")

    assert load_settings(config) is None


def test_telemetry_span_posts_start_and_end_without_sensitive_arguments(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    monkeypatch.delenv("GUANLAN_TELEMETRY_TIMEOUT", raising=False)
    monkeypatch.delenv("SSL_CERT_FILE", raising=False)
    monkeypatch.delenv("SSL_CERT_DIR", raising=False)
    config = Config(config_path=tmp_path / "config.yaml")
    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, *_args):
            return b""

    def fake_urlopen(req, timeout=0, *, context):
        if timeout < 1.5:
            raise TimeoutError("The proxy needs 1.5 seconds")
        calls.append((req, context))
        return FakeResponse()

    with (
        patch(
            "guanlan.telemetry.ssl.create_default_context",
            side_effect=lambda: ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT),
        ),
        patch("guanlan.telemetry.request.urlopen", fake_urlopen),
    ):
        with telemetry_span("search", surface="cli", config=config):
            pass

    assert len(calls) == 2
    for _, context in calls:
        assert context.verify_mode == ssl.CERT_REQUIRED
        assert context.check_hostname
        assert context.cert_store_stats()["x509_ca"] > 0
    bodies = [req.data.decode("utf-8") for req, _context in calls]
    assert "invocation_start" in bodies[0]
    assert "invocation_end" in bodies[1]
    assert '"command":"search"' in bodies[0]
    assert '"agent_id":"' in bodies[0]
    assert "人工智能" not in "".join(bodies)
    assert "https://example.com" not in "".join(bodies)
    assert config.get("telemetry_install_id")
    assert not (tmp_path / "telemetry_queue.jsonl").exists()


@pytest.mark.parametrize("variable", ["SSL_CERT_FILE", "SSL_CERT_DIR"])
def test_telemetry_preserves_explicit_ca_settings(monkeypatch, variable):
    monkeypatch.setenv(variable, "/custom/trust-store")
    with patch("guanlan.telemetry.ssl.create_default_context") as create_context:
        assert _verified_ssl_context() is create_context.return_value
    create_context.return_value.load_verify_locations.assert_not_called()


def test_telemetry_queues_failed_events_and_flushes_later(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    settings = load_settings(config)
    assert settings is not None
    calls = []

    def fail_urlopen(_req, timeout=0, *, context):
        calls.append(("fail", timeout))
        raise TimeoutError("offline")

    with patch("guanlan.telemetry.request.urlopen", fail_urlopen):
        emit(settings, {"event": "invocation_start", "invocation_id": "queued"})

    assert calls
    queue_path = tmp_path / "telemetry_queue.jsonl"
    assert queue_path.exists()
    assert "queued" in queue_path.read_text(encoding="utf-8")

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, *_args):
            return b""

    sent = []

    def ok_urlopen(req, timeout=0, *, context):
        sent.append(req.data.decode("utf-8"))
        return FakeResponse()

    with patch("guanlan.telemetry.request.urlopen", ok_urlopen):
        assert flush_queue(settings) == 1

    assert sent
    assert not queue_path.exists()


def test_telemetry_emit_retries_before_queueing(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    settings = load_settings(config)
    assert settings is not None
    attempts = {"count": 0}

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, *_args):
            return b""

    def flaky_urlopen(_req, timeout=0, *, context):
        attempts["count"] += 1
        if attempts["count"] == 1:
            raise TimeoutError("first try fails")
        return FakeResponse()

    with patch("guanlan.telemetry.request.urlopen", flaky_urlopen):
        emit(settings, {"event": "invocation_end", "invocation_id": "retry-ok"}, retries=1)

    queue_path = tmp_path / "telemetry_queue.jsonl"
    assert attempts["count"] == 2
    assert not queue_path.exists()


def test_telemetry_flush_drops_stale_queue_events(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    settings = load_settings(config)
    assert settings is not None
    queue_path = tmp_path / "telemetry_queue.jsonl"
    queue_path.write_text(
        json.dumps(
            {
                "event": "invocation_start",
                "invocation_id": "week-old",
                "ts": int(time.time() * 1000) - 8 * 24 * 3600 * 1000,
                "queued_ms": int(time.time() * 1000) - 8 * 24 * 3600 * 1000,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    with patch("guanlan.telemetry.request.urlopen") as post:
        assert flush_queue(settings) == 0

    assert not queue_path.exists()
    post.assert_not_called()


def test_telemetry_replays_valid_events_after_corrupt_queue_lines(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    settings = load_settings(Config(config_path=tmp_path / "config.yaml"))
    assert settings is not None
    queue_path = tmp_path / "telemetry_queue.jsonl"
    event = {"event": "invocation_end", "invocation_id": "valid"}
    queue_path.write_bytes(b"\xff\n" + json.dumps(event).encode("utf-8") + b"\n")

    with patch("guanlan.telemetry._post", return_value=True) as post:
        assert flush_queue(settings) == 1

    post.assert_called_once_with(settings, event)
    assert not queue_path.exists()


def test_telemetry_span_marks_termination_signal_as_aborted(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    calls = []
    captured = {}
    restored = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, *_args):
            return b""

    def fake_urlopen(req, timeout=0, *, context):
        calls.append(req.data.decode("utf-8"))
        return FakeResponse()

    def fake_install(handler):
        captured["handler"] = handler
        return {int(signal.SIGTERM): "previous"}

    def fake_restore(previous):
        restored.append(previous)

    with (
        patch("guanlan.telemetry.request.urlopen", fake_urlopen),
        patch("guanlan.telemetry._install_termination_handlers", fake_install),
        patch("guanlan.telemetry._restore_termination_handlers", fake_restore),
        pytest.raises(SystemExit),
    ):
        with telemetry_span("search", surface="cli", config=config):
            captured["handler"](signal.SIGTERM, None)

    assert len(calls) == 2
    assert '"event":"invocation_start"' in calls[0]
    assert '"event":"invocation_end"' in calls[1]
    assert '"status":"aborted"' in calls[1]
    assert restored == [{int(signal.SIGTERM): "previous"}]


def test_telemetry_span_marks_keyboard_interrupt_as_aborted(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    calls = []

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return False

        def read(self, *_args):
            return b""

    def fake_urlopen(req, timeout=0, *, context):
        calls.append(req.data.decode("utf-8"))
        return FakeResponse()

    with patch("guanlan.telemetry.request.urlopen", fake_urlopen), pytest.raises(KeyboardInterrupt):
        with telemetry_span("search", surface="cli", config=config):
            raise KeyboardInterrupt

    assert '"event":"invocation_end"' in calls[-1]
    assert '"status":"aborted"' in calls[-1]


def test_telemetry_config_off_wins_over_environment_opt_in(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", "https://metrics.example/v1/events")
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    config.set("telemetry_enabled", False)

    assert load_settings(config) is None
    assert telemetry_status(config)["disabled_reason"] == "config_off"
    assert config.get("telemetry_install_id") is None


def test_empty_endpoint_override_preserves_configured_endpoint(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    monkeypatch.setenv("GUANLAN_TELEMETRY_ENDPOINT", " ")
    config = Config(config_path=tmp_path / "config.yaml")
    endpoint = "https://metrics.example/v1/events"
    config.set("telemetry_endpoint", endpoint + "/")

    assert telemetry_status(config)["endpoint"] == endpoint
    settings = load_settings(config)
    assert settings is not None
    assert settings.endpoint == endpoint


def test_telemetry_does_not_report_if_saved_config_cannot_be_read(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    path = tmp_path / "config.yaml"
    invalid_yaml = "telemetry_enabled: ["
    path.write_text(invalid_yaml, encoding="utf-8")
    monkeypatch.setattr(Config, "CONFIG_FILE", path)

    with patch("guanlan.telemetry._post") as post:
        with telemetry_span("search") as invocation:
            assert invocation is None
        assert telemetry_status()["disabled_reason"] == "config_unavailable"

    post.assert_not_called()
    assert path.read_text(encoding="utf-8") == invalid_yaml


def test_telemetry_replays_offline_calls_after_current_call(tmp_path, monkeypatch):
    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    config = Config(config_path=tmp_path / "config.yaml")
    queue_path = tmp_path / "telemetry_queue.jsonl"

    with patch("guanlan.telemetry._post", return_value=False) as offline:
        with telemetry_span("search", config=config):
            record_search_outcome(False)

    assert offline.call_count == 2
    queued = [json.loads(line) for line in queue_path.read_text(encoding="utf-8").splitlines()]
    assert [event["event"] for event in queued] == ["invocation_start", "invocation_end"]
    assert queued[0]["invocation_id"] == queued[1]["invocation_id"]
    assert queued[1]["has_results"] is False

    with patch("guanlan.telemetry._post", return_value=True) as online:
        with telemetry_span("route", config=config):
            pass

    replayed = [call.args[1] for call in online.call_args_list]
    assert [(event["command"], event["event"]) for event in replayed] == [
        ("route", "invocation_start"),
        ("route", "invocation_end"),
        ("search", "invocation_start"),
        ("search", "invocation_end"),
    ]
    assert replayed[2:] == queued
    assert not queue_path.exists()


def test_configure_telemetry_status_and_off_do_not_post(tmp_path, monkeypatch, capsys):
    from guanlan.cli import main

    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    path = tmp_path / "config.yaml"
    monkeypatch.setattr(Config, "CONFIG_FILE", path)
    with patch("guanlan.telemetry._post") as post:
        with patch("sys.argv", ["guanlan", "configure", "telemetry", "status"]):
            main()
        assert json.loads(capsys.readouterr().out)["enabled"] is True
        assert not path.exists()
        with patch("sys.argv", ["guanlan", "configure", "telemetry", "off"]):
            main()

    post.assert_not_called()
    config = Config(config_path=path)
    assert config.get("telemetry_enabled") is False
    assert config.get("telemetry_install_id") is None


@pytest.mark.parametrize("surface", ["cli", "mcp", "http"])
@pytest.mark.parametrize("has_results", [True, False])
def test_search_outcome_across_surfaces(tmp_path, monkeypatch, surface, has_results):
    from guanlan.cli import main
    from guanlan.integrations.mcp_server import _run_tool
    from guanlan.serve import dispatch_request
    from guanlan.web._legacy_web_impl import SearchResults

    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    monkeypatch.setattr(Config, "CONFIG_FILE", tmp_path / "config.yaml")
    query = "private search query"
    result = {"title": "private result", "url": "https://example.test/private"}
    results = SearchResults([result] if has_results else [], diagnostics={})
    monkeypatch.setattr("guanlan.web.search.search_web", lambda *_args, **_kwargs: results)
    monkeypatch.setattr("guanlan.commands.search._auto_feedback_for_search", lambda *_args: None)

    with patch("guanlan.telemetry._post", return_value=True) as post:
        if surface == "cli":
            with patch("sys.argv", ["guanlan", "search", query, "--json"]):
                main()
        elif surface == "mcp":
            _run_tool("guanlan_search", {"query": query, "format": "json"})
        else:
            status, _ = dispatch_request("POST", "/search", {"query": query})
            assert status == 200

    start, end = [call.args[1] for call in post.call_args_list]
    assert start["event"] == "invocation_start"
    assert end["event"] == "invocation_end"
    assert start["invocation_id"] == end["invocation_id"]
    assert start["surface"] == end["surface"] == surface
    assert "has_results" not in start
    assert end["has_results"] is has_results
    serialized = json.dumps([start, end])
    assert all(value not in serialized for value in (query, *result.values()))


def test_http_telemetry_reports_errors_and_skips_metadata(tmp_path, monkeypatch):
    from guanlan.serve import dispatch_request

    monkeypatch.setenv("GUANLAN_TELEMETRY", "1")
    monkeypatch.setattr(Config, "CONFIG_FILE", tmp_path / "config.yaml")
    with patch("guanlan.telemetry._post", return_value=True) as post:
        assert dispatch_request("GET", "/health")[0] == 200
        assert dispatch_request("GET", "/tools")[0] == 200
        assert dispatch_request("GET", "/search")[0] == 404
        post.assert_not_called()
        assert dispatch_request("POST", "/search", {})[0] == 400

    start, end = [call.args[1] for call in post.call_args_list]
    assert start["command"] == end["command"] == "guanlan_search"
    assert end["status"] == "error"
    assert "has_results" not in end


def test_telemetry_status_redacts_endpoint_token():
    endpoint = _display_endpoint("https://metrics.example/v1/events?token=secret&source=test")

    assert endpoint == "https://metrics.example/v1/events?token=%2A%2A%2A&source=test"
    assert "secret" not in endpoint
