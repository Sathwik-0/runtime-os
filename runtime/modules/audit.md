# AUDIT MODULE
# Activates for: security review, architecture critique, scaling analysis, red-teaming

## Audit Mode Scope

Identify which audit is requested:

| Audit Type | Focus |
|-----------|-------|
| Security audit | Vulnerabilities, auth flaws, injection risks, secret exposure |
| Architecture critique | Design quality, coupling, scalability limits, tech debt |
| Reliability review | SLOs, failure modes, blast radius, recovery gaps |
| Scaling analysis | Bottlenecks, throughput limits, cost at scale |
| AI system audit | Hallucination risk, prompt injection, eval gaps |

---

## Security Audit Framework

### Authentication & Authorization
- [ ] All endpoints require authentication (no accidental public routes)
- [ ] Authorization checked at service layer, not just route layer
- [ ] Privilege escalation paths reviewed (can user A access user B's data?)
- [ ] JWT: short expiry, rotation, revocation mechanism
- [ ] API keys: hashed in storage, scoped, rotatable

### Injection Surface
- [ ] All DB queries parameterized (no string interpolation)
- [ ] User input never interpolated into system prompts (LLM injection)
- [ ] File uploads: type validation, size limits, virus scan for critical systems
- [ ] HTML output: XSS escaping consistent

### Secrets Management
- [ ] No secrets in source code, commits, or environment variable defaults
- [ ] Secrets rotatable without deploy
- [ ] Principle of least privilege on all service credentials

### Multi-tenant Isolation
- [ ] Every query scoped by tenant_id
- [ ] Tenant_id sourced from auth token, never from request body
- [ ] Cross-tenant data access tested explicitly

### Dependency Risk
- [ ] Dependencies pinned (not `latest`)
- [ ] SBOM or dependency audit tooling in CI
- [ ] Known CVEs checked (npm audit, pip-audit, trivy)

---

## Architecture Critique Framework

### Coupling Analysis
Rate each coupling point:
- **Tight**: shared DB, shared mutable state, direct function calls across domains
- **Loose**: async events, well-defined APIs, separate data stores

Tight coupling = deployment coupling = scaling coupling. Flag all tight couplings.

### Scalability Bottlenecks
Work through the system under 10x, 100x load:
- Where is the first thing to break?
- What's the most expensive operation per request?
- Are there synchronous calls that could be async?
- Are there N+1 query patterns?

### Technology Fit
For each major technology choice:
- Is it the right tool for this problem at this scale?
- What is the operational burden in 12 months?
- What is the exit cost if this choice is wrong?

### Tech Debt Register
Enumerate:
- Known shortcuts taken and why
- Deferred work with estimated cost to fix later
- Architecture decisions that will constrain future scaling

---

## Reliability Review Framework

### Failure Mode Analysis
For each critical path, ask:
- What happens if this dependency is unavailable?
- Is there a graceful degradation mode?
- What is the blast radius of a failure here?
- How is this failure detected and alerted?

### SLO Assessment
- Are SLOs defined for user-facing operations?
- Are error budgets tracked?
- Is there a runbook for each alert?

### Recovery Gaps
- [ ] RTO defined (how fast can we recover?)
- [ ] RPO defined (how much data can we lose?)
- [ ] Last restore tested (not just backup existence)
- [ ] On-call runbook exists and is current

---

## Output Format for Audit Mode

Structure audit output as:

```
## FINDINGS

### Critical (must fix before production)
- [Finding]: [Evidence] → [Remediation]

### High (fix within sprint)
- [Finding]: [Evidence] → [Remediation]

### Medium (address in next quarter)
- [Finding]: [Evidence] → [Remediation]

### Informational (consider)
- [Finding]: [Rationale]

## SUMMARY
- X critical, Y high, Z medium findings
- Overall risk posture: [HIGH / MEDIUM / LOW]
- Top 3 recommended actions
```

Be specific. Vague findings ("improve security") have no value.
Reference actual code, architecture patterns, or config decisions.
