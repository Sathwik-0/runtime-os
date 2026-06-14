# AI Engineering Runtime — Quickstart

Get from zero to a running session in 5 steps.

---


## Zero-Config Demo Mode

Don't have Supabase yet? Try demo mode first — runs with SQLite, no cloud DB needed.

```bash
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os
pip install -r runtime/requirements.txt
cp .env.example .env
# Only ANTHROPIC_API_KEY required for demo mode

RUNTIME_MODE=demo python -c "
from runtime.simple import run_task
result = run_task(
    project_id='demo',
    task='Write a Python function that validates email addresses',
    tier='T0',
    verbose=True
)
print('Status:', result['status'])
"
```

Demo mode uses SQLite instead of Supabase. Memory is in-process (not persisted between runs).
Perfect for evaluating RuntimeOS before setting up cloud infrastructure.

---

## PREREQUISITES

- Python 3.12+
- Supabase project (free tier works — this is the `claude skill` project)
- Anthropic API key
- OpenAI API key (for embeddings)
- Docker (for tool execution sandbox)

---

## STEP 1 — Clone and install

```bash
git clone <your-repo>/ai-engineering-orchestrator
cd ai-engineering-orchestrator
pip install -r requirements.txt
```

---

## STEP 2 — Configure environment

```bash
cp .env.example .env
```

Fill in `.env`:

```bash
SUPABASE_URL=https://<your-project-ref>.supabase.co
SUPABASE_SERVICE_KEY=<service-role-key>          # Settings → API → service_role
DATABASE_URL=postgresql://postgres:<password>@db.<ref>.supabase.co:5432/postgres
ANTHROPIC_API_KEY=<your-key>
OPENAI_API_KEY=<your-key>                        # used for embeddings only
WORKING_DIR=/tmp/workspace                        # where generated code is written
WORKER_CONCURRENCY=2                              # start low, scale up
LOG_LEVEL=INFO
```

---

## STEP 3 — Verify Supabase schema

The schema is already deployed (18 migrations). Confirm:

```bash
psql $DATABASE_URL -c "SELECT version FROM supabase_migrations.schema_migrations ORDER BY version;"
```

Should show 18 rows. If not, apply migrations from `migrations/` in order.

Quick health check:

```sql
SELECT COUNT(*) FROM tool_registry;        -- should be 13
SELECT COUNT(*) FROM module_registry;      -- should be 6
SELECT COUNT(*) FROM tool_routing_rules;   -- should be 9
```

---

## STEP 4 — Start the worker

```bash
python -m orchestrator.main
```

You should see:
```json
{"ts":"...","lvl":"INFO","msg":"...","event":"worker_start","concurrency":2}
```

Worker is now polling `task_queue` every 2 seconds.

---

## STEP 5 — Send your first task

In a second terminal:

```bash
psql $DATABASE_URL -c "
SELECT pgmq.send('task_queue', '{
    \"project_id\": \"my-first-project\",
    \"task\": \"Build a FastAPI health check endpoint with a /health route\",
    \"tier\": \"T1\",
    \"mode\": \"PRODUCT\",
    \"shared_context\": {
        \"environment\": \"startup\",
        \"scaling_assumption\": \"<10k\"
    }
}'::jsonb);"
```

Watch the worker terminal — you'll see state transitions logged as structured JSON.

Check the result:

```sql
SELECT task_summary, tier, mode, status, completed_at
FROM orchestration_sessions
ORDER BY created_at DESC
LIMIT 1;
```

---

## WHAT HAPPENS NEXT

The worker drives the task through the 11-step state machine:

```
[1] TASK_CLASSIFICATION → T1, PRODUCT mode
[2] SHARED_CONTEXT_LOCK → recalls prior memory for project
[3] CONSTRAINT_DETECTION → no compliance flags
[4] MODE_SELECTION → PRODUCT
[5] EXPERT_ACTIVATION → Principal Architect
[6] ARCHITECTURE_PASS → LLM produces architecture (Sonnet)
[7] IMPLEMENTATION_PASS → LLM produces code + plan_tasks (Sonnet)
[8] VALIDATION_PASS → ruff + mypy run (T1 = lint only)
[9] DEPLOYMENT_PASS → checks Dockerfile + env vars
[11] FINAL_OUTPUT → sections: implementation, setup, tradeoffs
```

T1 skips security scan, schema validation, AI eval, and governance.
Use `tier: T2` for a full production API with all validation stages.

---

## TIER REFERENCE

| Tier | Use for | Validation | Modules loaded |
|------|---------|-----------|----------------|
| T0 | Single function, no deploy | None | None |
| T1 | Small feature, local only | Lint + typecheck | None |
| T2 | Production API, deployed | Lint + test + security + deploy check | product / infra |
| T3 | AI system, platform | Full pipeline + AI eval | ai-systems + memory |
| T4 | Enterprise, regulated | Full + governance + audit | All |

---

## TROUBLESHOOTING

**Worker exits immediately:**
Check `DATABASE_URL` — asyncpg will fail fast on bad credentials.

**Task stuck in queue:**
Check visibility timeout: `TASK_VISIBILITY_SECS=300`. If a task takes >300s it reappears.
View stuck tasks: `SELECT * FROM task_retry_state WHERE promoted_to_dlq = false;`

**LLM calls failing:**
Check `ANTHROPIC_API_KEY`. Error codes logged to `llm_generation_tracing.error_code`.
Common: `rate_limit` (back off), `context_length` (reduce task detail), `auth_error` (bad key).

**Tool not found:**
Tools (ruff, mypy, pytest, trivy) must be installed in the container.
For local dev: `pip install ruff mypy pytest pytest-json-report bandit`

**Memory recall empty:**
First run has no memory — that's correct. Memory builds as sessions complete.
Check: `SELECT COUNT(*) FROM memory_decisions WHERE project_id = 'my-first-project';`

---

## OPERATIONAL INTELLIGENCE

Once you have sessions running, query the analytics views:

```sql
-- System health at a glance
SELECT * FROM v_session_summary;

-- What's failing and why
SELECT * FROM v_failure_patterns LIMIT 20;

-- Cost trend this week
SELECT * FROM v_cost_by_day
WHERE project_id = 'my-first-project'
  AND day > now() - INTERVAL '7 days';

-- Which tools are unreliable
SELECT tool_name, pass_rate_pct, failed, timed_out
FROM v_tool_reliability
ORDER BY pass_rate_pct ASC LIMIT 10;

-- Escalations happening repeatedly
SELECT reason, recurrence_count
FROM v_escalation_patterns
WHERE recurrence_count > 1;

-- Memory quality over time
SELECT avg_confidence, tool_confirmed, reasoning_only
FROM v_memory_quality
WHERE project_id = 'my-first-project';
```

---

## NEXT STEPS

- Read `modules/memory.md` — how memory recall improves over time
- Read `modules/tools.md` — configure tool trust levels and routing
- Read `modules/validation.md` — tune validation pipeline for your stack
- Read `modules/debugging.md` — 4-phase debug process when things fail
