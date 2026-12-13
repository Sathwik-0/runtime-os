"""Validation pipeline unit tests — these exercise runtime.validation directly."""
import pytest

from runtime import validation
from runtime.state_machine import should_run


def test_t0_runs_no_tools():
    """T0 tasks get no tool checks; T2 gets the full tool set."""
    assert validation.TOOLS_BY_TIER["T0"] == []
    assert [name for name, _, _ in validation.TOOLS_BY_TIER["T2"]] == ["ruff", "mypy", "pytest", "trivy"]
    assert should_run(9, "T0", "PRODUCT") is False  # no deployment pass for T0


def test_deploy_readiness_missing_dockerfile():
    """Deploy readiness check catches a missing Dockerfile and .env.example."""
    impl = {
        "files": [{"path": "main.py", "content": "print('hello')", "is_test": False}],
        "env_vars": [{"key": "API_KEY", "description": "API key", "required": True}],
    }
    result = validation.check_deploy_readiness(impl)
    assert result.passed is False
    assert "Dockerfile" in result.output
    assert ".env.example" in result.output


def test_deploy_readiness_passes_with_dockerfile():
    """Deploy readiness check passes with a Dockerfile, health check and documented env vars."""
    impl = {
        "files": [
            {"path": "Dockerfile", "content": "FROM python:3.12\nHEALTHCHECK CMD curl -f localhost/health"},
            {"path": ".env.example", "content": "API_KEY=changeme\n"},
        ],
        "env_vars": [{"key": "API_KEY", "description": "API key", "required": True}],
    }
    result = validation.check_deploy_readiness(impl)
    assert result.passed is True, result.output


def test_tdd_compliance_fails_without_tests():
    """TDD check flags every implementation file that has no test."""
    files = [{"path": "app/auth.py", "content": ""}, {"path": "app/models.py", "content": ""},
             {"path": "app/__init__.py", "content": ""}]
    result = validation.check_tdd_compliance(files)
    assert result.passed is False
    assert '"untested": ["app/auth.py", "app/models.py"]' in result.output


def test_tdd_compliance_passes_with_tests():
    """TDD check passes when each implementation file has a matching test."""
    files = [{"path": "app/auth.py", "content": ""},
             {"path": "tests/test_auth.py", "content": "", "is_test": True}]
    assert validation.check_tdd_compliance(files).passed is True


def test_generated_files_cannot_escape_workspace(tmp_path):
    """Paths from the LLM are confined to the session workspace."""
    for bad in ("../evil.py", "/etc/passwd", "a/../../evil.py", ""):
        with pytest.raises(ValueError):
            validation.write_generated_files([{"path": bad, "content": "x"}], tmp_path)
    written = validation.write_generated_files([{"path": "pkg/mod.py", "content": "x = 1\n"}], tmp_path)
    assert written == ["pkg/mod.py"]
    assert (tmp_path / "pkg" / "mod.py").read_text() == "x = 1\n"


async def test_missing_tool_is_skipped_not_passed(tmp_path, monkeypatch):
    """A tool binary that isn't installed is recorded as skipped and non-blocking."""
    monkeypatch.setenv("RUNTIME_MODE", "demo")
    monkeypatch.setenv("PATH", str(tmp_path))  # nothing on PATH
    monkeypatch.setattr("runtime.tools.adapters.resolve_binary", lambda name: "definitely-not-installed")
    result = await validation.run_tool("ruff", "check", {}, str(tmp_path), "s1", "p1")
    assert result.skipped is True
    assert result.blocking is False
    assert result.passed is False
