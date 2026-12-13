<div align="center">

# RuntimeOS

**Stop getting inconsistent AI-generated code. Get production-grade output every time.**

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Version](https://img.shields.io/badge/version-11.0.0-blue.svg)](CHANGELOG.md)
[![Python](https://img.shields.io/badge/python-3.12-green.svg)](https://python.org)
[![tests](https://github.com/Sathwik-0/runtime-os/actions/workflows/tests.yml/badge.svg)](https://github.com/Sathwik-0/runtime-os/actions/workflows/tests.yml)
[![Supabase](https://img.shields.io/badge/database-Supabase-3ECF8E.svg)](https://supabase.com)
[![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](CONTRIBUTING.md)

[Quickstart](#quickstart) · [See example output](examples/saas-example/sample_output.md) · [Docs](docs/) · [Examples](examples/)

</div>

---

## Before / After

**Without RuntimeOS:**
```
You:  "Build me a SaaS API with auth"
LLM:  Code with no tests, no Dockerfile, hardcoded secrets,
      different structure every time, no deployment config
```

**With RuntimeOS**, a task like `dispatch("Build a SaaS API with JWT auth", tier="T2")` goes through an 11-step pipeline:

```
  Architecture   → LLM decision with alternatives, tradeoffs and weakest assumption
  Implementation → LLM writes files, tests and per-task verification commands
  Validation     → generated code is saved and checked with ruff, mypy, pytest, trivy
  Deployment     → checks for a Dockerfile, a health check and documented env vars
  Memory         → the architecture decision is stored for similar future tasks
```

Each check's result is stored on the session (`validation_passed`, `tool_pass_rate`),
along with token usage and cost. See [example output](examples/saas-example/sample_output.md)
for the shape of a T2 result (illustrative, not a recorded run).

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
  ✓ Validation — ruff + mypy + pytest + trivy run on the generated code
  ✓ Deployment — checks for Dockerfile, .env.example, health endpoint
  ✓ Memory — decision written with confidence score for future recall
```

---

## What Is RuntimeOS?

RuntimeOS is a **modular AI engineering runtime** built around a structured execution model:

- **SKILL.md** — the core orchestration engine defining tiers, modes, state machine, and execution rules
- **Runtime modules** — 11 specialized modules: orchestration, memory, validation, tools, contracts, debugging, environments, AI systems, infrastructure, product, audit
- **Supabase backend** — SQL schema in `supabase/`, persistent memory with pgvector semantic search, execution telemetry, analytics views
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

### Try it without a database (demo mode)

Needs Python 3.12 and an Anthropic API key. Demo mode stores everything in SQLite.

```bash
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os
pip install -r requirements.lock
export ANTHROPIC_API_KEY=your-key
RUNTIME_MODE=demo python -c "
from runtime.simple import run_task
print(run_task('demo', 'Write a Python function that validates email addresses', tier='T1'))
"
```

### Full setup (Supabase + queue worker)

```bash
cp .env.example .env            # fill in ANTHROPIC_API_KEY, OPENAI_API_KEY, DATABASE_URL
psql "$DATABASE_URL" -f supabase/run_all.sql
python -m runtime.main          # starts the queue worker
bash scripts/smoke-test.sh      # sends a test task
```

→ See [QUICKSTART.md](QUICKSTART.md) for the full walkthrough.

### Run the tests

```bash
pip install -r requirements.lock
pytest
```

The end-to-end tests run tasks through every state in demo mode with the LLM calls
mocked, so they need no database or API keys. Tests that need a live database skip
unless `DATABASE_URL` is set.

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
# State 8 saves the generated files and runs real tools on them
from runtime import validation

workdir = validation.workspace_for(session_id)          # $WORKING_DIR/<session_id>
validation.write_generated_files(implementation["files"], workdir)
checks = await validation.run_tool_checks("T2", str(workdir), session_id, "my-saas")
print(validation.summarize(checks))
# e.g. "ruff passed, mypy passed, pytest passed, trivy skipped"
```

A tool that isn't installed is recorded as skipped, never as passed.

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
- Python 3.12 (3.13 isn't supported yet: the pinned asyncpg and pydantic don't build on it)
- Supabase account (free tier works)
- Anthropic API key
- OpenAI API key (embeddings only)
- Docker (for tool execution)

### Full Setup

```bash
# 1. Clone
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os

# 2. Install Python dependencies (exact versions)
pip install -r requirements.lock

# 3. Configure environment
cp .env.example .env
# Edit .env with your credentials

# 4. Apply and verify the Supabase schema
psql "$DATABASE_URL" -f supabase/run_all.sql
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

RuntimeOS's Supabase schema (`supabase/*.sql`, applied in order by `run_all.sql`) covers:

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
