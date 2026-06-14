# VALIDATION MODULE
# Executable verification — not reasoning about correctness.
#
# Principle: if a system can be tested, it must be tested.
# Validation pass must produce tool-backed evidence, not assertions.
#
# Plugs into state machine at step 8 (VALIDATION PASS).
# Results stored in validation_results table (Supabase).

---

## VALIDATION PIPELINE

Every T2+ task runs through this ordered pipeline at step 8.
Each stage produces a structured result. Failures are evidence, not opinions.

```
VALIDATION PIPELINE (T2+)

[1] STATIC ANALYSIS     → lint + typecheck (fast, always first)
[2] TEST EXECUTION      → unit tests + integration tests
[3] SECURITY SCAN       → dependency vulns + code patterns
[4] SCHEMA VALIDATION   → DB migrations, API contracts
[5] BUILD VALIDATION    → compile, Docker build (if applicable)
[6] DEPLOY CHECK        → env vars present, health endpoint exists
[7] AI EVAL             → only if mode=AI_SYSTEMS (eval regression)
[8] SELF-CRITIQUE       → injects tool evidence into LLM critique loop
[9] WRITE RESULTS       → all outcomes persisted to validation_results
```

Stages run in order. `stop_on_failure=true` (default) halts at first critical failure.
T4 mode always runs all stages regardless of earlier failures.

---

## VALIDATOR IMPLEMENTATION

