# ENVIRONMENTS MODULE
# Load when: T2+ and environment profile materially affects architecture decisions

## Environment Profiles

Match the deployment environment to the correct profile. Each profile changes
dependency choices, infra strategy, observability requirements, and security posture.

---

### LOCAL DEVELOPMENT
**Constraints:** fast iteration, no real infra, no prod data  
**Architecture guidance:**
- docker-compose over Kubernetes
- SQLite or local Postgres — no managed DB needed
- Hot reload, verbose logging, relaxed auth
- Skip observability stack entirely

**Don't add:** load balancers, secrets managers, CDNs, HA configs

---

### STARTUP / MVP
**Constraints:** speed > reliability, minimal ops burden, small team  
**Architecture guidance:**
- Managed services over self-hosted (RDS, Upstash, Railway, Render)
- Single region, single availability zone is fine
- One Dockerfile + one deploy script — no Kubernetes yet
- Feature flags over complex branching
- Logging to stdout → managed aggregator (Papertrail, Logtail)

**Don't add:** service meshes, multi-region failover, compliance controls, complex RBAC

---

### SAAS PRODUCTION
**Constraints:** reliability + observability required, multi-tenant likely  
**Architecture guidance:**
- Structured logging mandatory (request_id, tenant_id, duration_ms)
- Health + readiness probes on all services
- Zero-downtime deploy strategy (rolling or blue-green)
- Tenant isolation enforced at DB and API layer
- Error budgets tracked, alerts on SLO breach

**Requires:** auth hardening, secrets management, graceful shutdown, retry logic

---

### ENTERPRISE
**Constraints:** governance, compliance, procurement, change management  
**Architecture guidance:**
- RBAC with audit log for all privileged actions
- SSO / SAML integration likely required
- Change management process for infra changes
- Data residency constraints may affect region choices
- Compliance evidence collection built in from day one

**Requires:** full output contract, governance sections, security hardening, documented runbooks

---

### AI-NATIVE PRODUCT
**Constraints:** LLM costs, eval quality, hallucination risk, latency variance  
**Architecture guidance:**
- Prompt versioning in code, not hardcoded strings
- Eval pipeline on every deploy (regression evals)
- Structured outputs everywhere LLM feeds downstream logic
- Token cost tracked per request, per user, per feature
- Fallback to degraded mode if provider unavailable
- Human review queue for low-confidence outputs

**Load alongside:** `modules/ai-systems.md`

---

### EDGE RUNTIME
**Constraints:** <5ms cold start, no persistent connections, stateless, memory limits  
**Architecture guidance:**
- No ORM — raw queries or lightweight clients only
- No long-lived connections (no WebSockets, no connection pools)
- State externalized (KV store, Redis, Durable Objects)
- Bundle size matters — audit every dependency
- Avoid Node.js ecosystem assumptions (Cloudflare Workers ≠ Node)

**Don't add:** heavy frameworks, connection pools, in-process caching

---

### MOBILE BACKEND
**Constraints:** bandwidth efficiency, sync reliability, offline-first clients  
**Architecture guidance:**
- Payload size matters — avoid over-fetching (prefer field selection or GraphQL)
- Idempotent endpoints — clients retry on network failure
- Push notification infrastructure required early
- Auth token refresh flow must handle intermittent connectivity
- Rate limiting by device_id, not just user_id

---

### HIGH-SCALE PLATFORM
**Constraints:** >1M users, traffic spikes, multi-region, throughput-critical  
**Architecture guidance:**
- Read replicas from day one if DB-heavy
- Caching layer required (Redis, CDN) — identify cacheable paths early
- Async by default for non-critical paths (queues over synchronous calls)
- Database sharding strategy defined before hitting limits (not after)
- Load test before launch, not after incident
- Circuit breakers on all downstream dependencies

**Don't add:** premature sharding — only when profiling confirms the bottleneck

---

### COST-CONSTRAINED / FINOPS-FIRST
**Constraints:** infra budget is the primary constraint  
**Architecture guidance:**
- Spot/preemptible instances for batch and non-critical workloads
- Rightsizing: measure actual utilization before provisioning
- Serverless for low/unpredictable traffic (pay per invocation)
- Tag all resources: team, service, environment — cost attribution required
- Auto-scale down as aggressively as up
- Review expensive operations (full-table scans, large LLM contexts) before shipping

---

