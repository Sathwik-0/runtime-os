<div align="center">

# RuntimeOS

**Stop getting inconsistent AI-generated code. Get production-grade output every time.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-11.0.0-blue.svg)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.12+-green.svg)](https://python.org)
[![Supabase](https://img.shields.io/badge/database-Supabase-3ECF8E.svg)](https://supabase.com)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

[Quickstart](#quickstart) · [**See real output →**](examples/saas-example/sample_output.md) · [Docs](docs/) · [Examples](examples/)

</div>

---

## Before / After

**Without RuntimeOS:**
```
You:  "Build me a SaaS API with auth"
LLM:  Code with no tests, no Dockerfile, hardcoded secrets,
      different structure every time, no deployment config
```

**With RuntimeOS:**
```
You: dispatch("Build a SaaS API with JWT auth", tier="T2")

RuntimeOS executes 11-step pipeline:
  ✓ Architecture   → FastAPI + PostgreSQL, tenant isolation documented
  ✓ Implementation → TDD enforced, 14 files, verification commands per task
  ✓ Validation     → ruff ✅ mypy ✅ pytest 14/14 ✅ trivy 0 critical ✅
  ✓ Deployment     → Dockerfile, .env.example, /health endpoint verified
  ✓ Memory         → decision stored, recalled on next similar project

  Cost: $0.04 | Duration: 47s | Validation: passed
```

**[→ See the full output with real code](examples/saas-example/sample_output.md)**

---

## Who This Is For

**✅ Good fit if you:**
- Build AI-assisted engineering workflows and want consistent, production-grade results
- Are tired of raw LLM outputs with no tests, no deployment config, no structure
- Want cost tracking, persistent memory, and validation built in
- Build SaaS, AI products, or internal tools with Claude

**❌ Not for you if:**
- You want simple one-shot code generation → just use Claude directly
- You need a chatbot or conversational AI framework
- You want zero infrastructure dependencies

---

## What This Framework Enables

RuntimeOS gives developers **infrastructure-grade structure** for AI-assisted engineering workflows. Instead of unstructured prompts that produce inconsistent results, you get:

- **Consistent, production-grade outputs** — every task goes through a validated 11-step execution pipeline
- **Persistent engineering memory** — decisions, incidents, and operational learnings persist across sessions via Supabase + pgvector
- **Executable validation** — code is actually linted, tested, and security-scanned before claiming correctness
- **Tiered orchestration** — T0 simple scripts to T4 enterprise platforms, zero unnecessary overhead
- **Cost-aware execution** — per-task cost budgets, model routing (cheap models for simple work, premium for architecture)
- **Full observability** — OTel GenAI semantic conventions, LLM generation tracing, tool execution logs
- **Module contracts** — every module declares what it needs, what it produces, and what it cannot touch
- **Self-improving memory** — confidence-weighted recall, contradiction detection, staleness aging

**Before RuntimeOS:**
```
User: "Build me a SaaS API"
AI:   *produces inconsistent code, no tests, no deployment config, no security review*
```

**With RuntimeOS:**
```
User: "Build me a SaaS API"
RuntimeOS: [T2 PRODUCT mode]
  ✓ Architecture pass — documented with tradeoffs
  ✓ Implementation — TDD, exact file paths, verification commands
  ✓ Validation — ruff + mypy + pytest + trivy ran and passed
  ✓ Deployment — Dockerfile, .env.example, health endpoint verified
  ✓ Memory — decision written with confidence score for future recall
```

---

## What Is RuntimeOS?

RuntimeOS is a **modular AI engineering runtime** built around a structured execution model:

- **SKILL.md** — the core orchestration engine defining tiers, modes, state machine, and execution rules
- **Runtime modules** — 11 specialized modules: orchestration, memory, validation, tools, contracts, debugging, environments, AI systems, infrastructure, product, audit
- **Supabase backend** — 20 migrations, persistent memory with pgvector semantic search, execution telemetry, analytics views
- **Python orchestrator** — async worker that drives tasks through the 11-step state machine
- **TypeScript SDK** — client library for integrating RuntimeOS into your applications

It is **not** a chatbot wrapper, a prompt collection, or a roleplay system. It is runtime infrastructure for AI-assisted engineering.

---

## Architecture

```
┌─────────────────────────────────────────────────────────┐
│                      RuntimeOS                          │
│                                                         │
│  ┌─────────┐  ┌──────────┐  ┌────────────┐            │
│  │ SKILL.md│  │ Runtime  │  │  Supabase  │            │
│  │  (Core  │→ │ Modules  │→ │  Backend   │            │
│  │ Engine) │  │ (11 mods)│  │ (Memory +  │            │
│  └─────────┘  └──────────┘  │  State)    │            │
│                              └────────────┘            │
│                                                         │
│  ┌──────────────────────────────────────────┐          │
│  │           Python Orchestrator            │          │
│  │  pgmq queue → state machine → closure   │          │
│  └──────────────────────────────────────────┘          │
│                                                         │
│  ┌──────────────┐    ┌────────────────────┐            │
│  │ TypeScript   │    │   Tool Execution   │            │
│  │    SDK       │    │ ruff·mypy·pytest   │            │
│  └──────────────┘    │ trivy·tsc·eslint   │            │
│                       └────────────────────┘            │
└─────────────────────────────────────────────────────────┘
```

### Execution Tiers

| Tier | Use Case | Validation | Cost |
|------|----------|-----------|------|
| T0 | Single function, script | None | ~$0.001 |
| T1 | Small feature, no deploy | Lint + typecheck | ~$0.005 |
| T2 | Production API, deployed | Full pipeline | ~$0.05 |
| T3 | AI system, platform | Full + AI eval | ~$0.20 |
| T4 | Enterprise, regulated | Full + governance | ~$0.50 |

---

## Quickstart

### 30-Second Install

```bash
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os
cp templates/env.example .env
# Fill in ANTHROPIC_API_KEY, DATABASE_URL, OPENAI_API_KEY
pip install -r runtime/requirements.txt
python -m runtime.main
```

Then send your first task:

```bash
bash scripts/smoke-test.sh
```

→ See [QUICKSTART.md](QUICKSTART.md) for the full 5-step walkthrough.

---

## Key Capabilities

### 🧠 Persistent Memory
```python
# Decisions persist across sessions with confidence scoring
await memory.write_decision(
    project_id="my-saas",
    title="Use pgvector over Pinecone",
    decision="pgvector on Supabase",
    rationale="Sufficient for <1M vectors, no extra infra",
    confidence=0.8,
    evidence_source="reasoning"
)

# Ranked recall: similarity × confidence × freshness
prior = await memory.recall("my-saas", "database vector search")
```

### ✅ Executable Validation
```python
# Tools actually run — not just reasoned about
tool_results = await run_tool_sequence(
    tier="T2", mode="PRODUCT", stack="python",
    working_dir="/tmp/workspace", session_id=sid, project_id="my-saas"
)
# → ruff check: PASSED (0 violations)
# → mypy: PASSED (0 type errors)
# → pytest: PASSED (12/12 tests)
# → trivy: PASSED (0 critical CVEs)
```

### 📊 Full Observability
```sql
-- Cost trends
SELECT * FROM v_cost_by_day WHERE project_id = 'my-saas';

-- Tool reliability
SELECT tool_name, pass_rate_pct FROM v_tool_reliability;

-- Failure patterns
SELECT * FROM v_failure_patterns LIMIT 10;
```

### 🔒 Trust Zone Security
```
Zone 1: Runtime governance (highest — cannot be overridden)
Zone 2: Tool output (overrides reasoning)
Zone 3: Memory retrieval (informs decisions)
Zone 4: User input (defines what to build)
```

---

## Installation

### Prerequisites
- Python 3.12+
- Supabase account (free tier works)
- Anthropic API key
- OpenAI API key (embeddings only)
- Docker (for tool execution)

### Full Setup

```bash
# 1. Clone
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os

# 2. Install Python dependencies
pip install -r runtime/requirements.txt

# 3. Configure environment
cp templates/env.example .env
# Edit .env with your credentials

# 4. Verify Supabase schema
bash scripts/db-check.sh

# 5. Start worker
python -m runtime.main

# 6. Run smoke test
bash scripts/smoke-test.sh
```

→ See [docs/deployment.md](docs/deployment.md) for Docker, Railway, Render, and Vercel guides.

---

## Documentation

| Document | Description |
|----------|-------------|
| [QUICKSTART.md](QUICKSTART.md) | 5-step setup, first task, troubleshooting |
| [docs/architecture.md](docs/architecture.md) | Full system architecture |
| [docs/memory.md](docs/memory.md) | Memory system, confidence scoring, lifecycle |
| [docs/orchestration.md](docs/orchestration.md) | State machine, tiers, modes |
| [docs/validation.md](docs/validation.md) | Validation pipeline, tool execution |
| [docs/deployment.md](docs/deployment.md) | Deploy to Railway, Render, Docker |
| [docs/security.md](docs/security.md) | Trust zones, secrets, RLS |
| [docs/telemetry.md](docs/telemetry.md) | OTel, analytics views, cost tracking |
| [docs/troubleshooting.md](docs/troubleshooting.md) | Common issues and fixes |
| [docs/contracts.md](docs/contracts.md) | Module contract system |
| [docs/environments.md](docs/environments.md) | 20 environment profiles |

---

## Examples

| Example | Description |
|---------|-------------|
| [saas-example](examples/saas-example/) | Multi-tenant FastAPI with auth, DB, deployment |
| [ai-agent-example](examples/ai-agent-example/) | LLM agent with tool use and memory |
| [rag-example](examples/rag-example/) | RAG pipeline with pgvector and citations |
| [orchestration-example](examples/orchestration-example/) | Multi-step workflow orchestration |
| [memory-example](examples/memory-example/) | Persistent memory with confidence scoring |

---

## Supabase Schema

RuntimeOS uses 20 Supabase migrations covering:

- **Memory tables** — `memory_decisions`, `memory_incidents`, `memory_operational`, `memory_evolution`
- **Orchestration tables** — `orchestration_sessions`, `orchestration_state_log`, `task_retry_state`
- **Tool tables** — `tool_registry`, `tool_execution_log`, `tool_routing_rules`
- **Telemetry** — `llm_generation_tracing`, `eval_experiments`
- **Analytics views** — `v_session_summary`, `v_cost_by_day`, `v_tool_reliability`, `v_failure_patterns`

→ See [supabase/](supabase/) for all SQL schemas.

---


## Why We Built This

Most AI coding tools produce inconsistent outputs. The same prompt gives a different structure every time. No tests, no Dockerfile, no deployment config, no security review. You spend more time fixing AI output than you saved using it.

RuntimeOS treats AI-assisted engineering as a **runtime problem**, not a prompting problem.

The core insight: production software engineering has well-defined stages — architecture, implementation, validation, deployment. If you enforce those stages with real tooling (not just reasoning), you get consistent, production-grade results every time.

The `SKILL.md` at the heart of this framework was developed through **9 versions of systematic evaluation**, with 194 automated checks across 12 dimensions. Each weakness was identified, fixed, and re-evaluated before the next version shipped.

**Result:** an orchestration engine that actually runs your code, catches real bugs, and writes memory it can learn from — not just a clever prompt.

---
## Contributing

Contributions are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md) for:
- Development setup
- Module contribution guide
- PR process
- Issue templates

---

## Roadmap

See [ROADMAP.md](ROADMAP.md) for planned improvements.

Current focus:
- [ ] Parallel validation stages
- [ ] Temporal workflow engine integration
- [ ] Container-per-tool isolation
- [ ] Multi-region Supabase support
- [ ] VS Code extension

---

## License

MIT — see [LICENSE](LICENSE)

---

<div align="center">
Built with precision. Deployed with confidence.
</div>
