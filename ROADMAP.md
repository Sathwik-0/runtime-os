# Roadmap

RuntimeOS evolves based on real production feedback. This roadmap reflects planned work — not promises.

---

## v11.0.0 — Parallel Execution

- [ ] Parallel validation stages (`asyncio.gather` across tool sequence)
- [ ] Independent tool stages run concurrently
- [ ] Stage dependency graph for ordering
- [ ] Expected improvement: T2 validation time from ~4min → ~90s

## v12.0.0 — Container Isolation

- [ ] Per-tool Docker container execution
- [ ] Read-only filesystem per tool run
- [ ] Network isolation per tool
- [ ] Eliminates env contamination between tool calls

## v13.0.0 — Temporal Integration

- [ ] Replace pgmq state machine with Temporal workflows
- [ ] Durable workflow resumption after crashes
- [ ] Visual workflow history in Temporal UI
- [ ] Saga pattern for multi-step rollback

## v14.0.0 — SDK Maturity

- [ ] TypeScript SDK v1.0 stable
- [ ] npm package: `@runtime-os/sdk`
- [ ] Browser-safe client
- [ ] React hooks for RuntimeOS sessions

## v15.0.0 — Multi-Region

- [ ] Multi-region Supabase support
- [ ] Global memory with regional read replicas
- [ ] Latency-aware routing

## Future Explorations

- VS Code extension — inline RuntimeOS execution
- GitHub App — runtime on PR open
- CLI (`rtos`) — dispatch tasks from terminal
- Plugin registry — community tool adapters
- RuntimeOS Cloud — managed hosted version

---

## Recently Completed

- ✅ v10.0.0 — A/B testing, analytics views, cost budgets, multi-agent patterns
- ✅ v9.0.0 — OTel GenAI, error classification, trust zones, model routing
- ✅ v8.0.0 — Memory confidence, tool trust, execution dominance
- ✅ v7.0.0 — Execution closure, telemetry aggregation
- ✅ v6.0.0 — Tool execution layer, validation pipeline, TDD enforcement

---

Want to influence the roadmap? Open a [Discussion](https://github.com/Sathwik-0/runtime-os/discussions) or comment on existing roadmap issues.
