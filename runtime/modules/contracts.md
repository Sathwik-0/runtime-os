# CONTRACTS MODULE
# Activates when: building or extending the runtime itself, T3+ multi-module systems
# Defines: module interfaces, state mutation rules, immutable context, conflict resolution

---

## WHY CONTRACTS EXIST

Without contracts, modules:
- overwrite each other's state silently,
- make conflicting architectural assumptions,
- drift from the shared context established at step 2,
- and produce outputs that contradict each other.

Contracts make the runtime self-validating.

---

## MODULE CONTRACT SCHEMA

Every module must declare these fields. They are registered in `module_registry` (Supabase).

```python
class ModuleContract:
    name: str                    # unique identifier — matches module filename
    version: str                 # semver — bump on breaking interface changes
    trigger_conditions: list[str]# keywords/task types that activate this module
    required_context: list[str]  # shared context fields that MUST be set before activation
    produced_context: list[str]  # context fields this module writes or enriches
    allowed_mutations: list[str] # exhaustive list of state fields this module may change
    dependencies: list[str]      # other modules that must run first
    failure_modes: list[dict]    # {condition, mode: warn|fail|escalate, action}
    min_tier: str                # minimum tier required (T0-T4)
    violation_severity: str      # default response to violations: warn | fail | escalate
```

**Violation severity rules:**
- `warn` — log and continue (T0–T2 default)
- `fail` — raise error, halt state machine (T3 default)
- `escalate` — send to escalation queue + human review required (T4 default, all security modules)

---

## CURRENT MODULE CONTRACTS

### product
```
required_context:  product_stage, environment, scaling_assumption, compliance_scope
produced_context:  auth_model, api_contract, data_model, deployment_strategy
allowed_mutations: output_sections, experts_activated
dependencies:      []
min_tier:          T2
failure_modes:
  - condition: no auth model defined
    mode: escalate
    action: require explicit auth decision before proceeding
```

### ai-systems
```
required_context:  product_stage, environment, performance_profile, cost_sensitivity
produced_context:  eval_strategy, prompt_architecture, hallucination_controls, token_budget
allowed_mutations: output_sections, experts_activated, modules_loaded
dependencies:      [memory]
min_tier:          T2
failure_modes:
  - condition: no eval strategy defined for T3+
    mode: warn
    action: inject minimum eval stub
  - condition: structured output missing for fields that will be parsed
    mode: fail
    action: escalate — parsing unstructured LLM output is a production bug
```

### infra
```
required_context:  environment, infra_constraints, observability_req, cost_sensitivity
produced_context:  deployment_strategy, observability_stack, reliability_patterns
allowed_mutations: output_sections, experts_activated
dependencies:      []
min_tier:          T2
failure_modes:
  - condition: no health checks defined in Dockerfile or K8s manifests
    mode: fail
    action: add health checks before deployment output is valid
  - condition: secrets present in image layers or hardcoded in config
    mode: fail
    action: block — treat as critical security violation
```

### audit
```
required_context:  product_stage, environment, compliance_scope
produced_context:  findings, risk_posture, remediation_plan
allowed_mutations: output_sections
dependencies:      []
min_tier:          T1
failure_modes:
  - condition: critical findings present
    mode: escalate
    action: block deployment, require human sign-off
```

### memory
```
required_context:  product_stage, environment
produced_context:  prior_decisions, prior_incidents, operational_context
allowed_mutations: modules_loaded
dependencies:      []
min_tier:          T2
failure_modes:
  - condition: no embeddings generated
    mode: warn
    action: skip semantic search, fall back to project_id-only filter
```

### environments
```
required_context:  environment
produced_context:  infra_constraints, performance_patterns, compliance_requirements
allowed_mutations: shared_context (environment-derived fields only)
dependencies:      []
min_tier:          T2
failure_modes:     []
```

---

## STATE MUTATION RULES

### Immutable after Step 2 (SHARED CONTEXT LOCK)

These fields are set once and cannot be changed by any module:

```
IMMUTABLE KEYS:
  - environment
  - compliance_scope
  - scaling_assumption
  - product_stage
```

If a module needs to change these, it must escalate to the user — not mutate them silently.
The orchestrator enforces this at the code level in `contracts.py`.

### Mutable Context Fields

These fields can be written by modules within their declared `allowed_mutations`:

