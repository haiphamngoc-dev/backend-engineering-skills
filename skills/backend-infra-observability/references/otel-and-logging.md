# OpenTelemetry, RED/USE Metrics, SLOs & Logging — Reference

Load when instrumenting services, configuring OTel Collectors, or designing dashboards/alerts.

## 1. Metric Frameworks

| Framework | Scope | Signals |
| --- | --- | --- |
| **RED** | Every service / endpoint | **R**ate (req/s), **E**rrors (5xx / failed %), **D**uration (histogram) |
| **USE** | Every resource (CPU, RAM, disk, DB pool, queue) | **U**tilization (%), **S**aturation (wait/queue depth), **E**rrors |
| **Golden Signals** | User-facing service health (Google SRE) | Latency, Traffic, Errors, Saturation |

## 2. Histogram & Cardinality Rules

- **Never average `p99` across pods.** Export histograms (e.g. OTel explicit bucket or
  exponential/native histograms) and compute `histogram_quantile(0.99, sum by (le, route) (rate(...[5m])))`.
- **Bounded labels only:** `service`, `env`, `http.route` (`/orders/{id}`), `http.response.status_code`,
  `error.type`. **Never** `user_id`, `tenant_id` (if thousands of tenants), `order_id`, or raw URL.
- Split latency histograms by outcome (`status_class=2xx` vs `5xx`) so fast-failing `500`s
  do not mask slow `200`s.

## 3. SLI / SLO & Multi-Window Burn-Rate Alerts

Example SLO: **99.9% of valid requests succeed (`!5xx`) with latency < 300ms over 30 days.**

- Error budget = `0.1%` (`0.001`).
- **Burn rate = 1.0** means the 30-day budget will be exhausted in exactly 30 days.
- **Fast burn (page immediately):** burn rate ≥ 14.4× over **both** `1h` and `5m` windows
  (consumes 2% of monthly budget in 1 hour; short window ensures it is still happening now).
- **Slow burn (create ticket):** burn rate ≥ 3× over `6h` and `30m` windows.
- Every paging alert must include: **what is broken (symptom)**, **runbook URL**, and
  **dashboard link**.

## 4. Tail-Based Sampling Architecture (OTel Collector)

```text
[App SDKs (OTLP)]
       │
       ▼
[Tier 1: Gateway Collector]  -- loadbalancing exporter (routing_key: traceID)
       │                        (ensures ALL spans of a trace land on the same Tier 2 node)
       ▼
[Tier 2: Tail-Sampling Collector]
       │  processor: tail_sampling (decision_wait: 10s, num_traces: 100000)
       │    - policy 1: status_code == ERROR        -> 100%
       │    - policy 2: latency > 500ms (p99)       -> 100%
       │    - policy 3: probabilistic baseline      -> 2%
       ▼
[Trace Backend: Tempo / Jaeger / Datadog]
```

**Sizing Tier 2:** memory ≈ `spans_per_sec × decision_wait_sec × avg_span_bytes × safety_factor(2)`.
Without Tier 1 `loadbalancing` exporter, multi-collector deployments split traces and make
wrong sampling decisions.

## 5. Structured JSON Log Schema & Audit Separation

Operational log entry (to `stdout`):

```json
{
  "timestamp": "2026-12-01T16:20:00.123Z",
  "level": "ERROR",
  "service": "payment-api",
  "env": "prod",
  "version": "1.14.2",
  "trace_id": "4bf92f3577b34da6a3ce929d0e0e4736",
  "span_id": "00f067aa0ba902b7",
  "event": "payment.gateway.timeout",
  "duration_ms": 2004,
  "provider": "stripe",
  "error_type": "TimeoutError"
}
```

- **Operational logs:** `WARN`/`ERROR` 100%; `INFO` health/static/high-volume 200s sampled
  deterministically by `trace_id` so the whole request trace is kept or dropped together.
- **Audit logs:** separate stream/table (`audit_events` written in-tx or via outbox, or
  dedicated WORM sink). **0% sampling.** Fields: `actor_id`, `actor_ip`, `action`,
  `resource_type`, `resource_id`, `outcome`, `timestamp`, `trace_id`.
- **PII protection:** explicit allowlist of logged fields + regex/key redactor for
  `password`, `authorization`, `cookie`, `token`, `secret`, `ssn`, `card_number`.
