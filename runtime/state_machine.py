"""
RuntimeOS 11-step state machine.
Drives every task from classification to final output.
"""
import time
import json
import logging

logger = logging.getLogger(__name__)

STATES = {
    1: "TASK_CLASSIFICATION",
    2: "SHARED_CONTEXT_LOCK",
    3: "CONSTRAINT_DETECTION",
    4: "MODE_SELECTION",
    5: "EXPERT_ACTIVATION",
    6: "ARCHITECTURE_PASS",
    7: "IMPLEMENTATION_PASS",
    8: "VALIDATION_PASS",
    9: "DEPLOYMENT_PASS",
    10: "AUDIT_PASS",
    11: "FINAL_OUTPUT",
}

TIER_ORDER = ["T0", "T1", "T2", "T3", "T4"]
SKIP_IF_BELOW = {6: "T2", 9: "T2", 10: "T4"}


def should_run(state: int, tier: str, mode: str) -> bool:
    if state not in SKIP_IF_BELOW:
        return True
    if state == 10 and mode == "AUDIT":
        return True
    return TIER_ORDER.index(tier) >= TIER_ORDER.index(SKIP_IF_BELOW[state])


class EscalationRequired(Exception):
    def __init__(self, message: str, context: dict = None):
        super().__init__(message)
        self.context = context or {}


async def run(task, session_id: str):
    from runtime.session import advance_state, complete_session, record_validation
    from runtime.queue import send_to_escalation

    llm_calls: list[dict] = []   # session-scoped, never global
    prior_memory: list[dict] = []
    architecture: dict = {}
    implementation: dict = {}
    reconciliation: dict = {}
    checks: list = []            # validation.CheckResult from states 8–10
    ctx = task.shared_context.model_dump()

    for state_num, state_name in STATES.items():
        if not should_run(state_num, task.tier, task.mode):
            continue

        t_start = time.time()
        logger.info(json.dumps({"event": "state_enter", "session_id": session_id,
                                "state": state_num, "name": state_name}))
        try:
            notes = await _execute_state(
                state_num, task, session_id,
                prior_memory, architecture, implementation,
                ctx, llm_calls, reconciliation, checks
            )
        except EscalationRequired as e:
            logger.warning(json.dumps({"event": "escalation", "session_id": session_id,
                                       "state": state_num, "reason": str(e)}))
            await advance_state(session_id, state_num, state_name, notes=f"ESCALATED: {e}")
            await send_to_escalation(session_id, task.project_id, str(e),
                                     {**e.context, "state": state_num, "state_name": state_name})
            return

        duration_ms = int((time.time() - t_start) * 1000)
        await advance_state(session_id, state_num, state_name, notes=notes, duration_ms=duration_ms)

    if checks:
        await record_validation(session_id, task.project_id, [c.as_record() for c in checks])
    await complete_session(session_id, _output_sections(task.tier), llm_calls)
    logger.info(json.dumps({"event": "session_done", "session_id": session_id}))


