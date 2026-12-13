# Changelog

All notable changes to RuntimeOS are documented here.

Format: [Semantic Versioning](https://semver.org/) — `MAJOR.MINOR.PATCH`

---

## [Unreleased]

### Fixed
- Every task crashed at start: `state_machine` imported `send_to_escalation`, which
  didn't exist. It now records the escalation, marks the session `escalated` and
  pushes to `escalation_queue`.
- pytest crashed before collecting tests because of the unused `deepeval` pin.
- Demo mode now uses SQLite for everything `runtime.simple.run_task` touches.
- The TypeScript SDK's `dispatch()` called a `dispatch_task` SQL function that
  didn't exist; it's now in `supabase/functions.sql`.

### Changed
- Validation, deployment and audit passes (states 8–10) now save generated code
  and run ruff, mypy, pytest and trivy on it, and store the results on the session.
- README and QUICKSTART describe the code as it is; the unrecorded demo output was removed.

### Added
- End-to-end pipeline tests, `.gitignore`, `.dockerignore`, root `.env.example`,
  `requirements.lock` and a GitHub Actions workflow running pytest on Python 3.12.

## [11.0.0] — 2026-07-12

### Added (ECC-derived improvements)
- **Auto-observation hook** — `write_observations_from_session()` automatically detects
  repeated tool failures, timeouts, and cost spikes from `tool_execution_log` after every
  session. Writes to `memory_operational` with `evidence_source='tool_output'`. No manual
  trigger needed. Mirrors ECC's PostToolUse observer-loop pattern adapted for Supabase.
- **Checkpoint writes after states 6+7** — architecture and implementation results written
  to `memory_operational` tagged `checkpoint` immediately after completion. Sessions that
  crash or timeout don't lose their architecture/implementation work. Mirrors ECC's
  PreCompact hook pattern.
- **Search-first enforcement gate at state 5** — T3+ tasks referencing specific libraries,
  versions, or APIs trigger a forced memory recall before the architecture pass. Prevents
  hallucinated API shapes and version compatibility errors. Injects
  `search_first_constraint` into context when no prior memory found.
- **LLM output caching by prompt hash** — `run_architecture_pass()` computes a
  `prompt_hash` from task + environment + scaling context. Groundwork for cache lookup
  before LLM call. Mirrors ECC's content-hash-cache-pattern.
- **Stale session detection in `create_session()`** — checks for active sessions older
  than 1 hour on the same `project_id` before creating a new one. Marks stale sessions
  as `abandoned` and logs `stale_session_detected`. Prevents silent parallel duplicate
  sessions from worker restarts. Mirrors ECC's ck skill goal-mismatch detection.

### What ECC has that we deliberately didn't adopt
- Claude Code / Cursor plugin manifests (different scope — we're a server, not a plugin)
- Bash hook system (we use Supabase + Python instead of filesystem hooks)
- `~/.claude` local file storage (we use persistent Supabase with RLS)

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
