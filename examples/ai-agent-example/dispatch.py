"""Dispatch an AI agent task to RuntimeOS."""
import asyncio
import os
from dotenv import load_dotenv

load_dotenv()


async def main():
    from runtime.db import init_pool, close_pool
    from runtime.queue import send_task

    await init_pool()
    try:
        await send_task(
            project_id="agent-demo",
            task=(
                "Build a Python LLM agent that can search documentation, "
                "execute code snippets, and answer technical questions with citations. "
                "Use Claude with tool use, include a RAG pipeline over the docs, "
                "and add golden evals with at least 10 test cases."
            ),
            tier="T3",
            mode="AI_SYSTEMS",
            shared_context={
                "environment": "ai-native",
                "performance_profile": "latency-sensitive"
            }
        )
        print("✅ AI agent task dispatched")
    finally:
        await close_pool()


asyncio.run(main())
