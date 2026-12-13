"""
RuntimeOS Tool Adapters
Each adapter: typed input, structured JSON output, hard timeout, sandbox.
"""
import asyncio
import json
import os
import re
import shutil
import sys
import time
import logging
from dataclasses import dataclass
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


class ToolTrust(Enum):
    TRUSTED_LOCAL      = "trusted_local"
    TRUSTED_EXTERNAL   = "trusted_external"
    PARTIALLY_TRUSTED  = "partially_trusted"
    UNTRUSTED_EXTERNAL = "untrusted_external"
    RESTRICTED         = "restricted"


TOOL_TRUST: dict[str, ToolTrust] = {
    "ruff":      ToolTrust.TRUSTED_LOCAL,
    "mypy":      ToolTrust.TRUSTED_LOCAL,
    "pytest":    ToolTrust.TRUSTED_LOCAL,
    "tsc":       ToolTrust.TRUSTED_LOCAL,
    "jest":      ToolTrust.TRUSTED_LOCAL,
    "bandit":    ToolTrust.TRUSTED_LOCAL,
    "trivy":     ToolTrust.TRUSTED_EXTERNAL,
    "alembic":   ToolTrust.TRUSTED_EXTERNAL,
    "deepeval":  ToolTrust.PARTIALLY_TRUSTED,
    "docker":    ToolTrust.RESTRICTED,
    "terraform": ToolTrust.RESTRICTED,
}


@dataclass
class ToolResult:
    tool_name: str
    action: str
    passed: bool
    exit_code: int
    structured_output: dict
    stdout_summary: str
    stderr_summary: str
    duration_ms: int
    timed_out: bool = False

    def as_evidence(self) -> str:
        status = "PASSED" if self.passed else "FAILED"
        return (f"[TOOL:{self.tool_name}:{self.action}] {status} "
                f"({self.duration_ms}ms) — {json.dumps(self.structured_output)[:500]}")


def resolve_binary(name: str) -> str:
    """Find a tool on PATH, or next to the running interpreter (an unactivated venv)."""
    found = shutil.which(name)
    if found:
        return found
    beside = os.path.join(os.path.dirname(sys.executable), name)
    return beside if os.path.exists(beside) else name


def get_trust(tool_name: str) -> ToolTrust:
    return TOOL_TRUST.get(tool_name, ToolTrust.UNTRUSTED_EXTERNAL)


def is_blocking_failure(tool_name: str, result: ToolResult) -> bool:
    trust = get_trust(tool_name)
    if trust == ToolTrust.TRUSTED_LOCAL:     return not result.passed
    if trust == ToolTrust.TRUSTED_EXTERNAL:  return result.structured_output.get("critical", 0) > 0
    if trust == ToolTrust.PARTIALLY_TRUSTED: return False
    if trust == ToolTrust.RESTRICTED:        return True
    return False


