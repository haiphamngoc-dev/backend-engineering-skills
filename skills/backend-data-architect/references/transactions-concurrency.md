# Transactions & Concurrency — Reference

Load when reviewing concurrent mutations, choosing isolation levels, or implementing the outbox.

## 1. Anomalies vs isolation levels (practical behavior)

| Anomaly | PG Read Committed (default) | PG Repeatable Read (= Snapshot Isolation) | PG Serializable (SSI) | MySQL InnoDB Repeatable Read (default) |
| --- | --- | --- | --- | --- |
| Dirty read | prevented | prevented | prevented | prevented |
| Non-repeatable read | **possible** | prevented | prevented | prevented for consistent (non-locking) reads |
| Phantom | **possible** | prevented | prevented | consistent reads: snapshot; locking reads: next-key locks |
| Lost update (read-modify-write in app) | **possible** | detected → error `40001` | detected → `40001` | **possible** with plain SELECT then UPDATE |
| Write skew | **possible** | **possible** | prevented (abort `40001`) | **possible** unless locking reads used |

Rule: whatever the level, an application-level read-modify-write needs an explicit strategy.

## 2. Concurrency control recipes

**Atomic conditional update (inventory, balance):**

```sql
UPDATE accounts SET balance = balance - $1
WHERE id = $2 AND balance >= $1;
-- affected_rows = 0 => insufficient funds or missing row
```

**Optimistic locking:**

```sql
UPDATE documents SET body = $1, version = version + 1
WHERE id = $2 AND version = $3;
-- 0 rows => conflict: reload, re-apply, or return 409 to client
```

Expose `version`/ETag to HTTP clients and require `If-Match` for updates of user-edited resources.

**Pessimistic locking with consistent order (transfer between two accounts):**

```sql
BEGIN;
SELECT id, balance FROM accounts WHERE id IN ($a, $b) ORDER BY id FOR UPDATE;
-- validate, then update both
COMMIT;
```

**Write skew fix (on-call example):** lock a shared parent row (`SELECT ... FROM shifts WHERE id = $1 FOR UPDATE`)
before checking the count, or run under `SERIALIZABLE` with retry.

**DB-backed job queue:**

```sql
SELECT id, payload FROM jobs
WHERE status = 'READY' AND run_at <= now()
ORDER BY run_at
LIMIT 10
FOR UPDATE SKIP LOCKED;
```

## 3. Retry wrapper for serialization failures and deadlocks

```python
RETRYABLE = {"40001", "40P01"}  # PostgreSQL; MySQL: 1213 (deadlock), 1205 (lock wait timeout)

def run_in_tx(fn, max_attempts=5):
    for attempt in range(1, max_attempts + 1):
        try:
            with db.transaction(isolation="SERIALIZABLE"):
                return fn()
        except DbError as e:
            if e.sqlstate not in RETRYABLE or attempt == max_attempts:
                raise
            sleep(random.uniform(0, 0.01 * 2 ** attempt))  # full jitter
```

The **whole** transaction function is re-run; it must not have external side effects.

## 4. Transactional outbox

```sql
CREATE TABLE outbox (
  id            uuid PRIMARY KEY,
  aggregate_type text NOT NULL,
  aggregate_id  text NOT NULL,      -- use as partition/message key for ordering
  event_type    text NOT NULL,
  payload       jsonb NOT NULL,
  created_at    timestamptz NOT NULL DEFAULT now(),
  published_at  timestamptz
);
CREATE INDEX outbox_unpublished ON outbox (created_at) WHERE published_at IS NULL;
```

Write path (single transaction): business change + `INSERT INTO outbox`.

Relay options:

- **Polling relay:** `SELECT ... WHERE published_at IS NULL ORDER BY created_at LIMIT n FOR UPDATE SKIP LOCKED`
  → publish → mark published. Crash between publish and mark ⇒ duplicate publish (at-least-once).
- **CDC relay:** Debezium outbox event router reads the WAL/binlog; lower latency, no polling load.

Consumers must dedupe by event `id`. Purge published rows periodically (or partition by time).

## 5. Long-running workflows across services

Use a **saga**: sequence of local transactions, each publishing an event via outbox; failures
trigger compensating actions (refund, release stock). Avoid 2PC/XA across services. Persist
saga state so it can resume after crashes.

## 6. Transaction hygiene checklist

- [ ] Transaction boundary is at the service/use-case layer, not per repository call
- [ ] No network calls, sleeps, or user interaction inside
- [ ] ORM lazy loading does not trigger queries outside/after the transaction unexpectedly
- [ ] Timeouts configured (`statement_timeout`, `lock_timeout`, idle-in-transaction)
- [ ] Retry on retryable SQLSTATEs with bounded attempts
- [ ] Monitor long-running transactions (`pg_stat_activity.xact_start`) — they block VACUUM
