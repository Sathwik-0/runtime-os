"""
RuntimeOS validation, deployment and audit checks (states 8–10).

State 8 writes the generated files to a per-session workspace and runs the
tool adapters on them. State 9 checks the generated project is deployable.
State 10 runs a security scan if one hasn't run yet and summarises.

Which tools run per tier:
    T0      none (files are still written to the workspace)
    T1      ruff, mypy
    T2+     ruff, mypy, pytest, trivy

A tool that isn't installed is recorded as skipped, not passed: it doesn't
count towards tool_pass_rate and doesn't fail the session. A failing
blocking check sets validation_passed=false on the session; the session
still completes so the output can be inspected.
"""
import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from runtime.tools.adapters import get_adapter, is_blocking_failure

TIER_ORDER = ["T0", "T1", "T2", "T3", "T4"]

TOOLS_BY_TIER: dict[str, list[tuple[str, str, dict]]] = {
    "T0": [],
    "T1": [("ruff", "check", {}), ("mypy", "check", {})],
    "T2": [("ruff", "check", {}), ("mypy", "check", {}),
           ("pytest", "run", {}), ("trivy", "fs", {})],
}
TOOLS_BY_TIER["T3"] = TOOLS_BY_TIER["T2"]
TOOLS_BY_TIER["T4"] = TOOLS_BY_TIER["T2"]


@dataclass
class CheckResult:
    validation_type: str          # e.g. "lint", "test", "security", "tdd", "deploy_readiness"
    passed: bool
    tool_used: str | None = None
    skipped: bool = False
    blocking: bool = True
    output: str = ""
    duration_ms: int | None = None

    def as_record(self) -> dict:
        return {
            "validation_type": self.validation_type,
            "tool_used": self.tool_used,
            "passed": self.passed,
            "skipped": self.skipped,
            "blocking": self.blocking,
            "output": self.output[:2000],
            "duration_ms": self.duration_ms,
        }


def tier_at_least(tier: str, minimum: str) -> bool:
    return TIER_ORDER.index(tier) >= TIER_ORDER.index(minimum)


# ── Workspace ─────────────────────────────────────────────────────────────────

def workspace_for(session_id: str) -> Path:
    base = os.getenv("WORKING_DIR") or os.path.join(tempfile.gettempdir(), "runtime-os-workspace")
    return Path(base) / session_id


def _safe_relative(path: str) -> PurePosixPath:
    rel = PurePosixPath(path.replace("\\", "/"))
    if not path or rel.is_absolute() or ".." in rel.parts:
        raise ValueError(f"Refusing to write generated file outside the workspace: {path!r}")
    return rel


def write_generated_files(files: list[dict], dest: Path) -> list[str]:
    """Write the implementation pass's files under dest. Returns relative paths."""
    dest.mkdir(parents=True, exist_ok=True)
    written = []
    for f in files:
        rel = _safe_relative(f.get("path", ""))
        target = dest / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(f.get("content", ""), encoding="utf-8")
        written.append(str(rel))
    return written


# ── Static checks (no tools) ──────────────────────────────────────────────────

def _is_test_path(path: str) -> bool:
    name = PurePosixPath(path).name
    return name.startswith("test_") or name.endswith("_test.py") or "tests" in PurePosixPath(path).parts


def check_tdd_compliance(files: list[dict]) -> CheckResult:
    """Every non-trivial Python implementation file needs a test that names it."""
    paths = [f.get("path", "") for f in files]
    tests = [p for p in paths if p.endswith(".py") and (_is_test_path(p) or any(
        f.get("is_test") for f in files if f.get("path") == p))]
    impl = [p for p in paths if p.endswith(".py") and p not in tests
            and PurePosixPath(p).name not in ("__init__.py", "conftest.py")]
    untested = [p for p in impl
                if not any(PurePosixPath(p).stem in PurePosixPath(t).name for t in tests)]
    return CheckResult(
        validation_type="tdd",
        passed=not untested,
        output=json.dumps({"untested": untested, "tests": tests}),
    )


def check_deploy_readiness(implementation: dict) -> CheckResult:
    """A deployable project ships a Dockerfile, a health check and documents its env vars."""
    files = implementation.get("files", [])
    paths = [f.get("path", "") for f in files]
    all_content = "\n".join(f.get("content", "") for f in files)
    missing = []
    if not any(PurePosixPath(p).name == "Dockerfile" for p in paths):
        missing.append("Dockerfile")
    if "HEALTHCHECK" not in all_content and "/health" not in all_content:
        missing.append("health check (HEALTHCHECK or /health route)")
    required_env = [e["key"] for e in implementation.get("env_vars", []) if e.get("required")]
    env_example = next((f.get("content", "") for f in files
                        if PurePosixPath(f.get("path", "")).name == ".env.example"), None)
    if required_env and env_example is None:
        missing.append(".env.example")
    elif env_example is not None:
        undocumented = [k for k in required_env if k not in env_example]
        if undocumented:
            missing.append(f".env.example entries for {', '.join(undocumented)}")
    return CheckResult(
        validation_type="deploy_readiness",
        passed=not missing,
        output=json.dumps({"missing": missing}),
    )


# ── Tool checks ───────────────────────────────────────────────────────────────

_CATEGORY_TO_TYPE = {"lint": "lint", "test": "test", "security": "security",
                     "build": "build", "schema": "schema"}


async def run_tool(name: str, action: str, args: dict, working_dir: str,
                   session_id: str, project_id: str) -> CheckResult:
    adapter = get_adapter(name)
    vtype = _CATEGORY_TO_TYPE.get(getattr(adapter, "category", ""), name)
    if adapter is None:
        return CheckResult(vtype, passed=False, tool_used=name, skipped=True, blocking=False,
                           output=f"no adapter for {name}")
    result = await adapter.run(action, working_dir, args, session_id=session_id,
                               project_id=project_id)
    if result.structured_output.get("installable"):
        return CheckResult(vtype, passed=False, tool_used=name, skipped=True, blocking=False,
                           output=f"{name} not installed")
    if name == "pytest" and result.structured_output.get("no_tests"):
        return CheckResult(vtype, passed=False, tool_used=name, skipped=True, blocking=False,
                           output="no tests collected")
    # Trust level decides whether a non-zero exit counts: trusted local tools
    # (ruff, mypy, pytest) fail on any error, trivy only on critical findings.
    failed = not result.passed and is_blocking_failure(name, result)
    return CheckResult(vtype, passed=not failed, tool_used=name,
                       output=result.as_evidence(), duration_ms=result.duration_ms)


async def run_tool_checks(tier: str, working_dir: str, session_id: str,
                          project_id: str) -> list[CheckResult]:
    results = []
    for name, action, args in TOOLS_BY_TIER.get(tier, []):
        results.append(await run_tool(name, action, args, working_dir, session_id, project_id))
    return results


def summarize(results: list[CheckResult]) -> str:
    parts = []
    for r in results:
        label = r.tool_used or r.validation_type
        status = "skipped" if r.skipped else ("passed" if r.passed else "FAILED")
        parts.append(f"{label} {status}")
    return ", ".join(parts) if parts else "no checks"
