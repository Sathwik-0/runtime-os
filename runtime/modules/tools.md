# TOOLS MODULE
# The execution hands of the runtime.
# Activates when: T2+ tasks need build/test/lint/security/schema validation
#
# Principle: reasoning is NOT a substitute for tool output.
# If a system can be tested, it must be tested.
# Tool results are first-class evidence, not suggestions.

---

## TOOL ADAPTER LAYER

Every tool the runtime can invoke is registered in `tool_registry` (Supabase).
Tool adapters are typed: declared inputs, structured JSON outputs, explicit timeouts.

### Registered Adapters

| Tool | Category | Actions | Timeout |
|------|----------|---------|---------|
| `tsc` | build | typecheck | 60s |
| `eslint` | lint | lint, fix | 30s |
| `ruff` | lint | check, format | 30s |
| `mypy` | lint | typecheck | 60s |
| `pytest` | test | run, coverage | 120s |
| `jest` | test | run, coverage | 120s |
| `trivy` | security | fs, image, repo | 60s |
| `bandit` | security | scan | 30s |
| `docker` | build | build, validate | 120s |
| `terraform` | infra | validate, plan | 60s |
| `alembic` | schema | check, heads, current | 30s |
| `deepeval` | ai_eval | run, hallucination, ground | 180s |

---

## TOOL ADAPTER IMPLEMENTATION

