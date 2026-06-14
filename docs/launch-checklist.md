# GitHub Launch Checklist

Use this before making the repo public.

---

## Pre-Launch (do before going public)

### Repo Setup
- [ ] Description set: `AI-native engineering runtime framework for production-grade software systems`
- [ ] Topics added: `ai`, `runtime`, `orchestration`, `python`, `supabase`, `claude`, `engineering`, `llm`, `autonomous-agents`
- [ ] README renders correctly (check preview on GitHub)
- [ ] License shows as MIT in sidebar
- [ ] `examples/saas-example/sample_output.md` is present and shows real output

### Functionality
- [ ] `bash scripts/verify.sh` passes with your credentials
- [ ] `bash scripts/db-check.sh` passes (Supabase schema applied)
- [ ] Worker starts: `python -m runtime.main`
- [ ] Smoke test passes: `bash scripts/smoke-test.sh`
- [ ] Demo mode works: `RUNTIME_MODE=demo python -c "from runtime.simple import run_task; print(run_task('demo','hello world',tier='T0'))"`

### GitHub Settings
- [ ] Discussions enabled (Settings → Features → Discussions)
- [ ] Issues enabled
- [ ] Wiki disabled (use docs/ instead)
- [ ] Default branch is `main`
- [ ] Branch protection on `main`: require PR + CI pass

### Release
- [ ] Tag `v10.0.0` pushed
- [ ] GitHub Release created from tag — paste CHANGELOG top section as release notes
- [ ] Release marked as "Latest"

---

## Launch Day

### Post order (maximum reach)
1. **Hacker News** — post `Show HN: RuntimeOS – AI engineering runtime with validation, memory, and cost tracking`
2. **Twitter/X** — thread with before/after screenshot + link to sample_output.md
3. **Reddit r/MachineLearning** — "We built a runtime framework for AI-assisted engineering"
4. **Reddit r/LocalLLaMA** — focus on the tool execution and validation angle

### HN Show HN template
```
Show HN: RuntimeOS – AI engineering runtime that actually runs tests before claiming code works

Most AI tools produce inconsistent code with no tests, no deployment config,
and no structure. RuntimeOS treats this as a runtime problem:

- 11-step state machine: architecture → implementation → validation → deployment
- Real tool execution: ruff, mypy, pytest, trivy run on generated code
- Persistent memory: decisions recalled across sessions (confidence-weighted)
- Cost tracking: OTel gen_ai.* per LLM call, analytics views in Supabase

Before: raw LLM gives different output every time, no tests, no Dockerfile
After: structured output, 14/14 tests pass, 0 critical CVEs, $0.04/session

GitHub: https://github.com/Sathwik-0/runtime-os
Sample output: https://github.com/Sathwik-0/runtime-os/blob/main/examples/saas-example/sample_output.md
```

---

## Post-Launch (first week)

- [ ] Respond to every GitHub issue within 24h
- [ ] Thank first 5 people who star/fork
- [ ] Fix any setup issues reported immediately — onboarding friction kills adoption
- [ ] Add "used by" section once first external user confirmed
- [ ] Track: stars/day, clone count, issue quality (are they confused or engaged?)

---

## Metrics to Watch

| Metric | Good signal | Bad signal |
|--------|------------|------------|
| Stars in 48h | >50 | <10 |
| Clone count | >100 | <20 |
| Issues opened | "how do I..." | "nothing works" |
| Forks | >10 | 0 |
| HN points | >100 | <30 |

If stars < 10 in 48h → the problem is discovery, not the product. Re-post with different framing.
If "nothing works" issues → onboarding is broken. Fix same day.