### REGULATED / COMPLIANCE
**Constraints:** SOC2, HIPAA, GDPR, PCI — compliance is non-negotiable  
**Architecture guidance:**
- Data classification required before design (PII, PHI, PCI scope)
- Audit log for all data access, not just mutations
- Encryption at rest + in transit, key management documented
- Data residency constraints affect region and vendor choices
- Penetration testing required before go-live
- Incident response plan required

**Escalate to human:** compliance decisions, vendor agreements, data processing agreements

---

### AIR-GAPPED / INTERNAL
**Constraints:** no internet access, offline-compatible, internal network only  
**Architecture guidance:**
- No external dependencies at runtime (no CDNs, no public APIs)
- All dependencies vendored or mirrored internally
- Certificate management internal (private CA)
- Updates delivered via internal artifact registry
- No cloud-hosted AI APIs — local model serving only

---

### MULTI-TENANT SAAS
**Constraints:** tenant isolation is a security requirement, not a preference  
**Architecture guidance:**
- tenant_id in every DB row, indexed, enforced at query layer
- tenant_id sourced from auth token — never from request body
- Cross-tenant access tested explicitly in every deploy
- Per-tenant rate limiting
- Tenant onboarding / offboarding (data deletion) defined upfront
- Consider row-level security (Postgres RLS) for high-isolation requirements

---

## Performance Profiles

Classify the system's performance requirements before choosing concurrency model,
caching strategy, or infra sizing.

| Profile | Characteristics | Key Patterns |
|---------|----------------|--------------|
| **Latency-sensitive** | p99 < 100ms matters, user-facing, interactive | In-process cache, async I/O, no N+1 queries, connection pooling |
| **Throughput-heavy** | high RPS, batch ingestion, event processing | Worker pools, queues, backpressure, horizontal scaling |
| **Batch** | offline, scheduled, high-volume processing | Parallelism, checkpointing, idempotency, cost optimization |
| **Interactive** | real-time UX, streaming, live updates | WebSockets or SSE, stateful connections, low GC pressure |
| **Background** | async jobs, eventual consistency OK | Queues, retries, DLQ, idempotency, no latency SLO |
| **Standard** | typical CRUD, no extreme requirements | Defaults are fine — don't over-optimize |

**Do not apply high-scale optimization patterns to standard workloads.**
Profile first. Optimize only what profiling confirms is a bottleneck.

---

### SERVERLESS RUNTIME
**Constraints:** cold starts, execution time limits, stateless per invocation, per-invocation billing
**Architecture guidance:**
- Cold start budget: keep init code minimal, lazy-load heavy deps
- Execution time limit: never do unbounded work in a single invocation — chunk it
- No persistent in-process state — use external store (DB, KV, queue) for everything
- Connection pools don't work — use HTTP-based DB clients (Supabase REST, PlanetScale serverless driver)
- Bundle size: tree-shake aggressively — large bundles = slow cold starts
- Retries: idempotency required — platform may invoke the same event twice

**Don't add:** long-running processes, WebSocket servers, in-process caches, connection pools

---

### HYBRID CLOUD / ON-PREM
**Constraints:** split deployment — some workloads on-prem, some cloud; network boundary between them
**Architecture guidance:**
- Data gravity: keep sensitive/regulated data on-prem, compute-heavy workloads in cloud
- Network boundary: assume latency between on-prem and cloud — no synchronous calls in hot paths
- Identity: federated auth required (LDAP/AD on-prem + cloud IAM)
- Secrets: on-prem vault + cloud secrets manager — never replicate secrets across boundary
- Disaster recovery: define which side survives if the other is unreachable
- Compliance: data residency enforcement at the network boundary, not just policy

**Don't add:** assumptions that all services share a network — treat them as separate environments

---

### GPU INFERENCE SERVING
**Constraints:** GPU is the bottleneck, not CPU/memory; batch efficiency critical; cost per inference matters
**Architecture guidance:**
- Batching: dynamic batching maximizes GPU utilization — never serve one request at a time
- Model loading: warm models in memory — cold loading on request is unacceptable latency
- Queue in front of GPU workers — absorb traffic spikes, prevent OOM from concurrent loads
- Autoscaling: scale on GPU memory utilization + queue depth, not CPU%
- Quantization: INT8/INT4 reduces memory, increases throughput — evaluate tradeoff per model
- Spot instances: GPU spot can cut cost 60-70% for async inference
- Multi-GPU: tensor parallelism for large models; pipeline parallelism for throughput

