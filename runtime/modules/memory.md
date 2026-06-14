# MEMORY MODULE
# Activates for: T2+ tasks where persistent context improves architecture decisions
#
# LIVE BACKEND: Supabase project "claude skill"
# Tables: memory_decisions, memory_incidents, memory_operational, memory_evolution
# Search: search_memory_all(), search_decisions(), search_incidents()
# Queue:  pgmq task_queue, validation_queue, escalation_queue, dlq

---

## WHEN TO RECALL (before reasoning)

Always query memory BEFORE architecture or implementation decisions at T2+.

Recall triggers:
- Starting a new session on a known project
- Making a database, auth, or infra technology choice
- Designing a system that has been built before
- Encountering an error pattern that may have occurred before
- Any T3/T4 task — always recall first

Query: `search_memory_all(embedding, project_id, match_count=5, min_similarity=0.75)`

Memory recall prevents:
- Re-solving already solved problems
- Repeating past architectural mistakes
- Contradicting prior decisions without justification
- Missing known scaling bottlenecks

---

## WHAT GOES WHERE

### memory_decisions
Write when:
- A non-obvious technology or architecture choice is made
- An alternative was considered and rejected
- A tradeoff was accepted consciously

Fields to populate:
- `title`: short name of the decision ("Use pgvector over Pinecone")
- `decision`: what was chosen
- `rationale`: why — the reasoning that would help future sessions
- `alternatives`: array of rejected options with brief reason each
- `tradeoffs`: what was accepted in exchange
- `tier`, `environment`: from shared context contract

### memory_incidents
Write when:
- A production failure, regression, or outage occurs
- A significant bug is found and root-caused
- A deployment fails

Fields to populate:
- `severity`: critical / high / medium / low
- `root_cause`: the actual cause, not the symptom
- `resolution`: what fixed it
- `prevention`: what would prevent recurrence
- `affected`: which services/components

### memory_operational
Write when:
- A scaling bottleneck is discovered
- A performance observation is measured (not assumed)
- A cost anomaly is identified
- An infra pattern is validated in production

Fields to populate:
- `category`: scaling / performance / cost / reliability / security / observability / deployment
- `observation`: what was measured or observed
- `impact`: what it affected
- `metric_before` / `metric_after`: concrete numbers where available

### memory_evolution
Write when:
- A major architectural migration is completed
- A stack change is made
- A deprecation happens
- A significant refactor lands

Fields to populate:
- `change_type`: architecture / stack / migration / refactor / scaling / security / deprecation / addition
- `motivation`: why the change was made
- `before_state` / `after_state`: JSONB snapshots of relevant config/schema

---

## EMBEDDING STRATEGY

All memory entries require a `vector(1536)` embedding for semantic search.

Embedding input — concatenate these fields:
```
decisions:   title + " " + decision + " " + rationale
incidents:   title + " " + summary + " " + root_cause
operational: category + " " + observation + " " + impact
evolution:   change_type + " " + description + " " + motivation
```

Embedding model: `text-embedding-3-small` (OpenAI) or `text-embedding-004` (Google).
Dimension: 1536 — matches the vector column and HNSW indexes.

Without embeddings, entries are stored but not semantically searchable.
Always generate embeddings before INSERT.

---

## ORCHESTRATION STATE — HOW TO USE

### Starting a session
```sql
INSERT INTO orchestration_sessions
  (project_id, task_summary, tier, mode, shared_context, reasoning_depth)
VALUES
  ($1, $2, $3, $4, $5::jsonb, $6)
RETURNING id;
```

### Advancing state
```sql
SELECT advance_session_state(
  session_id  := $1,
  p_to_state  := $2,       -- 1–11
  p_state_name := $3,      -- e.g. 'IMPLEMENTATION PASS'
  p_notes     := $4,       -- optional context
  p_duration_ms := $5      -- time spent in previous state
);
```

### Recording tech debt (from self-critique loop)
```sql
INSERT INTO tech_debt
  (project_id, session_id, title, description, debt_type, severity, estimated_effort)
VALUES ($1, $2, $3, $4, $5, $6, $7);
```

### Escalating to human
```sql
INSERT INTO orchestration_escalations (session_id, reason, context)
VALUES ($1, $2, $3::jsonb);

-- Also push to escalation queue
SELECT pgmq.send('escalation_queue', $context::jsonb);
```

