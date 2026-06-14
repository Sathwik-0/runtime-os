# INFRA MODULE
# Activates for: CI/CD, Docker, Kubernetes, cloud infra, DevOps (T2–T4)

## Classification

Identify infra type before proceeding:

| Type | Scope |
|------|-------|
| Containerization | Dockerfile, docker-compose |
| CI/CD | GitHub Actions, GitLab CI, build/test/deploy pipelines |
| Kubernetes | manifests, helm charts, cluster config |
| Cloud provisioning | Terraform, CDK, Pulumi |
| Observability stack | Prometheus, Grafana, Loki, OpenTelemetry |
| Networking | ingress, service mesh, DNS, TLS |

---

## Dockerfile Patterns

```dockerfile
# Multi-stage: separate build from runtime
FROM node:20-alpine AS builder
WORKDIR /app
COPY package*.json ./
RUN npm ci --only=production

FROM node:20-alpine AS runtime
# Non-root user — required for production
RUN addgroup -S app && adduser -S app -G app
USER app
WORKDIR /app
COPY --from=builder /app .
EXPOSE 3000
CMD ["node", "server.js"]
```

Critical checklist:
- [ ] Multi-stage build (separate build and runtime layers)
- [ ] Non-root user
- [ ] .dockerignore present (exclude node_modules, .env, .git)
- [ ] HEALTHCHECK instruction
- [ ] Explicit CMD (not shell form)
- [ ] No secrets in image layers

## CI/CD Patterns

Pipeline stages (minimum viable):
```
lint → test → build → security-scan → deploy-staging → smoke-test → deploy-prod
```

Rules:
- Fail fast: lint and test before build
- Never deploy without passing tests
- Staging environment mirrors production
- Smoke test after every deploy
- Rollback strategy defined before first deploy

Secrets in CI:
- Use CI/CD secrets store (GitHub Secrets, Vault) — never in repo
- Rotate secrets on personnel change
- Audit secret access in logs

## Kubernetes Patterns

Minimum viable deployment:
```yaml
# Always set resource limits — never leave unbounded
resources:
  requests:
    cpu: 100m
    memory: 128Mi
  limits:
    cpu: 500m
    memory: 512Mi

# Liveness ≠ Readiness
livenessProbe:    # Is the process alive?
readinessProbe:   # Is it ready to serve traffic?

# Disruption budget for zero-downtime deploys
PodDisruptionBudget: minAvailable: 1
```

Critical checklist:
- [ ] Resource requests and limits on all containers
- [ ] Liveness + readiness probes
- [ ] PodDisruptionBudget for HA services
- [ ] Horizontal pod autoscaler configured
- [ ] Secrets via K8s Secrets or external secrets operator (not ConfigMaps)
- [ ] Network policies if multi-tenant

## Reliability Patterns

| Pattern | When Required |
|---------|--------------|
| Retry with exponential backoff | All external HTTP calls |
| Circuit breaker | Downstream services with SLOs |
| Timeout on all I/O | Every DB query, HTTP call, queue operation |
| Graceful shutdown | All long-running services |
| Bulkhead | Isolate critical paths from degraded paths |

Never leave a timeout unset. Default library timeouts are almost always wrong for production.

## Failure Recovery Engine

When execution fails the runtime must recover intelligently — not crash, not retry blindly.

### Recovery Decision Tree

```
FAILURE DETECTED
│
├── Is it transient? (network blip, rate limit, timeout)
│   └── YES → retry with exponential backoff + jitter
│              max 3 attempts, then escalate
│
├── Is it a logic error? (bad input, schema mismatch, parse failure)
│   └── YES → do NOT retry — fix the input or schema
│              log structured error, move to DLQ, alert
│
├── Is the dependency degraded? (slow DB, flaky API, provider outage)
│   └── YES → circuit breaker trips, activate degraded mode
│              serve from cache / return graceful fallback
│              re-check dependency health on interval
│
└── Is it unrecoverable? (data corruption, auth failure, unknown)
    └── YES → halt, escalate to human, preserve full context
```

### Retry Implementation

```python
import asyncio, random, logging

async def with_retry(fn, max_attempts=3, base_delay=1.0, max_delay=30.0):
    """
    Exponential backoff with jitter.
    Use for: HTTP calls, DB queries, queue operations.
    Do NOT use for: logic errors, validation failures.
    """
    for attempt in range(1, max_attempts + 1):
        try:
            return await fn()
        except TransientError as e:
            if attempt == max_attempts:
                raise
            delay = min(base_delay * (2 ** (attempt - 1)), max_delay)
            jitter = random.uniform(0, delay * 0.2)
            logging.warning(f"Attempt {attempt} failed: {e}. Retrying in {delay+jitter:.1f}s")
            await asyncio.sleep(delay + jitter)
```

