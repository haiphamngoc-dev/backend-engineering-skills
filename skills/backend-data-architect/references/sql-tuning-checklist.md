# SQL Tuning Checklist — Reference

Load when diagnosing a slow query or designing indexes.

## 1. Gather facts first

- Exact SQL with real parameter values (ORM-generated SQL, not the ORM code).
- Engine + version; table row counts and sizes; existing indexes (`\d table` / `SHOW INDEX`).
- Frequency (calls/min) and latency distribution — from `pg_stat_statements` or MySQL
  `performance_schema.events_statements_summary_by_digest` / slow query log.
- Optimize by **total time = calls × mean time**, not by the single slowest query.

## 2. Read the plan

PostgreSQL:

```sql
EXPLAIN (ANALYZE, BUFFERS, VERBOSE) <query>;
-- For writes, wrap in BEGIN; ... ROLLBACK; because ANALYZE executes the statement.
```

MySQL 8:

```sql
EXPLAIN ANALYZE <query>;
EXPLAIN FORMAT=TREE <query>;
```

What to look for:

| Symptom | Meaning | Typical fix |
| --- | --- | --- |
| `Seq Scan` on large table with selective filter | No usable index | Add/adjust index; check casts/functions |
| Estimated rows ≪ actual rows | Stale/insufficient statistics | `ANALYZE`; extended statistics for correlated columns |
| `Sort` with `external merge` / `Using filesort` on big sets | Sort spilled / no index order | Index matching ORDER BY; raise `work_mem` cautiously |
| `Nested Loop` with large outer side | Bad join order from misestimate | Fix stats; index on inner join key |
| `Rows Removed by Filter` very high | Index used for part of predicate only | Reorder composite columns (Equality → Sort → Range) |
| `Heap Fetches` high on Index Only Scan | Visibility map stale | VACUUM; check autovacuum settings |
| `shared read` ≫ `shared hit` | Cold cache / too much I/O | Covering index, reduce columns, partition |

## 3. Composite index design

Order: **Equality columns → Sort columns → Range columns**.

```sql
-- Query
SELECT id, total FROM orders
WHERE tenant_id = $1 AND status = 'PAID' AND created_at >= $2
ORDER BY created_at DESC
LIMIT 50;

-- Index
CREATE INDEX CONCURRENTLY orders_tenant_status_created
  ON orders (tenant_id, status, created_at DESC) INCLUDE (total);
```

- Range on column k ⇒ columns after k are filtered, not seeked.
- Skewed low-cardinality column (e.g. 1% `PENDING`) ⇒ partial index:
  `CREATE INDEX ... ON orders (created_at) WHERE status = 'PENDING';` (PostgreSQL).
- Expression index for normalized lookups: `CREATE INDEX ... ON users (lower(email));`
- Trigram (`pg_trgm` GIN) for `ILIKE '%term%'`; full-text search for words.
- BRIN for huge append-only, time-correlated tables.

## 4. Common rewrites

| Anti-pattern | Rewrite |
| --- | --- |
| `WHERE DATE(created_at) = '2026-01-01'` | `WHERE created_at >= '2026-01-01' AND created_at < '2026-01-02'` |
| `WHERE varchar_col = 123` | Compare with same type: `= '123'` |
| `SELECT *` on hot path | Select needed columns (enables covering index) |
| N+1 queries in a loop | `JOIN`, `WHERE id = ANY($1)`, or ORM eager loading / batching |
| `OR` across different columns | `UNION ALL` of two indexed queries |
| `NOT IN (subquery)` with NULLs | `NOT EXISTS` |
| `COUNT(*)` for "has more" | `LIMIT n + 1` |
| Huge `IN (...)` lists | Temporary table / array parameter / join |

## 5. Index hygiene

PostgreSQL unused indexes:

```sql
SELECT relname, indexrelname, idx_scan, pg_size_pretty(pg_relation_size(indexrelid))
FROM pg_stat_user_indexes
WHERE idx_scan = 0
ORDER BY pg_relation_size(indexrelid) DESC;
```

(Check replicas too — an index unused on primary may serve read replicas.)

MySQL: `sys.schema_unused_indexes`, `sys.schema_redundant_indexes`.

## 6. Migration safety

- PostgreSQL: `CREATE INDEX CONCURRENTLY` (not inside a transaction block; check for INVALID
  indexes after failure). Adding a column with a constant default is fast on PG ≥ 11.
  Add `NOT NULL` via `CHECK ... NOT VALID` + `VALIDATE CONSTRAINT`.
- MySQL: `ALGORITHM=INPLACE, LOCK=NONE` or `ALGORITHM=INSTANT`, gh-ost / pt-online-schema-change for large tables.
- Always set `lock_timeout` for DDL to avoid blocking the queue of waiting queries.
- Expand → migrate → contract for renames/type changes (backward-compatible deploys).

## 7. Verification report template

```markdown
**Query:** <fingerprint>  **Calls/min:** N  **Before:** p50/p95, buffers
**Root cause:** <plan node + reason>
**Change:** <index / rewrite / stats>  **Write cost:** <extra index maintenance, size>
**After:** p50/p95, buffers, plan excerpt
```