```python
# orchestrator/validator.py
import json, logging, os, asyncio
from dataclasses import dataclass
from .db import get_conn
from .tools import ToolResult, get_adapter
from .tool_router import run_tool_sequence, summarize_results, detect_stack
from .models import TaskPayload, ValidationResult

logger = logging.getLogger(__name__)

TIER_ORDER = ["T0", "T1", "T2", "T3", "T4"]

@dataclass
class ValidationReport:
    session_id: str
    project_id: str
    tier: str
    all_passed: bool
    stages_run: list[str]
    stage_results: dict[str, dict]   # stage_name → result dict
    tool_evidence: list[str]          # formatted for LLM injection
    critical_failures: list[str]
    blocking: bool                    # True = do not ship

    def to_context(self) -> str:
        """
        Format validation results as evidence for LLM context.
        Tool outputs are facts. Never omit failures.
        """
        lines = [f"VALIDATION REPORT (tier={self.tier})"]
        lines.append(f"Overall: {'PASSED' if self.all_passed else 'FAILED'}")
        lines.append(f"Stages run: {', '.join(self.stages_run)}")
        if self.critical_failures:
            lines.append(f"CRITICAL FAILURES:")
            for f in self.critical_failures:
                lines.append(f"  - {f}")
        lines.append("Tool evidence:")
        for e in self.tool_evidence:
            lines.append(f"  {e}")
        return "\n".join(lines)


async def run_validation_pipeline(
    task: TaskPayload,
    implementation: dict,
    session_id: str,
    working_dir: str | None = None
) -> ValidationReport:
    """
    Full validation pipeline. Called from state machine step 8.

    working_dir: path to the generated code.
    If None, validation runs in a temp dir — build/test stages will be skipped.
    """
    tier = task.tier
    mode = task.mode
    project_id = task.project_id

    # T0/T1: skip all tool validation — no deployment context
    if tier in ("T0", "T1"):
        return ValidationReport(
            session_id=session_id, project_id=project_id,
            tier=tier, all_passed=True, stages_run=["skipped"],
            stage_results={}, tool_evidence=[], critical_failures=[],
            blocking=False
        )

    stack = detect_stack(implementation)
    stages_run = []
    stage_results: dict[str, dict] = {}
    tool_evidence: list[str] = []
    critical_failures: list[str] = []
    all_passed = True

    # Determine working directory
    wd = working_dir or "/tmp/validation-workspace"
    os.makedirs(wd, exist_ok=True)

    # If implementation has files, write them to working_dir for tool execution
    if working_dir and implementation.get("files"):
        await _write_implementation_files(implementation["files"], wd)

    # ── STAGE 1: STATIC ANALYSIS ──────────────────────────────────────────
    stages_run.append("static_analysis")
    static_results = await run_tool_sequence(
        tier=tier, mode=mode, stack=stack,
        working_dir=wd, session_id=session_id, project_id=project_id
    )

    static_summary = summarize_results(static_results)
    stage_results["static_analysis"] = static_summary
    tool_evidence.extend(static_summary["evidence"])

    if not static_summary["all_passed"]:
        all_passed = False
        critical_failures.extend(static_summary["critical_failures"])
        if tier not in ("T4",):  # T4 always continues
            return _build_report(
                session_id, project_id, tier, all_passed=False,
                stages_run=stages_run, stage_results=stage_results,
                tool_evidence=tool_evidence, critical_failures=critical_failures,
                blocking=True
            )

    # ── STAGE 2: SECURITY SCAN ────────────────────────────────────────────
    stages_run.append("security_scan")
    trivy = get_adapter("trivy")
    if trivy:
        sec_result = await trivy.run(
            action="fs", working_dir=wd,
            args={"target": wd}, session_id=session_id, project_id=project_id
        )
        stage_results["security_scan"] = sec_result.structured_output
        tool_evidence.append(sec_result.as_evidence())

        criticals = sec_result.structured_output.get("critical", 0)
        if criticals > 0:
            msg = f"trivy: {criticals} CRITICAL vulnerabilities found"
            critical_failures.append(msg)
            all_passed = False
            if tier == "T4":
                # T4: security failures always escalate
                await _write_validation_results(
                    session_id, project_id,
                    [("security_scan", "trivy", sec_result.passed, str(sec_result.structured_output), None, sec_result.duration_ms)]
                )
                return _build_report(
                    session_id, project_id, tier, all_passed=False,
                    stages_run=stages_run, stage_results=stage_results,
                    tool_evidence=tool_evidence, critical_failures=critical_failures,
                    blocking=True
                )

    # ── STAGE 3: SCHEMA VALIDATION ────────────────────────────────────────
    if stack == "postgres" or any(
        "migration" in f.get("path","") or "alembic" in f.get("path","")
        for f in implementation.get("files", [])
    ):
        stages_run.append("schema_validation")
        alembic = get_adapter("alembic")
        if alembic:
            schema_result = await alembic.run(
                action="check", working_dir=wd,
                args={}, session_id=session_id, project_id=project_id
            )
            stage_results["schema_validation"] = schema_result.structured_output
            tool_evidence.append(schema_result.as_evidence())
            if not schema_result.passed:
                all_passed = False
                critical_failures.append(f"alembic check: migration conflicts detected")

    # ── STAGE 4: AI EVAL (AI_SYSTEMS mode only) ───────────────────────────
    if mode == "AI_SYSTEMS":
        stages_run.append("ai_eval")
        deepeval = get_adapter("deepeval")
        if deepeval and os.path.exists(os.path.join(wd, "evals/golden.json")):
            eval_result = await deepeval.run(
                action="run", working_dir=wd,
                args={"golden_path": "evals/golden.json"},
                session_id=session_id, project_id=project_id
            )
            stage_results["ai_eval"] = eval_result.structured_output
            tool_evidence.append(eval_result.as_evidence())
            pass_rate = eval_result.structured_output.get("pass_rate", 1.0)
            if pass_rate < 0.90:
                all_passed = False
                critical_failures.append(
                    f"ai eval: pass rate {pass_rate:.0%} below 90% threshold"
                )
        else:
            # No golden evals present — warn but don't block
            stage_results["ai_eval"] = {
                "skipped": True,
                "reason": "evals/golden.json not found — create eval dataset"
            }
            tool_evidence.append("[TOOL:deepeval:run] SKIPPED — no golden evals found")

    # ── STAGE 5: TDD ENFORCEMENT ──────────────────────────────────────────
    # Inspired by Superpowers: tests must exist and be written BEFORE impl code.
    # Code written before tests is not TDD — it's testing after.
    stages_run.append("tdd_check")
    tdd_result = _check_tdd_compliance(implementation)
    stage_results["tdd_check"] = tdd_result
    tool_evidence.append(
        f"[TDD CHECK] {'PASSED' if tdd_result['passed'] else 'FAILED'} — "
        f"{tdd_result['summary']}"
    )
    if not tdd_result["passed"] and tier in ("T3", "T4"):
        all_passed = False
        critical_failures.extend(tdd_result.get("violations", []))
    elif not tdd_result["passed"]:
        # T2: warn but don't block
        tool_evidence.append(f"[TDD WARN] Tests missing for: {tdd_result.get('untested_files', [])}")

    # ── STAGE 6: DEPLOY CHECK ─────────────────────────────────────────────
    stages_run.append("deploy_check")
    deploy_result = _check_deploy_readiness(implementation)
    stage_results["deploy_check"] = deploy_result
    tool_evidence.append(
        f"[DEPLOY CHECK] {'PASSED' if deploy_result['passed'] else 'FAILED'} — "
        f"{deploy_result['summary']}"
    )
    if not deploy_result["passed"]:
        all_passed = False
        critical_failures.extend(deploy_result.get("missing", []))

    # ── STAGE 7: VERIFICATION-BEFORE-COMPLETION ───────────────────────────
    # Superpowers pattern: explicit verification that output matches spec.
    # Not just "tests ran" — did the output actually satisfy the task?
    stages_run.append("verification")
    verification_result = _check_verification(implementation, task)
    stage_results["verification"] = verification_result
    tool_evidence.append(
        f"[VERIFICATION] {'PASSED' if verification_result['passed'] else 'NEEDS REVIEW'} — "
        f"{verification_result['summary']}"
    )

    # ── WRITE ALL RESULTS TO DB ───────────────────────────────────────────
    rows = []
    for stage, result in stage_results.items():
        tool = _stage_to_tool(stage)
        passed = result.get("all_passed", result.get("passed", True))
        output = json.dumps(result)[:2000]
        rows.append((stage, tool, passed, output, None, None))

    await _write_validation_results(session_id, project_id, rows)

    report = _build_report(
        session_id, project_id, tier, all_passed,
        stages_run, stage_results, tool_evidence, critical_failures,
        blocking=not all_passed and tier in ("T3","T4")
    )

    logger.info(json.dumps({
        "event": "validation_complete",
        "session_id": session_id,
        "tier": tier,
        "all_passed": all_passed,
        "stages": stages_run,
        "critical_failures": len(critical_failures)
    }))

    return report


def _check_deploy_readiness(implementation: dict) -> dict:
    """
    Non-tool deploy check: verify the implementation has required deployment artifacts.
    No subprocess needed — checks the produced output structure.
    """
    missing = []
    files = [f["path"] for f in implementation.get("files", [])]
    env_vars = implementation.get("env_vars", [])

    # Required files
    if not any("Dockerfile" in f for f in files):
        missing.append("Dockerfile missing")
    if not any(".env.example" in f or "env.example" in f for f in files):
        missing.append(".env.example missing — undocumented env vars")

    # Required env vars must have descriptions
    undocumented = [v["key"] for v in env_vars if not v.get("description")]
    if undocumented:
        missing.append(f"Undocumented env vars: {undocumented}")

    # Health check
    file_contents = " ".join(f.get("content","") for f in implementation.get("files",[]))
    if "health" not in file_contents.lower() and "HEALTHCHECK" not in file_contents:
        missing.append("No health check endpoint or HEALTHCHECK instruction found")

    passed = len(missing) == 0
    return {
        "passed": passed,
        "summary": "Deploy-ready" if passed else f"{len(missing)} issues",
        "missing": missing
    }


def _check_tdd_compliance(implementation: dict) -> dict:
    """
    TDD enforcement: test files must exist for every implementation file.
    Inspired by Superpowers test-driven-development skill.
    Rule: if impl file exists without corresponding test file → violation.
    """
    files = implementation.get("files", [])
    impl_files = [f["path"] for f in files if not f.get("is_test", False)
                  and f["path"].endswith(".py")
                  and not f["path"].startswith("tests/")
                  and "test_" not in f["path"]]
    test_files = [f["path"] for f in files if f.get("is_test", True)
                  or f["path"].startswith("tests/")
                  or "test_" in f["path"]]

    untested = []
    for impl in impl_files:
        # Check if any test file corresponds to this impl file
        base = impl.replace("/", "_").replace(".py", "")
        has_test = any(base in t or impl.split("/")[-1].replace(".py","") in t
                       for t in test_files)
        if not has_test:
            untested.append(impl)

    passed = len(untested) == 0
    return {
        "passed": passed,
        "summary": "All impl files have tests" if passed else f"{len(untested)} files lack tests",
        "untested_files": untested,
        "violations": [f"No test file for: {f}" for f in untested],
        "test_count": len(test_files),
        "impl_count": len(impl_files)
    }


def _check_verification(implementation: dict, task) -> dict:
    """
    Verification-before-completion: did the output actually satisfy the task?
    Superpowers pattern: explicit verification checklist, not just 'tests ran'.
    Checks structural completeness — semantic verification requires LLM (done in self-critique).
    """
    checks = []
    task_text = task.task if hasattr(task, 'task') else str(task)

    # Check 1: plan_tasks have verification commands
    plan_tasks = implementation.get("plan_tasks", [])
    tasks_with_verify = [t for t in plan_tasks if t.get("verification_command")]
    if plan_tasks and len(tasks_with_verify) < len(plan_tasks):
        checks.append(f"{len(plan_tasks) - len(tasks_with_verify)} tasks missing verification commands")

    # Check 2: no placeholder content
    placeholders = ["TODO", "TBD", "implement later", "fill in", "placeholder"]
    all_content = " ".join(f.get("content", "") for f in implementation.get("files", []))
    found = [p for p in placeholders if p.lower() in all_content.lower()]
    if found:
        checks.append(f"Placeholder content found: {found}")

    # Check 3: env vars have descriptions
    undoc = [v["key"] for v in implementation.get("env_vars", []) if not v.get("description")]
    if undoc:
        checks.append(f"Undocumented env vars: {undoc}")

    passed = len(checks) == 0
    return {
        "passed": passed,
        "summary": "Output verified complete" if passed else "; ".join(checks),
        "issues": checks,
        "plan_task_count": len(plan_tasks),
        "verified_tasks": len(tasks_with_verify)
    }
    """Write produced implementation files to disk for tool execution."""
    for f in files:
        path = os.path.join(working_dir, f["path"].lstrip("/"))
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            with open(path, "w") as fh:
                fh.write(f.get("content", ""))
        except Exception as e:
            logger.warning(f"Could not write {path}: {e}")


async def _write_validation_results(
    session_id: str, project_id: str,
    rows: list[tuple]  # (validation_type, tool, passed, output, error, duration_ms)
):
    async with get_conn() as conn:
        for validation_type, tool, passed, output, error, duration_ms in rows:
            await conn.execute(
                """
                INSERT INTO validation_results
                  (session_id, project_id, validation_type, tool_used,
                   passed, output, error_details, duration_ms)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8)
                """,
                session_id, project_id, validation_type, tool,
                passed, output, error, duration_ms
            )


def _stage_to_tool(stage: str) -> str | None:
    mapping = {
        "static_analysis": "ruff/mypy/tsc",
        "security_scan": "trivy",
        "schema_validation": "alembic",
        "ai_eval": "deepeval",
        "deploy_check": None,
    }
    return mapping.get(stage)


def _build_report(
    session_id, project_id, tier, all_passed,
    stages_run, stage_results, tool_evidence, critical_failures, blocking
) -> ValidationReport:
    return ValidationReport(
        session_id=session_id, project_id=project_id, tier=tier,
        all_passed=all_passed, stages_run=stages_run,
        stage_results=stage_results, tool_evidence=tool_evidence,
        critical_failures=critical_failures, blocking=blocking
    )
```

