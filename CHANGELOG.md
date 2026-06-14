# Changelog

All notable changes to RuntimeOS are documented here.

Format: [Semantic Versioning](https://semver.org/) — `MAJOR.MINOR.PATCH`

---

## [10.0.0] — 2026-06-07

### Added
- Cost budget enforcement per task (`MAX_TASK_COST_USD`)
- Cross-session analytics views (`v_session_summary`, `v_cost_by_day`, `v_tool_reliability`, `v_failure_patterns`, `v_memory_quality`, `v_escalation_patterns`)
- Multi-agent orchestration patterns (Generator+Critic, Fan-out+Fan-in)
- Skill A/B testing framework (`skill_ab_experiments`, `v_ab_comparison`)
- Rate limiting guidance with per-tenant token bucket pattern
- Streaming response handling (SSE pattern, OTel tracing after stream)
- QUICKSTART.md with 5-step setup and operational intelligence queries

### Fixed
- `_llm_calls` race condition — now session-scoped, not module-global
- `record_llm_trace()` now called immediately per LLM call, not only at session end

---

## [9.0.0] — 2026-05-30

### Added
- OTel GenAI semantic conventions (`gen_ai.*` attributes on all LLM calls)
- `llm_generation_tracing` table aligned to CNCF OTel GenAI spec
- `eval_experiments` table for regression eval tracking
- `_classify_llm_error()` — 7-code error classification (rate_limit, context_length, refusal, malformed_output, timeout, auth_error, server_error)
- `record_llm_generation()` Supabase helper function
- Dynamic model routing (`MODEL_ROUTING` dict, `route_model()`)
- Hierarchical trust zones (Zone 1–4) in SKILL.md and system prompt
- State ownership registry in contracts.md
- Secret lifecycle governance in product.md (rotation, scoping, leakage prevention)
- RAG chunking with overlap guidance

---

## [8.0.0] — 2026-05-28

### Added
- Memory confidence weighting (`confidence`, `evidence_source`, `status` columns)
- `search_memory_all_ranked()` — similarity × confidence × freshness scoring
- `confirm_decision_with_evidence()` — boosts confidence after tool validation
- `supersede_decision()` — marks outdated decisions as superseded
- Tool trust classification (`ToolTrust` enum: TRUSTED_LOCAL through RESTRICTED)
- Execution dominance rule (tool output overrides reasoning)

---

## [7.0.0] — 2026-05-27

### Added
- Execution closure layer: `reconcile_execution()`, `aggregate_telemetry()`, `write_session_memory()`
- `reconciliation_notes` on sessions — tracks reasoning vs tool output mismatches
- `aggregate_session_telemetry()` Supabase function
- Session-level telemetry columns on `orchestration_sessions`

---

## [6.0.0] — 2026-05-26

### Added
- Tool execution layer: `ToolAdapter`, `ToolResult`, 6 concrete adapters
- Tool trust classification, sandbox env restriction
- Runtime validation engine: 7-stage pipeline
- TDD enforcement (`_check_tdd_compliance`)
- Verification-before-completion stage
- Two-stage review (spec compliance + code quality)
- Systematic debugging module (4-phase process)
- Superpowers patterns: plan format, TDD, verification

---

## [5.0.0] — 2026-05-25

### Added
- Skill description changed to trigger-only (critical bug fix)
- Durable retry state (`task_retry_state` table)
- Memory lifecycle (retention, aging, compaction, contradiction detection)
- Module contract enforcement (pre/post execution validation)
- `validate_post_execution()` with ownership check
- Eval bias fixed (never penalize "I don't know")

---

## [1.0.0] — 2026-05-20

### Initial Release
- Core SKILL.md with T0–T4 tiers and 11-step state machine
- 11 runtime modules
- Supabase schema (memory, orchestration, queues)
- Python orchestrator skeleton
