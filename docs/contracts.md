# Module Contracts

Every RuntimeOS module declares a typed contract. The runtime validates these before and after execution.

## Contract Schema

```python
class ModuleContract:
    name: str                    # unique identifier
    version: str                 # semver
    trigger_conditions: list[str]# task keywords that activate this module
    required_context: list[str]  # shared context fields required before activation
    produced_context: list[str]  # context fields this module writes
    allowed_mutations: list[str] # state fields this module may change
    dependencies: list[str]      # modules that must run first
    failure_modes: list[dict]    # {condition, mode: warn|fail|escalate, action}
    min_tier: str                # T0–T4
    violation_severity: str      # warn | fail | escalate
```

## State Ownership

Each mutable context field has one primary owner. Only the owner may write.

```
auth_model             → product (owner)     ai-systems, audit (read-only)
deployment_strategy    → infra (owner)       product (read-only)
eval_strategy          → ai-systems (owner)  audit (read-only)
findings               → audit (owner)       (no consumers)
output_sections        → any module          (append-only)
```

## Immutable Context Keys

These fields are locked at step 2 and cannot be changed by any module:
- `environment`
- `compliance_scope`
- `scaling_assumption`
- `product_stage`

Attempting to mutate these triggers a contract violation.

## Violation Severity

| Severity | Behavior |
|----------|---------|
| `warn` | Log and continue (T0–T2 default) |
| `fail` | Halt state machine (T3 default) |
| `escalate` | Send to escalation queue + human review (T4 default) |

## Adding a New Module

1. Create `runtime/modules/<name>.md`
2. Insert into `module_registry` in Supabase
3. Add to reference table in `SKILL.md`
4. Write tests in `tests/`
