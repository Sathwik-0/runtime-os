# Memory Architecture

RuntimeOS uses Supabase + pgvector for persistent, confidence-weighted semantic memory.

## Memory Types

| Layer | Table | Stores | Confidence default |
|-------|-------|--------|-------------------|
| Decision | `memory_decisions` | Architecture choices, rationale, alternatives | 0.8 (reasoning) |
| Incident | `memory_incidents` | Production failures, root causes, prevention | 0.9 (incident) |
| Operational | `memory_operational` | Scaling pain, cost observations, bottlenecks | 0.7 (measured) |
| Evolution | `memory_evolution` | Migrations, stack changes, deprecations | 0.8 (reasoning) |

## Confidence Scoring

Not all memories carry equal weight. Each entry has:
- `confidence` (0.0–1.0) — how reliable is this memory?
- `evidence_source` — where did it come from?

**Evidence source hierarchy (highest → lowest):**
1. `tool_output` — confirmed by pytest/trivy/tsc (most reliable)
2. `measured` — confirmed by profiling or telemetry
3. `incident` — confirmed by a production outage
4. `human` — confirmed by human review
5. `reasoning` — LLM reasoning only (default, lowest)

## Ranked Retrieval

`search_memory_all_ranked()` scores results as:
```
ranked_score = similarity × confidence × freshness
```

A tool-confirmed decision from last week outranks a similar reasoning-only decision from a year ago.

## Lifecycle

**Aging:** `update_memory_aging()` runs daily via pg_cron. Staleness increases when entries aren't recalled:
- Not accessed in 30 days → +0.01/day
- Not accessed in 90 days → +0.02/day  
- Not accessed in 365 days → +0.05/day

**Archival:** Entries with `staleness_score >= 0.9` are archived (excluded from recall).

**Contradiction detection:** `detect_contradictions()` runs on every `write_decision()`. Cosine similarity > 0.97 triggers a contradiction flag.

**Compaction:** Monthly pg_cron job flags high-staleness clusters for review.

## Memory States

```
active → deprecated → superseded → archived → invalidated
```

Superseded decisions are excluded from ranked recall automatically.

## Writing Memory

```python
# Architecture decision (reasoning-based, 0.8 confidence)
await memory.write_decision(
    project_id="my-project",
    title="Use pgvector over Pinecone",
    decision="pgvector on Supabase",
    rationale="Sufficient for <1M vectors, no extra infra",
    confidence=0.8,
    evidence_source="reasoning"
)

# After tool validation confirms it works — boost confidence
await conn.execute(
    "SELECT confirm_decision_with_evidence($1, 'tool_output', 0.95)",
    decision_id
)
```

## Recalling Memory

```python
# Ranked recall — similarity × confidence × freshness
prior = await memory.recall(
    project_id="my-project",
    query="database vector search architecture",
    match_count=5,
    min_similarity=0.70
)
# Returns: [{memory_type, title, content, confidence, evidence_source, ranked_score}]
```

## Supabase Setup

pgvector must be enabled. The schema is in `supabase/memory.sql`.

```sql
-- Verify pgvector is active
SELECT extname FROM pg_extension WHERE extname = 'vector';

-- Check memory tables
SELECT COUNT(*) FROM memory_decisions;
SELECT AVG(confidence) FROM memory_decisions WHERE status = 'active';
```