```python
# orchestrator/tools.py
import asyncio, json, os, logging, time
from dataclasses import dataclass
from typing import Any
from .db import get_conn

logger = logging.getLogger(__name__)

@dataclass
class ToolResult:
    tool_name: str
    action: str
    passed: bool
    exit_code: int
    structured_output: dict       # always JSON — never raw stdout
    stdout_summary: str           # truncated — never full output in memory
    stderr_summary: str
    duration_ms: int
    timed_out: bool = False

    def as_evidence(self) -> str:
        """Format for injection into LLM context as first-class evidence."""
        status = "PASSED" if self.passed else "FAILED"
        return (
            f"[TOOL:{self.tool_name}:{self.action}] {status} "
            f"({self.duration_ms}ms) — {json.dumps(self.structured_output)[:500]}"
        )


class ToolAdapter:
    """
    Base class for all tool adapters.
    Subclass and override build_cmd() + parse_output().
    """
    name: str
    category: str
    timeout_secs: int = 30

    async def run(
        self,
        action: str,
        working_dir: str,
        args: dict[str, Any],
        session_id: str | None = None,
        project_id: str = "unknown"
    ) -> ToolResult:
        cmd = self.build_cmd(action, args)
        t_start = time.time()
        timed_out = False

        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=working_dir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
                # Sandbox: restrict env to minimal set
                env={
                    "PATH": os.environ.get("PATH", "/usr/bin:/usr/local/bin"),
                    "HOME": working_dir,
                    "PYTHONDONTWRITEBYTECODE": "1",
                }
            )
            try:
                stdout, stderr = await asyncio.wait_for(
                    proc.communicate(), timeout=self.timeout_secs
                )
            except asyncio.TimeoutError:
                proc.kill()
                await proc.communicate()
                timed_out = True
                stdout, stderr = b"", b"TIMEOUT"

        except FileNotFoundError:
            # Tool binary not installed — return structured failure
            return ToolResult(
                tool_name=self.name, action=action, passed=False,
                exit_code=-1,
                structured_output={"error": f"{self.name} not installed", "installable": True},
                stdout_summary="", stderr_summary=f"{self.name} binary not found",
                duration_ms=0, timed_out=False
            )

        duration_ms = int((time.time() - t_start) * 1000)
        exit_code = proc.returncode if not timed_out else -1

        stdout_str = stdout.decode("utf-8", errors="replace")[:2000]
        stderr_str = stderr.decode("utf-8", errors="replace")[:1000]

        structured = self.parse_output(exit_code, stdout_str, stderr_str, action)
        passed = (exit_code == 0) and not timed_out

        result = ToolResult(
            tool_name=self.name, action=action, passed=passed,
            exit_code=exit_code, structured_output=structured,
            stdout_summary=stdout_str[:500], stderr_summary=stderr_str[:300],
            duration_ms=duration_ms, timed_out=timed_out
        )

        # Persist to tool_execution_log
        await _log_result(result, working_dir, args, session_id, project_id)
        return result

    def build_cmd(self, action: str, args: dict) -> list[str]:
        raise NotImplementedError

    def parse_output(self, exit_code: int, stdout: str, stderr: str, action: str) -> dict:
        """Default: try to parse JSON from stdout, fall back to summary."""
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            return {
                "exit_code": exit_code,
                "summary": stdout[:300],
                "errors": _extract_errors(stderr)
            }


async def _log_result(
    result: ToolResult,
    working_dir: str,
    args: dict,
    session_id: str | None,
    project_id: str
):
    async with get_conn() as conn:
        await conn.execute(
            """
            INSERT INTO tool_execution_log
              (session_id, project_id, tool_name, action, working_dir,
               input_args, exit_code, stdout_summary, stderr_summary,
               structured_out, passed, duration_ms, timed_out)
            VALUES ($1,$2,$3,$4,$5,$6::jsonb,$7,$8,$9,$10::jsonb,$11,$12,$13)
            """,
            session_id, project_id, result.tool_name, result.action,
            working_dir, json.dumps(args), result.exit_code,
            result.stdout_summary, result.stderr_summary,
            json.dumps(result.structured_output), result.passed,
            result.duration_ms, result.timed_out
        )

def _extract_errors(text: str) -> list[str]:
    """Extract error lines from stderr/stdout for structured output."""
    lines = text.splitlines()
    return [l.strip() for l in lines if any(
        kw in l.lower() for kw in ("error", "fail", "exception", "fatal", "cannot")
    )][:10]  # cap at 10 errors


# ── CONCRETE ADAPTERS ────────────────────────────────────────────────────────

class RuffAdapter(ToolAdapter):
    name = "ruff"
    category = "lint"
    timeout_secs = 30

    def build_cmd(self, action: str, args: dict) -> list[str]:
        if action == "check":
            return ["ruff", "check", "--output-format=json", args.get("path", ".")]
        elif action == "format":
            return ["ruff", "format", "--check", args.get("path", ".")]
        raise ValueError(f"Unknown ruff action: {action}")

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        try:
            violations = json.loads(stdout) if stdout.strip() else []
            return {
                "violations": violations,
                "count": len(violations),
                "passed": exit_code == 0
            }
        except json.JSONDecodeError:
            return {"exit_code": exit_code, "summary": stdout[:300]}


class MypyAdapter(ToolAdapter):
    name = "mypy"
    category = "lint"
    timeout_secs = 60

    def build_cmd(self, action: str, args: dict) -> list[str]:
        return [
            "mypy", args.get("path", "."),
            "--json-report", "/dev/stdout",
            "--no-error-summary"
        ]

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        try:
            report = json.loads(stdout)
            return {
                "errors": report.get("files", {}).get("errors", []),
                "passed": exit_code == 0,
                "error_count": sum(
                    len(v.get("errors", [])) for v in report.get("files", {}).values()
                    if isinstance(v, dict)
                )
            }
        except json.JSONDecodeError:
            errors = _extract_errors(stdout + stderr)
            return {"exit_code": exit_code, "errors": errors, "passed": exit_code == 0}


class PytestAdapter(ToolAdapter):
    name = "pytest"
    category = "test"
    timeout_secs = 120

    def build_cmd(self, action: str, args: dict) -> list[str]:
        cmd = ["python", "-m", "pytest", "--json-report",
               "--json-report-file=/tmp/pytest-report.json", "-q"]
        if action == "coverage":
            cmd += ["--cov=.", "--cov-report=json:/tmp/coverage.json"]
        if args.get("path"):
            cmd.append(args["path"])
        return cmd

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        try:
            report = json.load(open("/tmp/pytest-report.json"))
            return {
                "passed": report["summary"].get("passed", 0),
                "failed": report["summary"].get("failed", 0),
                "errors": report["summary"].get("errors", 0),
                "duration": report.get("duration", 0),
                "all_passed": exit_code == 0,
                "failures": [
                    {"nodeid": t["nodeid"], "message": t.get("call", {}).get("longrepr", "")[:200]}
                    for t in report.get("tests", []) if t["outcome"] == "failed"
                ][:5]  # cap failures shown
            }
        except Exception:
            return {"exit_code": exit_code, "summary": stdout[:300], "all_passed": exit_code == 0}


class TrivyAdapter(ToolAdapter):
    name = "trivy"
    category = "security"
    timeout_secs = 60

    def build_cmd(self, action: str, args: dict) -> list[str]:
        target = args.get("target", ".")
        return ["trivy", action, "--format", "json", "--quiet", target]

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        try:
            report = json.loads(stdout)
            vulns = []
            for result in report.get("Results", []):
                for v in result.get("Vulnerabilities", []):
                    vulns.append({
                        "id": v.get("VulnerabilityID"),
                        "severity": v.get("Severity"),
                        "pkg": v.get("PkgName"),
                        "fixed_version": v.get("FixedVersion")
                    })
            critical = [v for v in vulns if v["severity"] == "CRITICAL"]
            high     = [v for v in vulns if v["severity"] == "HIGH"]
            return {
                "total_vulns": len(vulns),
                "critical": len(critical),
                "high": len(high),
                "critical_details": critical[:5],
                "passed": len(critical) == 0  # fail on any CRITICAL
            }
        except json.JSONDecodeError:
            return {"exit_code": exit_code, "raw": stdout[:300]}


class TscAdapter(ToolAdapter):
    name = "tsc"
    category = "build"
    timeout_secs = 60

    def build_cmd(self, action: str, args: dict) -> list[str]:
        return ["npx", "tsc", "--noEmit", "--pretty", "false"]

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        errors = [l for l in (stdout + stderr).splitlines() if "error TS" in l]
        return {
            "error_count": len(errors),
            "errors": errors[:10],
            "passed": exit_code == 0
        }


class AlembicAdapter(ToolAdapter):
    name = "alembic"
    category = "schema"
    timeout_secs = 30

    def build_cmd(self, action: str, args: dict) -> list[str]:
        return ["alembic", action]

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        return {
            "passed": exit_code == 0,
            "output": stdout[:300],
            "action": action
        }


# ── ADAPTER REGISTRY ─────────────────────────────────────────────────────────

ADAPTERS: dict[str, ToolAdapter] = {
    "ruff":     RuffAdapter(),
    "mypy":     MypyAdapter(),
    "pytest":   PytestAdapter(),
    "trivy":    TrivyAdapter(),
    "tsc":      TscAdapter(),
    "alembic":  AlembicAdapter(),
}

def get_adapter(name: str) -> ToolAdapter | None:
    return ADAPTERS.get(name)
```

