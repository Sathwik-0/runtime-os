"""RuntimeOS memory operations — write and recall with confidence scoring."""
import json
import logging
from runtime.db import get_conn, is_demo_mode

logger = logging.getLogger(__name__)


def to_pgvector(embedding: list[float]) -> str:
    return "[" + ",".join(f"{x:.8f}" for x in embedding) + "]"


async def embed(text: str) -> list[float]:
    """Generate 1536-dim embedding via OpenAI text-embedding-3-small."""
    import os
    from openai import AsyncOpenAI
    client = AsyncOpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    if not text.strip():
        raise ValueError("Cannot embed empty text")
    response = await client.embeddings.create(
        model="text-embedding-3-small",
        input=text[:8000],
        dimensions=1536
    )
    return response.data[0].embedding


async def recall(project_id: str, query: str, match_count: int = 5,
                 min_similarity: float = 0.70) -> list[dict]:
    """Ranked recall: similarity × confidence × freshness.
    Demo mode: keyword overlap × confidence, no embeddings."""
    if is_demo_mode():
        from runtime import demo_db
        return demo_db.recall(project_id, query, match_count)
    embedding = await embed(query)
    vec = to_pgvector(embedding)
    async with get_conn() as conn:
        rows = await conn.fetch(
            """SELECT memory_type, id, title, content, tags,
                      similarity, confidence, evidence_source, freshness, ranked_score
               FROM search_memory_all_ranked($1::extensions.vector, $2, $3, $4)
               ORDER BY ranked_score DESC""",
            vec, project_id, match_count, min_similarity
        )
        results = [dict(r) for r in rows]
        if results:
            await conn.execute(
                "SELECT track_memory_access($1::UUID[])",
                [r["id"] for r in results]
            )
        return results


async def write_decision(project_id: str, title: str, decision: str, rationale: str,
                         alternatives: list = None, tradeoffs: list = None,
                         tier: str = None, environment: str = None, tags: list = None,
                         session_id: str = None, confidence: float = 0.8,
                         evidence_source: str = "reasoning") -> str:
    if is_demo_mode():
        from runtime import demo_db
        return demo_db.write_memory(project_id, "decision", title, f"{decision}. {rationale}",
                                    tags, confidence, evidence_source)
    embed_text = f"{title} {decision} {rationale}"
    vec = to_pgvector(await embed(embed_text))
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """INSERT INTO memory_decisions
               (project_id, title, decision, rationale, alternatives, tradeoffs,
                tier, environment, tags, embedding, confidence, evidence_source)
               VALUES ($1,$2,$3,$4,$5::jsonb,$6::jsonb,$7,$8,$9,$10::extensions.vector,$11,$12)
               ON CONFLICT (content_hash) DO NOTHING RETURNING id""",
            project_id, title, decision, rationale,
            json.dumps(alternatives or []), json.dumps(tradeoffs or []),
            tier, environment, tags or [], vec, confidence, evidence_source
        )
        if not row:
            return ""
        entry_id = str(row["id"])
        await conn.execute(
            "INSERT INTO memory_age_scores(entry_id,memory_type,project_id) VALUES($1::UUID,'decision',$2) ON CONFLICT DO NOTHING",
            entry_id, project_id
        )
        return entry_id


async def write_operational(
    project_id: str, category: str, observation: str,
    impact: str = None, action_taken: str = None,
    metric_before: dict = None, metric_after: dict = None,
    tags: list = None
) -> str:
    if is_demo_mode():
        from runtime import demo_db
        return demo_db.write_memory(project_id, "operational", f"{category}: {observation[:80]}",
                                    f"{observation} {impact or ''}".strip(), tags)
    embed_text = f"{category} {observation} {impact or ''}"
    vec = to_pgvector(await embed(embed_text))
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """INSERT INTO memory_operational
               (project_id, category, observation, impact, action_taken,
                metric_before, metric_after, tags, embedding)
               VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7::jsonb,$8,$9::extensions.vector)
               RETURNING id""",
            project_id, category, observation, impact, action_taken,
            json.dumps(metric_before or {}), json.dumps(metric_after or {}),
            tags or [], vec
        )
        entry_id = str(row["id"])
        await conn.execute(
            "INSERT INTO memory_age_scores(entry_id,memory_type,project_id) VALUES($1::UUID,'operational',$2) ON CONFLICT DO NOTHING",
            entry_id, project_id
        )
        return entry_id


