"""Demonstrate RuntimeOS memory: write, recall, boost confidence."""
import asyncio
from dotenv import load_dotenv

load_dotenv()


async def main():
    from runtime.db import init_pool, close_pool
    from runtime.memory import write_decision, recall

    await init_pool()
    try:
        print("Writing architecture decision...")
        entry_id = await write_decision(
            project_id="memory-demo",
            title="Use pgvector over Pinecone",
            decision="pgvector on Supabase",
            rationale="Sufficient for <1M vectors, no extra infra, colocated with app DB",
            confidence=0.8,
            evidence_source="reasoning",
            tags=["database", "vectors", "architecture"]
        )
        print(f"  Written: {entry_id}")

        print("\nRecalling relevant decisions...")
        results = await recall("memory-demo", "vector database architecture choice", match_count=3)
        for r in results:
            print(f"  [{r['memory_type']}] {r['title']}")
            print(f"    confidence={r['confidence']:.2f} source={r['evidence_source']} score={r['ranked_score']:.3f}")

        print("\n✅ Memory demo complete")
    finally:
        await close_pool()


asyncio.run(main())
