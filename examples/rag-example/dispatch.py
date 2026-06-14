"""Dispatch a RAG pipeline task to RuntimeOS."""
import asyncio
from dotenv import load_dotenv

load_dotenv()


async def main():
    from runtime.db import init_pool, close_pool
    from runtime.queue import send_task

    await init_pool()
    try:
        await send_task(
            project_id="rag-demo",
            task=(
                "Build a RAG pipeline over internal PDF documentation. "
                "Chunk PDFs with 512-token chunks and 64-token overlap. "
                "Store embeddings in pgvector. "
                "Add cross-encoder reranking before generation. "
                "Return answers with source citations. "
                "Include deepeval regression tests."
            ),
            tier="T3",
            mode="AI_SYSTEMS",
            shared_context={
                "environment": "ai-native",
                "cost_sensitivity": "medium"
            }
        )
        print("✅ RAG task dispatched")
    finally:
        await close_pool()


asyncio.run(main())
