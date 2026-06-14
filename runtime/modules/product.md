# PRODUCT ENGINEERING MODULE
# Activates for: SaaS, APIs, apps, production services (T2+)

## Architecture Checklist

Before implementation, verify:
- [ ] Service boundaries are clear and minimal
- [ ] Auth model defined (JWT, session, API keys, OAuth)
- [ ] Data model designed with migrations in mind
- [ ] API contract defined (REST/GraphQL/tRPC)
- [ ] Error handling strategy consistent across layers
- [ ] Background job strategy if async work needed

## Implementation Priorities

1. Core data model + migrations
2. Auth/authz layer
3. Core API routes
4. Business logic (pure, testable)
5. Background workers (if needed)
6. Admin/ops tooling

## Required Patterns

### API Design
- Versioned endpoints (e.g. `/v1/`)
- Consistent error envelope: `{ error: { code, message, details } }`
- Request validation at boundary (zod, pydantic, joi)
- Pagination on list endpoints (cursor preferred over offset for scale)

### Auth
- Never store plaintext secrets
- JWT: short expiry + refresh token rotation
- RBAC: define roles upfront, enforce at service layer not route layer
- Multi-tenant: always scope queries by tenant_id, never trust client-supplied tenant

### Database
- Migrations are code — version control them
- Index on foreign keys and frequently filtered columns
- Soft deletes where audit trail matters
- Connection pooling configured explicitly (don't rely on defaults)

### Testing Strategy (T2 minimum)
- Unit tests: business logic, validators, transformers
- Integration tests: API routes with real DB (testcontainers or embedded)
- At minimum: happy path + auth boundary + error case per route

## Background Jobs / Async Workers

When the system requires async work (email, webhooks, data processing):

**Queue choice:**
- Simple / low volume: PostgreSQL-backed queue (pgqueue, Procrastinate) — no extra infra
- Medium volume: Redis + BullMQ / Celery
- High volume / guaranteed delivery: SQS, RabbitMQ, Kafka

**Required patterns:**
- Idempotency key on every job — safe to retry without side effects
- Dead-letter queue (DLQ) for failed jobs after max retries — never silently drop
- Max retry count explicit (3–5 typical) with exponential backoff
- Job timeout set — never let a worker hang indefinitely
- Worker concurrency configured explicitly — don't rely on defaults

**Checklist:**
- [ ] DLQ configured and monitored (alert on DLQ depth > 0)
- [ ] Idempotency enforced on every job handler
- [ ] Job schema versioned (consumers may lag behind deploys)
- [ ] Worker handles graceful shutdown — drains in-flight jobs before exit

## Observability (T2+)
- Structured JSON logs with: request_id, user_id, tenant_id, duration_ms, status
- Health check endpoint: `/health` (liveness) + `/ready` (readiness)
- Track: error rate, p95 latency, queue depth (if async)

## Deployment Checklist
- [ ] Environment variables documented
- [ ] Secrets not in repo (use vault, env, or secrets manager)
- [ ] Dockerfile present with non-root user
- [ ] Health checks configured
- [ ] Graceful shutdown handled
- [ ] Zero-downtime deploy strategy defined

## Secret Lifecycle Governance

Secrets are not static values. They have a lifecycle: creation → scoping → rotation → revocation.
Missing any stage is a security incident waiting to happen.

### Secret Classification

| Class | Examples | Storage | Max Age |
|-------|----------|---------|---------|
| Service credentials | DB passwords, API keys | Vault / secrets manager | 90 days |
| Session signing keys | JWT secret | Secrets manager | 30 days |
| Deployment keys | CI/CD tokens, infra keys | CI secrets store | Rotate on personnel change |
| Temporary credentials | STS tokens, OAuth | Memory only — never persist | Minutes to hours |
| Internal service keys | Inter-service auth | Secrets manager | 180 days |

### Scoping Rule

Every secret must have the minimum required scope. A leaked key's blast radius = its scope.

```python
# Wrong — admin key shared everywhere
DB_URL = "postgresql://admin:pass@host/db"

# Right — scoped per service role
API_DB_URL  = "postgresql://api_svc:pass@host/db"    # read+write on api schema only
WORKER_DB_URL = "postgresql://worker:pass@host/db"   # read-only on queue tables
```

### Zero-Downtime Rotation Pattern

```
1. Generate new secret
2. Deploy: app accepts BOTH old and new (overlap window: 1 hour)
3. Update all consumers to new secret
4. Revoke old secret
5. Deploy: app accepts new secret only
```

Never rotate by deploying → switching → hoping. Old secret must stay valid during cutover.

### Leakage Prevention Rules

```python
# Never log any part of a secret value
logger.info(f"key={api_key[:4]}...")     # WRONG — leaks prefix
logger.info(f"key_id={key_id}")          # right — ID is not a secret

# Never include secrets in exception messages
raise ValueError(f"Auth failed for {secret_key}")   # WRONG
raise ValueError(f"Auth failed for key_id={key_id}") # right

# Never serialize long-lived tokens into responses
{"user": uid, "token": jwt_token}    # WRONG if token is long-lived
{"user": uid, "session_id": sid}     # right — sid maps to token server-side
```

### Checklist

- [ ] Every secret has a max_age defined
- [ ] Rotation does not require a deploy
- [ ] Old secret stays valid during rotation overlap window
- [ ] Rotation tested in staging before production
- [ ] No secret values in logs, errors, or response bodies
- [ ] T4/regulated: all secret access logged with who/when/which secret ID

## Rate Limiting

Every public API needs rate limiting. Implement at the API gateway or middleware layer —
never rely on database-level throttling alone.

### Strategy selection

| Traffic pattern | Recommended algorithm |
|-----------------|----------------------|
| Steady API usage | Token bucket (allows bursts up to bucket capacity) |
| Strict per-second | Fixed window (simplest, slight edge-case at boundary) |
| Sliding fairness | Sliding window log (most accurate, higher memory) |
| Per-user billing | Leaky bucket (smooth output rate) |

### Per-tenant rate limiting (multi-tenant SaaS)

```python
# middleware/rate_limit.py
import time
from fastapi import Request, HTTPException
import redis.asyncio as redis

r = redis.from_url(os.getenv("REDIS_URL"))

async def rate_limit(request: Request, limit: int = 100, window_secs: int = 60):
    """
    Sliding window rate limit keyed on tenant_id from auth token.
    Tenant_id from token — never from request body (Zone 4 isolation).
    """
    tenant_id = request.state.user.tenant_id  # from verified JWT
    key = f"rl:{tenant_id}:{int(time.time() // window_secs)}"
    count = await r.incr(key)
    await r.expire(key, window_secs * 2)

    if count > limit:
        raise HTTPException(
            status_code=429,
            detail={"error": "rate_limit_exceeded",
                    "retry_after": window_secs - (int(time.time()) % window_secs)}
        )
    # Return remaining quota in headers
    request.state.rate_limit_remaining = limit - count
```

### Required response headers

```
X-RateLimit-Limit: 100
X-RateLimit-Remaining: 43
X-RateLimit-Reset: 1717200060
Retry-After: 17   # only on 429
```

### Checklist

- [ ] Rate limit by tenant_id, not just IP (shared IPs in enterprise)
- [ ] Separate limits for read vs write operations
- [ ] 429 response includes `retry_after` seconds
- [ ] Rate limit headers on every response (not just 429)
- [ ] Burst allowance documented in API contract
- [ ] Monitoring: alert when >5% of requests hit rate limit
