---
name: backend-infra-observability
description: >-
  Use when configuring load balancing (L4/L7, gRPC/HTTP2, algorithms, sticky sessions,
  graceful shutdown, health/liveness/readiness probes), designing structured JSON logging
  (trace_id correlation, PII redaction, audit log separation, log sampling), or setting up
  OpenTelemetry observability (RED/USE/Golden Signals, histograms, SLI/SLO burn-rate alerts,
  tail-based sampling). Triggers on Kubernetes probes, SIGTERM handling, logging middleware,
  metrics/tracing instrumentation, dashboard/alert design, and production incident triage.
---

# Backend Infrastructure & Observability

## Core Directives

### 1. Stateless services & load balancing

- No per-instance in-memory sessions or local-disk state; externalize to Redis/DB so any
  instance can serve any request. Avoid sticky sessions.
- Choose L4 vs L7 deliberately:
  - L4 balances **connections**, not requests — **gRPC / HTTP/2** multiplexes many requests
    onto one long-lived connection and will skew badly behind L4. Use L7 (HTTP/2-aware),
    client-side LB, or a service mesh.
- Routing: Round Robin assumes equal request cost; prefer **Least Connections** or
  **Power of Two Choices (P2C)** when latency varies (P2C avoids herding across multiple LBs).
  Consistent hashing when local cache locality matters.
- LB itself must be redundant (multi-AZ / Anycast) — no SPOF.
- Trust `X-Forwarded-For` / `X-Forwarded-Proto` **only** from trusted LB hops; first hop
  overwrites rather than appends.
- Details: [load-balancing-and-health.md](references/load-balancing-and-health.md).

### 2. Health checks & graceful shutdown

- Separate probes:
  - `/health/live` (liveness): process is alive and not deadlocked. **Never check DB/Redis
    here** — transient DB blips would trigger cascading pod restarts.
  - `/health/ready` (readiness): app is initialized and ready for traffic. Be cautious
    gating readiness on shared dependencies (DB): if DB flickers, *all* pods become unready
    at once and disappear from the LB. Prefer failing DB-dependent endpoints cleanly while
    staying ready, or gate only on per-instance prerequisites.
  - `startupProbe` for slow-booting apps.
- **Graceful shutdown** on `SIGTERM`: mark unready → wait `preStop` / drain window for LB
  endpoints to update → finish in-flight requests (bounded) → flush async logs/OTel batches →
  close DB pools and queue consumers → exit. Missing drain causes `502` spikes on every deploy.

### 3. Structured logging & audit separation

- Emit single-line **JSON** to `stdout`/`stderr` (containerized) using standardized fields:
  `timestamp` (UTC ISO-8601), `level`, `service`, `env`, `version`, `trace_id`, `span_id`,
  `event`, `duration_ms`.
- Propagate W3C `traceparent` / `X-Request-ID` across HTTP, gRPC, and message headers; logger
  injects `trace_id` automatically.
- Log each exception **once** at the boundary where it is handled, with stack trace — not at
  every layer as it bubbles up.
- **Protect sensitive data**: never log full request bodies or raw entities (use explicit
  field allowlists) as primary defense, plus automated redaction in the logger/collector
  pipeline. Apply retention and access controls to logs.
- **Separate audit logs** from operational logs: audit logs (who did what, when, to what
  resource) are **never sampled**, stored append-only (WORM/DB+outbox), and retained per
  compliance.
- Operational log cost control: keep 100% of `WARN`/`ERROR`; sample `INFO` on high-volume
  success paths **keyed by `trace_id`** so all logs of a sampled request stay intact.
  Async appenders reduce latency but can drop logs on crash — configure overflow policy and
  flush on shutdown.

### 4. Observability: metrics, traces, logs, and SLOs

- Value comes from **correlation**: metrics alert (exemplars) → trace pinpoints the slow
  span → logs with the same `trace_id` explain why.
- Use the three metric frameworks properly (do not conflate them):
  - **RED** (per service/endpoint): **R**ate, **E**rrors, **D**uration.
  - **USE** (per resource — CPU, RAM, disk, pool, queue): **U**tilization, **S**aturation, **E**rrors.
  - **Four Golden Signals** (SRE): Latency, Traffic, Errors, Saturation (≈ RED + Saturation).
- **Latency**: measure with **histograms** (`p50`, `p95`, `p99`), never averages, and **never
  average `p99` across instances** (aggregate histograms first). Split success vs error latency.
- **Cardinality discipline**: never put `user_id`, `order_id`, or raw URLs in metric labels —
  use route templates (`/orders/{id}`). High-cardinality attributes belong on spans and logs.
- **SLI / SLO & burn-rate alerting**: page on **user-facing symptoms** (error budget burn
  rate over multi-window alerts), not raw CPU/RAM. Every paging alert must be actionable and
  link to a runbook.
- **OpenTelemetry (OTel)**: instrument with OTel SDKs + OTel Collector (OTLP) and semantic
  conventions so storage backends remain swappable.
- **Tail-based sampling**: retains 100% of error and slow (`> p99`) traces while sampling
  healthy baseline traffic (e.g. 1–5%). **Requires `loadbalancing` exporter in front of the
  tail-sampling Collector tier** so all spans of a `trace_id` land on the same Collector;
  budget Collector memory for `decision_wait`.
- Details & Collector config: [otel-and-logging.md](references/otel-and-logging.md).

## Workflows

### Production readiness / service instrumentation review

1. **Stateless & LB**: verify no local session state; check L4/L7 fit (especially gRPC/HTTP2).
2. **Probes & Shutdown**: verify `/health/live`, `/health/ready`, `startupProbe`, and
   `SIGTERM` drain sequence (no `502` on rolling deploy).
3. **Logging**: verify JSON format, `trace_id` injection, no raw body dumps, redaction rules,
   and audit log separation (never sampled).
4. **Metrics**: verify RED per endpoint, USE for pools/queues, histograms (no averaged p99),
   and bounded label cardinality.
5. **Tracing**: verify W3C `traceparent` propagation (HTTP + queues) and sampling topology.
6. **Alerting**: verify SLOs exist and alerts page on burn rate / user symptoms with runbooks.

### Incident triage workflow (high latency or error spike)

1. Check **Golden Signals / RED** by endpoint to isolate scope (all endpoints vs one,
   read vs write, errors vs latency).
2. Check **Saturation** (DB pool wait, consumer lag, thread pool queue, CPU throttling) and
   downstream dependency dashboards.
3. Jump from metric spike (exemplar) to **Trace** to find which span (app, DB, downstream)
   consumes the time or fails.
4. Filter **Logs** by `trace_id` for error context; check recent deploys/config changes.

## Hand-offs

- Slow DB queries or pool sizing → `backend-data-architect`
- Missing timeouts, retry storms, DLQ growth → `backend-resilience-engineer`
- Auth failures, rate-limit tuning, PII exposure in API responses → `backend-security-guard`