**Requires:** GPU-specific monitoring (utilization, memory, batch size distribution), not just CPU metrics

---

### REAL-TIME STREAMING
**Constraints:** continuous data flow, low-latency processing, backpressure handling, ordered delivery
**Architecture guidance:**
- Backpressure first: if consumer is slower than producer, you need explicit backpressure — not just buffers
- Ordering guarantees: define them upfront — Kafka partitions give ordering per key, not global
- Watermarks: for event-time processing, define watermark strategy before writing any aggregation
- State management: streaming state must be checkpointed — Flink/Spark Structured Streaming handle this
- Dead letters: malformed events that can't be processed must go to DLQ immediately, not block the stream
- Latency vs throughput: micro-batching (Spark) vs true streaming (Flink) — choose per SLO

**Don't add:** synchronous HTTP calls inside stream processors — they become latency bombs

---

### MEMORY-CONSTRAINED
**Constraints:** hard memory ceiling (embedded, Lambda limits, small VMs, mobile edge)
**Architecture guidance:**
- Memory budget: profile actual usage, not peak RSS — use heap snapshots
- Lazy loading: load modules only when needed — never eager-load full dependency tree
- Streaming over buffering: stream large responses rather than buffering full response in memory
- Object pooling: reuse allocations for hot-path objects rather than allocating per request
- No in-process caching: memory is too precious — cache externally or don't cache
- Pagination everywhere: never load full dataset into memory

**Profile first.** Memory constraints require measurement, not assumption.

---

### CPU-CONSTRAINED
**Constraints:** limited CPU budget (shared hosting, burst credits, cost ceiling on compute)
**Architecture guidance:**
- Async I/O: non-blocking I/O frees CPU for actual work — blocking calls waste burst budget
- Offload CPU-heavy work: image processing, encryption, compression → async workers or external service
- Cache aggressively: if a computation is pure and expensive, cache its output
- Algorithm choices matter: O(n²) is fine at n=100, catastrophic at n=10,000
- Avoid unnecessary serialization: JSON parsing in hot paths burns CPU — binary formats (msgpack, protobuf) for internal services

---

### PRIVACY-SENSITIVE CONSUMER
**Constraints:** user data must be protected; regulatory exposure; user trust is a product feature
**Architecture guidance:**
- Data minimization: collect only what's needed, delete when no longer needed
- Consent: granular consent management built into data model from day one — not retrofitted
- PII isolation: separate storage for PII — join only when needed, not by default
- Right to deletion: hard delete path required, not just soft delete
- Anonymization: analytics on anonymized/aggregated data — never raw PII in analytics pipeline
- Local processing first: process on device where possible, sync minimal data to server

**Escalate to human:** data retention decisions, third-party data sharing, ad-tech integrations

---

### LOW-TRUST INTEGRATION ENVIRONMENT
**Constraints:** integrating with external APIs, partners, or third-party systems you don't control
**Architecture guidance:**
- Assume failure: external systems will be slow, wrong, and unavailable — design defensively
- Schema validation: validate every response from external systems — never trust their contract
- Rate limit awareness: track your quota usage, implement backoff before you hit limits (not after)
- Webhook security: verify signatures on all incoming webhooks — never trust the source IP alone
- Data sanitization: treat all data from external systems as untrusted input
- Versioning: pin to specific API versions — never use `latest` or unversioned endpoints
- Egress control: whitelist external domains — prevent SSRF and unexpected data exfiltration

---

## Additional Performance Profiles

| Profile | Characteristics | Key Patterns |
|---------|----------------|--------------|
| **GPU-bound** | Model inference, matrix ops, rendering | Dynamic batching, warm pool, GPU utilization monitoring |
| **Memory-bound** | Large dataset ops, caching systems | Object pooling, streaming, external cache, pagination |
| **IO-bound** | High concurrency, network/disk heavy | Async I/O, connection pooling, parallel fan-out, buffer tuning |
| **Streaming real-time** | Continuous data, ms latency | Backpressure, checkpointing, DLQ for bad events, watermarks |
| **Burst traffic** | Unpredictable spikes, P99 matters | Queue-based load leveling, pre-warming, autoscale triggers |
| **Event-driven high fanout** | One event → many consumers | Topic partitioning, consumer group design, idempotent consumers |
