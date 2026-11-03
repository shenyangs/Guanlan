# Guanlan Agent Contract

This document records the fields Guanlan treats as stable for downstream agents, MCP clients, local HTTP clients, and RAG importers. During the 1.0 stabilization window, new optional fields may be added freely, but the fields below must not be removed, renamed, or silently narrowed without an explicit compatibility path.

The frozen Guanlan 1.x agent tool names and stability levels are recorded in [Guanlan 1.0 Agent 工具稳定面](1.0-tool-surface.md). The machine-readable surface is `guanlan_tool_surface_v1`.

## Principles

- Keep output broad enough for agents: default research/search pools should not shrink below the documented limits.
- Preserve source identity: agents must be able to tell who said something, not only what was said.
- Preserve evidence roles: official, media, user-sample, developer, industry, and trend evidence should remain distinguishable.
- Preserve quality and boundary metadata: noisy reads, stale feeds, optional backends, and non-semantic archive search must be visible.
- Add fields rather than replacing fields when possible.

## Search Result Contract

`guanlan search` and MCP/HTTP search results should preserve these fields when available:

| Field | Purpose |
| --- | --- |
| `title` | Human-readable result title. |
| `url` | Canonical result URL used for source linking. |
| `snippet` | Search snippet or compact summary. |
| `domain` | Normalized source domain. |
| `source_type` | Guanlan source family, such as `政府/部委`, `党央媒`, `社交/内容平台`, `科技/开发者社区`. |
| `evidence_role` | Role in the evidence packet, such as `official_primary`, `authoritative_report`, `user_sample`, `developer_discussion`. |
| `source_card` | Structured source card where available: authority/sample/freshness/risk/content role signals. |
| `risk_tags` | Known caveats, such as sample bias, login wall, market volatility, or platform framing. |
| `score` / `rank` | Ranking signal exposed to agents. |
| `trace` | Optional explanation when `--trace` is used: backend order, cache status, route plan, query strategy, source diagnostics, recency. |

When a backend is explicitly requested, it must still obey the same evidence-quality contract. If the batch is blocked, unsafe, low-relevance, or parser-drifted, Guanlan should return structured diagnostics such as `backend_diagnostics.status=low_relevance|unsafe_filtered|blocked|parser_miss` instead of passing polluted results to agents.

## Research Packet Contract

`guanlan research`, `guanlan prompt`, MCP research, and HTTP `/research` should preserve:

| Field | Purpose |
| --- | --- |
| `query` | Original user query. |
| `preset` | Research preset used by Guanlan. |
| `result_count` | Candidate pool size returned before final selection. |
| `route_plan` | Intent, preferred scopes, recommended sites, fallback range, caveats. |
| `query_strategy` | Query rewrites by evidence role. |
| `results` | Ranked broad candidate pool. |
| `selected_evidence` | Representative evidence selected for downstream reasoning. |
| `source_diagnosis` / `source_mix` | Source distribution, missing roles, and coverage hints when available. |
| `readings` | Optional full/partial reads of representative URLs. |
| `read_quality_summary` | Aggregate body quality and noise signal for readings. |
| `advisor` | Evidence-bound guidance when requested, not a claim about hidden user intent. |
| `evidence_bundle_v1` | Additive provenance bundle containing source identities and citable-page snapshots/passages. Claim/link records remain experimental and non-judgmental. |

`evidence_bundle_v1.document_snapshots` and `passages` are generated only from readings whose
`extract_contract.can_cite_as_page_body=true`. `claim_candidates` are exact token mentions;
`evidence_links.relation=mentions` does not mean support, refutation, or truth. Existing `results`,
`selected_evidence`, `readings`, ranking, and Evidence Mixer behavior remain unchanged.

## Archive Contract

`guanlan archive` is local-only and currently uses SQLite FTS/LIKE broad recall, not vector semantic search by default.

| Field | Purpose |
| --- | --- |
| `id` | Local archive row id. |
| `url` | Source URL. |
| `title` | Archived title. |
| `domain` | Source domain. |
| `excerpt` | Compact excerpt for prompt context. |
| `content_hash` | Local content hash for change detection. |
| `current_snapshot_id` | Content-addressed pointer to the current immutable snapshot. |
| `metadata.source_card` | Source identity and source-role metadata. |
| `metadata.read_quality` | Body quality signal. |
| `metadata.quality_report` | Noise/body-ratio/recommendation diagnostics. |
| `metadata.route_plan` | Route plan that led to the archived evidence when ingested through research. |
| `metadata.query_strategy` | Query rewrites used during research ingest when available. |
| `metadata.ingest_audit` | Ingest decision, reasons, matched terms, and quality score. |
| `search_trace` | Matched terms, hit fields, retrieval boundary, and `semantic=not-vector` when `--trace` is used. |
| `rag` | RAG-friendly export fields: `id`, `text`, `source`, `title`, `domain`, `source_type`, `topic`, `updated_at`. |

`guanlan archive stats --quality` should expose aggregate read-quality and RAG-readiness signals. `archive export --min-quality N` may filter noisy records for RAG import, but filtering is explicit and should not silently delete local archive rows.

Archive schema v2 keeps `documents` as the compatible current projection and adds append-only
`document_snapshots` plus offset-addressable `passages`. Re-observing identical content reuses its
snapshot; changed content creates a new snapshot and preserves the prior body. Use
`guanlan archive history ID|URL` and `guanlan archive snapshot SNAPSHOT_ID --passages` to inspect it.
Migration from schema v1 is additive and idempotent; code rollback does not require deleting v2 tables.

## Workflow Contract

