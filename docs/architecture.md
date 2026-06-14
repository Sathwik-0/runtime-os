# Architecture

RuntimeOS is built around three layers that work together:

## Layer 1 — The Core Engine (SKILL.md)

`SKILL.md` is the orchestration brain. It defines:
- **Complexity tiers** T0–T4 — matches overhead to task complexity
- **Runtime modes** — FAST, PRODUCT, AI_SYSTEMS, INFRA, AUDIT
- **11-step state machine** — TASK_CLASSIFICATION through FINAL_OUTPUT
- **Shared context contract** — locks environment, compliance, scaling assumptions
- **Trust zone model** — Zone 1 (governance) through Zone 4 (user input)
- **Execution dominance rule** — tool output always beats reasoning

## Layer 2 — Runtime Modules (11 modules)

Each module activates only when needed:

| Module | Activates for | Min tier |
|--------|--------------|---------|
| `product.md` | SaaS, API, app | T2 |
| `ai-systems.md` | LLM, RAG, agents | T2 |
| `infra.md` | CI/CD, Docker, K8s | T2 |
| `audit.md` | Security review | T1 |
| `memory.md` | Known projects | T2 |
| `validation.md` | All deployable tasks | T2 |
| `tools.md` | Build/test/lint/scan | T2 |
| `contracts.md` | Multi-module systems | T3 |
| `debugging.md` | Validation failures | Any |
| `environments.md` | Environment profiling | T2 |
| `orchestrator.md` | Building the runtime itself | T3 |

## Layer 3 — Supabase Backend

Persistent state that survives session boundaries:

```
Memory Layer:
  memory_decisions        ← architecture decisions + confidence scores
  memory_incidents        ← production failures + root causes
  memory_operational      ← scaling observations + telemetry
  memory_evolution        ← system migrations + architecture changes

Orchestration Layer:
  orchestration_sessions  ← full session state + telemetry
  orchestration_state_log ← per-state timing audit trail
  task_retry_state        ← durable retry (survives worker restart)

Tool Layer:
  tool_registry           ← registered adapters + trust levels
  tool_execution_log      ← every tool run result
  tool_routing_rules      ← tier+mode+stack → tool sequence

Telemetry Layer:
  llm_generation_tracing  ← OTel gen_ai.* per LLM call
  eval_experiments        ← regression eval results
```

## Execution Flow

```
Task arrives via pgmq
        ↓
[1] TASK_CLASSIFICATION  — tier + mode detected
[2] SHARED_CONTEXT_LOCK  — environment locked, memory recalled
[3] CONSTRAINT_DETECTION — compliance flags, escalations
[4] MODE_SELECTION       — module loading decision
[5] EXPERT_ACTIVATION    — specialists activated
[6] ARCHITECTURE_PASS    — Claude Sonnet, prior memory injected
[7] IMPLEMENTATION_PASS  — TDD enforced, exact paths, verify commands
[7b] TOOL_ROUTING        — stack detected, tool sequence loaded
[8] VALIDATION_PASS      — lint→test→security→schema→ai_eval→deploy check
[9] DEPLOYMENT_PASS      — artifact verification
[10] AUDIT_PASS          — T4 only
[11] FINAL_OUTPUT        — sections scaled to tier, memory written
```
