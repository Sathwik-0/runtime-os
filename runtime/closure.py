"""
RuntimeOS execution closure — reconcile, telemetry, session memory.
Closes the feedback loop between tool results and reasoning.
"""
import json
import logging
from runtime.db import get_conn

logger = logging.getLogger(__name__)


async def reconcile_execution(
    session_id: str,
    architecture: dict,
    tool_evidence: list[str],
    validation_passed: bool
) -> dict:
    """Compare architectural assumptions against actual tool results."""
    mismatches, notes = [], []

    arch_confidence = architecture.get("confidence", 0.8)
    if arch_confidence >= 0.8 and not validation_passed:
        mismatches.append(
            f"Architecture confidence was {arch_confidence:.0%} but validation failed"
        )
        notes.append("Reasoning was over-confident — tool results contradicted assumptions")

    weakest = architecture.get("weakest_assumption", "")
    if weakest and not validation_passed:
        mentioned = any(
            any(w.lower() in ev.lower() for w in weakest.split()[:3])
            for ev in tool_evidence if "FAIL" in ev
        )
        if not mentioned:
            mismatches.append("Failure area not predicted by self-critique")
            notes.append("Blind spot detected — failure was outside predicted weakness")

    trivy_failed = any("trivy" in ev and "FAIL" in ev for ev in tool_evidence)
    if trivy_failed and "security" not in str(architecture.get("tradeoffs", [])).lower():
        mismatches.append("Security not flagged in architecture but trivy found vulnerabilities")

    if mismatches or notes:
        async with get_conn() as conn:
            await conn.execute(
                "UPDATE orchestration_sessions SET reconciliation_notes=$2, updated_at=now() WHERE id=$1::uuid",
                session_id, (mismatches + notes)
            )

    result = {
        "mismatches": mismatches,
        "notes": notes,
        "reasoning_was_accurate": len(mismatches) == 0,
        "confidence_adjustment": -0.1 * len(mismatches)
    }
    logger.info(json.dumps({
        "event": "execution_reconciled",
        "session_id": session_id,
        "mismatches": len(mismatches),
        "reasoning_accurate": result["reasoning_was_accurate"]
    }))
    return result


async def aggregate_telemetry(session_id: str, llm_calls: list[dict]) -> dict:
    """Aggregate session-level telemetry from all LLM calls and tool executions."""
    total_input = sum(c.get("input_tokens", 0) for c in llm_calls)
    total_output = sum(c.get("output_tokens", 0) for c in llm_calls)
    total_cost = sum(c.get("cost_usd_approx", 0.0) for c in llm_calls)

    async with get_conn() as conn:
        await conn.execute(
            """UPDATE orchestration_sessions
               SET total_input_tokens=$2, total_output_tokens=$3,
                   total_llm_cost_usd=$4, updated_at=now()
               WHERE id=$1::uuid""",
            session_id, total_input, total_output, round(total_cost, 6)
        )
        row = await conn.fetchrow(
            "SELECT * FROM aggregate_session_telemetry($1::uuid)", session_id
        )

    summary = {
        "total_input_tokens":  total_input,
        "total_output_tokens": total_output,
        "total_llm_cost_usd":  round(total_cost, 6),
        "total_duration_ms":   row["total_duration_ms"] if row else 0,
        "tool_pass_rate":      row["tool_pass_rate"] if row else None,
        "validation_passed":   row["validation_passed"] if row else None,
    }
    logger.info(json.dumps({"event": "telemetry_aggregated", "session_id": session_id, **summary}))
    return summary


async def write_session_memory(
    session_id: str, project_id: str,
    task: str, tier: str, mode: str,
    telemetry: dict, reconciliation: dict
):
    """Write session outcome to memory_operational — closes the feedback loop."""
    if tier in ("T0", "T1"):
        return

    from runtime.memory import write_operational
    observation = (
        f"{mode} task '{task[:80]}' completed at tier {tier}. "
        f"Validation: {'passed' if telemetry.get('validation_passed') else 'failed'}. "
        f"Tool pass rate: {telemetry.get('tool_pass_rate', 'N/A')}. "
        f"LLM cost: ${telemetry.get('total_llm_cost_usd', 0):.4f}. "
        f"Duration: {telemetry.get('total_duration_ms', 0)}ms."
    )
    impact = None
    if reconciliation.get("mismatches"):
        impact = f"Reasoning mismatches: {'; '.join(reconciliation['mismatches'][:2])}"

    await write_operational(
        project_id=project_id,
        category="performance",
        observation=observation,
        impact=impact,
        metric_after={
            "cost_usd":       telemetry.get("total_llm_cost_usd"),
            "duration_ms":    telemetry.get("total_duration_ms"),
            "tool_pass_rate": telemetry.get("tool_pass_rate"),
        },
        tags=["session", tier.lower(), mode.lower()]
    )
    # Auto-observation: ECC-derived PostToolUse observer pattern
    # Detect repeated failures, cost spikes, timeouts — write automatically
    try:
        from runtime.memory import write_observations_from_session
        obs_count = await write_observations_from_session(project_id, session_id)
        if obs_count:
            logger.info(json.dumps({
                "event": "auto_observations_written",
                "session_id": session_id,
                "count": obs_count
            }))
    except Exception as e:
        logger.warning(json.dumps({"event": "auto_observation_error", "error": str(e)}))

    logger.info(json.dumps({
        "event": "session_memory_written",
        "session_id": session_id, "project_id": project_id,
        "tier": tier, "mode": mode
    }))


async def record_llm_trace(session_id: str, project_id: str, fn_name: str, call_record: dict):
    """Write OTel-aligned LLM generation trace — called immediately per LLM call."""
    async with get_conn() as conn:
        await conn.execute(
            "SELECT record_llm_generation($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12)",
            session_id, project_id,
            call_record.get("trace_id"),
            fn_name,
            call_record.get("model", "unknown"),
            call_record.get("input_tokens", 0),
            call_record.get("output_tokens", 0),
            call_record.get("duration_ms"),
            call_record.get("cost_usd_approx", 0.0),
            call_record.get("finish_reason", "stop"),
            call_record.get("error_code"),
            call_record.get("error_message"),
        )
