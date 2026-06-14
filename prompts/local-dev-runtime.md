# Local Development Runtime Prompt

Use for fast local iteration — minimal overhead, no deployment validation.

## Shared Context Override

```json
{
  "shared_context": {
    "product_stage": "prototype",
    "environment": "local",
    "compliance_scope": "none",
    "scaling_assumption": "single-user",
    "cost_sensitivity": "high",
    "observability_req": "minimal"
  }
}
```

## What this activates

- T0/T1 tier (no validation overhead)
- docker-compose over Kubernetes
- SQLite or local Postgres
- No secrets manager
- Hot reload, verbose logging

## Example dispatch

```python
await send_task(
    project_id="local-dev",
    task="Write a Python script to process CSV files and output summary stats",
    tier="T0",
    mode="PRODUCT",
    shared_context={"environment": "local"}
)
```