class ToolAdapter:
    name: str
    category: str
    timeout_secs: int = 30

    async def run(self, action: str, working_dir: str, args: dict[str, Any],
                  session_id: str | None = None, project_id: str = "unknown") -> ToolResult:
        cmd = self.build_cmd(action, args)
        cmd = [resolve_binary(cmd[0]), *cmd[1:]]
        t_start = time.time()
        timed_out = False
        try:
            proc = await asyncio.create_subprocess_exec(
                *cmd, cwd=working_dir,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                env={"PATH": os.environ.get("PATH", "/usr/bin:/usr/local/bin"),
                     "HOME": working_dir, "PYTHONDONTWRITEBYTECODE": "1"}
            )
            try:
                stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=self.timeout_secs)
            except asyncio.TimeoutError:
                proc.kill(); await proc.communicate()
                timed_out = True; stdout, stderr = b"", b"TIMEOUT"
        except FileNotFoundError:
            return ToolResult(
                tool_name=self.name, action=action, passed=False, exit_code=-1,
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
        # Log to DB
        try:
            from runtime.db import get_conn, is_demo_mode
            if is_demo_mode():
                from runtime import demo_db
                demo_db.log_tool_result(session_id, project_id, self.name, action, working_dir,
                                        exit_code, structured, passed, duration_ms, timed_out)
                return result
            async with get_conn() as conn:
                await conn.execute(
                    """INSERT INTO tool_execution_log
                       (session_id,project_id,tool_name,action,working_dir,
                        exit_code,stdout_summary,stderr_summary,structured_out,passed,duration_ms,timed_out)
                       VALUES($1,$2,$3,$4,$5,$6,$7,$8,$9::jsonb,$10,$11,$12)""",
                    session_id, project_id, self.name, action, working_dir,
                    exit_code, stdout_str[:500], stderr_str[:300],
                    json.dumps(structured), passed, duration_ms, timed_out
                )
        except Exception as e:
            logger.warning(f"Could not log tool result: {e}")
        return result

    def build_cmd(self, action: str, args: dict) -> list[str]:
        raise NotImplementedError

    def parse_output(self, exit_code: int, stdout: str, stderr: str, action: str) -> dict:
        try:
            return json.loads(stdout)
        except json.JSONDecodeError:
            return {"exit_code": exit_code, "summary": stdout[:300],
                    "errors": [l.strip() for l in (stdout+stderr).splitlines()
                               if any(k in l.lower() for k in ("error","fail","exception"))][:10]}


class RuffAdapter(ToolAdapter):
    name = "ruff"; category = "lint"; timeout_secs = 30
    def build_cmd(self, action, args):
        return ["ruff", "check", "--output-format=json", args.get("path", ".")]
    def parse_output(self, exit_code, stdout, stderr, action):
        try:
            v = json.loads(stdout) if stdout.strip() else []
            return {"violations": v, "count": len(v), "passed": exit_code == 0}
        except json.JSONDecodeError:
            return {"exit_code": exit_code, "summary": stdout[:300]}


class MypyAdapter(ToolAdapter):
    name = "mypy"; category = "lint"; timeout_secs = 60
    def build_cmd(self, action, args):
        return ["mypy", args.get("path", "."), "--no-error-summary", "--ignore-missing-imports"]
    def parse_output(self, exit_code, stdout, stderr, action):
        errors = [l for l in (stdout+stderr).splitlines() if "error:" in l.lower()]
        return {"error_count": len(errors), "errors": errors[:10], "passed": exit_code == 0}


class PytestAdapter(ToolAdapter):
    name = "pytest"; category = "test"; timeout_secs = 120
    def build_cmd(self, action, args):
        # Same interpreter as the runtime; -p no:cacheprovider keeps the workspace clean.
        return [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                args.get("path", ".")]
    def parse_output(self, exit_code, stdout, stderr, action):
        counts = {k: int(n) for n, k in re.findall(r"(\d+) (passed|failed|errors?)", stdout)}
        return {"passed": counts.get("passed", 0),
                "failed": counts.get("failed", 0) + counts.get("error", 0) + counts.get("errors", 0),
                "all_passed": exit_code == 0,
                "no_tests": exit_code == 5,   # pytest exit code 5: nothing collected
                "failures": [l.split(" - ")[0] for l in stdout.splitlines()
                             if l.startswith(("FAILED ", "ERROR "))][:5]}


class TrivyAdapter(ToolAdapter):
    name = "trivy"; category = "security"; timeout_secs = 60
    def build_cmd(self, action, args):
        return ["trivy", action, "--format", "json", "--quiet", args.get("target", ".")]
    def parse_output(self, exit_code, stdout, stderr, action):
        try:
            r = json.loads(stdout)
            vulns = [{"id": v.get("VulnerabilityID"), "severity": v.get("Severity"), "pkg": v.get("PkgName")}
                     for res in r.get("Results",[]) for v in res.get("Vulnerabilities",[])]
            critical = [v for v in vulns if v["severity"] == "CRITICAL"]
            return {"total_vulns": len(vulns), "critical": len(critical),
                    "critical_details": critical[:5], "passed": len(critical) == 0}
        except json.JSONDecodeError:
            return {"exit_code": exit_code, "raw": stdout[:300]}


class TscAdapter(ToolAdapter):
    name = "tsc"; category = "build"; timeout_secs = 60
    def build_cmd(self, action, args):
        return ["npx", "tsc", "--noEmit", "--pretty", "false"]
    def parse_output(self, exit_code, stdout, stderr, action):
        errors = [l for l in (stdout+stderr).splitlines() if "error TS" in l]
        return {"error_count": len(errors), "errors": errors[:10], "passed": exit_code == 0}


class AlembicAdapter(ToolAdapter):
    name = "alembic"; category = "schema"; timeout_secs = 30
    def build_cmd(self, action, args):
        return ["alembic", action]
    def parse_output(self, exit_code, stdout, stderr, action):
        return {"passed": exit_code == 0, "output": stdout[:300], "action": action}


ADAPTERS: dict[str, ToolAdapter] = {
    "ruff": RuffAdapter(), "mypy": MypyAdapter(), "pytest": PytestAdapter(),
    "trivy": TrivyAdapter(), "tsc": TscAdapter(), "alembic": AlembicAdapter(),
}

def get_adapter(name: str) -> ToolAdapter | None:
    return ADAPTERS.get(name)