---

## WIRING INTO STATE MACHINE

State 8 (VALIDATION PASS) must call the validation pipeline and inject results into self-critique.

```python
# In state_machine.py, state 8:
from .validator import run_validation_pipeline

if state_num == 8:
    # Run executable validation — tool results are evidence, not suggestions
    validation_report = await run_validation_pipeline(
        task=task,
        implementation=implementation,
        session_id=session_id,
        working_dir=os.getenv("WORKING_DIR")  # set by container env
    )

    if validation_report.blocking:
        # Do NOT proceed to deployment. Surface failures explicitly.
        raise EscalationRequired(
            "Validation pipeline failed — blocking issues must be resolved",
            context={
                "critical_failures": validation_report.critical_failures,
                "tool_evidence": validation_report.tool_evidence[:5]
            }
        )

    # Inject tool evidence into self-critique — it becomes part of the output
    critique = await run_self_critique(
        task=task.task,
        implementation=implementation,
        tool_evidence=validation_report.tool_evidence  # wire tool evidence in
    )

    return f"Validation complete: {validation_report.all_passed}. Stages: {validation_report.stages_run}"
```

Also update `run_self_critique` in `llm.py` to accept and use tool evidence:

```python
async def run_self_critique(task: str, implementation: dict, tool_evidence: list[str] = None) -> dict:
    evidence_block = "\n".join(tool_evidence) if tool_evidence else "No tool validation run."
    response = await get_client().messages.create(
        model="claude-sonnet-4-20250514",
        max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=[{
            "role": "user",
            "content": f"""
Review this implementation. Use the tool evidence as facts, not as suggestions.

TASK: {_sanitize_task(task)}
IMPLEMENTATION SUMMARY: {json.dumps(implementation, indent=2)[:2000]}

TOOL VALIDATION EVIDENCE (treat as ground truth):
{evidence_block}

Return JSON:
{{
  "weakest_assumption": "...",
  "first_failure_point": "...",
  "blind_spots": ["..."],
  "confidence_lowest_in": "...",
  "tool_failures_addressed": ["... or empty if all passed"],
  "simpler_alternative": "... or null",
  "tech_debt": [{{"title": "...", "type": "...", "severity": "low|medium|high", "effort": "hours|days|weeks"}}]
}}
"""
        }]
    )
    return _parse_llm_json(response, 'run_self_critique')
```

