# Orchestration

## State Machine

RuntimeOS drives every task through an 11-step state machine. States are recorded with timing data in `orchestration_state_log`.

```
[1]  TASK_CLASSIFICATION   Detect tier, mode, environment, performance profile
[2]  SHARED_CONTEXT_LOCK   Lock environment, recall prior memory
[3]  CONSTRAINT_DETECTION  Check compliance, surface blockers
[4]  MODE_SELECTION        Select FAST / PRODUCT / AI_SYSTEMS / INFRA / AUDIT
[5]  EXPERT_ACTIVATION     Activate required specialists
[6]  ARCHITECTURE_PASS     Claude Sonnet with memory context
[7]  IMPLEMENTATION_PASS   TDD enforced, exact paths, verification commands
[7b] TOOL_ROUTING          Detect stack, load tool sequence
[8]  VALIDATION_PASS       Full executable pipeline
[9]  DEPLOYMENT_PASS       Artifact verification
[10] AUDIT_PASS            T4 or AUDIT mode only
[11] FINAL_OUTPUT          Sections scaled to tier
```

## Complexity Tiers

| Tier | Tasks | Validation | Est. cost |
|------|-------|-----------|-----------|
| T0 | Single function, regex, bug fix | None | ~$0.001 |
| T1 | Small feature, isolated module | Lint + typecheck | ~$0.005 |
| T2 | Production API, SaaS feature | Full pipeline | ~$0.05 |
| T3 | AI system, multi-service | Full + AI eval | ~$0.20 |
| T4 | Enterprise, regulated | Full + governance | ~$0.50 |

## Runtime Modes

| Mode | Activates for | Modules loaded |
|------|--------------|----------------|
| FAST | T0–T1 utilities | None |
| PRODUCT | SaaS, APIs, apps | product.md |
| AI_SYSTEMS | LLM, agents, RAG | ai-systems.md + memory.md |
| INFRA | CI/CD, Docker, K8s | infra.md |
| AUDIT | Security/arch review | audit.md |

## Dispatching Tasks

```bash
# Via psql
psql $DATABASE_URL -c "
SELECT pgmq.send('task_queue', '{
    \"project_id\": \"my-project\",
    \"task\": \"Build a JWT auth service with refresh tokens\",
    \"tier\": \"T2\",
    \"mode\": \"PRODUCT\",
    \"shared_context\": {
        \"environment\": \"startup\",
        \"scaling_assumption\": \"<10k\"
    }
}'::jsonb);"

# Via Python
from runtime.queue import send_task
await send_task(project_id="my-project", task="...", tier="T2", mode="PRODUCT")
```

## Durable Retries

Retry state persists in `task_retry_state` — survives worker restarts and multi-worker races.

- Max retries: configurable via `MAX_RETRIES` env var (default 3)
- Backoff: exponential (60s, 120s, 240s)
- After max retries: moved to `dlq` queue + escalation logged
