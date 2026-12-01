---
name: backend-security-guard
description: >-
  Use when designing, implementing, or reviewing backend authentication, session/token
  handling, authorization (RBAC/ABAC/ReBAC, multi-tenancy, IDOR/BOLA prevention, mass
  assignment), password storage, CSRF/cookie settings, or rate limiting of public,
  login, OTP, and expensive endpoints. Triggers on new API endpoints, auth middleware,
  JWT/OAuth/OIDC/session code, permission checks, "is this endpoint secure", and
  security reviews of backend code.
---

# Backend Security & Access Control Guard

Log redaction and PII in logs are owned by `backend-infra-observability`; this skill only
flags them during reviews.

## Operating Modes

Pick the mode from the request, then follow its workflow.

| Mode | When | Output |
| --- | --- | --- |
| **Design** | New endpoint/feature, choosing an auth model | Short design note: identity source, permission model, rate-limit policy, open risks |
| **Implement** | Writing middleware, handlers, policies | Code + tests that prove denial paths |
| **Review** | Auditing existing code or a diff | Findings table (see [Review Output](#review-output)) |

## Core Directives

### 1. Identity comes only from verified credentials

- Derive `user_id`, `tenant_id`, roles **only** from a verified session or a validated token.
  Never from body, query string, path, or unverified headers.
- Token validation must pin accepted algorithms (reject `alg: none`, prevent HS/RS confusion),
  check `exp`, `nbf`, `iss`, `aud`, and resolve keys by `kid` from a JWKS that supports rotation.
- Service-to-service: mTLS or workload identity (SPIFFE, cloud IAM), not shared static secrets.

### 2. Sessions and tokens must be revocable — state the revocation latency honestly

- Default: short-lived access token (5–15 min) + **refresh token rotation** stored server-side,
  with **reuse detection** (reused refresh token ⇒ revoke the whole token family).
- Revoking a refresh token does **not** kill already-issued access tokens. If the requirement
  is immediate revocation (compromise, password change, role downgrade), add a denylist by
  `jti` or a per-user `session_version` check, or use opaque tokens.

### 3. Browser token storage implies CSRF defense

- Do not store sensitive tokens in `localStorage`/`sessionStorage`.
- Use cookies with `HttpOnly`, `Secure`, `SameSite=Lax` (or `Strict`), `__Host-` prefix when possible.
- Cookie auth **requires** CSRF protection for state-changing requests: CSRF token
  (synchronizer or signed double-submit) plus `Origin` check. `SameSite` alone is not sufficient.
- For SPAs prefer the **BFF pattern** (tokens stay server-side; browser holds a session cookie).

### 4. Passwords

- Argon2id (preferred), scrypt, bcrypt, or PBKDF2 when FIPS is required. Never fast hashes.
- bcrypt truncates at 72 bytes — enforce a max length or pre-hash deliberately.
- Check new passwords against breached-password lists; generic login error messages.

### 5. Authorization on every resource access — deny by default

- Every handler that touches a resource checks **Subject + Action + Resource** server-side.
  UI hiding is not a control.
- Prevent **IDOR/BOLA**: scope queries with ownership/tenant predicates
  (`WHERE id = $1 AND tenant_id = $2`) or check ownership right after loading.
  Return `404` instead of `403` when existence itself is sensitive.
- UUIDs are mitigation, never a substitute for checks.
- `tenant_id` comes from the authenticated principal. Consider PostgreSQL Row-Level Security
  as defense in depth.
- Prevent **mass assignment**: bind requests to explicit DTOs/allowlists, never directly to entities.
- Centralize decisions in one policy layer (module, OPA, Cedar, OpenFGA/SpiceDB) — no scattered `if`s.
- Model choice: RBAC for coarse roles, ABAC for contextual rules, ReBAC (Zanzibar-style) for
  hierarchical sharing. Hybrids are normal. Details: [authz-models.md](references/authz-models.md).

### 6. Rate limiting

- Token bucket / GCRA as default; sliding window counter when strict windows matter.
  Never in-process counters when running multiple instances — use Redis with an atomic Lua script.
- Respond `429` with `Retry-After` (and `RateLimit-*` headers where supported).
- **Decide fail-open vs fail-closed** when the limiter store is down (login/OTP: fail-closed
  or local fallback limit).
- Key selection: IP alone breaks behind NAT/CGNAT and is spoofable via `X-Forwarded-For`
  unless taken from a trusted proxy hop. Sensitive endpoints limit by **target account and IP**.
- Layering: coarse per-IP at edge/gateway; fine per-user/plan/cost at the application.
- Rate limiting protects per-client fairness; overall overload protection needs concurrency
  limits / load shedding (see `backend-resilience-engineer`).
- Algorithms and Lua template: [rate-limiting.md](references/rate-limiting.md).

## Workflows

### Review workflow (existing code or diff)

1. **Map entry points**: list every route/handler/consumer touched.
2. **Identity**: trace where the principal comes from. Flag any client-supplied identity.
3. **Authorization**: for each resource access, find the ownership/tenant predicate or policy
   call. Grep for repository calls by bare ID (`findById`, `get(id)`, `WHERE id = ?`) without scope.
4. **Input binding**: look for entity binding, `**request.body`, `Object.assign(entity, body)`.
5. **Tokens/cookies**: verify validation params, cookie flags, CSRF on cookie-auth mutations.
6. **Abuse surface**: login, OTP, password reset, search, export, expensive endpoints — rate-limited?
7. **Leakage**: error bodies with stack traces, secrets in logs/config, verbose auth errors.
8. Produce the findings table.

### Implement workflow

1. Write the policy/authorization check first, then the handler.
2. Add tests for **denial paths**: other user's resource ⇒ 404/403; other tenant ⇒ 404;
   missing/expired/forged token ⇒ 401; over limit ⇒ 429 with `Retry-After`.
3. Verify by running those tests; a change without a negative test is incomplete.

Full checklist: [auth-patterns.md](references/auth-patterns.md).

## Review Output

```markdown
| # | Severity | Location | Finding | Exploit scenario | Fix |
|---|----------|----------|---------|------------------|-----|
| 1 | Critical | orders/handler.go:42 | Order loaded by id without owner scope | User B reads /orders/{A's id} | Add `AND owner_id = $2`; add negative test |
```

Severity: **Critical** (cross-user/tenant data access, auth bypass), **High** (missing CSRF,
irrevocable sessions for sensitive apps, no rate limit on login/OTP), **Medium**
(defense-in-depth gaps), **Low** (hardening).
End with: what was not reviewed and assumptions made.

## Hand-offs

- Retries/idempotency of auth calls, overload protection → `backend-resilience-engineer`
- Log redaction, audit logging → `backend-infra-observability`
- Session/rate-limit storage in Redis/DB performance → `backend-data-architect`