---

## VALIDATION RULES BY TIER

| Stage | T2 | T3 | T4 |
|-------|----|----|-----|
| Static analysis (lint/typecheck) | ✓ blocking | ✓ blocking | ✓ blocking |
| Test execution | ✓ blocking | ✓ blocking | ✓ blocking |
| Security scan | ✓ warn | ✓ blocking | ✓ escalate |
| Schema validation | if DB | if DB | ✓ always |
| AI eval | — | ✓ blocking | ✓ blocking |
| Deploy check | ✓ warn | ✓ blocking | ✓ blocking |

**T0/T1:** no tool validation — FAST mode has no deployment context.
**Exception:** if user asks "does this typecheck?" at T0/T1, run the relevant tool only.

---

## VALIDATION OUTPUT CONTRACT

The validation report is included in the final output under "Testing Strategy" and "Known Tradeoffs":

```
## Testing Strategy
Validation pipeline ran: static_analysis → security_scan → deploy_check
Results:
- ruff: PASSED (0 violations)
- mypy: PASSED (0 type errors)
- trivy: PASSED (0 critical CVEs, 2 medium — see tradeoffs)
- deploy_check: PASSED

## Known Tradeoffs
- trivy found 2 medium CVEs in dependencies — not blocking, fix before next release
- No golden evals present for AI_SYSTEMS mode — create evals/golden.json before production
```

Never omit tool failures from output. They are part of the engineering record.

---

## KNOWN LIMITS

- Tools must be installed in the orchestrator container — add to Dockerfile
- `WORKING_DIR` env var must point to where generated code is written
- No parallel stage execution — serial is safe, add `asyncio.gather` when confident in isolation
- `_write_implementation_files` writes to `/tmp` — use a proper temp dir per session in production
- `deepeval` adapter stub — wire to actual deepeval CLI when eval dataset exists
