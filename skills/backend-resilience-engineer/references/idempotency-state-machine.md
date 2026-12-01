# Idempotency State Machine — Reference

Load when implementing `Idempotency-Key` handling or idempotent consumers.

## 1. States

```mermaid
stateDiagram-v2
    [*] --> PROCESSING: atomic claim (INSERT ON CONFLICT / SET NX)
    PROCESSING --> COMPLETED: effect committed + response stored
    PROCESSING --> FAILED_RETRYABLE: system error before any effect
    PROCESSING --> STUCK: process crashed / lock expired
    STUCK --> COMPLETED: reconciliation finds effect happened
    STUCK --> FAILED_RETRYABLE: reconciliation finds no effect
    FAILED_RETRYABLE --> [*]: record deleted, client may retry with same key
    COMPLETED --> [*]: expires after retention TTL
```

## 2. Request handling algorithm

```text
on request(principal, endpoint, key, body):
  if key missing and endpoint requires it      -> 400
  h = sha256(canonical_json(body))
  row = INSERT INTO idempotency_keys(scope, key, request_hash, status, locked_until)
        VALUES (principal+endpoint, key, h, 'PROCESSING', now()+60s)
        ON CONFLICT (scope, key) DO NOTHING
        RETURNING *
  if row inserted:
      execute business logic (see §4 for transaction strategy)
      store status='COMPLETED', response_code, response_body
      return response
  else:
      existing = SELECT ... WHERE scope=? AND key=?
      if existing.request_hash != h            -> 422 (key reused with different payload)
      if existing.status == 'COMPLETED'        -> replay stored response (same status code + body)
      if existing.status == 'PROCESSING':
          if existing.locked_until > now()     -> 409 Conflict (Retry-After: 1), or poll briefly
          else                                 -> treat as STUCK: run recovery (§5)
```

Add response header (e.g. `Idempotent-Replayed: true`) when replaying, for client debugging.

## 3. Schema (PostgreSQL)

```sql
CREATE TABLE idempotency_keys (
  scope          text        NOT NULL,          -- e.g. tenant:user:POST /payments
  key            text        NOT NULL,
  request_hash   bytea       NOT NULL,
  status         text        NOT NULL CHECK (status IN ('PROCESSING','COMPLETED')),
  recovery_point text,                          -- for multi-step flows
  response_code  int,
  response_body  jsonb,
  locked_until   timestamptz,
  created_at     timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (scope, key)
);
CREATE INDEX idempotency_keys_created ON idempotency_keys (created_at);  -- for cleanup job
```

Redis variant (`SET scope:key PROCESSING NX PX 60000`) is acceptable for the claim, but the
final result should be stored durably if replay must survive Redis loss.

## 4. Transaction strategy

**Effect is local to our DB (best case):** do claim + business change + `COMPLETED` update in
**one transaction**. A crash rolls everything back; the key disappears; retry is clean.

```sql
BEGIN;
INSERT INTO idempotency_keys (...) VALUES (...) ON CONFLICT DO NOTHING;   -- check row count
INSERT INTO payments (...);                                              -- business effect
UPDATE idempotency_keys SET status='COMPLETED', response_code=201, response_body=$r WHERE ...;
COMMIT;
```

Note: under concurrency the second transaction's `INSERT ... ON CONFLICT` waits for the first
to commit/rollback (unique index lock), then sees the conflict — correct behavior.

**Effect calls an external provider (payment gateway):** split into recovery points.

```text
RP0 started            -> tx: claim key, create local payment row status=PENDING, outbox/none
RP1 provider_called    -> call provider WITH provider idempotency key = our key (or derived)
                          on response: tx: update payment status, store response, COMPLETED
on timeout             -> unknown outcome: do NOT mark failed; reconciliation job queries
                          provider by our idempotency key / reference and finalizes
```

Retries of the client request with the same key resume from the stored recovery point.

## 5. Recovery of stuck keys

A background job scans `status='PROCESSING' AND locked_until < now()`:

- Local-only effects: if business row exists ⇒ mark `COMPLETED` with reconstructed response;
  else delete the key (allow retry).
- External effects: query provider status by reference ⇒ finalize accordingly.
Alert if stuck count grows.

## 6. Response replay policy

| First attempt outcome | Stored? | Replay behavior |
| --- | --- | --- |
| 2xx success | yes | replay identical response |
| 4xx business/validation error | yes | replay identical error (client must use new key after fixing input) |
| 5xx before any side effect | no — delete key | client retry re-executes |
| 5xx/timeout after possible side effect | keep PROCESSING → recovery | 409 until resolved, then replay |

Document this contract in the API reference.

## 7. Idempotent consumers

```sql
CREATE TABLE processed_messages (
  consumer   text NOT NULL,
  message_id text NOT NULL,
  processed_at timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (consumer, message_id)
);
```

```text
BEGIN
  INSERT INTO processed_messages(consumer, message_id) VALUES (...) ON CONFLICT DO NOTHING
  if 0 rows: COMMIT; ACK; return            -- duplicate
  apply business effect
COMMIT
ACK
```

If the consumer's effect is an external call, apply the same recovery-point approach and pass
the message ID as the provider idempotency key.

## 8. Tests

- Same key, same body, sequential ⇒ one effect, identical responses.
- Same key, same body, concurrent (e.g. 20 parallel) ⇒ exactly one effect, others 409 or replay.
- Same key, different body ⇒ 422.
- Crash injected after effect but before response ⇒ retry returns success without second effect.
- Key from user A used by user B ⇒ independent (scoped), no data leakage.
- Expired key ⇒ treated as new (document the retention window).
