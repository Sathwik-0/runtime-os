-- RuntimeOS Analytics Views
-- Run after schema.sql

CREATE VIEW v_session_summary WITH (security_invoker=true) AS
SELECT project_id, tier, mode,
    COUNT(*) AS total_sessions,
    COUNT(*) FILTER (WHERE status='completed') AS completed,
    COUNT(*) FILTER (WHERE status='failed') AS failed,
    COUNT(*) FILTER (WHERE status='escalated') AS escalated,
    ROUND(AVG(total_llm_cost_usd)::NUMERIC,4) AS avg_cost_usd,
    ROUND(SUM(total_llm_cost_usd)::NUMERIC,4) AS total_cost_usd,
    ROUND(AVG(total_duration_ms)::NUMERIC,0) AS avg_duration_ms,
    ROUND(AVG(tool_pass_rate)::NUMERIC,3) AS avg_tool_pass_rate,
    COUNT(*) FILTER (WHERE validation_passed=true) AS validation_passed,
    COUNT(*) FILTER (WHERE validation_passed=false) AS validation_failed
FROM orchestration_sessions WHERE total_llm_cost_usd IS NOT NULL
GROUP BY project_id, tier, mode ORDER BY total_cost_usd DESC;

CREATE VIEW v_cost_by_day WITH (security_invoker=true) AS
SELECT project_id, DATE_TRUNC('day',created_at) AS day,
    COUNT(*) AS sessions,
    ROUND(SUM(total_llm_cost_usd)::NUMERIC,4) AS cost_usd,
    SUM(total_input_tokens) AS input_tokens,
    SUM(total_output_tokens) AS output_tokens
FROM orchestration_sessions WHERE total_llm_cost_usd>0
GROUP BY project_id, DATE_TRUNC('day',created_at) ORDER BY day DESC;

CREATE VIEW v_tool_reliability WITH (security_invoker=true) AS
SELECT project_id, tool_name, action,
    COUNT(*) AS total_runs,
    COUNT(*) FILTER (WHERE passed=true) AS passed,
    COUNT(*) FILTER (WHERE passed=false) AS failed,
    COUNT(*) FILTER (WHERE timed_out=true) AS timed_out,
    ROUND(AVG(duration_ms)::NUMERIC,0) AS avg_duration_ms,
    ROUND(100.0*COUNT(*) FILTER (WHERE passed)::NUMERIC/NULLIF(COUNT(*),0),1) AS pass_rate_pct
FROM tool_execution_log
GROUP BY project_id, tool_name, action ORDER BY failed DESC;

CREATE VIEW v_failure_patterns WITH (security_invoker=true) AS
SELECT project_id, tier, LEFT(task_summary,60) AS task_prefix,
    COUNT(*) AS failure_count,
    array_agg(DISTINCT status) AS failure_types,
    MIN(created_at) AS first_seen, MAX(created_at) AS last_seen
FROM orchestration_sessions WHERE status IN ('failed','escalated')
GROUP BY project_id, tier, LEFT(task_summary,60) HAVING COUNT(*)>=2 ORDER BY failure_count DESC;

CREATE VIEW v_memory_quality WITH (security_invoker=true) AS
SELECT project_id, 'decision'::text AS memory_type,
    COUNT(*) AS total,
    COUNT(*) FILTER (WHERE status='active') AS active,
    COUNT(*) FILTER (WHERE status='superseded') AS superseded,
    ROUND(AVG(confidence)::NUMERIC,3) AS avg_confidence,
    COUNT(*) FILTER (WHERE evidence_source='tool_output') AS tool_confirmed,
    COUNT(*) FILTER (WHERE evidence_source='reasoning') AS reasoning_only
FROM memory_decisions GROUP BY project_id;

CREATE VIEW v_escalation_patterns WITH (security_invoker=true) AS
SELECT oe.session_id, os.project_id, os.tier, oe.reason, oe.created_at,
    COUNT(*) OVER (PARTITION BY os.project_id, oe.reason) AS recurrence_count
FROM orchestration_escalations oe
JOIN orchestration_sessions os ON os.id=oe.session_id
ORDER BY recurrence_count DESC, oe.created_at DESC;
