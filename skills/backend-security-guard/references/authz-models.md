# Authorization Models — Reference

Load when choosing or reviewing a permission model, multi-tenancy design, or IDOR fixes.

## 1. Model comparison

| Model | Decision input | Strength | Weakness | Typical tools |
| --- | --- | --- | --- | --- |
| RBAC | user → roles → permissions | Simple, auditable | Role explosion; no per-resource rules | Built-in tables, Spring Security, Casbin |
| ABAC | attributes of subject, resource, context | Expressive (department, status, time, IP) | Harder to audit "who can access X?" | OPA/Rego, Cedar, Casbin |
| ReBAC | relationship graph (owner, member, parent folder) | Hierarchies, sharing, inheritance | Needs dedicated store; consistency concerns | OpenFGA, SpiceDB, Ory Keto |

Common hybrid: RBAC for coarse capabilities ("can access billing module"), ReBAC/ABAC for
object-level checks ("can edit *this* invoice").

## 2. IDOR / BOLA fix patterns

**Scoped query (preferred — one round trip, impossible to forget the filter later):**

```sql
SELECT * FROM invoices WHERE id = $1 AND tenant_id = $2;
-- 0 rows => 404 (do not reveal whether the id exists in another tenant)
```

**Load-then-authorize (when the policy is complex):**

```python
invoice = repo.get(invoice_id)
if invoice is None or not policy.can(principal, "invoice:update", invoice):
    raise NotFound()   # or Forbidden when existence is not sensitive
```

**Repository-level enforcement:** make tenant scope a required parameter of every repository
method (`repo.get(tenant_id, id)`), or apply a global query filter / RLS so unscoped access
is impossible by construction.

PostgreSQL RLS sketch:

```sql
ALTER TABLE invoices ENABLE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON invoices
  USING (tenant_id = current_setting('app.tenant_id')::uuid);
-- per transaction: SET LOCAL app.tenant_id = '<from principal>';
```

Caveat: with PgBouncer transaction pooling use `SET LOCAL` inside the transaction, never
session-level `SET`. Table owners bypass RLS unless `FORCE ROW LEVEL SECURITY`.

## 3. Grep heuristics for reviews

Search for object access by bare identifier and verify a scope exists nearby:

```text
findById(  getById(  get(id  .find(  WHERE id = ?  WHERE id = $1  :id  {id}  params.id
```

Also check: list/search/export endpoints (often forget tenant filters), bulk operations
(`ids[]` arrays — every id must be checked), GraphQL resolvers and nested fields,
file download URLs, webhooks/callbacks that accept resource IDs.

## 4. Mass assignment

- Bind input to request DTOs with explicit fields; never `entity.update(**body)`.
- Fields like `role`, `tenant_id`, `owner_id`, `is_verified`, `balance`, `status` must never
  be client-writable unless a specific privileged action allows it.
- Response DTOs: never serialize entities directly (leaks `password_hash`, internal flags).

## 5. Policy testing

Write a table-driven test matrix: rows = (role/relationship, action, resource state),
column = expected decision. Include at least:

- owner vs non-owner same tenant
- same role, different tenant
- deleted/archived resource
- privilege escalation attempts (user setting own role)
