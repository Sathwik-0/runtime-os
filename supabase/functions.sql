-- RuntimeOS Database Functions
-- Run after schema.sql and policies.sql

-- ── UTILITY ──────────────────────────────────────────────────────────────────
CREATE TRIGGER decisions_updated_at  BEFORE UPDATE ON memory_decisions        FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER sessions_updated_at   BEFORE UPDATE ON orchestration_sessions  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
CREATE TRIGGER retry_state_updated   BEFORE UPDATE ON task_retry_state        FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- ── MEMORY SEARCH ────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION search_memory_all_ranked(
    query_embedding extensions.vector(1536),
    match_project_id TEXT,
    match_count INT DEFAULT 5,
    min_similarity FLOAT DEFAULT 0.7
)
RETURNS TABLE (
    memory_type TEXT, id UUID, title TEXT, content TEXT, tags TEXT[],
    similarity FLOAT, confidence FLOAT, evidence_source TEXT,
    freshness FLOAT, ranked_score FLOAT
)
LANGUAGE sql STABLE SET search_path = public, extensions AS $$
    SELECT 'decision'::TEXT, d.id, d.title, d.decision, d.tags,
           1-(d.embedding<=>query_embedding),
           COALESCE(d.confidence,0.8), COALESCE(d.evidence_source,'reasoning'),
           GREATEST(0.1, 1.0-LEAST(1.0, EXTRACT(EPOCH FROM (now()-COALESCE(a.last_accessed,d.created_at)))/(365*86400.0))),
           (1-(d.embedding<=>query_embedding))*COALESCE(d.confidence,0.8)*GREATEST(0.1,1.0-LEAST(1.0,EXTRACT(EPOCH FROM (now()-COALESCE(a.last_accessed,d.created_at)))/(365*86400.0)))
    FROM memory_decisions d LEFT JOIN memory_age_scores a ON a.entry_id=d.id
    WHERE d.project_id=match_project_id AND COALESCE(d.status,'active')='active'
      AND 1-(d.embedding<=>query_embedding)>min_similarity
    UNION ALL
    SELECT 'incident'::TEXT, i.id, i.title, i.summary, i.tags,
           1-(i.embedding<=>query_embedding), COALESCE(i.confidence,0.9), COALESCE(i.evidence_source,'incident'),
           GREATEST(0.1,1.0-LEAST(1.0,EXTRACT(EPOCH FROM (now()-COALESCE(a.last_accessed,i.created_at)))/(365*86400.0))),
           (1-(i.embedding<=>query_embedding))*COALESCE(i.confidence,0.9)*GREATEST(0.1,1.0-LEAST(1.0,EXTRACT(EPOCH FROM (now()-COALESCE(a.last_accessed,i.created_at)))/(365*86400.0)))
    FROM memory_incidents i LEFT JOIN memory_age_scores a ON a.entry_id=i.id
    WHERE i.project_id=match_project_id AND 1-(i.embedding<=>query_embedding)>min_similarity
    UNION ALL
    SELECT 'operational'::TEXT, o.id, o.category, o.observation, o.tags,
           1-(o.embedding<=>query_embedding), COALESCE(o.confidence,0.7), COALESCE(o.evidence_source,'measured'),
           GREATEST(0.1,1.0-LEAST(1.0,EXTRACT(EPOCH FROM (now()-COALESCE(a.last_accessed,o.created_at)))/(365*86400.0))),
           (1-(o.embedding<=>query_embedding))*COALESCE(o.confidence,0.7)*GREATEST(0.1,1.0-LEAST(1.0,EXTRACT(EPOCH FROM (now()-COALESCE(a.last_accessed,o.created_at)))/(365*86400.0)))
    FROM memory_operational o LEFT JOIN memory_age_scores a ON a.entry_id=o.id
    WHERE o.project_id=match_project_id AND 1-(o.embedding<=>query_embedding)>min_similarity
    ORDER BY ranked_score DESC LIMIT match_count;
$$;

-- ── ORCHESTRATION HELPERS ─────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION advance_session_state(p_session_id UUID, p_to_state INTEGER, p_state_name TEXT, p_notes TEXT DEFAULT NULL, p_duration_ms INTEGER DEFAULT NULL)
RETURNS VOID LANGUAGE plpgsql SET search_path = public, extensions AS $$
DECLARE v_from INTEGER;
BEGIN
    SELECT current_state INTO v_from FROM orchestration_sessions WHERE id=p_session_id;
    UPDATE orchestration_sessions SET current_state=p_to_state, updated_at=now() WHERE id=p_session_id;
    INSERT INTO orchestration_state_log(session_id,from_state,to_state,state_name,notes,duration_ms)
    VALUES(p_session_id,v_from,p_to_state,p_state_name,p_notes,p_duration_ms);
END;$$;

