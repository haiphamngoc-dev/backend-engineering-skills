# Timeouts & Retries — Reference

Load when configuring remote clients, retry policies, circuit breakers, or deadlines.

## 1. Timeout budget worksheet

```text
User-facing SLO latency target (e.g. p99 < 800 ms)
└── Gateway timeout                     1000 ms
    └── Service A overall deadline       900 ms  (own work ~100 ms)
        ├── Call B: deadline = remaining - safety (e.g. ≤ 600 ms)
        │   ├── connect timeout          200 ms
        │   ├── per-attempt timeout      250 ms  (≈ B p99 + margin)
        │   └── max 1 retry within remaining deadline
        └── DB statement_timeout         300 ms
```

Rules:

- Per-attempt timeout × attempts + backoff ≤ overall deadline.
- Inner timeouts strictly smaller than outer ones.
- Before each retry, check remaining deadline; skip retry if insufficient.

## 2. Client configuration examples

**Go (net/http + context):**

```go
client := &http.Client{
    Transport: &http.Transport{
        DialContext:           (&net.Dialer{Timeout: 500 * time.Millisecond}).DialContext,
        TLSHandshakeTimeout:   500 * time.Millisecond,
        ResponseHeaderTimeout: 2 * time.Second,
        IdleConnTimeout:       90 * time.Second,
        MaxIdleConnsPerHost:   100,
    },
    // No client.Timeout: rely on per-request context deadline (propagated from inbound request)
}
ctx, cancel := context.WithTimeout(r.Context(), remainingBudget(r.Context(), 600*time.Millisecond))
defer cancel()
req, _ := http.NewRequestWithContext(ctx, http.MethodGet, url, nil)
```

**Java (Resilience4j + HttpClient):**

```java
HttpClient http = HttpClient.newBuilder()
    .connectTimeout(Duration.ofMillis(500))
    .build();
HttpRequest req = HttpRequest.newBuilder(uri).timeout(Duration.ofMillis(800)).build();

RetryConfig retry = RetryConfig.custom()
    .maxAttempts(3)                                  // 1 call + 2 retries
    .intervalFunction(IntervalFunction.ofExponentialRandomBackoff(100, 2.0, 1.0, 2000))
    .retryOnException(e -> isTransient(e))
    .build();

CircuitBreakerConfig cb = CircuitBreakerConfig.custom()
    .slidingWindowType(SlidingWindowType.TIME_BASED).slidingWindowSize(10)
    .minimumNumberOfCalls(20)
    .failureRateThreshold(50)
    .slowCallDurationThreshold(Duration.ofMillis(800)).slowCallRateThreshold(50)
    .waitDurationInOpenState(Duration.ofSeconds(15))
    .permittedNumberOfCallsInHalfOpenState(5)
    .build();
```

**Python (httpx + tenacity):**

```python
client = httpx.Client(timeout=httpx.Timeout(connect=0.5, read=2.0, write=2.0, pool=1.0))

@retry(
    retry=retry_if_exception(is_transient),
    wait=wait_random_exponential(multiplier=0.1, max=2),   # full jitter
    stop=stop_after_attempt(3) | stop_after_delay(remaining_budget()),
    reraise=True,
)
def get_profile(uid): ...
```

**DB side:** PostgreSQL `statement_timeout`, `lock_timeout`, `idle_in_transaction_session_timeout`;
MySQL `max_execution_time` (SELECT only), `innodb_lock_wait_timeout`.

## 3. Error classification

| Signal | Transient? | Retry if operation safe? |
| --- | --- | --- |
| Connection refused/reset, DNS temp failure | yes | yes |
| Connect timeout | yes | yes (request never sent) |
| Read timeout after request sent | unknown outcome | only if idempotent / with key |
| 408, 502, 503, 504 | yes | yes |
| 429 | yes | yes, after `Retry-After` |
| 500 | maybe | case by case; prefer not for writes |
| 400, 401, 403, 404, 409, 422 | no | no (401: refresh token once, then retry once) |
| gRPC UNAVAILABLE, RESOURCE_EXHAUSTED | yes | yes |
| gRPC DEADLINE_EXCEEDED | unknown outcome | only if idempotent; check remaining deadline |
| gRPC INVALID_ARGUMENT, PERMISSION_DENIED, NOT_FOUND, ALREADY_EXISTS | no | no |
| DB serialization failure / deadlock | yes | retry whole transaction |

## 4. Retry amplification

With `r` retries per layer (r + 1 attempts) and `d` layers each retrying, worst-case attempts
at the deepest service = `(r + 1)^d`. 3 layers × 3 retries ⇒ 64 calls per user request.
Mitigations: retry at one layer, retry budgets (token-bucket of retries, e.g. 10% of
successes), "do not retry" response header/metadata when the server is overloaded, and
circuit breakers.

## 5. Circuit breaker states

```mermaid
stateDiagram-v2
    Closed --> Open: failure/slow rate > threshold (min calls reached)
    Open --> HalfOpen: wait duration elapsed
    HalfOpen --> Closed: probe calls succeed
    HalfOpen --> Open: probe calls fail
```

- Count timeouts and 5xx as failures; do not count 4xx client errors.
- When open: fail fast with a clear error (`503` + `Retry-After`) or a correct fallback.
- One breaker per dependency (or per host/endpoint for big dependencies), not one global breaker.

## 6. Bulkheads and load shedding

- Separate connection pools / semaphores per dependency so a slow dependency cannot consume all
  worker threads.
- Adaptive concurrency limits (e.g. Netflix concurrency-limits, Envoy adaptive concurrency)
  or simple max-in-flight + short queue; reject early with `503` rather than queue unboundedly.
- Prioritize: shed low-priority traffic (batch, prefetch) before user-critical paths.

## 7. Fault-injection test cases

- Dependency latency > per-attempt timeout ⇒ caller returns within overall deadline.
- 503, 503, 200 ⇒ success after retries, retries metric incremented.
- 400 ⇒ no retry.
- Response dropped after server committed a write ⇒ retry with same idempotency key, single effect.
- Dependency down for 60s ⇒ breaker opens, calls fail fast, recovers via half-open.
- Inbound request cancelled ⇒ downstream calls cancelled.
