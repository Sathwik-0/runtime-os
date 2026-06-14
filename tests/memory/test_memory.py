"""Memory write and recall tests."""
import pytest
import os


@pytest.mark.asyncio
async def test_memory_write_recall():
    """Decision written can be recalled semantically."""
    if not os.getenv("DATABASE_URL") or not os.getenv("OPENAI_API_KEY"):
        pytest.skip("DATABASE_URL or OPENAI_API_KEY not set")

    from runtime.db import init_pool, close_pool
    from runtime.memory import write_decision, recall

    await init_pool()
    try:
        entry_id = await write_decision(
            project_id="test-memory",
            title="Test: Use FastAPI over Flask",
            decision="FastAPI",
            rationale="Better async support and auto-generated docs",
            confidence=0.8,
            evidence_source="reasoning"
        )
        assert entry_id != ""

        results = await recall("test-memory", "web framework async Python", match_count=3)
        assert len(results) > 0
        assert any(r["title"] == "Test: Use FastAPI over Flask" for r in results)
    finally:
        await close_pool()
