# Startup Runtime Prompt

Use this prompt when activating RuntimeOS for a startup/MVP context.

## Shared Context Override

```json
{
  "shared_context": {
    "product_stage": "mvp",
    "environment": "startup",
    "performance_profile": "standard",
    "compliance_scope": "none",
    "scaling_assumption": "<10k",
    "cost_sensitivity": "high",
    "observability_req": "minimal"
  }
}
```

## What this activates

- Speed over reliability
- Managed services over self-hosted
- Minimal ops burden
- Single region, single AZ is fine
- docker-compose over Kubernetes
- No enterprise governance sections

## Example dispatch

```python
await send_task(
    project_id="my-startup",
    task="Build an MVP SaaS dashboard with user auth and basic analytics",
    tier="T2",
    mode="PRODUCT",
    shared_context={
        "environment": "startup",
        "product_stage": "mvp",
        "cost_sensitivity": "high"
    }
)
```
