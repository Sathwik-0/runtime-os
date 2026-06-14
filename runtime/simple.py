"""
RuntimeOS Simple API — synchronous wrapper for quick integration.

Usage:
    from runtime.simple import run_task, get_result

    result = run_task(
        project_id="my-project",
        task="Write a Python function that validates email addresses",
        tier="T1"
    )
    print(result["status"])   # completed
    print(result["output"])   # the generated code

No worker process needed — runs inline.
"""
import asyncio
import os
import uuid
import time
import logging
from typing import Optional
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger(__name__)


def run_task(
    project_id: str,
    task: str,
    tier: str = "T1",
    mode: str = "PRODUCT",
    shared_context: Optional[dict] = None,
    timeout_secs: int = 120,
    verbose: bool = False
) -> dict:
    """
    Run a RuntimeOS task synchronously — no background worker needed.
    Returns the session result when complete.

    Args:
        project_id:     Your project identifier
        task:           What to build (be specific)
        tier:           T0=script, T1=feature, T2=production, T3=AI/platform, T4=enterprise
        mode:           PRODUCT, AI_SYSTEMS, INFRA, AUDIT, or FAST
        shared_context: Override environment, scaling, compliance settings
        timeout_secs:   Max wait time (default 120s)
        verbose:        Print state transitions as they happen

    Returns:
        dict with: status, session_id, output_sections, cost_usd, duration_ms,
                   validation_passed, tool_pass_rate, error (if any)

    Example:
        result = run_task(
            project_id="my-app",
            task="Build a Python function to parse CSV files and return summary stats",
            tier="T0"
        )
    """
    return asyncio.run(_run_task_async(
        project_id=project_id,
        task=task,
        tier=tier,
        mode=mode,
        shared_context=shared_context or {},
        timeout_secs=timeout_secs,
        verbose=verbose
    ))


async def _run_task_async(
    project_id: str, task: str, tier: str, mode: str,
    shared_context: dict, timeout_secs: int, verbose: bool
) -> dict:
    from runtime.db import init_pool, close_pool, get_conn
    from runtime.models import TaskPayload, SharedContext
    from runtime.session import create_session
    from runtime.state_machine import run as run_state_machine

    await init_pool()
    session_id = None

    try:
        # Build task payload
        ctx = SharedContext(**{**{"environment": "local"}, **shared_context})
        task_payload = TaskPayload(
            project_id=project_id,
            task=task,
            tier=tier,
            mode=mode,
            shared_context=ctx
        )

        # Create session
        session_id = str(await create_session(task_payload))
        if verbose:
            print(f"[RuntimeOS] Session started: {session_id[:8]} | tier={tier} mode={mode}")

        # Run state machine with timeout
        try:
            await asyncio.wait_for(
                run_state_machine(task_payload, session_id),
                timeout=timeout_secs
            )
        except asyncio.TimeoutError:
            return {
                "status": "timeout",
                "session_id": session_id,
                "error": f"Task exceeded {timeout_secs}s timeout",
                "output_sections": [],
                "cost_usd": None,
                "duration_ms": timeout_secs * 1000,
                "validation_passed": None,
            }

        # Fetch result
        async with get_conn() as conn:
            row = await conn.fetchrow(
                """SELECT status, output_sections, total_llm_cost_usd,
                          total_duration_ms, validation_passed, tool_pass_rate,
                          reconciliation_notes
                   FROM orchestration_sessions WHERE id=$1""",
                session_id
            )

        if verbose:
            print(f"[RuntimeOS] Complete: {row['status']} | "
                  f"cost=${row['total_llm_cost_usd'] or 0:.4f} | "
                  f"duration={row['total_duration_ms'] or 0}ms")

        return {
            "status":              row["status"],
            "session_id":         session_id,
            "output_sections":    list(row["output_sections"] or []),
            "cost_usd":           row["total_llm_cost_usd"],
            "duration_ms":        row["total_duration_ms"],
            "validation_passed":  row["validation_passed"],
            "tool_pass_rate":     row["tool_pass_rate"],
            "reconciliation_notes": list(row["reconciliation_notes"] or []),
        }

    except Exception as e:
        logger.error(f"run_task error: {e}")
        return {
            "status": "error",
            "session_id": session_id,
            "error": str(e),
            "output_sections": [],
            "cost_usd": None,
            "duration_ms": None,
            "validation_passed": None,
        }
    finally:
        await close_pool()


def get_result(session_id: str) -> dict:
    """
    Fetch the result of a previously dispatched task by session ID.
    Use this when you dispatched via the worker and want to poll for completion.
    """
    return asyncio.run(_get_result_async(session_id))


async def _get_result_async(session_id: str) -> dict:
    from runtime.db import init_pool, close_pool, get_conn
    await init_pool()
    try:
        async with get_conn() as conn:
            row = await conn.fetchrow(
                """SELECT status, output_sections, total_llm_cost_usd,
                          total_duration_ms, validation_passed, tool_pass_rate
                   FROM orchestration_sessions WHERE id=$1""",
                session_id
            )
        if not row:
            return {"status": "not_found", "session_id": session_id}
        return {
            "status":             row["status"],
            "session_id":         session_id,
            "output_sections":    list(row["output_sections"] or []),
            "cost_usd":           row["total_llm_cost_usd"],
            "duration_ms":        row["total_duration_ms"],
            "validation_passed":  row["validation_passed"],
            "tool_pass_rate":     row["tool_pass_rate"],
        }
    finally:
        await close_pool()
