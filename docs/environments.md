# Environment Profiles

RuntimeOS includes 20 pre-built environment profiles that adapt architecture guidance, dependency choices, and validation intensity.

## How Environments Work

At step 2 (SHARED_CONTEXT_LOCK), the runtime locks the environment. This affects:
- Which modules are required
- What validation stages run
- What infra choices are recommended
- What gets flagged as "don't add"

## Environment List

| Environment | Use case |
|-------------|---------|
| `local` | Fast iteration, no real infra |
| `startup` | Speed > reliability, minimal ops |
| `saas` | Multi-tenant, reliability required |
| `enterprise` | Governance, compliance, RBAC |
| `ai-native` | Evals, hallucination controls, cost tracking |
| `edge` | <5ms cold start, stateless |
| `mobile-backend` | Bandwidth efficiency, idempotent |
| `high-scale` | >1M users, queues, caching |
| `cost-constrained` | FinOps-first, spot instances |
| `regulated` | SOC2/HIPAA/GDPR/PCI |
| `air-gapped` | No internet, offline-compatible |
| `multi-tenant` | tenant_id isolation mandatory |
| `serverless` | Cold starts, no persistent connections |
| `hybrid-cloud` | Split on-prem + cloud |
| `gpu-inference` | Dynamic batching, GPU utilization |
| `streaming` | Backpressure, checkpointing |
| `memory-constrained` | Streaming over buffering |
| `cpu-constrained` | Async I/O, offload heavy work |
| `privacy-consumer` | Data minimization, consent |
| `low-trust-integration` | External APIs, validate all responses |

## Setting Environment

```python
# In your task payload
{
    "shared_context": {
        "environment": "saas",
        "scaling_assumption": "10k-1M",
        "compliance_scope": "none"
    }
}
```

## Performance Profiles

| Profile | Key patterns |
|---------|-------------|
| `latency-sensitive` | In-process cache, no N+1 queries |
| `throughput-heavy` | Worker pools, queues, backpressure |
| `batch` | Checkpointing, idempotency, cost optimization |
| `gpu-bound` | Dynamic batching, warm pool |
| `memory-bound` | Object pooling, external cache |
| `io-bound` | Async I/O, connection pooling |
| `streaming-realtime` | Backpressure, watermarks |
| `burst-traffic` | Queue-based load leveling, pre-warming |
| `standard` | Defaults are fine |
