"""Smoke test: verify queue operations work."""
import pytest
import asyncio
import os


@pytest.mark.asyncio
async def test_queue_send_receive():
    """Task can be sent to queue and read back."""
    if not os.getenv("DATABASE_URL"):
        pytest.skip("DATABASE_URL not set")

    from runtime.db import init_pool, close_pool
    from runtime.queue import send_task, read_task, ack_task

    await init_pool()
    try:
        await send_task(
            project_id="test-project",
            task="Test task for smoke test",
            tier="T0",
            mode="PRODUCT"
        )
        result = await read_task(visibility_secs=30)
        assert result is not None
        msg_id, payload = result
        assert payload["project_id"] == "test-project"
        assert payload["tier"] == "T0"
        await ack_task(msg_id)
    finally:
        await close_pool()
