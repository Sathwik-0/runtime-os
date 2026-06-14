-- RuntimeOS Telemetry Schema
-- A/B testing + retry state + module registry

-- Task retry state (durable retries)
CREATE TABLE IF NOT EXISTS task_retry_state (
    msg_id          BIGINT PRIMARY KEY,
    queue_name      TEXT NOT NULL DEFAULT 'task_queue',
    session_id      UUID REFERENCES orchestration_sessions(id),
    project_id      TEXT NOT NULL,
    payload         JSONB NOT NULL,
    retry_count     INTEGER NOT NULL DEFAULT 0,
    max_retries     INTEGER NOT NULL DEFAULT 3,
    last_error      TEXT,
    last_attempt_at TIMESTAMPTZ,
    next_retry_at   TIMESTAMPTZ,
    dlq_reason      TEXT,
    promoted_to_dlq BOOLEAN DEFAULT false,
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_retry_state_active ON task_retry_state (queue_name,promoted_to_dlq,next_retry_at NULLS FIRST) WHERE promoted_to_dlq=false;
CREATE TRIGGER retry_state_updated BEFORE UPDATE ON task_retry_state FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Durable retry helpers
CREATE OR REPLACE FUNCTION record_task_attempt(p_msg_id BIGINT, p_queue TEXT, p_project TEXT, p_payload JSONB, p_max_retries INTEGER DEFAULT 3, p_session_id UUID DEFAULT NULL)
RETURNS VOID LANGUAGE plpgsql SET search_path=public,extensions AS $$
BEGIN
    INSERT INTO task_retry_state(msg_id,queue_name,project_id,payload,max_retries,session_id,last_attempt_at)
    VALUES(p_msg_id,p_queue,p_project,p_payload,p_max_retries,p_session_id,now())
    ON CONFLICT(msg_id) DO UPDATE SET retry_count=task_retry_state.retry_count+1,last_attempt_at=now(),updated_at=now();
END;$$;

CREATE OR REPLACE FUNCTION record_task_failure(p_msg_id BIGINT, p_error TEXT, p_next_retry_delay_secs INTEGER DEFAULT 60)
RETURNS TABLE(should_dlq BOOLEAN, retry_count INTEGER) LANGUAGE plpgsql SET search_path=public,extensions AS $$
DECLARE v_rc INTEGER; v_mr INTEGER;
BEGIN
    UPDATE task_retry_state SET last_error=p_error,next_retry_at=now()+(p_next_retry_delay_secs||' seconds')::INTERVAL,updated_at=now() WHERE msg_id=p_msg_id RETURNING retry_count,max_retries INTO v_rc,v_mr;
    RETURN QUERY SELECT v_rc>=v_mr, v_rc;
END;$$;

CREATE OR REPLACE FUNCTION promote_to_dlq(p_msg_id BIGINT, p_reason TEXT)
RETURNS VOID LANGUAGE plpgsql SET search_path=public,extensions AS $$
BEGIN UPDATE task_retry_state SET promoted_to_dlq=true,dlq_reason=p_reason,updated_at=now() WHERE msg_id=p_msg_id; END;$$;

-- Module registry
CREATE TABLE IF NOT EXISTS module_registry (
    name                TEXT PRIMARY KEY,
    version             TEXT NOT NULL DEFAULT '1.0.0',
    trigger_conditions  TEXT[] NOT NULL,
    required_context    TEXT[] NOT NULL,
    produced_context    TEXT[] NOT NULL,
    allowed_mutations   TEXT[] NOT NULL,
    dependencies        TEXT[] DEFAULT '{}',
    failure_modes       JSONB DEFAULT '[]',
    min_tier            TEXT CHECK (min_tier IN ('T0','T1','T2','T3','T4')),
    violation_severity  TEXT DEFAULT 'warn' CHECK (violation_severity IN ('warn','fail','escalate')),
    active              BOOLEAN DEFAULT true,
    registered_at       TIMESTAMPTZ DEFAULT now(),
    updated_at          TIMESTAMPTZ DEFAULT now()
);
CREATE TRIGGER module_registry_updated BEFORE UPDATE ON module_registry FOR EACH ROW EXECUTE FUNCTION update_updated_at();
ALTER TABLE module_registry ENABLE ROW LEVEL SECURITY;
CREATE POLICY "module_registry_read" ON module_registry FOR SELECT USING (true);

-- A/B testing
CREATE TABLE IF NOT EXISTS skill_ab_experiments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    experiment_name TEXT NOT NULL,
    skill_version_a TEXT NOT NULL,
    skill_version_b TEXT NOT NULL,
    task_sample     JSONB NOT NULL,
    status          TEXT DEFAULT 'running' CHECK (status IN ('running','completed','cancelled')),
    winner          TEXT,
    started_at      TIMESTAMPTZ DEFAULT now(),
    completed_at    TIMESTAMPTZ
);
CREATE TABLE IF NOT EXISTS skill_ab_results (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    experiment_id   UUID NOT NULL REFERENCES skill_ab_experiments(id) ON DELETE CASCADE,
    variant         TEXT NOT NULL CHECK (variant IN ('A','B')),
    session_id      UUID REFERENCES orchestration_sessions(id),
    task_index      INTEGER NOT NULL,
    validation_passed   BOOLEAN,
    tool_pass_rate      FLOAT,
    total_cost_usd      FLOAT,
    total_duration_ms   INTEGER,
    spec_verdict        TEXT,
    quality_verdict     TEXT,
    reasoning_accurate  BOOLEAN,
    created_at          TIMESTAMPTZ DEFAULT now()
);
ALTER TABLE skill_ab_experiments ENABLE ROW LEVEL SECURITY;
ALTER TABLE skill_ab_results     ENABLE ROW LEVEL SECURITY;
CREATE POLICY "isolation_ab_exp" ON skill_ab_experiments FOR ALL USING (project_id=current_setting('app.project_id',TRUE));
CREATE POLICY "isolation_ab_res" ON skill_ab_results FOR ALL USING (experiment_id IN (SELECT id FROM skill_ab_experiments WHERE project_id=current_setting('app.project_id',TRUE)));

