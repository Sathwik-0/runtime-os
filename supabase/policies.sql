-- RuntimeOS RLS Policies
-- Run after schema.sql

ALTER TABLE memory_decisions         ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_incidents         ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_operational       ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_evolution         ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration_sessions   ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration_state_log  ENABLE ROW LEVEL SECURITY;
ALTER TABLE orchestration_escalations ENABLE ROW LEVEL SECURITY;
ALTER TABLE tech_debt                ENABLE ROW LEVEL SECURITY;
ALTER TABLE task_retry_state         ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_registry            ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_execution_log       ENABLE ROW LEVEL SECURITY;
ALTER TABLE tool_routing_rules       ENABLE ROW LEVEL SECURITY;
ALTER TABLE validation_results       ENABLE ROW LEVEL SECURITY;
ALTER TABLE llm_generation_tracing   ENABLE ROW LEVEL SECURITY;
ALTER TABLE eval_experiments         ENABLE ROW LEVEL SECURITY;

-- Project isolation policies
CREATE POLICY "isolation_decisions"    ON memory_decisions        FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_incidents"    ON memory_incidents        FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_operational"  ON memory_operational      FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_evolution"    ON memory_evolution        FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_sessions"     ON orchestration_sessions  FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_tech_debt"    ON tech_debt               FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_retry_state"  ON task_retry_state        FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_tool_log"     ON tool_execution_log      FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_validation"   ON validation_results      FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_llm_tracing"  ON llm_generation_tracing  FOR ALL USING (project_id = current_setting('app.project_id', TRUE));
CREATE POLICY "isolation_eval_exp"     ON eval_experiments        FOR ALL USING (project_id = current_setting('app.project_id', TRUE));

-- State log: scoped via session
CREATE POLICY "isolation_state_log"    ON orchestration_state_log FOR ALL USING (
    session_id IN (SELECT id FROM orchestration_sessions WHERE project_id = current_setting('app.project_id', TRUE))
);
CREATE POLICY "isolation_escalations"  ON orchestration_escalations FOR ALL USING (
    session_id IN (SELECT id FROM orchestration_sessions WHERE project_id = current_setting('app.project_id', TRUE))
);

-- Tool registry: readable by all, writable by service role only
CREATE POLICY "tool_registry_read"     ON tool_registry           FOR SELECT USING (true);
CREATE POLICY "tool_routing_read"      ON tool_routing_rules      FOR SELECT USING (true);
