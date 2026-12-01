# Backend Engineering Skills

Bộ **4 Agent Skills** thực chiến được xây dựng từ [Cẩm Nang Nền Tảng Backend Engineering](docs/backend-engineering-handbook.md), thiết kế theo nguyên tắc **Progressive Disclosure** (mỗi `SKILL.md` ngắn gọn ~100–130 dòng, chi tiết kỹ thuật và mẫu cấu hình nằm trong `references/`).

## Kiến trúc 4 Skills

| Skill | Phạm vi (trong 15 khái niệm) | Khi nào kích hoạt |
| --- | --- | --- |
| [`backend-security-guard`](skills/backend-security-guard/SKILL.md) | 01. AuthN · 02. AuthZ · 08. Rate Limiting | Thiết kế/review API, auth middleware, JWT/session/cookie, phân quyền, IDOR, rate limit |
| [`backend-data-architect`](skills/backend-data-architect/SKILL.md) | 03. Caching · 04. Indexing · 05. Transactions · 06. Pooling · 07. Pagination | Thiết kế schema, tối ưu `EXPLAIN`, concurrency/outbox, sizing pool, phân trang, Redis cache |
| [`backend-resilience-engineer`](skills/backend-resilience-engineer/SKILL.md) | 09. Queues · 10. Timeouts · 11. Retries · 12. Idempotency | Gọi HTTP/gRPC/payment ngoài, timeout/deadline, retry/circuit breaker, idempotency, worker queue |
| [`backend-infra-observability`](skills/backend-infra-observability/SKILL.md) | 13. Load Balancing · 14. Logging · 15. Observability | L4/L7 LB, K8s probes & graceful shutdown, JSON logging & PII/audit, OTel RED/USE/SLO |

## Cấu trúc thư mục

```text
.
├── docs/
│   └── backend-engineering-handbook.md
├── README.md
├── scripts/
│   └── validate_skills.py
└── skills/
    ├── backend-security-guard/
    │   ├── SKILL.md
    │   └── references/
    │       ├── auth-patterns.md
    │       ├── authz-models.md
    │       └── rate-limiting.md
    ├── backend-data-architect/
    │   ├── SKILL.md
    │   └── references/
    │       ├── cache-patterns.md
    │       ├── pooling-and-pagination.md
    │       ├── sql-tuning-checklist.md
    │       └── transactions-concurrency.md
    ├── backend-resilience-engineer/
    │   ├── SKILL.md
    │   └── references/
    │       ├── idempotency-state-machine.md
    │       ├── queues-and-consumers.md
    │       └── timeouts-and-retries.md
    └── backend-infra-observability/
        ├── SKILL.md
        └── references/
            ├── load-balancing-and-health.md
            └── otel-and-logging.md
```

## Cách cài đặt & sử dụng

Tùy công cụ đang dùng, copy hoặc symlink thư mục `skills/*` vào vị trí tương ứng:

- **Antigravity (project):** `.agents/skills/` trong repo dự án
- **Antigravity (global):** `~/.gemini/config/skills/`
- **Claude Code:** `.claude/skills/` (project) hoặc `~/.claude/skills/` (global)
- **Cursor / Windsurf / Agents convention:** `.agents/skills/`

Ví dụ cài đặt global cho Antigravity:

```bash
mkdir -p ~/.gemini/config/skills
ln -s "$PWD/skills/"* ~/.gemini/config/skills/
```

## Kiểm tra cấu trúc skills

```bash
python3 scripts/validate_skills.py
```
