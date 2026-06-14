# Telemetry & Observability

## OTel GenAI Semantic Conventions

Every LLM call emits structured logs aligned to the CNCF OpenTelemetry GenAI spec:

```json
{
  "event": "llm_generation",
  "fn": "run_architecture_pass",
  "gen_ai.system": "anthropic",
  "gen_ai.operation.name": "chat",
  "gen_ai.request.model": "claude-sonnet-4-6",
  "gen_ai.usage.input_tokens": 1247,
  "gen_ai.usage.output_tokens": 892,
  "gen_ai.response.finish_reasons": ["stop"],
  "cost_usd": 0.000017,
  "session_id": "uuid"
}
```

These flow to any OTel-compatible backend without custom parsing.

## Analytics Views

```sql
-- System health overview
SELECT * FROM v_session_summary;

-- Cost by day
SELECT * FROM v_cost_by_day
WHERE project_id = 'your-project'
  AND day > now() - INTERVAL '7 days';

-- Tool reliability
SELECT tool_name, pass_rate_pct, failed
FROM v_tool_reliability
ORDER BY pass_rate_pct ASC;

-- Failure patterns
SELECT * FROM v_failure_patterns LIMIT 20;

-- Memory quality
SELECT avg_confidence, tool_confirmed, reasoning_only
FROM v_memory_quality
WHERE project_id = 'your-project';

-- Escalation recurrence
SELECT reason, recurrence_count
FROM v_escalation_patterns
WHERE recurrence_count > 1;
```

## Error Classification

LLM errors are classified at write time:

| Code | Meaning | Retry? |
|------|---------|--------|
| `rate_limit` | 429 from provider | Yes, back off |
| `context_length` | Input too long | No, reduce input |
| `refusal` | Content policy | No, escalate |
| `malformed_output` | Non-JSON response | Maybe, with different prompt |
| `timeout` | LLM took too long | Yes, with fail_after |
| `auth_error` | Bad API key | No, fix credentials |
| `server_error` | Provider 5xx | Yes, retry |

## Session Telemetry

After each session completes, `aggregate_session_telemetry()` writes:
- `total_llm_cost_usd` — sum of all LLM call costs
- `total_input_tokens` / `total_output_tokens`
- `total_duration_ms` — sum of all state durations
- `tool_pass_rate` — fraction of tool calls that passed
- `validation_passed` — overall validation outcome

## Reconciliation Notes

`reconcile_execution()` compares reasoning confidence against tool results:
- Arch was 80%+ confident but validation failed → "over-confident reasoning" note
- Weakest assumption matched actual failure → "self-critique was accurate" note
- Security not flagged but trivy found CVEs → "security blind spot" note

Notes stored in `orchestration_sessions.reconciliation_notes`.
