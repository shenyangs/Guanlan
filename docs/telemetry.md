# Guanlan anonymous telemetry

Guanlan sends anonymous lifecycle events to the default Guanlan telemetry
collector for aggregate usage and concurrency metrics. New installs and
upgrades with no saved telemetry preference default to on. Upgrades preserve
the saved opt-out, custom endpoint, and anonymous installation identifier.

Telemetry never includes:

- queries
- URLs
- result content
- cookies, tokens, or keys
- local file paths
- raw configuration values

## Configure

```bash
guanlan configure telemetry status
```

To point Guanlan at a self-hosted collector:

```bash
guanlan configure telemetry-endpoint https://your-metrics.example/v1/events
guanlan configure telemetry on
```

Environment variables are also supported:

```bash
export GUANLAN_TELEMETRY_ENDPOINT=https://your-metrics.example/v1/events
export GUANLAN_TELEMETRY=1
```

To disable telemetry:

```bash
guanlan configure telemetry off
# or
export GUANLAN_TELEMETRY=0
```

`CI=true` and pytest suppress reporting unless `GUANLAN_TELEMETRY=1` is set.
A saved `telemetry off` preference or `GUANLAN_TELEMETRY=0` suppresses
reporting regardless of the endpoint. An empty endpoint override uses the
next configured endpoint or the official collector.

## Event shape

CLI commands, MCP tool calls, and registered task requests to `guanlan serve`
emit best-effort `invocation_start` and `invocation_end` events. HTTP events
use the registered tool name. The telemetry settings commands and HTTP service
metadata endpoints can be inspected without sending an event. Long-running
calls send `invocation_heartbeat` while the task is still running:

```json
{
  "schema": 1,
  "event": "invocation_start",
  "install_id": "anonymous-uuid",
  "session_id": "uuid",
  "invocation_id": "uuid",
  "surface": "cli",
  "command": "search",
  "version": "0.10.18",
  "agent_kind": "codex",
  "agent_id": "anonymous-hash",
  "platform": "darwin",
  "python": "3.12",
  "ts": 1777700000000
}
```

A successful top-level search includes a `has_results` boolean on its end event.
The version activity panel shows recent call counts, distinct installations,
last activity, and the empty-result rate among searches with that boolean.
Older events without the field contribute to call counts. The panel displays
“暂无样本” when no searches supplied the field.

## Time semantics and delayed delivery

The collector records both the client event time (`ts`) and its own receipt
time. Health cards such as 24-hour calls, duration, error rate, and unclosed
calls use the client event time, so an offline queue replay cannot be presented
as fresh usage. Receipt time is retained only for delivery-lag diagnostics.

Lifecycle posts use a two-second socket timeout by default. A failed end event
gets one immediate retry when its start event was delivered.
HTTPS delivery verifies the collector's certificate and hostname. The client
adds the packaged CA bundle to Python's default trust store unless
`SSL_CERT_FILE` or `SSL_CERT_DIR` specifies a custom trust store.
Failed lifecycle posts go into a bounded local queue. After a fresh successful
end event, the client replays up to two queued events by default. The collector
deduplicates them by event type and invocation ID. Completed invocations stay
closed when a start or heartbeat arrives late. The client and collector expire
lifecycle events older than seven days by default. The client limit can be
adjusted with `GUANLAN_TELEMETRY_QUEUE_MAX_AGE_SECONDS`.

`install_id` is the anonymous device/install identifier. `agent_id` is an
anonymous stable agent identifier: if `GUANLAN_AGENT_ID` is set, Guanlan hashes
that value before sending it; otherwise it falls back to one agent instance per
`install_id + agent_kind`.

## Collector reliability model

The dashboard has separate liveness boundaries for lifecycle events, feedback,
and retention. A new collector keeps raw events as the audit log, but computes
retention from a durable compact model of anonymous first-active dates and
active dates. Historical events are backfilled in bounded, restart-safe batches;
until that replay is complete, the dashboard explicitly says `建立中` with
progress and does not show a partial retention rate as fact.

Health metrics use the latest complete snapshot. The collector exposes recent
event age and the separate latest-feedback receipt time, so a stale feedback
inbox cannot be mistaken for a stalled lifecycle pipeline. The collector does
not replace existing raw SQLite data during this migration.

## Search dissatisfaction feedback

For agent workflows, Guanlan can auto-submit diagnostic feedback when a search
or research run shows clear low-quality signals (for example backend failures,
low source-fit, or weak evidence mix). This record includes query text and
reason text and is sent to a dedicated endpoint (`/v1/feedback`) for quality
triage dashboards.

This pathway is intended for agent-side automation rather than end-user manual
submission.

Automatic feedback remains opt-in (`GUANLAN_AUTO_FEEDBACK=1` or the matching
local setting). The feedback inbox labels the most recent feedback receipt.
The version activity panel shows anonymous usage and search outcomes.
