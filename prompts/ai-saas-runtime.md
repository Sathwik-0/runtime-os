# AI SaaS Runtime Prompt

Use when building AI-native SaaS products requiring eval pipelines and hallucination controls.

## Shared Context Override

```json
{
  "shared_context": {
    "product_stage": "production",
    "environment": "ai-native",
    "performance_profile": "latency-sensitive",
    "cost_sensitivity": "medium",
    "observability_req": "full"
  }
}
```

## What this activates

- Eval strategy required (deepeval)
- Prompt versioning enforced
- Structured outputs everywhere
- Token cost tracked per request
- Hallucination controls documented
- Fallback to degraded mode on provider failure

## Example dispatch

```python
await send_task(
    project_id="ai-product",
    task="Build a RAG-powered customer support agent with citations and eval regression",
    tier="T3",
    mode="AI_SYSTEMS",
    shared_context={
        "environment": "ai-native",
        "performance_profile": "latency-sensitive"
    }
)
```
