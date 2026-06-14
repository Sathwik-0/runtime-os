"""RuntimeOS pgmq queue operations."""
import asyncpg
import os
import json
import logging
from runtime.db import get_conn

logger = logging.getLogger(__name__)


async def read_task(visibility_secs: int = 300):
    async with get_conn() as conn:
        rows = await conn.fetch(
            "SELECT msg_id, message FROM pgmq.read('task_queue', $1, 1)",
            visibility_secs
        )
        if not rows:
            return None
        row = rows[0]
        payload = json.loads(row["message"])
        await conn.execute(
            "SELECT record_task_attempt($1, 'task_queue', $2, $3::jsonb)",
            row["msg_id"], payload.get("project_id", "unknown"), json.dumps(payload)
        )
        return row["msg_id"], payload


async def ack_task(msg_id: int):
    async with get_conn() as conn:
        await conn.execute("SELECT pgmq.delete('task_queue', $1)", msg_id)


async def get_retry_count(msg_id: int) -> int:
    async with get_conn() as conn:
        row = await conn.fetchrow(
            "SELECT retry_count FROM task_retry_state WHERE msg_id = $1", msg_id
        )
        return row["retry_count"] if row else 0


async def record_failure(msg_id: int, error: str, attempt: int) -> bool:
    delay = min(60 * (2 ** (attempt - 1)), 300)
    async with get_conn() as conn:
        rows = await conn.fetch(
            "SELECT should_dlq, retry_count FROM record_task_failure($1, $2, $3)",
            msg_id, error, delay
        )
        return rows[0]["should_dlq"] if rows else True


async def send_to_dlq(msg_id: int, payload: dict, reason: str):
    payload_copy = {**payload, "dlq_reason": reason}
    async with get_conn() as conn:
        await conn.execute("SELECT promote_to_dlq($1, $2)", msg_id, reason)
        await conn.execute("SELECT pgmq.send('dlq', $1::jsonb)", json.dumps(payload_copy))
        await conn.execute("SELECT pgmq.delete('task_queue', $1)", msg_id)
    logger.error(json.dumps({"event": "task_dlq", "msg_id": msg_id, "reason": reason}))


async def send_task(project_id: str, task: str, tier: str = "T2", mode: str = "PRODUCT", shared_context: dict = None):
    """Convenience function: dispatch a task to the queue."""
    payload = {
        "project_id": project_id,
        "task": task,
        "tier": tier,
        "mode": mode,
        "shared_context": shared_context or {}
    }
    async with get_conn() as conn:
        await conn.execute("SELECT pgmq.send('task_queue', $1::jsonb)", json.dumps(payload))
