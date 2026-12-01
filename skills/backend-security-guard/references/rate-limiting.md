# Rate Limiting — Reference

Load when implementing or reviewing a rate limiter.

## 1. Algorithm selection

| Algorithm | Memory/key | Burst behavior | Accuracy | Notes |
| --- | --- | --- | --- | --- |
| Fixed window | 1 counter | Up to 2× limit at window boundary | Low | Only for coarse limits |
| Sliding window log | N timestamps | Exact | Exact | Expensive at high limits |
| Sliding window counter | 2 counters | Smoothed | Approximate (good) | Good default for per-minute quotas |
| Token bucket | tokens + timestamp | Allows bursts up to capacity | Exact rate | Default for APIs (AWS, Stripe describe it) |
| GCRA | 1 timestamp (TAT) | Equivalent to token bucket | Exact | `redis-cell` module, very compact |
| Leaky bucket (queue) | queue | Smooths output | — | Traffic shaping, not rejection |

## 2. Atomic token bucket in Redis (Lua)

```lua
-- KEYS[1] = bucket key
-- ARGV[1] = capacity, ARGV[2] = refill_per_sec, ARGV[3] = now_ms, ARGV[4] = cost
local capacity = tonumber(ARGV[1])
local rate     = tonumber(ARGV[2])
local now      = tonumber(ARGV[3])
local cost     = tonumber(ARGV[4])

local state  = redis.call('HMGET', KEYS[1], 'tokens', 'ts')
local tokens = tonumber(state[1]) or capacity
local ts     = tonumber(state[2]) or now

tokens = math.min(capacity, tokens + (now - ts) / 1000 * rate)
local allowed = tokens >= cost
local retry_after_ms = 0
if allowed then
  tokens = tokens - cost
else
  retry_after_ms = math.ceil((cost - tokens) / rate * 1000)
end

redis.call('HSET', KEYS[1], 'tokens', tokens, 'ts', now)
redis.call('PEXPIRE', KEYS[1], math.ceil(capacity / rate * 1000) + 1000)
return { allowed and 1 or 0, math.floor(tokens), retry_after_ms }
```

Notes:

- Pass `now` from the application consistently, or use `redis.call('TIME')` to avoid clock
  skew between app instances (preferred).
- In Redis Cluster all keys of one script must be in the same hash slot.
- Consider an in-process pre-filter for extremely hot keys to reduce Redis load.

## 3. Response contract

```http
HTTP/1.1 429 Too Many Requests
Retry-After: 12
RateLimit-Limit: 100
RateLimit-Remaining: 0
RateLimit-Reset: 12
Content-Type: application/problem+json

{"type":"https://example.com/errors/rate-limited","title":"Too Many Requests","status":429}
```

The `RateLimit-*` fields follow an IETF draft; some ecosystems use `X-RateLimit-*`.
Be consistent and document it.

## 4. Key design

| Endpoint class | Key(s) | Example limit |
| --- | --- | --- |
| Login | `login:acct:{normalized_username}` + `login:ip:{ip}` | 5/min per account, 50/min per IP |
| OTP / password reset | `otp:dest:{phone_or_email}` + IP | 3 per 15 min per destination |
| Authenticated API | `api:{tenant}:{user}` or `api:key:{api_key}` | per plan |
| Expensive endpoint (export, search) | per user, weighted cost | cost-based token bucket |
| Anonymous public | IP (from trusted proxy) | coarse, at edge |

Client IP: take the right-most untrusted address from `X-Forwarded-For` after removing your
own trusted proxy hops; never the left-most value blindly.

## 5. Failure policy

| Limiter store failure | Choose | Rationale |
| --- | --- | --- |
| General API | fail-open + local coarse limit | availability over strictness |
| Login, OTP, payments abuse | fail-closed or strict local limit | abuse cost > availability cost |

Emit metrics: allowed/rejected counts per policy, limiter latency, limiter errors.

## 6. Tests

- Burst up to capacity succeeds; capacity + 1 returns 429 with correct `Retry-After`.
- Refill after waiting restores allowance.
- Two app instances share the same budget.
- Spoofed `X-Forwarded-For` from client does not change the key.