---

## TOOL ROUTING SYSTEM

Routes (tier, mode, stack) → ordered tool sequence.
Stored in `tool_routing_rules` (Supabase). Loaded at runtime — never hardcoded.

```python
# orchestrator/tool_router.py
import json, logging
from .db import get_conn
from .tools import get_adapter, ToolResult

logger = logging.getLogger(__name__)

async def get_tool_sequence(
    tier: str, mode: str, stack: str
) -> list[str]:
    """Load ordered tool sequence from routing rules table."""
    async with get_conn() as conn:
        row = await conn.fetchrow(
            """
            SELECT tool_sequence, stop_on_failure
            FROM tool_routing_rules
            WHERE tier = $1 AND mode = $2
              AND (stack = $3 OR stack = 'any')
            ORDER BY stack DESC  -- prefer specific over 'any'
            LIMIT 1
            """,
            tier, mode, stack
        )
    return (list(row["tool_sequence"]), row["stop_on_failure"]) if row else ([], True)

async def run_tool_sequence(
    tier: str,
    mode: str,
    stack: str,
    working_dir: str,
    session_id: str,
    project_id: str,
    extra_args: dict | None = None
) -> list[ToolResult]:
    """
    Run the full tool sequence for this tier/mode/stack.
    Stops on first critical failure (configurable via stop_on_failure).
    Returns all results regardless of pass/fail.
    """
    tool_names, stop_on_failure = await get_tool_sequence(tier, mode, stack)

    if not tool_names:
        logger.warning(f"No tool sequence for tier={tier} mode={mode} stack={stack}")
        return []

    results: list[ToolResult] = []
    args = extra_args or {}

    for tool_name in tool_names:
        adapter = get_adapter(tool_name)
        if not adapter:
            logger.warning(f"No adapter registered for tool: {tool_name}")
            continue

        logger.info(f"[tools] Running {tool_name} for session {session_id}")
        result = await adapter.run(
            action=_default_action(tool_name),
            working_dir=working_dir,
            args=args,
            session_id=session_id,
            project_id=project_id
        )
        results.append(result)

        if not result.passed and stop_on_failure:
            logger.warning(f"[tools] {tool_name} failed — stopping sequence")
            break

    return results

def _default_action(tool_name: str) -> str:
    defaults = {
        "ruff": "check", "mypy": "typecheck", "pytest": "run",
        "tsc": "typecheck", "trivy": "fs", "bandit": "scan",
        "alembic": "check", "deepeval": "run", "jest": "run"
    }
    return defaults.get(tool_name, "run")

def summarize_results(results: list[ToolResult]) -> dict:
    """
    Produce summary suitable for LLM context injection.
    Tool evidence goes into the architecture/validation pass as facts,
    not as suggestions.
    """
    all_passed = all(r.passed for r in results)
    failures = [r for r in results if not r.passed]
    return {
        "all_passed": all_passed,
        "tools_run": len(results),
        "failures": len(failures),
        "evidence": [r.as_evidence() for r in results],
        "critical_failures": [
            r.as_evidence() for r in failures
            if r.structured_output.get("critical", 0) > 0
               or r.structured_output.get("error_count", 0) > 5
        ]
    }
```

