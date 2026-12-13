# Sample Output — SaaS API (T2 PRODUCT)

> **Note:** this is not a recorded run of the current pipeline. It shows the shape of the output; the cost, duration and tool results are illustrative.

**Task:** Build a REST API for a multi-tenant SaaS app with JWT auth and team invitations.
**Tier:** T2 | **Mode:** PRODUCT | **Environment:** startup | **Cost:** $0.04 | **Duration:** 47s

---

## Architecture Decision (State 6)

```json
{
  "decision": "FastAPI + PostgreSQL with row-level tenant isolation",
  "rationale": "Async-first, auto-generated docs, tenant_id enforced at query layer.",
  "alternatives": [
    {"option": "Django REST", "rejected_because": "Sync-first, heavier for startup scale"},
    {"option": "Separate DB per tenant", "rejected_because": "Ops burden too high at <10k users"}
  ],
  "tradeoffs": ["JWT revocation needs Redis if required", "Single DB = noisy-neighbor risk at scale"],
  "weakest_assumption": "tenant_id isolation sufficient — no cross-tenant query leakage",
  "first_failure_point": "Connection pool exhaustion under concurrent invitations"
}
```

## Files Produced (State 7 — TDD enforced, tests written first)

```
saas-api/
├── tests/
│   ├── test_auth.py          ← FIRST (TDD)
│   ├── test_projects.py
│   └── test_members.py
├── app/
│   ├── main.py
│   ├── auth.py               ← JWT + tenant_id from token (never from body)
│   ├── models.py             ← SQLAlchemy with TenantMixin
│   └── routers/projects.py
├── migrations/001_initial.py
├── Dockerfile
└── .env.example
```

## Validation Results (State 8)

```
[TOOL:ruff:check]  PASSED (180ms)  — 0 violations
[TOOL:mypy]        PASSED (2.1s)   — 0 type errors
[TOOL:pytest]      PASSED (4.8s)   — 14/14 tests passed
[TOOL:trivy:fs]    PASSED (12s)    — 0 CRITICAL CVEs
[DEPLOY CHECK]     PASSED          — Dockerfile + .env.example + /health verified
```

## Memory Written
```
[DECISION] Architecture: FastAPI + PostgreSQL multi-tenant SaaS
  confidence=0.80 (reasoning) → boosted to 0.95 after tool validation passed
  Future sessions on this project will recall this decision automatically.
```
