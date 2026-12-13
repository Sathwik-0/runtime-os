# RuntimeOS — Quickstart

Two ways to run RuntimeOS:

- **Demo mode** — SQLite, no database to set up. Tasks run inline from Python.
- **Full mode** — Supabase (PostgreSQL + pgvector + pgmq) and a queue worker.

Both need **Python 3.12** (3.13 isn't supported yet: the pinned asyncpg and
pydantic don't build on it) and an Anthropic API key.

---

## 1. Install

```bash
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.lock        # exact versions; runtime/requirements.txt has the ranges
cp .env.example .env
```

`requirements.lock` includes ruff, mypy and pytest, which the validation pass
runs on generated code. [trivy](https://trivy.dev) is optional; without it the
security scan is recorded as skipped.

---

## 2a. Demo mode (no database)

Set in `.env`:

```bash
ANTHROPIC_API_KEY=your-key
RUNTIME_MODE=demo
```

Run a task inline:

```bash
python -c "
from runtime.simple import run_task
result = run_task(
    project_id='demo',
    task='Write a Python function that validates email addresses',
    tier='T1',
    verbose=True,
)
print(result)
"
```

`run_task` returns `status`, `session_id`, `output_sections`, `cost_usd`,
`duration_ms`, `validation_passed` and `tool_pass_rate`. The generated files
are in `$WORKING_DIR/<session_id>` (default `/tmp/workspace`), and everything
else is in the SQLite file at `DEMO_DB_PATH` (default `/tmp/runtime-os-demo.db`).

Demo mode differences:

- Memory recall uses keyword overlap instead of embeddings, so no OpenAI key is needed.
- There's no queue: `python -m runtime.main` exits in demo mode. Use `run_task`.
- The analytics views and auto-observations are PostgreSQL-only.

---

## 2b. Full mode (Supabase + worker)

### Configure

Fill in `.env`:

```bash
ANTHROPIC_API_KEY=your-key
OPENAI_API_KEY=your-key                 # embeddings for memory recall
SUPABASE_URL=https://your-project-ref.supabase.co
SUPABASE_SERVICE_KEY=your-service-role-key
DATABASE_URL=postgresql://postgres:your-db-password@db.your-project-ref.supabase.co:5432/postgres
WORKING_DIR=/tmp/workspace
WORKER_CONCURRENCY=2
```

Leave `RUNTIME_MODE` empty.

### Apply the schema

`schema.sql` enables the `vector`, `pgmq` and `pg_cron` extensions. If your
database refuses `CREATE EXTENSION`, enable them in Supabase under
Database → Extensions first. Then, from the repo root:

```bash
psql "$DATABASE_URL" -f supabase/run_all.sql
bash scripts/db-check.sh
```

`run_all.sql` applies `schema.sql`, `memory.sql`, `telemetry.sql`,
`policies.sql`, `functions.sql`, `seed.sql` and `analytics.sql` in order.
Check the seed data:

```sql
SELECT COUNT(*) FROM tool_registry;        -- 13
SELECT COUNT(*) FROM tool_routing_rules;   -- 9
```

### Start the worker

```bash
python -m runtime.main
```

You should see a `runtime_start` log line with the version and concurrency.
The worker polls `task_queue` every 2 seconds.

### Send a task

From Python:

```python
import asyncio
from runtime.db import init_pool, close_pool
from runtime.queue import send_task

async def main():
    await init_pool()
    await send_task("my-first-project", "Build a FastAPI /health endpoint", tier="T1")
    await close_pool()

asyncio.run(main())
```

Or with SQL / the smoke test:

```bash
bash scripts/smoke-test.sh
```

Or from TypeScript with the SDK in `sdk/` (it calls the `dispatch_task`
function from `supabase/functions.sql`, using the service role key).

Check the result:

```sql
SELECT task_summary, tier, status, validation_passed, tool_pass_rate,
       total_llm_cost_usd, completed_at
FROM orchestration_sessions
ORDER BY created_at DESC
LIMIT 1;
```

---

## What happens to a task

The state machine (`runtime/state_machine.py`) runs these states, skipping
some by tier:

```
[1]  TASK_CLASSIFICATION
[2]  SHARED_CONTEXT_LOCK   recall project memory (T2+)
[3]  CONSTRAINT_DETECTION  compliance scope other than none/internal-only → escalate
[4]  MODE_SELECTION
[5]  EXPERT_ACTIVATION     T3+: forced memory recall for named libraries/versions
[6]  ARCHITECTURE_PASS     LLM (T2+); decision written to memory
[7]  IMPLEMENTATION_PASS   LLM writes files, tests and verification commands
[8]  VALIDATION_PASS       files saved to $WORKING_DIR/<session_id>; tools run on them
[9]  DEPLOYMENT_PASS       Dockerfile, health check, documented env vars (T2+)
[10] AUDIT_PASS            security scan + summary of blocking failures (T4 or AUDIT mode)
[11] FINAL_OUTPUT
```

Tools run in state 8:

| Tier | Tools | Also checked |
|------|-------|--------------|
| T0 | none (files are still saved) | — |
| T1 | ruff, mypy | — |
| T2–T4 | ruff, mypy, pytest, trivy | TDD (every module has a test), deploy readiness |

A failing check sets `validation_passed = false` on the session; the session
still completes so you can inspect the output. A tool that isn't installed is
recorded as skipped and doesn't count either way.

**Escalation:** if state 3 finds a compliance scope that needs a human (for
example `hipaa`), the session is marked `escalated`, a row goes to
`orchestration_escalations` and a message to `escalation_queue`. No LLM calls
are made.

---

## Troubleshooting

**Worker exits immediately:** check `DATABASE_URL`; asyncpg fails fast on bad
credentials. In demo mode the worker always exits; use `run_task`.

**`pip install` fails on Python 3.13:** use Python 3.12.

**Task stuck in queue:** a task that takes longer than `TASK_VISIBILITY_SECS`
(default 300) reappears. Stuck tasks:
`SELECT * FROM task_retry_state WHERE promoted_to_dlq = false;`

**LLM calls failing:** check `ANTHROPIC_API_KEY`. Common error codes in the
logs: `rate_limit`, `context_length`, `auth_error`.

**A tool shows as skipped:** it isn't on `PATH` (or next to the Python
interpreter). `pip install ruff mypy pytest`; install trivy separately.

**Memory recall is empty:** expected on the first run. Memory builds as T2+
sessions complete.

---

## Analytics (full mode)

```sql
SELECT * FROM v_session_summary;
SELECT * FROM v_failure_patterns LIMIT 20;
SELECT * FROM v_cost_by_day WHERE project_id = 'my-first-project';
SELECT tool_name, pass_rate_pct FROM v_tool_reliability ORDER BY pass_rate_pct;
SELECT reason, recurrence_count FROM v_escalation_patterns WHERE recurrence_count > 1;
```

---

## Next steps

- `runtime/modules/memory.md` — how memory recall works
- `runtime/modules/tools.md` — tool trust levels
- `runtime/modules/validation.md` — the validation design
- `docs/` — architecture, deployment, security and telemetry
