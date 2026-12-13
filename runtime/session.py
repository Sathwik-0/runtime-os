"""RuntimeOS session lifecycle management."""
import json
import uuid
from runtime.db import get_conn, is_demo_mode
from runtime.models import TaskPayload


def _reasoning_depth(tier: str) -> str:
    return {"T0": "minimal", "T1": "minimal", "T2": "standard", "T3": "full", "T4": "governance"}.get(tier, "standard")


async def create_session(task: TaskPayload) -> uuid.UUID | str:
    if is_demo_mode():
        from runtime import demo_db
        return demo_db.create_session(
            task.project_id, task.task, task.tier, task.mode,
            task.shared_context.model_dump(), _reasoning_depth(task.tier)
        )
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
    if is_demo_mode():
        from runtime import demo_db
        demo_db.advance_state(session_id, to_state, state_name, notes, duration_ms)
        return
    async with get_conn() as conn:
        await conn.execute(
            "SELECT advance_session_state($1, $2, $3, $4, $5)",
            session_id, to_state, state_name, notes, duration_ms
        )


def summarize_llm_usage(llm_calls: list[dict]) -> dict:
    return {
        "input_tokens": sum(c.get("input_tokens", 0) for c in llm_calls),
        "output_tokens": sum(c.get("output_tokens", 0) for c in llm_calls),
        "cost_usd": round(sum(c.get("cost_usd_approx", 0.0) for c in llm_calls), 6),
    }


async def complete_session(session_id: str, sections: list[str], llm_calls: list[dict] | None = None):
    usage = summarize_llm_usage(llm_calls or [])
    if is_demo_mode():
        from runtime import demo_db
        demo_db.complete_session(session_id, sections, usage)
        return
    async with get_conn() as conn:
        await conn.execute(
            """UPDATE orchestration_sessions
               SET status='completed', output_sections=$2,
                   total_input_tokens=$3, total_output_tokens=$4, total_llm_cost_usd=$5,
                   total_duration_ms=(SELECT COALESCE(SUM(duration_ms),0)
                                      FROM orchestration_state_log WHERE session_id=$1),
                   completed_at=now(), updated_at=now()
               WHERE id=$1""",
            session_id, sections, usage["input_tokens"], usage["output_tokens"], usage["cost_usd"]
        )


async def record_validation(session_id: str, project_id: str, results: list[dict]):
    """Store validation check results and the session-level verdict.

    results: dicts with validation_type, tool_used, passed, skipped, blocking,
    output, duration_ms (see runtime.validation.CheckResult.as_record).
    Skipped checks (tool not installed, nothing to check) are stored but don't
    count towards the pass rate; a session passes only if no blocking check failed.
    """
    ran = [r for r in results if not r.get("skipped")]
    tool_runs = [r for r in ran if r.get("tool_used")]
    tool_pass_rate = (round(sum(1 for r in tool_runs if r["passed"]) / len(tool_runs), 3)
                      if tool_runs else None)
    validation_passed = not any(r.get("blocking") and not r["passed"] for r in ran)
    if is_demo_mode():
        from runtime import demo_db
        demo_db.record_validation(session_id, project_id, results, validation_passed, tool_pass_rate)
        return validation_passed
    async with get_conn() as conn:
        for r in results:
            await conn.execute(
                """INSERT INTO validation_results
                   (session_id, project_id, validation_type, tool_used, passed, output, duration_ms)
                   VALUES ($1::uuid, $2, $3, $4, $5, $6, $7)""",
                session_id, project_id, r["validation_type"], r.get("tool_used"),
                r["passed"], r.get("output"), r.get("duration_ms")
            )
        await conn.execute(
            """UPDATE orchestration_sessions SET validation_passed=$2, tool_pass_rate=$3,
               updated_at=now() WHERE id=$1::uuid""",
            session_id, validation_passed, tool_pass_rate
        )
    return validation_passed


async def get_session_summary(session_id: str) -> dict | None:
    """Fields runtime.simple returns for a session, from either backend."""
    if is_demo_mode():
        from runtime import demo_db
        return demo_db.get_session(session_id)
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """SELECT status, output_sections, total_llm_cost_usd,
                      total_duration_ms, validation_passed, tool_pass_rate,
                      reconciliation_notes
               FROM orchestration_sessions WHERE id=$1::uuid""",
            session_id
        )
    return dict(row) if row else None


async def record_tech_debt(project_id: str, session_id: str, title: str,
                           description: str, debt_type: str, severity: str, estimated_effort: str):
    async with get_conn() as conn:
        await conn.execute(
            """INSERT INTO tech_debt
               (project_id, session_id, title, description, debt_type, severity, estimated_effort)
               VALUES ($1,$2,$3,$4,$5,$6,$7)""",
            project_id, session_id, title, description, debt_type, severity, estimated_effort
        )