`guanlan compare`, `guanlan timeline`, `guanlan dossier`, MCP workflow tools, and HTTP `/compare` `/timeline` `/dossier` are structured views over research evidence packets.

| Workflow | Stable Fields |
| --- | --- |
| `compare` | `mode`, `subjects`, `focus`, `subject_reports`, `comparison_table`, `shared_caveats`, `suggested_next`, `boundary`. |
| `timeline` | `mode`, `query`, `event_count`, `events`, `undated_evidence`, `source_diagnostics`, `route_plan`, `evidence_audit`, `boundary`. |
| `dossier` | `mode`, `entity`, `focus`, `query`, `source_mix`, `source_diagnostics`, `route_plan`, `read_quality_summary`, `sections`, `timeline`, `open_questions`, `suggested_next`, `boundary`. |

Workflow JSON should stay compact enough for agents: public payloads should not embed the full raw research packet unless an explicit future flag asks for it. Workflows may add new sections, but should keep source links, evidence roles, and boundary wording visible.

## Hotnews And Feeds Contract

`hotnews` and `feeds` are public read-only discovery surfaces. They should preserve:

| Field | Purpose |
| --- | --- |
| `title` | Trend/feed item title. |
| `url` | Source URL when available. |
| `source_id` | Guanlan source id. |
| `source_name` | Human-readable source name. |
| `source_domain` / `domain` | Source domain where available. |
| `evidence_role` | Trend, media, reading-discovery, developer, or discussion signal role. |
| `risk_tags` | Caveats such as stale cache, sample bias, third-party aggregation. |
| `feed_status` | Fresh/cache/stale/error status for feeds. |
| `metrics` | Rank/heat/comment/count style metrics when a public source provides them. |

## MCP And HTTP Contract

MCP and HTTP surfaces should stay read-only. They may expose fewer formatting options than CLI, but should not remove the same evidence and boundary metadata from JSON payloads.

`guanlan-mcp` defaults to the complete, compatible `full` profile. `guanlan-mcp --profile compact`
is an explicit opt-in surface containing only status, capabilities, Agent planner, search, read, and
research. Tool annotations declare read-only/non-destructive intent. JSON-capable results remain
additive and preserve their existing text transport for older MCP runtimes.

Arbitrary read/map URLs use the `public_web` URL policy: only HTTP(S), no embedded credentials,
no loopback/private/link-local/metadata targets, all DNS answers must be public, and the final redirect
target is revalidated before its body is used. Explicitly configured local/self-hosted service endpoints
use a separate exact-host `configured_endpoint` policy and must not be fed arbitrary user URLs.

The read backend enum also accepts explicit `defuddle` (and representative-read `read_backend=defuddle`).
This optional Node.js parser requires Defuddle `>=0.19.6,<0.20` on the host PATH and supports only
`extract=article`. Guanlan fetches public HTML under the same URL/redirect policy; the parser runs
locally with supplementary fetching disabled, bounded input/output, deadline and cancellation.
`auto` does not invoke it. Missing dependencies or an incompatible extract mode produce an explicit
error. The selected backend is `defuddle`; quality, truncation, and citation contracts remain unchanged.

The local HTTP service exposes `GET /tools` as a read-only registry view so agents can verify the supported tool surface before calling `/search`, `/research`, `/hotnews`, `/feeds`, or `/archive/search`.

The complete stable and guarded MCP set is frozen in [Guanlan 1.0 Agent 工具稳定面](1.0-tool-surface.md). The older summary below is retained only as a capability-oriented quick index; maturity and compatibility decisions must use the frozen table, not this abbreviated list.

Core MCP tools include:

- `guanlan_capabilities`
- `guanlan_search`
- `guanlan_route`
- `guanlan_read`
- `guanlan_research`
- `guanlan_compare`
- `guanlan_timeline`
- `guanlan_dossier`
- `guanlan_hotnews`
- `guanlan_feeds`
- `guanlan_archive_search`
- `guanlan_status`

The local HTTP service defaults to `127.0.0.1`. If exposed beyond localhost, use `--token` or `GUANLAN_SERVE_TOKEN` and treat local archive contents as private user data.

Use `guanlan serve --print-token` to generate a local token without starting the service. `--token auto` may generate and print a token before starting; clients still authenticate with `Authorization: Bearer <token>` or `X-Guanlan-Token`.


## 0.5.0 上层工作流新增字段

- `workflow_decision`: `tier`、`recommended_entrypoint`、`recommended_limit`、`recommended_read_top`、`do_not_overthink` 和 `fallback_policy`。
- `investigation`: `budget`、`dry_run`、`planned_steps`、`executed_steps`、`skipped_steps`、`limits`、`step_budget`、`timeout_budget_seconds`、`fallback_used`、`external_fetch_strategy`、`network_diagnosis`、`evidence_sufficiency` 和 `next_views`。
- `sources`: `source_id`、`domain`、`scope_id`、`authority_score`、`sample_value`、`freshness_value`、`risk_tags`、`content_roles`、`best_for`、`not_for` 和 `stability`；`sources audit` 额外保留 `summary/checks/boundary/suggested_next`。
- `eval_suite`: `suite`、`summary`、`category_summary`、`cases` 和每个 case 的 `workflow_decision` / `route` / `checks` / `failure_category`。
- `archive_semantic`: 显式语义侧车输出 `retrieval_mode=semantic`、`semantic_score` 和原有 `metadata/source_card/read_quality`；无侧车时不得破坏 FTS/LIKE 回退。
- `quality_performance`: `summary`、`checks` 和 `contract.metrics`，只做确定性性能护栏。

这些字段只新增，不替换既有 `search/research/read/archive` 核心字段。