async def _execute_state(state_num, task, session_id,
                         prior_memory, architecture, implementation,
                         ctx, llm_calls, reconciliation, checks) -> str:
    if state_num == 1:
        return f"tier={task.tier} mode={task.mode}"

    if state_num == 2:
        # Memory recall — T2+ only
        if TIER_ORDER.index(task.tier) >= TIER_ORDER.index("T2"):
            from runtime.memory import recall
            recalled = await recall(task.project_id, task.task, match_count=5)
            prior_memory.extend(recalled)
            return f"recalled {len(recalled)} memory entries"
        return "T0/T1 — memory recall skipped"

    if state_num == 3:
        scope = ctx.get("compliance_scope", "none")
        if scope not in ("none", "internal-only"):
            raise EscalationRequired(
                f"Compliance scope '{scope}' requires human review",
                context={"compliance_scope": scope}
            )
        return f"constraints clear (compliance={scope})"

    if state_num == 4:
        return f"mode={task.mode}"

    if state_num == 5:
        # SEARCH-FIRST GATE (ECC-derived) — T3+ tasks referencing specific
        # libraries/versions/APIs must recall memory before architecture pass.
        # Prevents hallucinated API shapes and version compatibility errors.
        research_notes = []
        if TIER_ORDER.index(task.tier) >= TIER_ORDER.index("T3"):
            import re
            # Detect version-pinned or library-specific references
            version_patterns = re.findall(
                r'(?:v\d+\.\d+|\d+\.\d+\.\d+|fastapi|django|sqlalchemy|'
                r'langchain|openai|anthropic|supabase|redis|celery|kafka|'
                r'kubernetes|terraform|docker|postgres|mysql|mongodb)',
                task.task.lower()
            )
            if version_patterns:
                # Force memory recall before architecture — must have context
                from runtime.memory import recall
                tech_memory = await recall(
                    task.project_id,
                    f"architecture decisions {' '.join(set(version_patterns[:3]))}",
                    match_count=3,
                    min_similarity=0.65
                )
                prior_memory.extend([m for m in tech_memory if m not in prior_memory])
                if tech_memory:
                    research_notes.append(
                        f"Search-first: recalled {len(tech_memory)} prior decisions "
                        f"for {', '.join(set(version_patterns[:3]))}"
                    )
                else:
                    research_notes.append(
                        f"Search-first: no prior memory for "
                        f"{', '.join(set(version_patterns[:3]))} — architecture pass "
                        f"must be explicit about version assumptions"
                    )
                    # Inject search-first constraint into context
                    ctx["search_first_constraint"] = (
                        f"No prior memory found for: {', '.join(set(version_patterns[:3]))}. "
                        f"State all version/API assumptions explicitly in architecture pass. "
                        f"Do not assume API shapes — look them up or state uncertainty."
                    )
        note = f"tier={task.tier} experts activated"
        if research_notes:
            note += " | " + " | ".join(research_notes)
        return note

    if state_num == 6:
        from runtime.llm import run_architecture_pass
        arch = await run_architecture_pass(
            task=task.task, context=ctx, prior_memory=prior_memory,
            session_id=session_id, project_id=task.project_id, llm_calls=llm_calls
        )
        architecture.update(arch)
        if TIER_ORDER.index(task.tier) >= TIER_ORDER.index("T2"):
            from runtime.memory import write_decision
            await write_decision(
                project_id=task.project_id,
                title=f"Architecture: {task.task[:80]}",
                decision=arch.get("decision",""),
                rationale=arch.get("rationale",""),
                alternatives=arch.get("alternatives",[]),
                tradeoffs=arch.get("tradeoffs",[]),
                tier=task.tier, environment=ctx.get("environment"),
                tags=["architecture", task.mode.lower()],
                confidence=0.8, evidence_source="reasoning"
            )
        # CHECKPOINT — ECC PreCompact equivalent
        # Write architecture to memory_operational so it survives crashes/timeouts
        if TIER_ORDER.index(task.tier) >= TIER_ORDER.index("T2"):
            from runtime.memory import write_operational
            await write_operational(
                project_id=task.project_id,
                category="other",
                observation=f"CHECKPOINT:state6:{session_id}",
                impact=json.dumps(arch)[:2000],
                tags=["checkpoint", "architecture", session_id[:8]],
            )
        return (f"Architecture complete. Decision: {arch.get('decision','')[:60]}. "
                f"Weakest assumption: {arch.get('weakest_assumption','unknown')[:50]}")

    if state_num == 7:
        from runtime.llm import run_implementation_pass
        impl = await run_implementation_pass(
            task=task.task, architecture=architecture, context=ctx,
            session_id=session_id, project_id=task.project_id, llm_calls=llm_calls
        )
        implementation.update(impl)
        # CHECKPOINT — write implementation summary so crashes don't lose work
        if TIER_ORDER.index(task.tier) >= TIER_ORDER.index("T2"):
            from runtime.memory import write_operational
            file_paths = [f.get("path","") for f in impl.get("files",[])]
            await write_operational(
                project_id=task.project_id,
                category="other",
                observation=f"CHECKPOINT:state7:{session_id}",
                impact=json.dumps({"files": file_paths, "plan_tasks": len(impl.get("plan_tasks",[]))})[:2000],
                tags=["checkpoint", "implementation", session_id[:8]],
            )
        return (f"Implementation complete. "
                f"{len(impl.get('files',[]))} files, "
                f"{len(impl.get('plan_tasks',[]))} plan tasks.")

    if state_num == 8:
        # Validation pass: save generated code, then run the tool adapters on it
        from runtime import validation
        files = implementation.get("files", [])
        if not files:
            return "validation skipped: implementation produced no files"
        workdir = validation.workspace_for(session_id)
        written = validation.write_generated_files(files, workdir)
        implementation["workspace"] = str(workdir)
        logger.info(json.dumps({"event": "validation_start", "session_id": session_id,
                                "working_dir": str(workdir), "files": len(written)}))
        results = await validation.run_tool_checks(task.tier, str(workdir), session_id,
                                                   task.project_id)
        if validation.tier_at_least(task.tier, "T2"):
            results.append(validation.check_tdd_compliance(files))
        checks.extend(results)
        return f"wrote {len(written)} files to {workdir}; {validation.summarize(results)}"

    if state_num == 9:
        # Deployment pass: static deploy-readiness check of the generated project
        from runtime import validation
        if not implementation.get("files"):
            return "deployment check skipped: no files"
        result = validation.check_deploy_readiness(implementation)
        checks.append(result)
        return f"deploy readiness {'passed' if result.passed else 'FAILED'}: {result.output}"

    if state_num == 10:
        # Audit pass: make sure a security scan ran, then summarise blocking failures
        from runtime import validation
        workdir = implementation.get("workspace")
        if workdir and not any(c.tool_used == "trivy" for c in checks):
            checks.append(await validation.run_tool("trivy", "fs", {}, workdir,
                                                    session_id, task.project_id))
        failed = [c.tool_used or c.validation_type for c in checks
                  if not c.skipped and c.blocking and not c.passed]
        skipped = [c.tool_used or c.validation_type for c in checks if c.skipped]
        return (f"audit: {len(failed)} blocking failure(s){': ' + ', '.join(failed) if failed else ''}"
                f"{'; skipped: ' + ', '.join(skipped) if skipped else ''}")

    if state_num == 11:
        return f"output sections: {_output_sections(task.tier)}"

    return f"state {state_num} complete"


def _output_sections(tier: str) -> list[str]:
    base = ["implementation"]
    if tier in ("T1", "T2", "T3", "T4"):
        base += ["setup_instructions", "known_tradeoffs", "assumptions"]
    if tier in ("T2", "T3", "T4"):
        base += ["repo_structure", "env_vars", "deployment", "testing", "security"]
    if tier in ("T3", "T4"):
        base += ["observability", "scaling"]
    if tier == "T4":
        base += ["governance"]
    return base