---

## EXECUTION SANDBOX

Tools run in an isolated subprocess environment. The sandbox:
- Restricts env vars to `PATH` + `HOME` only
- Caps `HOME` to the working directory
- Hard timeout via `asyncio.wait_for` — never hangs
- Returns structured JSON — never raw stdout in LLM context

**What the sandbox does NOT do (current limits):**
- No filesystem namespace isolation (no chroot/container per tool call)
- No network restriction per subprocess
- No CPU/memory cgroup limits

For production deployment, wrap the orchestrator in a Docker container with:
```dockerfile
# In orchestrator Dockerfile — restrict at container level
RUN addgroup --system sandbox && adduser --system --group sandbox
USER sandbox
# No internet access for tool execution containers
# --network=none per tool worker if using K8s
```

---

## TOOL RESULTS AS FIRST-CLASS EVIDENCE

Tool outputs must be injected into LLM prompts as evidence, not ignored.

**Correct usage in state machine (state 8 validation pass):**

```python
# In state_machine.py state 8:
from .tool_router import run_tool_sequence, summarize_results

tool_results = await run_tool_sequence(
    tier=task.tier,
    mode=task.mode,
    stack=detect_stack(implementation),  # 'python' | 'typescript' | 'docker' etc.
    working_dir=working_dir,
    session_id=session_id,
    project_id=task.project_id
)

summary = summarize_results(tool_results)

if not summary["all_passed"]:
    # Tool evidence goes INTO the self-critique prompt — not discarded
    critique = await run_self_critique(
        task.task, implementation,
        tool_evidence=summary["evidence"]  # injected as facts
    )
```

**Wrong (reasoning instead of tool evidence):**
```python
# NEVER do this:
return "The code appears to compile correctly based on the implementation."
# That is reasoning. Run tsc. Get the actual result.
```

---

## STACK DETECTION

```python
def detect_stack(implementation: dict) -> str:
    """Infer stack from produced files to select correct tool sequence."""
    files = [f["path"] for f in implementation.get("files", [])]
    if any(f.endswith(".ts") or f.endswith(".tsx") for f in files):
        return "typescript"
    if any(f == "Dockerfile" or f.endswith(".dockerfile") for f in files):
        return "docker"
    if any(f.endswith(".tf") for f in files):
        return "terraform"
    if any(f == "alembic.ini" or "migrations/" in f for f in files):
        return "postgres"
    return "python"  # default
```

---

## TOOL LAYER INTEGRATION WITH SKILL TIERS

| Tier | Tools run | Blocking on failure |
|------|-----------|-------------------|
| T0 | None — FAST mode skips tools | N/A |
| T1 | None — no deployment context | N/A |
| T2 | lint + typecheck + test | Yes — fix before output |
| T3 | lint + typecheck + test + security | Yes |
| T4 | All tools + security + schema | Yes + escalate on CRITICAL |

