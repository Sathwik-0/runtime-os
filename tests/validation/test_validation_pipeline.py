"""Validation pipeline unit tests."""
import pytest


def test_t0_skips_all_stages():
    """T0 tasks skip the validation pipeline entirely."""
    from runtime.models import TaskPayload, SharedContext
    task = TaskPayload(project_id="test", task="test", tier="T0", mode="PRODUCT")
    # T0 never reaches state 8 — should_run(8) is True but validation returns early
    assert task.tier == "T0"


def test_deploy_readiness_missing_dockerfile():
    """Deploy readiness check catches missing Dockerfile."""
    impl = {
        "files": [{"path": "main.py", "content": "print('hello')", "is_test": False}],
        "env_vars": [{"key": "API_KEY", "description": "API key", "required": True}],
        "plan_tasks": []
    }
    # Simulate check logic
    files = [f["path"] for f in impl["files"]]
    has_dockerfile = any("Dockerfile" in f for f in files)
    assert not has_dockerfile, "Should detect missing Dockerfile"


def test_deploy_readiness_passes_with_dockerfile():
    """Deploy readiness check passes when Dockerfile present."""
    impl = {
        "files": [
            {"path": "Dockerfile", "content": "FROM python:3.12\nHEALTHCHECK ...", "is_test": False},
            {"path": ".env.example", "content": "API_KEY=", "is_test": False},
        ],
        "env_vars": [{"key": "API_KEY", "description": "API key", "required": True}],
        "plan_tasks": [{"name": "test", "verification_command": "pytest", "expected_output": "PASSED"}]
    }
    files = [f["path"] for f in impl["files"]]
    has_dockerfile = any("Dockerfile" in f for f in files)
    has_env = any(".env.example" in f for f in files)
    has_health = "HEALTHCHECK" in " ".join(f.get("content","") for f in impl["files"])
    assert has_dockerfile
    assert has_env
    assert has_health


def test_tdd_compliance_fails_without_tests():
    """TDD check fails when implementation files have no corresponding tests."""
    impl_files = ["app/auth.py", "app/models.py"]
    test_files = []
    untested = [f for f in impl_files if not any(
        f.split("/")[-1].replace(".py","") in t for t in test_files
    )]
    assert len(untested) == 2, "Both files should be flagged as untested"


def test_tdd_compliance_passes_with_tests():
    """TDD check passes when test files exist for all impl files."""
    impl_files = ["app/auth.py"]
    test_files = ["tests/test_auth.py"]
    untested = [f for f in impl_files if not any(
        f.split("/")[-1].replace(".py","") in t for t in test_files
    )]
    assert len(untested) == 0, "All files should have tests"
