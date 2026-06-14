# DEBUGGING MODULE
# Activates when: a validation fails, an incident is recorded, or a task produces wrong output.
# Pattern adapted from Superpowers systematic-debugging (MIT license).
#
# Rule: 95% of "no root cause" cases are incomplete investigation.
# Never declare "environmental" or "timing-dependent" until Phase 3 is exhausted.

---

## WHEN THIS ACTIVATES

Load this module when:
- Validation pipeline reports a failure (state 8 blocked)
- An incident is being recorded to `memory_incidents`
- Self-critique identifies a first failure point
- A tool execution returns unexpected results
- A bug is being root-caused before a fix is written

Do NOT load for: new feature implementation, architecture design, performance optimization.

---

## THE 4-PHASE PROCESS

### PHASE 1 — GATHER EVIDENCE (never skip)

Before forming any hypothesis, collect:

```
EVIDENCE CHECKLIST

□ Exact error message (full text, not paraphrase)
□ Stack trace (complete, not truncated)
□ Tool output (exit code, stdout, stderr)
□ What was expected vs what actually happened
□ When it started failing (first known occurrence)
□ What changed before it started failing (deploys, config, deps)
□ Whether it's reproducible (always / sometimes / once)
□ Environment (local / staging / production / CI)
```

Do not skip to Phase 2 until all checkboxes are attempted.
"I don't know" is valid — record the gap.

### PHASE 2 — FORM HYPOTHESES

Based only on Phase 1 evidence, generate 2-4 hypotheses ordered by likelihood:

```
HYPOTHESIS FORMAT

H1: [Most likely] [specific mechanism, not vague]
    Evidence for: [which Phase 1 items support this]
    Evidence against: [what contradicts this]
    Test: [one concrete action that would confirm or eliminate]

H2: [Second most likely]
    ...
```

Common failure categories (use as a checklist, not as an answer):
- State mutation — something changed state it shouldn't have
- Timing / race condition — two things interacted in unexpected order
- Configuration — wrong env var, wrong value, wrong scope
- Dependency — upstream changed, version mismatch, missing dep
- Logic error — wrong condition, off-by-one, wrong type assumption
- Resource exhaustion — memory, connections, file handles, rate limit

### PHASE 3 — TEST HYPOTHESES

For each hypothesis in order, run the smallest test that confirms or eliminates it.

```
HYPOTHESIS TESTING RULES

1. Test one hypothesis at a time — never change multiple things simultaneously
2. Make the test reproducible — write it down, not just in your head
3. Record result immediately — pass/fail + what you observed
4. If H1 eliminated, move to H2 — do not invent new theories mid-test
5. If all eliminated: return to Phase 1 — evidence is incomplete
```

For code bugs, the test is a failing unit test:
```python
# Write THIS before touching implementation
def test_the_specific_bug():
    # Arrange: exact state that triggers the bug
    # Act: the operation that fails
    # Assert: what SHOULD happen (not what does happen)
    assert result == expected  # this will FAIL — that's correct
```

Run it. Watch it fail. That failure is now your baseline.

### PHASE 4 — FIX + VERIFY

Only after Phase 3 confirms a hypothesis:

```
FIX RULES

1. Fix the root cause — not the symptom
2. Minimal change — don't refactor while fixing
3. Run the Phase 3 test — it must now PASS
4. Run the full test suite — no regressions
5. Write to incident memory — root cause, fix, prevention
6. Add defense-in-depth — validation at adjacent layers if the bug could recur
```

If the fix causes other tests to fail: that's information, not a problem.
Understand why, then fix at the right layer.

---

## ANTI-PATTERNS (from Superpowers — never do these)

| Anti-pattern | Why it fails |
|---|---|
| "It's probably environmental" without evidence | 95% of these have a real root cause |
| Changing multiple things simultaneously | Can't attribute the fix |
| Not writing a failing test before fixing | Can't verify the fix works |
| Declaring victory before test suite passes | Confirmation bias |
| Truncating stack traces | The root cause is usually at the bottom |
| Guessing based on recent changes | May miss pre-existing issues exposed by the change |

---

## INTEGRATION WITH MEMORY SYSTEM

After Phase 4, always write to `memory_incidents`:

```python
await memory.write_incident(
    project_id=project_id,
    title=f"Bug: {short_description}",
    severity="high",  # set based on impact
    summary=phase_1_evidence_summary,
    root_cause=phase_3_confirmed_hypothesis,
    resolution=phase_4_fix_description,
    prevention="Add test for this case / add validation at X layer",
    tags=["bug", component_name]
)
```

This prevents the same bug from being investigated twice.
Before starting Phase 1, always query memory:

```python
prior = await memory.recall(
    project_id=project_id,
    query=f"bug {error_message[:100]}",
    min_similarity=0.80
)
# If prior incidents found — check if same root cause before starting fresh investigation
```

---

## SUB-TECHNIQUES

### Root Cause Tracing

When stack trace points to a library or framework call:
- Trace backward through the call stack to your code
- The bug is almost always in YOUR code, not the library
- Exception: if using a known-buggy version → check changelogs

### Defense in Depth

After fixing the root cause, ask:
- Where else could this same assumption be violated?
- Add validation at the layer above AND below the fix
- Example: fixed null check in service layer → also add DB constraint + API input validation

### Condition-Based Waiting

Never use `sleep(N)` to fix timing issues. Instead:
```python
# Wrong: arbitrary timeout
await asyncio.sleep(2)
assert system.ready

# Right: condition polling with timeout
async def wait_for_condition(check_fn, timeout=10, interval=0.1):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if await check_fn():
            return True
        await asyncio.sleep(interval)
    raise TimeoutError(f"Condition not met within {timeout}s")

await wait_for_condition(lambda: system.ready)
```

---

## WIRING INTO STATE MACHINE

When validation pipeline blocks (state 8 raises EscalationRequired):

```python
# In state_machine.py — before escalating, attempt debugging
if validation_report.blocking and task.tier in ("T2", "T3"):
    from .debugger import run_debugging_pass

    debug_result = await run_debugging_pass(
        failures=validation_report.critical_failures,
        tool_evidence=validation_report.tool_evidence,
        session_id=session_id,
        project_id=task.project_id
    )

    if debug_result.get("root_cause"):
        # Attempt to apply fix and re-run validation
        # If second validation passes, continue without escalation
        pass
    else:
        # Escalate with debug analysis attached
        raise EscalationRequired(
            "Validation failed — debug analysis attached",
            context={
                "critical_failures": validation_report.critical_failures,
                "debug_analysis": debug_result,
                "tool_evidence": validation_report.tool_evidence[:5]
            }
        )
```

---

## KNOWN LIMITS

- Phase 1-3 can be executed by the LLM reasoning layer when tool outputs are available
- Phase 4 fix requires writing files — needs `WORKING_DIR` and tool re-execution
- Full automated debugging loop (Phase 1→4 without human) is T3+ only
- T2 debugging: produce Phase 1-3 analysis for human, don't attempt automated fix