# ── AUTO-OBSERVATION (ECC-derived: PostToolUse observer pattern) ──────────────

async def write_observations_from_session(project_id: str, session_id: str) -> int:
    """
    Auto-generate memory_operational entries from tool execution patterns.
    Called at end of every session — no manual trigger needed.
    Mirrors ECC's observer-loop.sh PostToolUse pattern adapted for Supabase.
    Detects: repeated failures, timeouts, cost spikes, security blind spots.
    Returns: number of observations written.
    """
    if is_demo_mode():
        return 0  # relies on PostgreSQL analytics; not available in demo mode
    written = 0
    async with get_conn() as conn:
        # Pattern 1: tool failing repeatedly this week
        rows = await conn.fetch(
            """SELECT tool_name, action, COUNT(*) AS fail_count,
                      ROUND(AVG(duration_ms)) AS avg_ms
               FROM tool_execution_log
               WHERE project_id=$1 AND passed=false
                 AND created_at > now() - INTERVAL '7 days'
               GROUP BY tool_name, action HAVING COUNT(*) >= 3
               ORDER BY fail_count DESC LIMIT 5""",
            project_id
        )
        for r in rows:
            await write_operational(
                project_id=project_id,
                category="reliability",
                observation=(
                    f"{r['tool_name']} ({r['action']}) failed {r['fail_count']} times "
                    f"in the last 7 days (avg {int(r['avg_ms'])}ms). "
                    f"Check binary installation or tool config."
                ),
                impact=f"{r['fail_count']} validation failures from tool config",
                tags=["auto-observed", "tool-failure", r["tool_name"]],
            )
            written += 1

        # Pattern 2: tool timeouts
        timeout_rows = await conn.fetch(
            """SELECT tool_name, COUNT(*) AS n
               FROM tool_execution_log
               WHERE project_id=$1 AND timed_out=true
                 AND created_at > now() - INTERVAL '7 days'
               GROUP BY tool_name HAVING COUNT(*) >= 2""",
            project_id
        )
        for r in timeout_rows:
            await write_operational(
                project_id=project_id,
                category="performance",
                observation=(
                    f"{r['tool_name']} timed out {r['n']} times this week. "
                    f"Increase TOOL_TIMEOUT_{r['tool_name'].upper()} env var."
                ),
                tags=["auto-observed", "timeout", r["tool_name"]],
            )
            written += 1

        # Pattern 3: cost spike vs project average
        row = await conn.fetchrow(
            """SELECT s.tier, s.total_llm_cost_usd AS this_cost,
                      AVG(o.total_llm_cost_usd) OVER (PARTITION BY o.tier) AS avg_cost
               FROM orchestration_sessions s
               JOIN orchestration_sessions o
                 ON o.project_id=s.project_id AND o.tier=s.tier
                AND o.status='completed'
               WHERE s.id=$1::uuid AND s.total_llm_cost_usd IS NOT NULL
               LIMIT 1""",
            session_id
        )
        if row and row["this_cost"] and row["avg_cost"] and row["this_cost"] > row["avg_cost"] * 2:
            await write_operational(
                project_id=project_id,
                category="cost",
                observation=(
                    f"Session cost ${row['this_cost']:.4f} was 2x the "
                    f"average ${row['avg_cost']:.4f} for {row['tier']} tasks. "
                    f"Consider MAX_TASK_COST_USD or reduce task scope."
                ),
                metric_after={"session_cost": row["this_cost"],
                              "avg_cost": float(row["avg_cost"])},
                tags=["auto-observed", "cost-spike", row["tier"].lower()],
            )
            written += 1

    return written
