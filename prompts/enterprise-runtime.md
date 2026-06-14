# Enterprise Runtime Prompt

Use when building for enterprise environments requiring compliance, RBAC, and governance.

## Shared Context Override

```json
{
  "shared_context": {
    "product_stage": "enterprise",
    "environment": "enterprise",
    "compliance_scope": "SOC2",
    "scaling_assumption": ">1M",
    "cost_sensitivity": "low",
    "observability_req": "full"
  }
}
```

## What this activates

- Full governance output sections
- RBAC with audit log
- SSO/SAML integration guidance
- Data residency constraints noted
- Compliance evidence collection guidance
- T4 validation (full + audit pass)

## Example dispatch

```python
await send_task(
    project_id="enterprise-platform",
    task="Build a SOC2-compliant multi-tenant API platform with RBAC and audit logging",
    tier="T4",
    mode="PRODUCT",
    shared_context={
        "environment": "enterprise",
        "compliance_scope": "SOC2",
        "scaling_assumption": ">1M"
    }
)
```
