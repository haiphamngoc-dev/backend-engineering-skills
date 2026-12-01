# Connection Pooling & Pagination — Reference

Load when sizing pools, debugging connection exhaustion, or designing list endpoints.

## Part A — Connection pooling

### 1. Sizing procedure

1. **DB-side budget** (total concurrently *active* connections the DB handles well):
   start with `(DB cores × 2) + effective spindles` (PostgreSQL wiki formula, quoted by HikariCP).
   For SSD/NVMe treat it as a starting point only; load-test to find the throughput knee.
2. **App-side demand** via Little's Law per instance:
   `busy_connections ≈ queries_per_second × mean_query_seconds`.
   Example: 400 q/s × 0.005s = 2 busy connections on average ⇒ pool of 5–10 is plenty.
3. **Cluster invariant:**
   `max_replicas × pool_max + background_jobs + migrations + admin_headroom < max_connections`.
4. If the invariant cannot hold (many services/pods), add a pooler
   (PgBouncer/PgCat/RDS Proxy for PostgreSQL, ProxySQL for MySQL).

### 2. HikariCP-style settings (equivalents exist in other pools)

| Setting | Recommendation | Why |
| --- | --- | --- |
| `maximumPoolSize` | small, derived above | avoid DB thrashing |
| `minimumIdle` | = max (fixed-size pool) for steady services | avoid connection churn |
| `connectionTimeout` | 1000–3000 ms | fail fast under saturation |
| `maxLifetime` | a few minutes, < DB/LB/firewall idle cutoffs by ≥ 30s | avoid silently killed connections |
| `idleTimeout` | only matters if minIdle < max | — |
| `leakDetectionThreshold` | ~2× expected max transaction time | find unreturned connections |
| `keepaliveTime` | below network idle timeouts | keep NAT/LB mappings alive |

### 3. PgBouncer modes

| Mode | Server connection held for | Breaks |
| --- | --- | --- |
| session | whole client session | nothing (but little multiplexing) |
| transaction | one transaction | session `SET`, session advisory locks, `LISTEN/NOTIFY`, `WITH HOLD` cursors, temp tables across tx; protocol prepared statements unless PgBouncer ≥ 1.21 + `max_prepared_statements` |
| statement | one statement | multi-statement transactions |

Use `SET LOCAL` inside transactions; transaction-scoped advisory locks (`pg_advisory_xact_lock`).

### 4. Diagnosing exhaustion

Symptoms: `Connection is not available, request timed out after 3000ms`, rising p99, threads blocked.

Check in order:

1. Pool metrics: active = max and pending > 0?
2. Long transactions / idle in transaction:

   ```sql
   SELECT pid, state, now() - xact_start AS xact_age, query
   FROM pg_stat_activity
   WHERE state <> 'idle' ORDER BY xact_start NULLS LAST LIMIT 20;
   ```

3. External calls inside transactions (code search around transaction boundaries).
4. Lock waits (`pg_locks` join `pg_stat_activity`, `wait_event_type = 'Lock'`).
5. Connection leaks (leak detection logs).
6. Sudden replica scale-out multiplying connections.

Raising pool size is the **last** resort and usually makes it worse.

## Part B — Pagination

### 1. Decision table

| Situation | Strategy |
| --- | --- |
| Infinite scroll, feeds, public/partner APIs, data sync | Keyset/cursor |
| Small bounded set (< ~10k rows) or admin with page numbers | Offset with max depth cap |
| Exports of everything | Background job + keyset batches, stream to file |
| Search engines (Elasticsearch/OpenSearch) | `search_after` + point-in-time, not deep `from` |

### 2. Keyset query (newest first, tie-breaker `id`)

```sql
-- index: (tenant_id, created_at DESC, id DESC)
SELECT id, created_at, title
FROM posts
WHERE tenant_id = $1
  AND (created_at, id) < ($2, $3)          -- PostgreSQL row comparison
ORDER BY created_at DESC, id DESC
LIMIT $4 + 1;
```

Portable form (MySQL-friendly):

```sql
WHERE tenant_id = ?
  AND (created_at < ? OR (created_at = ? AND id < ?))
```

First page omits the cursor predicate. Backward pagination flips comparison and order, then
reverses results in the application.

### 3. Cursor format

```text
cursor = base64url( json({ "v":1, "k":[ "2026-12-01T10:00:00Z", "8f3c..." ], "f": "<hash of filters+sort>" }) )
         + "." + base64url( HMAC-SHA256(secret, payload) )      # when tamper-resistance matters
```

- Reject cursor if version unknown, signature invalid, or filter hash differs from current request.
- Response shape:

```json
{ "data": [ ... ], "page": { "next_cursor": "eyJ2Ijox...", "has_more": true } }
```

### 4. Pitfalls

- Sort column nullable ⇒ define NULLS ordering explicitly or use a non-null column.
- Sorting by a mutable column (e.g. `updated_at`, `score`) ⇒ items can move between pages; accept
  or snapshot.
- Timestamp precision mismatch between DB and cursor encoding (microseconds vs milliseconds)
  causes skipped/duplicated rows — encode full precision.
- Exact `COUNT(*)` on large tables is expensive; use estimates (`pg_class.reltuples`, planner
  row estimate) or omit totals.
