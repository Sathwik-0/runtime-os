"""RuntimeOS session lifecycle management."""
import json
import uuid
from runtime.db import get_conn
from runtime.models import TaskPayload


def _reasoning_depth(tier: str) -> str:
    return {"T0": "minimal", "T1": "minimal", "T2": "standard", "T3": "full", "T4": "governance"}.get(tier, "standard")


async def create_session(task: TaskPayload) -> uuid.UUID:
    async with get_conn() as conn:
        # STALE SESSION DETECTION (ECC-derived: ck skill goal-mismatch detection)
        # Warn if same project already has an active session older than 1 hour.
        # Prevents silent parallel duplicate sessions from worker restarts.
        import logging, json as _json
        _logger = logging.getLogger(__name__)
        stale = await conn.fetchrow(
            """SELECT id, task_summary, created_at
               FROM orchestration_sessions
               WHERE project_id=$1 AND status='active'
                 AND created_at < now() - INTERVAL '1 hour'
               ORDER BY created_at DESC LIMIT 1""",
            task.project_id
        )
        if stale:
            _logger.warning(_json.dumps({
                "event": "stale_session_detected",
                "project_id": task.project_id,
                "stale_session_id": str(stale["id"]),
                "stale_task": (stale["task_summary"] or "")[:60],
                "age": ">1 hour",
                "action": "marking_abandoned_before_new_session"
            }))
            # Mark stale session as abandoned — it's likely a crash or worker restart
            await conn.execute(
                """UPDATE orchestration_sessions
                   SET status='abandoned', updated_at=now()
                   WHERE id=$1""",
                stale["id"]
            )

        row = await conn.fetchrow(
            """
            INSERT INTO orchestration_sessions
              (project_id, task_summary, tier, mode, shared_context, reasoning_depth)
            VALUES ($1, $2, $3, $4, $5::jsonb, $6)
            RETURNING id
            """,
            task.project_id, task.task, task.tier, task.mode,
            json.dumps(task.shared_context.model_dump()),
            _reasoning_depth(task.tier)
        )
        return row["id"]


async def advance_state(session_id: str, to_state: int, state_name: str,
                        notes: str = None, duration_ms: int = None):
    async with get_conn() as conn:
        await conn.execute(
            "SELECT advance_session_state($1, $2, $3, $4, $5)",
            session_id, to_state, state_name, notes, duration_ms
        )


async def complete_session(session_id: str, sections: list[str]):
    async with get_conn() as conn:
        await conn.execute(
            """UPDATE orchestration_sessions
               SET status='completed', output_sections=$2, completed_at=now()
               WHERE id=$1""",
            session_id, sections
        )


async def record_tech_debt(project_id: str, session_id: str, title: str,
                           description: str, debt_type: str, severity: str, estimated_effort: str):
    async with get_conn() as conn:
        await conn.execute(
            """INSERT INTO tech_debt
               (project_id, session_id, title, description, debt_type, severity, estimated_effort)
               VALUES ($1,$2,$3,$4,$5,$6,$7)""",
            project_id, session_id, title, description, debt_type, severity, estimated_effort
        )