```
MUTABLE BY MODULES:
  - output_sections        (any module may add sections)
  - experts_activated      (any module may activate experts)
  - modules_loaded         (any module may declare dependencies)
  - auth_model             (product module)
  - api_contract           (product module)
  - data_model             (product module)
  - deployment_strategy    (product, infra modules)
  - eval_strategy          (ai-systems module)
  - prompt_architecture    (ai-systems module)
  - hallucination_controls (ai-systems module)
  - token_budget           (ai-systems module)
  - observability_stack    (infra module)
  - reliability_patterns   (infra module)
  - findings               (audit module)
  - risk_posture           (audit module)
  - prior_decisions        (memory module)
  - prior_incidents        (memory module)
```

---

## STATE OWNERSHIP REGISTRY

Every mutable context field has exactly one **primary owner** and zero or more **read-only consumers**.
Only the primary owner may write. Consumers may read but not mutate.
When two modules claim the same field, the primary owner wins — consumers must accept the value.

```
FIELD                    PRIMARY OWNER     READ-ONLY CONSUMERS
─────────────────────────────────────────────────────────────────
auth_model               product           ai-systems, audit
api_contract             product           ai-systems, infra, audit
data_model               product           infra, audit
deployment_strategy      infra             product, audit
observability_stack      infra             product, ai-systems
reliability_patterns     infra             product
eval_strategy            ai-systems        audit
prompt_architecture      ai-systems        —
hallucination_controls   ai-systems        audit
token_budget             ai-systems        —
findings                 audit             —
risk_posture             audit             —
remediation_plan         audit             —
prior_decisions          memory            all modules (read)
prior_incidents          memory            all modules (read)
operational_context      memory            all modules (read)
output_sections          any module        —  (append-only, never overwrite)
experts_activated        any module        —  (append-only)
modules_loaded           any module        —  (append-only)
```

**Append-only fields** (`output_sections`, `experts_activated`, `modules_loaded`):
No module may remove another module's entries. Only additions are allowed.

**Ownership conflict rule:**
If module B writes to a field owned by module A, `validate_post_execution()` raises a violation.
Severity: `fail` for T3+, `warn` for T2.

**Practical example — deployment_strategy conflict:**
```python
# product module sets deployment_strategy = "docker-compose" (valid at T2)
# infra module overwrites deployment_strategy = "kubernetes"
# → infra is the primary owner — its value stands
# → conflict logged to orchestration_state_log with both values
# → surfaced in "Assumptions Made" section of output
```

## CONFLICT RESOLUTION PROTOCOL

When two modules produce conflicting values for the same context field:

```
CONFLICT RESOLUTION ORDER:

1. DETECT    — log conflict with both values and module sources
2. ESCALATE  — surface conflict to user if it affects immutable fields
3. LAST-WRITE — for mutable fields: later module in execution order wins
4. RECORD    — log conflict in orchestration_state_log with notes

Never silently discard a conflicting value.
Always surface conflicts in the "Assumptions Made" output section.
```

Example conflict: `product` module sets `deployment_strategy = "docker-compose"`,
`infra` module sets `deployment_strategy = "kubernetes"`.
→ Log conflict, use infra module's value (runs after product), surface in Assumptions.

---

## VALIDATION CHECKPOINTS

The orchestrator runs contract validation at two points:

### PRE-EXECUTION (before module activates)
- All `required_context` fields are set and non-null
- `min_tier` is satisfied
- All `dependencies` have already run
- Violations → warning logged, escalation if blocking

### POST-EXECUTION (after module completes)
- No `IMMUTABLE KEYS` were changed
- Only `allowed_mutations` fields were modified
- `produced_context` fields are populated (warn if missing)
- Violations → logged to `orchestration_state_log`, flagged in output

---

## CONFIDENCE-AWARE OUTPUT RULES

For T2+ outputs, every major decision must carry:

```
CONFIDENCE ENVELOPE (required in Known Tradeoffs section)

confidence:          [high | medium | low | speculative]
weakest_assumption:  "The single assumption most likely to be wrong"
first_failure_point: "Under real load, this breaks first"
what_changes_this:   "If X is true instead, the recommendation changes to Y"
```

Low or speculative confidence items must be:
- explicitly labeled in the output,
- not presented as settled decisions,
- and flagged for human review if they affect deployment.

Do not pad confidence. "I'm not certain this scales beyond 10k users" is more
valuable than false confidence that causes a production incident.

---

## ADDING A NEW MODULE

To add a new module to the runtime:

1. Create `modules/<name>.md` following the existing structure
2. Insert into `module_registry` in Supabase:
   ```sql
   INSERT INTO module_registry
     (name, version, trigger_conditions, required_context, produced_context,
      allowed_mutations, dependencies, failure_modes, min_tier)
   VALUES (...);
   ```
3. Add to the reference table in `SKILL.md`
4. Write at least one test case verifying tier classification and output sections
5. Run self-eval: does this module add value that isn't already covered?
   If not, extend an existing module instead of adding a new one.
