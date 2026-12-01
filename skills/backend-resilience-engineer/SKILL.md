---
name: backend-resilience-engineer
description: >-
  Use when integrating third-party or internal remote services (HTTP, gRPC, payment gateways,
  webhooks), configuring timeouts and deadlines, adding retries/backoff/circuit breakers/bulkheads,
  designing idempotent APIs (Idempotency-Key, duplicate requests, double charges), or building
  message-queue producers/consumers (Kafka, RabbitMQ, SQS, DLQ, ordering, at-least-once).
  Triggers on HTTP client code, "add retry", "requests hang", "duplicate orders/charges",
  background workers, and event-driven designs.
---

# Backend Distributed Resilience Engineer

Treat timeouts, retries, idempotency, and queues as one system: **timeouts create unknown outcomes → retries resolve them →
idempotency makes retries safe → queues move work off the request path with at-least-once
delivery that again requires idempotency.**

## Core Directives

### 1. Every remote call has explicit time limits

- No library defaults (many are infinite). Configure separately: connect timeout
  (≈0.5–2s intra-DC), read/idle timeout, and an **overall deadline** that also bounds retries.
- Derive values from measured downstream latency (p99/p99.9 + margin), not guesses.
- **Propagate the remaining deadline** downstream (gRPC deadlines natively; for HTTP a
  custom header such as `X-Request-Deadline` plus in-process context). Cancel in-flight work
  when the deadline passes.
- Outer layers must have longer timeouts than inner layers (gateway > service > DB statement).
- A timed-out **write** has an **unknown outcome**. Never report it as failed and never
  blindly re-execute: query status by ID or retry with the same idempotency key.

### 2. Retries are opt-in, bounded, and jittered

- Retry only if **both**: the error is transient (connect errors, timeouts, `502/503/504`,
  `429` honoring `Retry-After`, `408`, DB `40001`/deadlock) **and** the operation is safe to repeat
  (reads, naturally idempotent writes, or writes carrying an idempotency key).
- Never retry `400/401/403/404/409/422` or validation/business errors. Treat generic `500`
  case by case.
- Exponential backoff with **full jitter**: `sleep = random(0, min(cap, base × 2^attempt))`;
  2–3 retries typical; total time within the overall deadline.
- **Retry at one layer only** (usually closest to the failure or at the edge) and cap with a
  **retry budget** (e.g. retries ≤ 10% of successful requests) to prevent multiplicative storms.
- Circuit breaker per dependency (Closed → Open → Half-Open with probe requests), bulkheads
  (separate pools/concurrency limits per dependency), explicit fallbacks only where
  correctness allows (never silent fallback for payments).
- Overload protection: concurrency limits / load shedding returning `503` early.
- Details and config examples: [timeouts-and-retries.md](references/timeouts-and-retries.md).

### 3. Idempotency for every non-idempotent mutation that may be retried

- Prefer **natural idempotency** first: set-style updates, `PUT`, `UNIQUE` business keys
  (`UNIQUE(order_id)` on payments).
- Otherwise `Idempotency-Key` header (client-generated unique value, e.g. UUIDv4/UUIDv7);
  client **reuses the key on retry**, new key per new intent.
- Key scope = principal (`tenant_id`/`user_id`) + endpoint + key.
- Claim the key **atomically** (`INSERT ... ON CONFLICT DO NOTHING` or Redis `SET NX PX`);
  concurrent duplicate in flight ⇒ `409 Conflict` (or wait briefly for the first result).
- Store a hash of the normalized request; same key + different payload ⇒ `422`.
- Persist key record and business effect **in the same DB transaction**; for external side
  effects, forward the key to the provider and use recovery points + reconciliation for keys
  stuck in `PROCESSING`.
- Replay the stored response of the first completed attempt (including business `4xx`);
  define and document what happens on pre-effect system errors.
- Retention (TTL/cleanup) longer than the client's maximum retry window (e.g. 24h).
- State machine and schema: [idempotency-state-machine.md](references/idempotency-state-machine.md).

### 4. Queues: at-least-once by design

- Producer publishes reliably — via **transactional outbox** when tied to a DB change
  (see `backend-data-architect`). Respond `202 Accepted` + status resource for async work.
- Consumer `ACK`/commits offset **only after** durable processing. Every consumer is
  **idempotent** (dedupe table keyed by message/event ID written in the same transaction as
  the effect, or naturally idempotent writes).
- Ordering is only per partition / message group: choose the partition key by business entity;
  include a version/sequence so consumers can drop stale events.
- Retries with delay (retry topics/delay queues), max attempts, then **DLQ** with error context,
  alerting, and a redrive procedure. Permanent errors go to DLQ immediately.
- Backpressure: prefetch / `max.poll.records`; processing time < visibility timeout /
  `max.poll.interval.ms`. Graceful shutdown finishes or releases in-flight messages.
- Monitor queue depth, **age of oldest message / consumer lag**, DLQ size; autoscale on lag.
- Versioned schemas with backward-compatible evolution.
- Details: [queues-and-consumers.md](references/queues-and-consumers.md).

## Workflows

### Integrating a remote dependency

1. Classify the call: read vs write; idempotent or not; user-facing latency budget; criticality.
2. Set connect/read timeouts and overall deadline from the latency budget; propagate deadline.
3. Decide retry policy (which errors, attempts, backoff, which layer) — none for unsafe writes
   without idempotency keys.
4. Add circuit breaker + bulkhead; define fallback or explicit failure response.
5. For writes: idempotency key forwarded to the provider; handle unknown outcome via status
   lookup / reconciliation job.
6. Emit metrics: latency histogram, errors by class, retries, breaker state.
7. **Verify with fault injection**: test with a stub that delays beyond the timeout, returns
   503 then 200, drops the response after committing (duplicate check), and stays down
   (breaker opens).

### Building a consumer

1. Define message contract, key (ordering), and idempotency key (event ID).
2. Implement handler: begin tx → insert into `processed_messages` (conflict ⇒ already done, ACK)
   → apply effect → commit → ACK.
3. Classify errors: transient ⇒ retry with delay; permanent ⇒ DLQ.
4. Configure prefetch/batch, timeouts, DLQ, alerts, graceful shutdown.
5. Test: duplicate delivery, out-of-order delivery, poison message, crash before ACK.

### Review checklist

- [ ] Every HTTP/gRPC/DB/cache client has explicit timeouts; overall deadline exists
- [ ] Deadline propagated; work cancelled on expiry
- [ ] Retries limited to transient errors + safe operations, backoff with jitter, single layer
- [ ] Circuit breaker/bulkhead on critical dependencies
- [ ] Mutating endpoints that clients may retry are idempotent (natural or key-based)
- [ ] Key claim is atomic; payload hash check; same-transaction persistence
- [ ] Timeout on writes handled as unknown outcome
- [ ] Consumers ACK after processing, are idempotent, have DLQ + lag alerts
- [ ] Events published via outbox, not directly after commit

Report findings with severity: **Critical** (double charge/duplicate side effects possible,
message loss), **High** (missing timeouts, retry storms, no DLQ), **Medium**, **Low**,
each with the failure scenario that triggers it.

## Hand-offs

- Outbox table, transaction boundaries, DB retry on serialization errors → `backend-data-architect`
- Dashboards/alerts for breaker state, lag, retries → `backend-infra-observability`
- Rate limiting per client → `backend-security-guard`
