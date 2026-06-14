# Troubleshooting

## Worker won't start

**Symptom:** `asyncpg.exceptions.InvalidPasswordError` or connection refused

**Fix:**
```bash
# Test database connection
psql $DATABASE_URL -c "SELECT 1;"

# Check env vars are loaded
python3 -c "import os; print(os.getenv('DATABASE_URL', 'NOT SET'))"
```

---

## Task stuck in queue

**Symptom:** Task dispatched but no session created

**Fix:**
```sql
-- Check queue depth
SELECT * FROM pgmq.read('task_queue', 1, 1);

-- Check retry state
SELECT msg_id, retry_count, last_error
FROM task_retry_state
WHERE promoted_to_dlq = false;

-- Check DLQ
SELECT * FROM pgmq.read('dlq', 300, 10);
```

Visibility timeout: if task takes > `TASK_VISIBILITY_SECS` (default 300s), it reappears. Increase if processing is slow.

---

## LLM calls failing

**Symptom:** `[rate_limit]` or `[auth_error]` in logs

**Fix:**
```sql
-- Check error distribution
SELECT error_code, COUNT(*)
FROM llm_generation_tracing
WHERE created_at > now() - INTERVAL '1 hour'
GROUP BY error_code;
```

- `rate_limit` → reduce WORKER_CONCURRENCY or add delays
- `auth_error` → check ANTHROPIC_API_KEY
- `context_length` → task description too long; add length limit

---

## Tools not found

**Symptom:** `FileNotFoundError: ruff not installed` in tool execution log

**Fix:**
```bash
pip install ruff mypy pytest pytest-json-report bandit
# For trivy: https://aquasecurity.github.io/trivy/latest/getting-started/installation/
# For tsc: npm install -g typescript
```

Or use Docker — the Dockerfile installs all tool binaries.

---

## Memory recall empty

**Symptom:** `recalled 0 memory entries` on a known project

**Fix:**
```sql
-- Check memory exists
SELECT COUNT(*), AVG(confidence)
FROM memory_decisions
WHERE project_id = 'your-project';

-- Check embeddings populated
SELECT COUNT(*) FROM memory_decisions
WHERE project_id = 'your-project' AND embedding IS NULL;
```

If `embedding IS NULL` → OPENAI_API_KEY not set or embedding call failed.

---

## Supabase schema missing tables

**Symptom:** `relation "memory_decisions" does not exist`

**Fix:**
```bash
bash scripts/db-check.sh
# Apply missing migrations:
psql $DATABASE_URL -f supabase/schema.sql
```

---

## High costs

**Fix:**
```bash
# Set per-task budget
MAX_TASK_COST_USD=0.10  # in .env

# Check which sessions are expensive
SELECT tier, mode, AVG(total_llm_cost_usd), MAX(total_llm_cost_usd)
FROM orchestration_sessions
GROUP BY tier, mode
ORDER BY avg DESC;
```

---

## Validation always failing

**Symptom:** Every T2 session fails at static_analysis stage

**Fix:**
```sql
-- See which tool fails
SELECT tool_name, exit_code, stderr_summary
FROM tool_execution_log
WHERE passed = false
ORDER BY created_at DESC
LIMIT 10;
```

If `ruff` fails on generated code, the generated code has lint errors. This is expected — check the session output for details.