-- ── TELEMETRY ─────────────────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION aggregate_session_telemetry(p_session_id UUID)
RETURNS TABLE(total_duration_ms INTEGER, tool_pass_rate FLOAT, validation_passed BOOLEAN)
LANGUAGE plpgsql SET search_path = public, extensions AS $$
DECLARE v_dur INTEGER; v_tool FLOAT; v_val BOOLEAN;
BEGIN
    SELECT COALESCE(SUM(duration_ms),0) INTO v_dur FROM orchestration_state_log WHERE session_id=p_session_id;
    SELECT CASE WHEN COUNT(*)=0 THEN NULL ELSE ROUND(AVG(CASE WHEN passed THEN 1.0 ELSE 0.0 END)::NUMERIC,3)::FLOAT END INTO v_tool FROM tool_execution_log WHERE session_id=p_session_id;
    SELECT BOOL_AND(passed) INTO v_val FROM validation_results WHERE session_id=p_session_id;
    UPDATE orchestration_sessions SET total_duration_ms=v_dur, tool_pass_rate=v_tool, validation_passed=v_val, updated_at=now() WHERE id=p_session_id;
    RETURN QUERY SELECT v_dur, v_tool, v_val;
END;$$;

CREATE OR REPLACE FUNCTION record_llm_generation(p_session_id UUID, p_project_id TEXT, p_trace_id TEXT, p_fn_name TEXT, p_model TEXT, p_input_tokens INTEGER, p_output_tokens INTEGER, p_duration_ms INTEGER, p_cost_usd FLOAT, p_finish_reason TEXT DEFAULT 'stop', p_error_code TEXT DEFAULT NULL, p_error_message TEXT DEFAULT NULL)
RETURNS UUID LANGUAGE plpgsql SET search_path = public, extensions AS $$
DECLARE v_id UUID;
BEGIN
    INSERT INTO llm_generation_tracing(session_id,project_id,trace_id,fn_name,gen_ai_system,gen_ai_operation_name,gen_ai_request_model,gen_ai_usage_input_tokens,gen_ai_usage_output_tokens,gen_ai_response_finish_reason,duration_ms,cost_usd,error_code,error_message)
    VALUES(p_session_id,p_project_id,p_trace_id,p_fn_name,'anthropic','chat',p_model,p_input_tokens,p_output_tokens,p_finish_reason,p_duration_ms,p_cost_usd,p_error_code,p_error_message) RETURNING id INTO v_id;
    RETURN v_id;
END;$$;

-- ── TASK DISPATCH (called by the TypeScript SDK via /rest/v1/rpc/dispatch_task) ──
-- Parameter names match the SDK's TaskPayload keys, which PostgREST maps by name.
CREATE OR REPLACE FUNCTION dispatch_task(
    project_id     TEXT,
    task           TEXT,
    tier           TEXT  DEFAULT 'T2',
    mode           TEXT  DEFAULT 'PRODUCT',
    shared_context JSONB DEFAULT '{}'::jsonb
)
RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, extensions AS $$
DECLARE v_msg_id BIGINT;
BEGIN
    IF dispatch_task.project_id IS NULL OR length(trim(dispatch_task.project_id)) = 0 THEN
        RAISE EXCEPTION 'project_id is required';
    END IF;
    IF dispatch_task.task IS NULL OR length(trim(dispatch_task.task)) = 0 THEN
        RAISE EXCEPTION 'task is required';
    END IF;
    IF dispatch_task.tier NOT IN ('T0','T1','T2','T3','T4') THEN
        RAISE EXCEPTION 'invalid tier: %', dispatch_task.tier;
    END IF;
    IF dispatch_task.mode NOT IN ('FAST','PRODUCT','AI_SYSTEMS','INFRA','AUDIT') THEN
        RAISE EXCEPTION 'invalid mode: %', dispatch_task.mode;
    END IF;
    SELECT * INTO v_msg_id FROM pgmq.send('task_queue', jsonb_build_object(
        'project_id',     dispatch_task.project_id,
        'task',           dispatch_task.task,
        'tier',           dispatch_task.tier,
        'mode',           dispatch_task.mode,
        'shared_context', COALESCE(dispatch_task.shared_context, '{}'::jsonb)
    ));
    RETURN v_msg_id;
END;$$;

-- Only the service role may enqueue work (the SDK is meant to run server-side
-- with the service key). anon/authenticated exist on Supabase, not plain Postgres.
REVOKE ALL ON FUNCTION dispatch_task(TEXT, TEXT, TEXT, TEXT, JSONB) FROM PUBLIC;
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
        REVOKE ALL ON FUNCTION dispatch_task(TEXT, TEXT, TEXT, TEXT, JSONB) FROM anon;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
        REVOKE ALL ON FUNCTION dispatch_task(TEXT, TEXT, TEXT, TEXT, JSONB) FROM authenticated;
    END IF;
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') THEN
        GRANT EXECUTE ON FUNCTION dispatch_task(TEXT, TEXT, TEXT, TEXT, JSONB) TO service_role;
    END IF;
END$$;
