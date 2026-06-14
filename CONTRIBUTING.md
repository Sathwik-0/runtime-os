# Contributing to RuntimeOS

Thank you for your interest in contributing. RuntimeOS is designed to be extended — every module, adapter, and environment profile can be improved.

---

## Ground Rules

1. **Execution over theater** — contributions that make the runtime more executable beat contributions that make it look more impressive
2. **Test what you add** — every new module or adapter needs a test in `tests/`
3. **Document what you change** — update the relevant `docs/` file and `CHANGELOG.md`
4. **One thing per PR** — focused PRs get reviewed faster

---

## Development Setup

```bash
git clone https://github.com/Sathwik-0/runtime-os.git
cd runtime-os
pip install -r runtime/requirements.txt
pip install -r tests/requirements-dev.txt
cp templates/env.example .env
# Fill in test credentials
```

Run tests:
```bash
pytest tests/ -v
bash scripts/smoke-test.sh
```

---

## What You Can Contribute

### 1. New Tool Adapters (`runtime/tools/`)
Add support for new linting, testing, security, or build tools.

```python
class NewToolAdapter(ToolAdapter):
    name = "newtool"
    category = "lint"   # lint | test | security | build | schema | ai_eval
    timeout_secs = 30

    def build_cmd(self, action: str, args: dict) -> list[str]:
        return ["newtool", "--json", args.get("path", ".")]

    def parse_output(self, exit_code, stdout, stderr, action) -> dict:
        try:
            return {"passed": exit_code == 0, **json.loads(stdout)}
        except json.JSONDecodeError:
            return {"passed": exit_code == 0, "summary": stdout[:300]}
```

Then add it to `ADAPTERS` in `runtime/tools/adapters.py` and register it in Supabase `tool_registry`.

### 2. New Environment Profiles (`runtime/modules/environments.md`)
Add a new deployment environment profile following the existing format:
- Name, constraints, architecture guidance, don't-add list

### 3. Documentation Improvements (`docs/`)
Fix errors, add examples, improve clarity.

### 4. Example Applications (`examples/`)
Add a new runnable example. Each example needs:
- `README.md` explaining what it demonstrates
- Working code
- `.env.example`

### 5. Bug Fixes
Check [Issues](https://github.com/Sathwik-0/runtime-os/issues) for open bugs.

---

## PR Process

1. Fork the repo
2. Create a branch: `git checkout -b feat/your-feature`
3. Make changes with tests
4. Run: `pytest tests/ -v && bash scripts/smoke-test.sh`
5. Update `CHANGELOG.md` under `[Unreleased]`
6. Open a PR with the template

**PR Title Format:**
```
feat: add Jest test adapter
fix: session-scoped llm_calls accumulator
docs: improve memory lifecycle explanation
chore: update dependencies
```

---

## Module Contribution Guide

When contributing a new runtime module:

1. Create `runtime/modules/<name>.md` following the existing structure
2. Insert into `module_registry` in Supabase:
```sql
INSERT INTO module_registry (name, version, trigger_conditions, required_context, produced_context, allowed_mutations, min_tier)
VALUES ('mymodule', '1.0.0', ARRAY['...'], ARRAY['...'], ARRAY['...'], ARRAY['...'], 'T2');
```
3. Add to reference table in `SKILL.md`
4. Write at least one test case in `tests/`
5. Update `docs/` if the module needs explanation

---

## Issue Templates

Use the templates in `.github/ISSUE_TEMPLATE/`:
- **Bug Report** — for runtime failures, code errors, unexpected behavior
- **Feature Request** — for new capabilities, modules, adapters
- **Documentation** — for missing or incorrect docs

---

## Code Style

- Python: `ruff` for linting, `mypy` for types
- TypeScript: `eslint` + `tsc`
- No `print()` in runtime code — use structured `logger.info(json.dumps(...))`
- All async functions use `async with get_conn()` — never raw `asyncpg.connect()`

---

## Questions?

Open a [Discussion](https://github.com/Sathwik-0/runtime-os/discussions) for questions that aren't bugs or feature requests.
