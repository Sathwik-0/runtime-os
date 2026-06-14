"""State machine unit tests."""
import pytest
from runtime.state_machine import should_run, _output_sections, STATES


def test_t0_skips_architecture():
    """T0 tasks skip architecture pass."""
    assert should_run(6, "T0", "PRODUCT") is False


def test_t2_runs_architecture():
    """T2 tasks run architecture pass."""
    assert should_run(6, "T2", "PRODUCT") is True


def test_t0_skips_deployment():
    """T0 tasks skip deployment pass."""
    assert should_run(9, "T0", "PRODUCT") is False


def test_audit_mode_runs_audit_pass():
    """AUDIT mode runs audit pass regardless of tier."""
    assert should_run(10, "T1", "AUDIT") is True


def test_t4_runs_all_states():
    """T4 tasks run all states."""
    for state_num in STATES:
        assert should_run(state_num, "T4", "PRODUCT") is True


def test_output_sections_scale_with_tier():
    """Output sections increase with tier."""
    t0_sections = _output_sections("T0")
    t4_sections = _output_sections("T4")
    assert len(t0_sections) < len(t4_sections)
    assert "governance" in t4_sections
    assert "governance" not in t0_sections