### Circuit Breaker

```python
class CircuitBreaker:
    """
    States: CLOSED (normal) → OPEN (failing) → HALF_OPEN (testing recovery)
    Open after: 5 consecutive failures
    Recovery probe: after 60 seconds
    """
    def __init__(self, name: str, threshold=5, recovery_secs=60):
        self.name = name
        self.failures = 0
        self.threshold = threshold
        self.state = "CLOSED"   # CLOSED | OPEN | HALF_OPEN
        self.opened_at = None
        self.recovery_secs = recovery_secs

    async def call(self, fn):
        if self.state == "OPEN":
            if (time.time() - self.opened_at) > self.recovery_secs:
                self.state = "HALF_OPEN"
            else:
                raise CircuitOpenError(f"Circuit {self.name} is OPEN")

        try:
            result = await fn()
            if self.state == "HALF_OPEN":
                self._reset()
            return result
        except Exception as e:
            self._record_failure()
            raise

    def _record_failure(self):
        self.failures += 1
        if self.failures >= self.threshold:
            self.state = "OPEN"
            self.opened_at = time.time()
            logging.error(f"Circuit {self.name} OPENED after {self.failures} failures")

    def _reset(self):
        self.failures = 0
        self.state = "CLOSED"
        logging.info(f"Circuit {self.name} CLOSED — recovery confirmed")
```

### Degraded Mode Patterns

Every T2+ service must define its degraded mode before going to production.

| Service Type | Normal Mode | Degraded Mode |
|---|---|---|
| API with DB | Live queries | Return cached response + stale warning |
| LLM pipeline | Full generation | Return template response + queue for async |
| Auth service | JWT validation | Allow cached valid sessions only |
| Queue worker | Real-time processing | Batch processing on recovery |
| Search | Live vector search | Keyword fallback |

Define degraded mode in code, not in a runbook. Runbooks get skipped at 3am.

### Escalation Triggers (auto-escalate, never swallow)

- Failure rate > 10% over 5 minutes on any critical path
- Circuit breaker opens on a tier-1 dependency
- DLQ depth > 0 (immediate alert)
- Auth failure spike (potential attack surface)
- Unknown exception type not in retry policy

### Graceful Shutdown Pattern

```python
import signal, asyncio

shutdown_event = asyncio.Event()

def handle_signal(sig):
    logging.info(f"Signal {sig} received — initiating graceful shutdown")
    shutdown_event.set()

signal.signal(signal.SIGTERM, lambda s, f: handle_signal(s))
signal.signal(signal.SIGINT,  lambda s, f: handle_signal(s))

async def main():
    await asyncio.gather(
        worker_loop(),
        shutdown_event.wait()  # blocks until signal received
    )
    # Drain in-flight work before exit
    await drain_inflight(timeout_secs=30)
    logging.info("Shutdown complete")
```

Never use `sys.exit()` in long-running services — it skips cleanup and leaves messages invisible.

## FinOps Checkpoints (T3+)

- Tag all cloud resources (team, environment, service)
- Set billing alerts before deploying
- Review instance types against actual utilization (not assumed)
- Spot/preemptible for non-critical batch workloads
- Auto-scaling down matters as much as up

## Observability Stack

Minimum viable:
- Structured logs → log aggregator (Loki, CloudWatch, Datadog)
- Metrics → Prometheus + Grafana (or managed equivalent)
- Traces → OpenTelemetry → Jaeger/Tempo/X-Ray
- Alerts → on error rate, latency p95, saturation

Alert on symptoms (user-visible impact), not just causes (CPU%).

### OTel GenAI Semantic Conventions (LLM observability standard)

For AI systems, use OTel GenAI `gen_ai.*` attributes — the CNCF standard as of 2026.
Our orchestrator already emits these. Auto-instrumentation packages available:

```bash
pip install opentelemetry-instrumentation-anthropic
pip install opentelemetry-instrumentation-openai
```

Key `gen_ai.*` span attributes to emit on every LLM call:

| Attribute | Value |
|-----------|-------|
| `gen_ai.system` | `anthropic` or `openai` |
| `gen_ai.operation.name` | `chat` |
| `gen_ai.request.model` | e.g. `claude-sonnet-4-6` |
| `gen_ai.usage.input_tokens` | from response.usage |
| `gen_ai.usage.output_tokens` | from response.usage |
| `gen_ai.response.finish_reasons` | `["stop"]` or `["max_tokens"]` |

These flow through any OTel-compatible backend (Datadog, Honeycomb, Grafana, Langfuse)
without custom parsing — same pipeline as your HTTP traces and DB spans.

LLM traces land in `llm_generation_tracing` (Supabase) and can be forwarded
to any OTLP-compatible backend via OpenTelemetry Collector.
