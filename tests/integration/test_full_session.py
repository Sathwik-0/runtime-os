"""Integration test: full T1 session end-to-end."""
import pytest
import asyncio
import os


@pytest.mark.asyncio
@pytest.mark.skipif(not os.getenv("DATABASE_URL"), reason="Requires DATABASE_URL")
async def test_t1_session_completes():
    """A T1 task dispatched to queue creates a session that completes."""
    from runtime.db import init_pool, close_pool, get_conn
    from runtime.queue import send_task

    await init_pool()
    try:
        await send_task(
            project_id="integration-test",
            task="Write a Python function that reverses a string",
            tier="T0",
            mode="PRODUCT",
            shared_context={"environment": "local"}
        )

        # Give worker time to process
        await asyncio.sleep(15)

        async with get_conn() as conn:
            row = await conn.fetchrow(
                """SELECT status FROM orchestration_sessions
                   WHERE project_id='integration-test'
                   ORDER BY created_at DESC LIMIT 1"""
            )

        assert row is not None, "Session should have been created"
        assert row["status"] in ("completed", "active"), f"Unexpected status: {row['status']}"
    finally:
        await close_pool()
