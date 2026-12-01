# Authentication & Session Patterns — Reference

Load when designing an auth flow or reviewing token/session code.

## 1. Choosing a session model

| Model | Pros | Cons | Use when |
| --- | --- | --- | --- |
| Opaque session ID + server store (Redis/DB) | Instant revocation, small cookie, no crypto pitfalls | One lookup per request | Default for first-party web apps |
| Self-contained JWT/PASETO access token only | No lookup | Cannot revoke before `exp` | Low-risk internal APIs with very short TTL |
| Short JWT access + rotating refresh (server-side) | Cheap verification, revocable at refresh | Revocation latency = access TTL | Mobile/API clients, multi-service |
| BFF (server holds OAuth tokens, browser holds session cookie) | Tokens never reach JS | Extra hop/component | SPAs needing third-party/OIDC tokens |

**Revocation latency must be an explicit, documented number.** If product/security says
"logout everywhere must be immediate", add a `session_version` check:

```text
token claims: { sub, sid, ver: 7, exp }
on request:   if redis.get("user:{sub}:ver") > claims.ver -> 401
on password change / revoke-all: INCR user:{sub}:ver
```

## 2. Refresh token rotation with reuse detection

```text
POST /auth/refresh  (refresh token RT_n, family F)
  1. Look up RT_n by hash (store only SHA-256 of refresh tokens).
  2. If not found                      -> 401
  3. If RT_n.used == true              -> REUSE DETECTED: revoke family F, alert, 401
  4. Mark RT_n.used = true (atomically, e.g. UPDATE ... WHERE used = false)
  5. Issue RT_{n+1} in family F + new access token
```

Allow a short grace window (a few seconds) for legitimate concurrent refreshes from the same
client if needed, but log it.

## 3. JWT validation checklist

- [ ] Algorithm allowlist configured on the verifier (never read `alg` from the token to choose).
- [ ] `exp` and `nbf` checked with small clock skew (≤ 60s).
- [ ] `iss` and `aud` checked against exact expected values.
- [ ] Key resolved by `kid` from a cached JWKS; unknown `kid` triggers a rate-limited refresh.
- [ ] Token not accepted from query string (leaks via logs, Referer).
- [ ] No sensitive data in claims (JWTs are encoded, not encrypted).

## 4. Cookie settings

```http
Set-Cookie: __Host-session=<opaque>; Path=/; Secure; HttpOnly; SameSite=Lax; Max-Age=1209600
```

- `__Host-` requires `Secure`, `Path=/`, and no `Domain` — prevents subdomain overwrite.
- `SameSite=Strict` breaks inbound links that need the session; `Lax` is the common default.
- CSRF: for every non-safe method (`POST/PUT/PATCH/DELETE`) require a CSRF token header
  and validate `Origin` (fallback `Referer`) against an allowlist.

## 5. Password storage parameters (starting points, tune to ~100–500ms on prod hardware)

| Algorithm | Starting parameters |
| --- | --- |
| Argon2id | m=19–64 MiB, t=2–3, p=1 (OWASP minimum: m=19 MiB, t=2, p=1) |
| scrypt | N=2^17, r=8, p=1 |
| bcrypt | cost ≥ 10 (12 common); max 72 input bytes |
| PBKDF2-HMAC-SHA256 | ≥ 600,000 iterations (FIPS contexts) |

Store the full encoded hash string (algorithm + params + salt); re-hash on login when params change.

## 6. Login endpoint hardening

- Generic error: "Invalid credentials" for both unknown user and wrong password; equalize
  timing (hash a dummy password when user not found).
- Rate limit by account (e.g. 5/min, exponential lockout) **and** by IP; consider CAPTCHA
  escalation after thresholds (handled by product, not bypassed).
- MFA / Passkeys (WebAuthn) for privileged accounts.
- Password reset tokens: single-use, short TTL (≤ 30 min), stored hashed, invalidate sessions on reset.

## 7. Service-to-service

- Prefer mTLS with automatic cert rotation (service mesh) or workload identity tokens
  with audience restriction.
- Propagate the *end-user* identity separately (signed internal token), never by trusting
  an `X-User-Id` header from anywhere except an authenticated internal gateway.

## 8. Full endpoint security checklist

- [ ] Principal derived from verified credential only
- [ ] Authorization check for Subject + Action + Resource (scoped query or policy call)
- [ ] Tenant isolation enforced from principal
- [ ] Request bound to DTO allowlist (no mass assignment); response DTO hides internal fields
- [ ] Input validated (types, ranges, lengths, page size caps)
- [ ] CSRF protection if cookie-authenticated and state-changing
- [ ] Rate limit appropriate to cost/abuse risk
- [ ] Errors do not leak stack traces, SQL, or existence of other users' resources
- [ ] Negative tests: unauthenticated, wrong user, wrong tenant, over limit
- [ ] Secrets loaded from a secret manager, not code or images
