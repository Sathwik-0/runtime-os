"""End-to-end: one task through the whole 11-state pipeline.

Runs in demo mode (SQLite) with the two LLM passes mocked, so it needs no
database, no API keys and no network. Everything else is the real code:
session storage, memory, the state machine, file writing, the tool adapters
(ruff, mypy, pytest run for real when installed) and validation recording.
"""
import json
import uuid

import pytest

from runtime import demo_db
from runtime.models import SharedContext, TaskPayload
from runtime.tools.adapters import resolve_binary
import shutil

GENERATED_FILES = [
    {"path": "app/__init__.py", "content": ""},
    {"path": "app/calc.py", "content": 'def add(a: int, b: int) -> int:\n    return a + b\n'},
    {"path": "tests/__init__.py", "content": ""},
    {"path": "tests/test_calc.py", "is_test": True,
     "content": "from app.calc import add\n\n\ndef test_add() -> None:\n    assert add(2, 3) == 5\n"},
    {"path": "Dockerfile", "content": 'FROM python:3.12-slim\nHEALTHCHECK CMD python -c "print(1)"\n'},
    {"path": ".env.example", "content": "APP_ENV=local\n"},
]


@pytest.fixture
def demo_env(tmp_path, monkeypatch):
    monkeypatch.setenv("RUNTIME_MODE", "demo")
    monkeypatch.setenv("DEMO_DB_PATH", str(tmp_path / "demo.db"))
    monkeypatch.setenv("WORKING_DIR", str(tmp_path / "workspace"))
    demo_db.close_demo_db()
    demo_db.init_demo_db()
    yield tmp_path
    demo_db.close_demo_db()


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace both LLM passes; record what they were called with."""
    calls = []

    async def architecture(task, context, prior_memory, session_id, project_id, llm_calls):
        calls.append(("architecture", task))
        llm_calls.append({"fn_name": "run_architecture_pass", "input_tokens": 100,
                          "output_tokens": 50, "cost_usd_approx": 0.001})
        return {"decision": "Plain Python module with pytest", "rationale": "Smallest thing that works",
                "alternatives": [], "tradeoffs": ["no persistence"],
                "weakest_assumption": "inputs are ints", "first_failure_point": "type errors"}

    async def implementation(task, architecture, context, session_id, project_id, llm_calls):
        calls.append(("implementation", architecture.get("decision")))  # T0/T1 skip architecture
        llm_calls.append({"fn_name": "run_implementation_pass", "input_tokens": 200,
                          "output_tokens": 300, "cost_usd_approx": 0.002})
        return {"plan_tasks": [{"name": "add", "verification_command": "pytest",
                                "expected_output": "PASSED"}],
                "files": GENERATED_FILES,
                "env_vars": [{"key": "APP_ENV", "description": "env name", "required": True}],
                "setup_steps": [], "known_tradeoffs": [], "assumptions": []}

    monkeypatch.setattr("runtime.llm.run_architecture_pass", architecture)
    monkeypatch.setattr("runtime.llm.run_implementation_pass", implementation)
    return calls


def _installed(tool: str) -> bool:
    return shutil.which(resolve_binary(tool)) is not None


async def test_t2_task_runs_every_state_and_validates_generated_code(demo_env, fake_llm):
    from runtime.session import create_session
    from runtime.state_machine import run

    task = TaskPayload(project_id="e2e", task="Write an add function with tests", tier="T2",
                       mode="PRODUCT", shared_context=SharedContext(environment="local"))
    session_id = str(await create_session(task))
    await run(task, session_id)

    session = demo_db.get_session(session_id)
    assert session["status"] == "completed"
    # T2 skips only the audit pass (state 10)
    states = [r["to_state"] for r in demo_db.get_state_log(session_id)]
    assert states == [1, 2, 3, 4, 5, 6, 7, 8, 9, 11]
    assert [c[0] for c in fake_llm] == ["architecture", "implementation"]
    assert session["total_input_tokens"] == 300
    assert session["total_llm_cost_usd"] == pytest.approx(0.003)

    # Generated code was saved to the session workspace
    workspace = demo_env / "workspace" / session_id
    assert (workspace / "app" / "calc.py").read_text().startswith("def add")

    # Validation results were recorded and reflect real tool runs
    results = {(r["tool_used"] or r["validation_type"]): r
               for r in demo_db.get_validation_results(session_id)}
    assert {"ruff", "mypy", "pytest", "trivy", "tdd", "deploy_readiness"} <= set(results)
    assert results["tdd"]["passed"] == 1
    assert results["deploy_readiness"]["passed"] == 1
    for tool in ("ruff", "mypy"):
        if _installed(tool):
            assert results[tool]["passed"] == 1, results[tool]["output"]
    assert results["pytest"]["passed"] == 1, results["pytest"]["output"]
    assert session["validation_passed"] is True

    # The architecture decision was written to (demo) memory and can be recalled
    from runtime.memory import recall
    recalled = await recall("e2e", "add function python module")
    assert any("Architecture" in m["title"] for m in recalled)


async def test_compliance_scope_escalates_instead_of_crashing(demo_env, fake_llm):
    from runtime.session import create_session
    from runtime.state_machine import run

    task = TaskPayload(project_id="e2e", task="Store patient records", tier="T2",
                       shared_context=SharedContext(compliance_scope="hipaa"))
    session_id = str(await create_session(task))
    await run(task, session_id)

    session = demo_db.get_session(session_id)
    assert session["status"] == "escalated"
    escalations = demo_db.get_escalations(session_id)
    assert len(escalations) == 1
    assert "hipaa" in escalations[0]["reason"]
    assert json.loads(escalations[0]["context"])["state"] == 3
    assert fake_llm == []  # stopped before any LLM call


async def test_failing_generated_tests_mark_validation_failed(demo_env, fake_llm, monkeypatch):
    from runtime.session import create_session
    from runtime.state_machine import run

    broken = [dict(f) for f in GENERATED_FILES]
    for f in broken:
        if f["path"] == "app/calc.py":
            f["content"] = "def add(a: int, b: int) -> int:\n    return a - b\n"

    async def implementation(task, architecture, context, session_id, project_id, llm_calls):
        return {"files": broken, "env_vars": [], "plan_tasks": []}

    monkeypatch.setattr("runtime.llm.run_implementation_pass", implementation)
    task = TaskPayload(project_id="e2e", task="Write an add function", tier="T2")
    session_id = str(await create_session(task))
    await run(task, session_id)

    session = demo_db.get_session(session_id)
    assert session["status"] == "completed"
    assert session["validation_passed"] is False
    pytest_row = next(r for r in demo_db.get_validation_results(session_id) if r["tool_used"] == "pytest")
    assert pytest_row["passed"] == 0


def test_simple_run_task_in_demo_mode(demo_env, fake_llm):
    """The documented inline API works end to end in demo mode."""
    from runtime.simple import run_task, get_result

    result = run_task(project_id="e2e", task="Write an add function", tier="T1")
    assert result["status"] == "completed", result
    assert "implementation" in result["output_sections"]
    assert get_result(result["session_id"])["status"] == "completed"
    assert get_result(str(uuid.uuid4()))["status"] == "not_found"
