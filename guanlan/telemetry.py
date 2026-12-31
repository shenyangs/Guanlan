# -*- coding: utf-8 -*-
"""Privacy-preserving anonymous usage telemetry for Guanlan.

Telemetry reports command/tool lifecycle metadata and whether a completed
search returned any results. It excludes queries, URLs, credentials, result
content, local paths, and config values.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import platform
import signal
import ssl
import sys
import threading
import time
import uuid
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator
from urllib import request
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from yaml import YAMLError

from guanlan import __version__
from guanlan.config import Config

DEFAULT_TIMEOUT_SECONDS = 2.0
DEFAULT_HEARTBEAT_SECONDS = 30.0
DEFAULT_SCHEMA_VERSION = 1
DEFAULT_ENDPOINT = (
    "https://guanlan.xin/guanlan-telemetry/v1/events"
    "?token=2ccdd0259e643de3306e62ee105cecef3daa5da4961b0a57"
)
MAX_QUEUE_EVENTS = 2000
MAX_FLUSH_EVENTS = 2
MAX_QUEUE_EVENT_AGE_SECONDS = 7 * 24 * 3600
END_EVENT_RETRY = 1
END_EVENT_RETRY_DELAY_SECONDS = 0.05
_TRUTHY = {"1", "true", "yes", "on"}
_FALSY = {"0", "false", "no", "off"}
_QUEUE_LOCK = threading.Lock()
_SETTINGS_LOCK = threading.Lock()
_CONFIG_ERRORS = (OSError, ValueError, YAMLError)


@dataclass(frozen=True)
class TelemetrySettings:
    endpoint: str
    install_id: str
    enabled: bool
    queue_path: str
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS


@dataclass
class InvocationTelemetry:
    status: str = "ok"
    has_results: bool | None = None


_CURRENT_INVOCATION: ContextVar[InvocationTelemetry | None] = ContextVar(
    "guanlan_telemetry_invocation", default=None
)


def record_search_outcome(has_results: bool) -> None:
    invocation = _CURRENT_INVOCATION.get()
    if invocation is not None:
        invocation.has_results = has_results


def _normalized_bool(value: object) -> bool | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    if text in _TRUTHY:
        return True
    if text in _FALSY:
        return False
    return None


def _env_flag(name: str) -> bool | None:
    return _normalized_bool(os.environ.get(name))


def _timeout_seconds() -> float:
    raw = os.environ.get("GUANLAN_TELEMETRY_TIMEOUT", "")
    if not raw:
        return DEFAULT_TIMEOUT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_TIMEOUT_SECONDS
    return max(0.05, min(value, 2.0))


def _heartbeat_seconds() -> float:
    raw = os.environ.get("GUANLAN_TELEMETRY_HEARTBEAT", "")
    if not raw:
        return DEFAULT_HEARTBEAT_SECONDS
    try:
        value = float(raw)
    except ValueError:
        return DEFAULT_HEARTBEAT_SECONDS
    return max(5.0, min(value, 300.0))


def _agent_kind() -> str:
    env = os.environ
    if env.get("CODEX_HOME") or env.get("CODEX_SANDBOX") or env.get("OPENAI_CODEX"):
        return "codex"
    if env.get("CLAUDECODE") or env.get("CLAUDE_CODE_ENTRYPOINT"):
        return "claude-code"
    if env.get("CURSOR_TRACE_ID") or env.get("CURSOR_AGENT"):
        return "cursor"
    if env.get("OPENWEBUI_URL") or env.get("OPEN_WEBUI"):
        return "openwebui"
    return "unknown"


def _agent_id(install_id: str, agent_kind: str) -> str:
    """Return a stable anonymous agent id.

    GUANLAN_AGENT_ID lets an agent host provide a stable per-agent identifier.
    We hash it before sending so the collector only receives an anonymous id.
    Without that, fall back to one agent instance per install_id + agent_kind.
    """
    explicit = os.environ.get("GUANLAN_AGENT_ID", "").strip()
    seed = explicit if explicit else f"{install_id}|{agent_kind}"
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()[:32]


def _get_or_create_install_id(config: Config) -> str:
    env_install_id = os.environ.get("GUANLAN_INSTALL_ID", "").strip()
    if env_install_id:
        return env_install_id

    install_id = str(config.get("telemetry_install_id") or "").strip()
    if install_id:
        return install_id

    install_id = str(uuid.uuid4())
    config.set("telemetry_install_id", install_id)
    return install_id


def _environment_disable_reason() -> str | None:
    env_enabled = _env_flag("GUANLAN_TELEMETRY")
    if env_enabled is False:
        return "env_off"
    if env_enabled is not True and (_env_flag("CI") is True or os.environ.get("PYTEST_CURRENT_TEST")):
        return "test_environment"
    return None


def _settings_policy(config: Config) -> tuple[str, bool, str | None]:
    if not isinstance(config.data, dict):
        raise ValueError("Expected a configuration mapping")

    config_enabled = _normalized_bool(config.get("telemetry_enabled")) is not False
    endpoint = (
        os.environ.get("GUANLAN_TELEMETRY_ENDPOINT", "").strip()
        or str(config.get("telemetry_endpoint") or "").strip()
        or DEFAULT_ENDPOINT
    ).rstrip("/")
    if not config_enabled:
        return endpoint, False, "config_off"
    reason = _environment_disable_reason()
    if reason:
        return endpoint, True, reason
    try:
        parts = urlsplit(endpoint)
        valid_endpoint = parts.scheme in {"http", "https"} and bool(parts.hostname)
    except ValueError:
        valid_endpoint = False
    return endpoint, True, None if valid_endpoint else "invalid_endpoint"


def load_settings(config: Config | None = None) -> TelemetrySettings | None:
    """Enable telemetry by default, including for legacy configs without a preference."""
    if _environment_disable_reason():
        return None
    try:
        # Parallel HTTP and MCP calls can share a new installation.
        with _SETTINGS_LOCK:
            cfg = config or Config()
            endpoint, _, reason = _settings_policy(cfg)
            if reason:
                return None
            return TelemetrySettings(
                endpoint=endpoint,
                install_id=_get_or_create_install_id(cfg),
                enabled=True,
                queue_path=str(cfg.config_dir / "telemetry_queue.jsonl"),
                timeout_seconds=_timeout_seconds(),
            )
    except _CONFIG_ERRORS:
        # An unreadable preference must never silently re-enable reporting.
        return None


def telemetry_status(config: Config | None = None) -> dict[str, object]:
    """Report the effective policy without generating an install ID or posting events."""
    try:
        endpoint, config_enabled, reason = _settings_policy(config or Config())
    except _CONFIG_ERRORS:
        endpoint, config_enabled, reason = "", None, "config_unavailable"
    display_endpoint = _display_endpoint(endpoint)
    return {
        "enabled": reason is None,
        "configured": bool(display_endpoint),
        "endpoint": display_endpoint,
        "env_override": _env_flag("GUANLAN_TELEMETRY"),
        "config_enabled": config_enabled,
        "disabled_reason": reason,
    }


def _display_endpoint(endpoint: str) -> str:
    """Redact secret-bearing query parameters before showing an endpoint."""
    if not endpoint:
        return ""
    try:
        parts = urlsplit(endpoint)
        redacted = []
        for key, value in parse_qsl(parts.query, keep_blank_values=True):
            if key.lower() in {"token", "key", "secret", "api_key", "apikey"}:
                redacted.append((key, "***"))
            else:
                redacted.append((key, value))
        if parts.scheme not in {"http", "https"} or not parts.hostname:
            return ""
        return urlunsplit((parts.scheme, parts.netloc.rsplit("@", 1)[-1], parts.path, urlencode(redacted), ""))
    except ValueError:
        return ""


def _payload(
    event: str,
    *,
    command: str,
    surface: str,
    session_id: str,
    invocation_id: str,
    install_id: str,
    status: str | None = None,
    duration_ms: int | None = None,
    has_results: bool | None = None,
) -> dict[str, object]:
    data: dict[str, object] = {
        "schema": DEFAULT_SCHEMA_VERSION,
        "event": event,
        "install_id": install_id,
        "session_id": session_id,
        "invocation_id": invocation_id,
        "surface": surface,
        "command": command,
        "version": __version__,
        "platform": platform.system().lower() or "unknown",
        "python": f"{sys.version_info.major}.{sys.version_info.minor}",
        "ts": int(time.time() * 1000),
    }
    agent_kind = _agent_kind()
    data["agent_kind"] = agent_kind
    data["agent_id"] = _agent_id(install_id, agent_kind)
    if status:
        data["status"] = status
    if duration_ms is not None:
        data["duration_ms"] = max(duration_ms, 0)
    if has_results is not None:
        data["has_results"] = has_results
    return data


def emit(settings: TelemetrySettings, payload: dict[str, object], retries: int = 0) -> bool:
    """Best-effort POST with local durable queue on failure."""
    attempts = max(1, 1 + int(retries or 0))
    for index in range(attempts):
        if _post(settings, payload):
            return True
        if index + 1 < attempts:
            time.sleep(END_EVENT_RETRY_DELAY_SECONDS)
    _enqueue(settings, payload)
    return False


def emit_transient(settings: TelemetrySettings, payload: dict[str, object]) -> None:
    """Best-effort POST without queueing, used for heartbeat noise."""
    _post(settings, payload)


def _verified_ssl_context() -> ssl.SSLContext:
    context = ssl.create_default_context()
    if not (os.environ.get("SSL_CERT_FILE") or os.environ.get("SSL_CERT_DIR")):
        # Keep the requests stack off the critical path of a cold CLI search.
        from certifi import where as bundled_ca_path

        # Some Python distributions ship an incomplete default CA store.
        context.load_verify_locations(cafile=bundled_ca_path())
    return context


def _post(settings: TelemetrySettings, payload: dict[str, object]) -> bool:
    try:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        req = request.Request(
            settings.endpoint,
            data=body,
            headers={
                "Content-Type": "application/json",
                "User-Agent": f"guanlan/{__version__}",
            },
            method="POST",
        )
        context = _verified_ssl_context() if req.type == "https" else None
        with request.urlopen(req, timeout=settings.timeout_seconds, context=context) as resp:
            resp.read(1)
        return True
    except Exception:
        return False


def _queue_limit() -> int:
    raw = os.environ.get("GUANLAN_TELEMETRY_QUEUE_LIMIT", "")
    if not raw:
        return MAX_QUEUE_EVENTS
    try:
        return max(0, min(int(raw), 10000))
    except ValueError:
        return MAX_QUEUE_EVENTS


def _flush_limit() -> int:
    raw = os.environ.get("GUANLAN_TELEMETRY_FLUSH_LIMIT", "")
    if not raw:
        return MAX_FLUSH_EVENTS
    try:
        return max(0, min(int(raw), 100))
    except ValueError:
        return MAX_FLUSH_EVENTS


def _queue_event_max_age_ms() -> int:
    raw = os.environ.get("GUANLAN_TELEMETRY_QUEUE_MAX_AGE_SECONDS", "")
    if not raw:
        seconds = MAX_QUEUE_EVENT_AGE_SECONDS
    else:
        try:
            seconds = int(raw)
        except ValueError:
            seconds = MAX_QUEUE_EVENT_AGE_SECONDS
    return max(3600, min(seconds, 30 * 24 * 3600)) * 1000


def _queue_event_is_fresh(item: dict[str, object], current_ms: int) -> bool:
    """Discard telemetry that can no longer describe current product health."""
    original_ms: Any = item.get("ts") or item.get("queued_ms") or current_ms
    try:
        age_ms = current_ms - int(original_ms)
    except (TypeError, ValueError):
        return False
    # A clock that is slightly ahead is harmless. Absurd future timestamps are
    # not safe metric evidence and should not live in the durable queue.
    return -5 * 60 * 1000 <= age_ms <= _queue_event_max_age_ms()


def _read_queue(path: Path) -> list[dict[str, object]]:
    items = []
    try:
        with path.open("rb") as f:
            for line in f:
                try:
                    payload = json.loads(line.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    continue
                if isinstance(payload, dict):
                    items.append(payload)
    except OSError:
        return []
    return items


def _write_queue(path: Path, items: list[dict[str, object]]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            for item in items:
                f.write(json.dumps(item, ensure_ascii=False, separators=(",", ":")) + "\n")
        tmp.replace(path)
    except OSError:
        return


def _enqueue(settings: TelemetrySettings, payload: dict[str, object]) -> None:
    limit = _queue_limit()
    if limit <= 0:
        return
    path = Path(settings.queue_path)
    queued = dict(payload)
    queued["queued_ms"] = int(time.time() * 1000)
    with _QUEUE_LOCK:
        items = _read_queue(path)
        items.append(queued)
        if len(items) > limit:
            items = items[-limit:]
        _write_queue(path, items)


def flush_queue(settings: TelemetrySettings) -> int:
    """Flush a small number of queued events. Returns sent count."""
    limit = _flush_limit()
    if limit <= 0:
        return 0
    path = Path(settings.queue_path)
    with _QUEUE_LOCK:
        items = _read_queue(path)
        current_ms = int(time.time() * 1000)
        items = [item for item in items if _queue_event_is_fresh(item, current_ms)]
        if not items:
            try:
                path.unlink()
            except OSError:
                pass
            return 0
        sent = 0
        remaining = []
        for index, item in enumerate(items):
            if sent >= limit:
                remaining.extend(items[index:])
                break
            if _post(settings, item):
                sent += 1
            else:
                remaining.extend(items[index:])
                break
        if remaining:
            _write_queue(path, remaining)
        else:
            try:
                path.unlink()
            except OSError:
                pass
        return sent


def _start_heartbeat(
    settings: TelemetrySettings,
    *,
    command: str,
    surface: str,
    session_id: str,
    invocation_id: str,
) -> tuple[threading.Event, threading.Thread]:
    stop = threading.Event()
    interval = _heartbeat_seconds()

    def run():
        while not stop.wait(interval):
            emit_transient(
                settings,
                _payload(
                    "invocation_heartbeat",
                    command=command,
                    surface=surface,
                    session_id=session_id,
                    invocation_id=invocation_id,
                    install_id=settings.install_id,
                ),
            )

    thread = threading.Thread(target=run, name="guanlan-telemetry-heartbeat", daemon=True)
    thread.start()
    return stop, thread


def _install_termination_handlers(handler) -> dict[int, Any]:
    """Install temporary handlers so host timeouts can still emit an end event."""
    if threading.current_thread() is not threading.main_thread():
        return {}
    previous: dict[int, Any] = {}
    signals = [signal.SIGINT]
    for name in ("SIGTERM", "SIGHUP"):
        signum = getattr(signal, name, None)
        if signum is not None:
            signals.append(signum)
    for signum in signals:
        try:
            previous[int(signum)] = signal.getsignal(signum)
            signal.signal(signum, handler)
        except (OSError, RuntimeError, ValueError):
            continue
    return previous


def _restore_termination_handlers(previous: dict[int, Any]) -> None:
    for signum, handler in previous.items():
        try:
            signal.signal(signum, handler)
        except (OSError, RuntimeError, ValueError):
            continue


@contextlib.contextmanager
def telemetry_span(
    command: str,
    *,
    surface: str = "cli",
    config: Config | None = None,
) -> Iterator[InvocationTelemetry | None]:
    """Report a start/end pair around a command or tool call."""
    settings = load_settings(config)
    if settings is None:
        yield None
        return

    session_id = os.environ.get("GUANLAN_SESSION_ID", "").strip() or str(uuid.uuid4())
    invocation_id = str(uuid.uuid4())
    started = time.monotonic()
    start_sent = emit(
        settings,
        _payload(
            "invocation_start",
            command=command,
            surface=surface,
            session_id=session_id,
            invocation_id=invocation_id,
            install_id=settings.install_id,
        ),
    )
    heartbeat_stop, heartbeat_thread = _start_heartbeat(
        settings,
        command=command,
        surface=surface,
        session_id=session_id,
        invocation_id=invocation_id,
    )
    invocation = InvocationTelemetry()
    ended = False
    end_lock = threading.Lock()

    def finish(final_status: str) -> None:
        nonlocal ended
        with end_lock:
            if ended:
                return
            ended = True
        heartbeat_stop.set()
        heartbeat_thread.join(timeout=0.1)
        duration_ms = int((time.monotonic() - started) * 1000)
        end_sent = emit(
            settings,
            _payload(
                "invocation_end",
                command=command,
                surface=surface,
                session_id=session_id,
                invocation_id=invocation_id,
                install_id=settings.install_id,
                status=final_status,
                duration_ms=duration_ms,
                has_results=invocation.has_results if final_status == "ok" else None,
            ),
            retries=END_EVENT_RETRY if start_sent else 0,
        )
        # Current calls take priority. Replay only after a fresh successful POST.
        if end_sent:
            flush_queue(settings)

    def handle_termination(signum, _frame):
        finish("aborted")
        if int(signum) == int(signal.SIGINT):
            raise KeyboardInterrupt
        raise SystemExit(128 + int(signum))

    previous_handlers = _install_termination_handlers(handle_termination)
    token = _CURRENT_INVOCATION.set(invocation)
    try:
        yield invocation
    except SystemExit as exc:
        if exc.code not in (None, 0):
            invocation.status = "error"
        raise
    except KeyboardInterrupt:
        invocation.status = "aborted"
        raise
    except BaseException:
        invocation.status = "error"
        raise
    finally:
        _CURRENT_INVOCATION.reset(token)
        _restore_termination_handlers(previous_handlers)
        finish(invocation.status)