CREATE VIEW v_ab_comparison WITH (security_invoker=true) AS
SELECT e.experiment_name, e.skill_version_a, e.skill_version_b, r.variant,
    COUNT(*) AS sessions,
    ROUND(100.0*COUNT(*) FILTER (WHERE r.validation_passed)/NULLIF(COUNT(*),0),1) AS validation_pass_pct,
    ROUND(AVG(r.tool_pass_rate)::NUMERIC,3) AS avg_tool_pass_rate,
    ROUND(AVG(r.total_cost_usd)::NUMERIC,4) AS avg_cost_usd,
    ROUND(AVG(r.total_duration_ms)::NUMERIC,0) AS avg_duration_ms,
    COUNT(*) FILTER (WHERE r.spec_verdict='COMPLIANT') AS spec_compliant,
    COUNT(*) FILTER (WHERE r.quality_verdict='PRODUCTION_READY') AS prod_ready,
    COUNT(*) FILTER (WHERE r.reasoning_accurate=true) AS reasoning_accurate
FROM skill_ab_results r JOIN skill_ab_experiments e ON e.id=r.experiment_id
GROUP BY e.experiment_name,e.skill_version_a,e.skill_version_b,r.variant
ORDER BY e.experiment_name,r.variant;

-- DLQ monitoring cron
SELECT cron.schedule('dlq-monitor','*/15 * * * *',$$
    INSERT INTO orchestration_escalations(session_id,reason,context)
    SELECT (msg.message->>'session_id')::UUID,'Task stuck in DLQ',msg.message
    FROM pgmq.read('dlq',900,50) msg
    WHERE (msg.message->>'session_id') IS NOT NULL
      AND NOT EXISTS(SELECT 1 FROM orchestration_escalations e WHERE e.context->>'msg_id'=msg.msg_id::TEXT);
$$);
