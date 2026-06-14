"""RuntimeOS memory operations — write and recall with confidence scoring."""
import json
import logging
from runtime.db import get_conn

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
    """Ranked recall: similarity × confidence × freshness."""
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