**T0/T1 exception:** if the user explicitly asks "does this typecheck?" or "run the tests",
activate the relevant tool even at T0/T1. Task intent overrides tier default.

---

## TOOL TRUST CLASSIFICATION

Not all tools carry equal authority. Trust level affects how their output is treated.

| Trust Class | Examples | Output treatment | Failure handling |
|-------------|----------|-----------------|-----------------|
| `trusted_local` | ruff, mypy, pytest, tsc | Authoritative — output overrides reasoning | Blocking failure |
| `trusted_external` | trivy, alembic | Authoritative for their domain | Blocking on CRITICAL |
| `partially_trusted` | deepeval, LLM-as-judge | Evidence but not sole authority | Warn, don't block alone |
| `untrusted_external` | user-supplied tools, webhooks | Validate output schema, never trust raw | Reject on schema fail |
| `restricted` | docker build, terraform apply | Requires explicit user confirmation | Never auto-execute |

```python
from enum import Enum

class ToolTrust(Enum):
    TRUSTED_LOCAL      = "trusted_local"       # local binary, known output schema
    TRUSTED_EXTERNAL   = "trusted_external"    # external service, vetted
    PARTIALLY_TRUSTED  = "partially_trusted"   # probabilistic output (LLM tools)
    UNTRUSTED_EXTERNAL = "untrusted_external"  # unknown source
    RESTRICTED         = "restricted"          # destructive actions — require confirmation

# Trust map — loaded alongside ADAPTERS registry
TOOL_TRUST: dict[str, ToolTrust] = {
    "ruff":      ToolTrust.TRUSTED_LOCAL,
    "mypy":      ToolTrust.TRUSTED_LOCAL,
    "pytest":    ToolTrust.TRUSTED_LOCAL,
    "tsc":       ToolTrust.TRUSTED_LOCAL,
    "jest":      ToolTrust.TRUSTED_LOCAL,
    "bandit":    ToolTrust.TRUSTED_LOCAL,
    "trivy":     ToolTrust.TRUSTED_EXTERNAL,
    "alembic":   ToolTrust.TRUSTED_EXTERNAL,
    "deepeval":  ToolTrust.PARTIALLY_TRUSTED,   # LLM-backed — probabilistic
    "docker":    ToolTrust.RESTRICTED,           # never auto-build without confirmation
    "terraform": ToolTrust.RESTRICTED,           # never auto-apply
}

def get_trust(tool_name: str) -> ToolTrust:
    return TOOL_TRUST.get(tool_name, ToolTrust.UNTRUSTED_EXTERNAL)

def is_blocking_failure(tool_name: str, result: "ToolResult") -> bool:
    """
    Determines if a tool failure blocks the pipeline.
    trusted_local failures always block.
    partially_trusted failures warn but don't block alone.
    restricted tools: failure means they didn't run — escalate.
    """
    trust = get_trust(tool_name)
    if trust == ToolTrust.TRUSTED_LOCAL:
        return not result.passed
    if trust == ToolTrust.TRUSTED_EXTERNAL:
        # Block only on CRITICAL findings, not warnings
        return result.structured_output.get("critical", 0) > 0
    if trust == ToolTrust.PARTIALLY_TRUSTED:
        # Never sole blocker — contributes to overall confidence, doesn't block alone
        return False
    if trust == ToolTrust.RESTRICTED:
        # Should never have run — if we have a result, something went wrong
        return True
    return False  # UNTRUSTED_EXTERNAL — validate schema, don't block on content
```

**Rule: `RESTRICTED` tools never execute autonomously.**
`docker build` and `terraform apply` require explicit user confirmation before running.
The runtime can propose them, validate the plan, but not execute them.

---

## KNOWN LIMITS

- Tools must be installed in the orchestrator environment — they are not auto-installed
- `deepeval` requires `OPENAI_API_KEY` or `ANTHROPIC_API_KEY` to run AI evals
- `trivy` requires internet access for CVE database updates (disable with `--skip-db-update` in air-gapped)
- No parallel tool execution yet — sequence is serial; safe but slower
- Sandbox isolation is at env-var level only — use container-level isolation for production