---

## QUEUE PATTERNS

### Dispatch a task
```sql
SELECT pgmq.send('task_queue', '{
  "session_id": "uuid",
  "project_id": "my-project",
  "task": "Build auth service",
  "tier": "T2",
  "mode": "PRODUCT"
}'::jsonb);
```

### Read and process
```sql
-- Visibility timeout: 30s (task_queue default)
SELECT * FROM pgmq.read('task_queue', 30, 1);

-- After successful processing:
SELECT pgmq.delete('task_queue', msg_id);

-- On failure (increment retry counter externally):
-- After max_retries exceeded, move to DLQ:
SELECT pgmq.send('dlq', message);
SELECT pgmq.delete('task_queue', msg_id);
```

### Send to validation
```sql
SELECT pgmq.send('validation_queue', '{
  "session_id": "uuid",
  "output_hash": "sha256...",
  "sections_produced": ["implementation", "deployment", "testing"],
  "self_critique": {...}
}'::jsonb);
```

---

## MEMORY RETRIEVAL — RANKED BY CONFIDENCE + FRESHNESS

Use `search_memory_all_ranked()` instead of `search_memory_all()` for T2+ recall.
Ranked retrieval scores each result as: `similarity × confidence × freshness`.

This means:
- A highly similar but stale, low-confidence reasoning-entry loses to a slightly less similar but recent, tool-confirmed decision
- Incident memories sourced from real outages rank above speculative operational notes
- Superseded decisions (`status='superseded'`) are excluded automatically

```python
async def recall(
    project_id: str,
    query: str,
    match_count: int = 5,
    min_similarity: float = 0.70   # lower threshold — confidence weighting filters noise
) -> list[dict]:
    """Ranked recall: similarity × confidence × freshness."""
    embedding = await embed(query)
    vec = to_pgvector(embedding)

    async with get_conn() as conn:
        rows = await conn.fetch(
            """
            SELECT memory_type, id, title, content, tags,
                   similarity, confidence, evidence_source,
                   freshness, ranked_score
            FROM search_memory_all_ranked($1::extensions.vector, $2, $3, $4)
            ORDER BY ranked_score DESC
            """,
            vec, project_id, match_count, min_similarity
        )
        results = [dict(r) for r in rows]
        if results:
            await conn.execute(
                "SELECT track_memory_access($1::UUID[])",
                [r["id"] for r in results]
            )
        return results
```

**Confidence source hierarchy** (highest to lowest authority):
1. `tool_output` — confirmed by executable tool (trivy, pytest, tsc)
2. `measured` — confirmed by profiling or telemetry
3. `incident` — confirmed by a production incident
4. `human` — confirmed by human review
5. `reasoning` — LLM reasoning only (default, lowest confidence)

## CONFIDENCE MANAGEMENT

### Writing with confidence

```python
await memory.write_decision(
    project_id=project_id,
    title="Use pgvector over Pinecone",
    decision="pgvector on Supabase",
    rationale="Sufficient for <1M vectors, no extra infra",
    confidence=0.8,          # reasoning-based — set explicitly
    evidence_source="reasoning"
)
```

### Boosting confidence after tool confirmation

```python
# After running benchmarks that confirm the decision:
await conn.execute(
    "SELECT confirm_decision_with_evidence($1, 'measured', 0.95)",
    decision_id
)
```

### Superseding an outdated decision

```python
# Old decision made when scale was <10k users — now at 500k:
await conn.execute(
    "SELECT supersede_decision($1, $2, 'Scale exceeded pgvector viable range')",
    old_decision_id, new_decision_id
)
# Old entry gets status='superseded' — excluded from future ranked recall
```

## MEMORY RETRIEVAL EXAMPLE

Before designing an auth system for project "acme":

```sql
SELECT * FROM search_memory_all(
  query_embedding := $embedding,   -- embed "authentication JWT multi-tenant"
  match_project_id := 'acme',
  match_count := 5,
  min_similarity := 0.75
);
```

If results include a prior decision: "Use short-lived JWTs + Redis blocklist" —
that decision context MUST inform the current architecture pass.
Do not contradict prior decisions without surfacing the conflict explicitly.

---

## MEMORY LIMITS

