# Cache Patterns — Reference

Load when designing or reviewing a caching layer.

## 1. Pattern selection

| Pattern | Write path | Read path | Risk | Use when |
| --- | --- | --- | --- | --- |
| Cache-aside | Write DB, delete key | Miss ⇒ load DB, set with TTL | Stale-set race | Default |
| Read-through | Write DB, delete key | Cache library loads on miss | Same as above | Library support available |
| Write-through | Write DB and cache synchronously | Always from cache | Write latency; still need invalidation on failures | Read-heavy, small hot set |
| Write-behind | Write cache, flush DB async | From cache | **Data loss** if cache dies | Counters/metrics, loss-tolerant data |

## 2. Cache-aside with stampede protection (pseudo-code)

```python
def get_product(pid):
    key = f"product:v3:{pid}"           # version prefix allows global invalidation on schema change
    hit = redis.get(key)
    if hit is not None:
        return None if hit == NULL_MARKER else decode(hit)

    # singleflight: dedupe concurrent loads in THIS process
    return singleflight.do(key, lambda: load_and_set(key, pid))

def load_and_set(key, pid):
    # cross-instance protection for very hot keys
    lock = redis.set(f"lock:{key}", token, nx=True, px=3000)
    if not lock:
        sleep(0.05)
        hit = redis.get(key)
        if hit is not None:
            return None if hit == NULL_MARKER else decode(hit)
        # fall through: load anyway rather than fail (bounded by DB concurrency limit)

    row = db.fetch_product(pid)
    ttl = 300 + random.randint(0, 60)   # jitter
    if row is None:
        redis.set(key, NULL_MARKER, ex=30)   # negative caching
    else:
        redis.set(key, encode(row), ex=ttl)
    if lock:
        release_lock_if_token_matches(f"lock:{key}", token)   # Lua compare-and-delete
    return row
```

## 3. Invalidation and the stale-set race

```text
t1  Reader A: cache miss
t2  Reader A: SELECT -> old value
t3  Writer B: UPDATE row; DELETE key
t4  Reader A: SET key = old value   <-- stale until TTL
```

Mitigations (combine as needed):

1. **TTL always** — bounds staleness.
2. **Delayed double delete** — delete again ~0.5–2s after the write (via queue/timer).
3. **Versioned set** — store `version`/`updated_at` with the value; use a Lua script that only
   sets if the incoming version is newer than the cached one.
4. **Lease tokens** (Facebook memcache) — a miss hands out a lease; a delete invalidates leases;
   sets without a valid lease are rejected.
5. **CDC invalidation** (Debezium → Kafka → invalidator) — catches writes from all services
   and scripts; still eventual (sub-second lag typical).

Never delete the cache **before** writing the DB (opens a wider window for stale sets).

## 4. Failure modes

| Mode | Cause | Mitigation |
| --- | --- | --- |
| Penetration | Requests for non-existent keys | Negative cache (short TTL), Bloom filter, input validation, rate limit |
| Breakdown / stampede | Hot key expires | Singleflight + distributed lock, stale-while-revalidate, early probabilistic refresh (XFetch) |
| Avalanche | Many keys expire together / cache cluster down | TTL jitter, replicas/cluster, warm-up, DB concurrency limit + circuit breaker |
| Hot key | One key gets disproportionate traffic | Local in-process cache (short TTL) in front, key replication with suffixes |
| Big key | Multi-MB values | Split/compress, cache only needed fields |

XFetch (probabilistic early expiration): refresh when
`now - delta * beta * ln(random()) >= expiry`, where `delta` is recompute time, `beta ≈ 1`.

## 5. Two-level cache (local + Redis)

- L1 in-process (Caffeine, ristretto, lru-cache) with short TTL (1–10s) for ultra-hot keys.
- Invalidate L1 across instances via pub/sub, or accept TTL-bounded staleness.
- Never use L1 for data requiring cross-instance consistency (permissions just revoked, balances).

## 6. Key design and data safety

- Pattern: `{service}:{entity}:v{schema}:{tenant}:{id}` — schema version enables safe format changes.
- Personalized data must include the principal scope. Responses that vary by role must include
  a role/permission hash or not be cached.
- HTTP layer: `Cache-Control: private, max-age=...` or `no-store` for user data; `Vary: Authorization, Cookie`
  where shared caches might see it; CDN must not cache responses with `Set-Cookie`.
- Do not cache authorization decisions longer than the acceptable revocation latency.

## 7. Operations

- Redis: set `maxmemory` and `maxmemory-policy` (`allkeys-lfu`/`allkeys-lru` for pure cache;
  `volatile-*` if mixing persistent keys — better to separate instances).
- Metrics: hit ratio per keyspace, latency p99, evictions, memory, connected clients, hot keys
  (`redis-cli --hotkeys` with LFU policy).
- Timeouts on cache client (tens of ms) and treat cache errors as misses — the cache must not
  become a hard dependency unless designed so.
