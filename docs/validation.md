# Validation Pipeline

RuntimeOS runs executable validation — tools actually run, not just reasoned about.

## Pipeline Stages (T2+)

```
[1] Static Analysis    → ruff/mypy (Python) or tsc/eslint (TypeScript)
[2] Test Execution     → pytest or jest
[3] TDD Check          → test files must exist before implementation files
[4] Security Scan      → trivy (CRITICAL CVEs block)
[5] Schema Validation  → alembic check (if DB migrations present)
[6] AI Eval            → deepeval (if evals/golden.json exists)
[7] Deploy Check       → Dockerfile, .env.example, health endpoint present
[8] Verification       → no TODO/TBD placeholders, all tasks have verify commands
```

## Tier Policy

| Stage | T0 | T1 | T2 | T3 | T4 |
|-------|----|----|----|----|-----|
| Static analysis | — | ✓ | ✓ blocking | ✓ blocking | ✓ blocking |
| Tests | — | — | ✓ blocking | ✓ blocking | ✓ blocking |
| TDD check | — | — | ✓ warn | ✓ blocking | ✓ blocking |
| Security scan | — | — | ✓ warn | ✓ blocking | ✓ escalate |
| Schema validation | — | — | if DB | if DB | ✓ always |
| AI eval | — | — | — | ✓ blocking | ✓ blocking |
| Deploy check | — | — | ✓ warn | ✓ blocking | ✓ blocking |

## Tool Evidence as Ground Truth

Tool results are injected into the self-critique prompt as facts:

```
TOOL VALIDATION EVIDENCE (treat as ground truth):
[TOOL:ruff:check] PASSED (230ms) — {"violations": [], "count": 0, "passed": true}
[TOOL:pytest:run] PASSED (4821ms) — {"passed": 12, "failed": 0, "all_passed": true}
[TOOL:trivy:fs] PASSED (2100ms) — {"total_vulns": 2, "critical": 0, "high": 1}
```

The LLM cannot contradict tool output. If trivy found vulns, the security review must address them.

## Adding Tool Adapters

See `runtime/tools/adapters.py` and `CONTRIBUTING.md` for how to add new tool adapters.