- Embeddings are required for semantic search — entries without them are invisible to recall
- min_similarity 0.75 is conservative — lower to 0.65 for broader recall on sparse projects
- `write_decision()` is idempotent via `content_hash` unique index — retrying the same decision is safe
- Memory does not auto-expire — pg_cron jobs handle archival at 90 days for sessions
- Cross-project memory isolation enforced by `ENABLE ROW LEVEL SECURITY` on all memory tables
- RLS policy uses `current_setting('app.project_id', TRUE)` — set this before any query:
  ```sql
  SET app.project_id = 'your-project-id';  -- or via connection pool session config
  ```
- Service role bypasses RLS — always use service key in orchestrator, never anon key

---

## MEMORY LIFECYCLE MANAGEMENT

Memory quality degrades over time without active management.
The lifecycle system prevents: bloat, noisy recall, contradicting prior decisions, cost explosion.

### Retention Policies

Set per project, per memory type. Stored in `memory_retention_policies`.

```sql
-- Keep all incidents forever for a production project
INSERT INTO memory_retention_policies
  (project_id, memory_type, retain_forever, priority_boost)
VALUES ('my-project', 'incident', true, 'critical');

-- Archive operational observations after 1 year
INSERT INTO memory_retention_policies
  (project_id, memory_type, archive_after_days, delete_after_days)
VALUES ('my-project', 'operational', 365, NULL);
```

Rules of thumb:
- Architecture decisions → retain forever, tag `architecture-core` for permanent preservation
- Critical incidents → retain forever
- Operational observations → archive after 1 year, delete after 3
- Project evolution → retain forever (migration history is always useful)

### Memory Aging

`pg_cron` runs `update_memory_aging()` daily at 3am.

Staleness score increases when entries are not recalled:
- Not accessed in 30 days → +0.01/day
- Not accessed in 90 days → +0.02/day
- Not accessed in 365 days → +0.05/day

Entries tagged `critical`, `permanent`, or `architecture-core` are never archived.
All others archive at staleness ≥ 0.9.

Recall resets staleness — accessed memories stay fresh:
```sql
SELECT track_memory_access($entry_ids::UUID[]);
```

### Contradiction Detection

Automatically runs on every `write_decision()` call.
Compares new entry embedding against existing decisions (cosine sim > 0.97).

High similarity + different conclusion = likely contradiction.
Contradictions are logged to `memory_contradictions`.

Weekly `pg_cron` job escalates unresolved contradictions older than 7 days.

**Resolution workflow:**
```sql
-- Review open contradictions
SELECT * FROM memory_contradictions
WHERE project_id = 'my-project' AND resolved = false;

-- Resolve: mark which entry wins
UPDATE memory_contradictions
SET resolved = true,
    resolution = 'Entry B supersedes Entry A — newer architecture decision',
    winning_entry_id = 'uuid-of-winning-entry',
    resolved_at = now()
WHERE id = 'contradiction-uuid';
```

### Compaction

Monthly `pg_cron` job flags high-staleness clusters for compaction review.
Compaction is not automatic — it requires human or orchestrator review.

When compacting manually:
```sql
-- Log the merge
INSERT INTO memory_compaction_log
  (project_id, memory_type, source_ids, target_id, reason, similarity_score)
VALUES ('my-project', 'decision', ARRAY['uuid1','uuid2'], 'uuid1', 'duplicate', 0.97);

-- Archive the merged entry
UPDATE memory_age_scores SET archived = true WHERE entry_id = 'uuid2';
```

### memory_evolution Age Scores

`memory_evolution` entries get age scores seeded on write (backfilled in migration 13).
Tag critical migrations with `permanent` to prevent archival:

```sql
UPDATE memory_evolution
SET tags = array_append(tags, 'permanent')
WHERE description ILIKE '%production%' OR change_type IN ('migration','architecture');
```

### Write Thresholds

Not everything deserves a memory entry. Write to memory only when:

| Worth writing | Not worth writing |
|---|---|
| Non-obvious technology choice | "Used Python" |
| Rejected alternative with reasoning | "Decided to write tests" |
| Production incident with root cause | "Got a 404 once" |
| Scaling bottleneck measured in production | "Might be slow someday" |
| Major architecture migration | "Updated a dependency" |

Low-signal entries pollute recall and raise contradiction detection noise.
When in doubt — don't write. Memory quality > memory quantity.
