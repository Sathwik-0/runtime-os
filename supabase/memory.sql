-- RuntimeOS Memory Tables + Lifecycle
-- Separated for clarity — included in schema.sql

-- Memory age scores (lifecycle tracking)
CREATE TABLE IF NOT EXISTS memory_age_scores (
    entry_id        UUID PRIMARY KEY,
    memory_type     TEXT NOT NULL,
    project_id      TEXT NOT NULL,
    base_similarity_boost FLOAT DEFAULT 1.0,
    access_count    INTEGER DEFAULT 0,
    last_accessed   TIMESTAMPTZ DEFAULT now(),
    staleness_score FLOAT DEFAULT 0.0,
    archived        BOOLEAN DEFAULT false,
    updated_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_age_scores_project ON memory_age_scores (project_id, memory_type, archived);
CREATE TRIGGER age_scores_updated_at BEFORE UPDATE ON memory_age_scores FOR EACH ROW EXECUTE FUNCTION update_updated_at();

-- Memory retention policies
CREATE TABLE IF NOT EXISTS memory_retention_policies (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id       TEXT NOT NULL,
    memory_type      TEXT NOT NULL CHECK (memory_type IN ('decision','incident','operational','evolution')),
    retain_forever   BOOLEAN DEFAULT false,
    archive_after_days INTEGER DEFAULT 365,
    delete_after_days  INTEGER,
    priority_boost   TEXT CHECK (priority_boost IN ('critical','high','normal','low')),
    tags_filter      TEXT[],
    created_at       TIMESTAMPTZ DEFAULT now(),
    UNIQUE (project_id, memory_type)
);

-- Memory compaction log
CREATE TABLE IF NOT EXISTS memory_compaction_log (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    memory_type     TEXT NOT NULL,
    source_ids      UUID[] NOT NULL,
    target_id       UUID,
    reason          TEXT NOT NULL CHECK (reason IN ('duplicate','superseded','stale','merged','pruned')),
    similarity_score FLOAT,
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- Memory contradiction registry
CREATE TABLE IF NOT EXISTS memory_contradictions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    entry_a_id      UUID NOT NULL,
    entry_b_id      UUID NOT NULL,
    memory_type     TEXT NOT NULL,
    conflict_description TEXT NOT NULL,
    similarity_score     FLOAT,
    resolved        BOOLEAN DEFAULT false,
    resolution      TEXT,
    winning_entry_id UUID,
    detected_at     TIMESTAMPTZ DEFAULT now(),
    resolved_at     TIMESTAMPTZ
);
CREATE INDEX IF NOT EXISTS idx_contradictions_project ON memory_contradictions (project_id, resolved);

-- Memory lifecycle functions
CREATE OR REPLACE FUNCTION update_memory_aging()
RETURNS VOID LANGUAGE plpgsql SET search_path = public, extensions AS $$
BEGIN
    UPDATE memory_age_scores SET
        staleness_score = LEAST(1.0, staleness_score + CASE
            WHEN last_accessed < now() - INTERVAL '365 days' THEN 0.05
            WHEN last_accessed < now() - INTERVAL '90 days'  THEN 0.02
            WHEN last_accessed < now() - INTERVAL '30 days'  THEN 0.01
            ELSE 0 END),
        updated_at = now()
    WHERE archived = false;

    UPDATE memory_age_scores mas SET archived = true, updated_at = now()
    WHERE mas.staleness_score >= 0.9
      AND mas.entry_id NOT IN (
          SELECT id FROM memory_decisions WHERE tags && ARRAY['critical','permanent','architecture-core']
      );
END;$$;

CREATE OR REPLACE FUNCTION track_memory_access(p_entry_ids UUID[])
RETURNS VOID LANGUAGE plpgsql SET search_path = public, extensions AS $$
BEGIN
    UPDATE memory_age_scores SET
        access_count = access_count + 1,
        last_accessed = now(),
        staleness_score = GREATEST(0.0, staleness_score - 0.05),
        updated_at = now()
    WHERE entry_id = ANY(p_entry_ids);
END;$$;

CREATE OR REPLACE FUNCTION detect_contradictions(
    p_entry_id UUID, p_memory_type TEXT, p_project_id TEXT,
    p_embedding extensions.vector(1536), p_threshold FLOAT DEFAULT 0.97
)
RETURNS INTEGER LANGUAGE plpgsql SET search_path = public, extensions AS $$
DECLARE v_count INTEGER := 0; v_similar RECORD;
BEGIN
    IF p_memory_type = 'decision' THEN
        FOR v_similar IN
            SELECT id, 1-(embedding<=>p_embedding) AS sim FROM memory_decisions
            WHERE project_id=p_project_id AND id!=p_entry_id AND 1-(embedding<=>p_embedding)>p_threshold
        LOOP
            INSERT INTO memory_contradictions(project_id,entry_a_id,entry_b_id,memory_type,conflict_description,similarity_score)
            VALUES(p_project_id,p_entry_id,v_similar.id,p_memory_type,'Near-duplicate decisions (sim>0.97)',v_similar.sim)
            ON CONFLICT DO NOTHING;
            v_count := v_count + 1;
        END LOOP;
    END IF;
    RETURN v_count;
END;$$;

CREATE OR REPLACE FUNCTION confirm_decision_with_evidence(p_decision_id UUID, p_evidence_type TEXT, p_confidence FLOAT DEFAULT NULL)
RETURNS VOID LANGUAGE plpgsql SET search_path = public, extensions AS $$
BEGIN
    UPDATE memory_decisions SET
        confidence=LEAST(1.0,COALESCE(p_confidence,confidence+0.1)),
        evidence_source=p_evidence_type, validated_at=now(), updated_at=now()
    WHERE id=p_decision_id;
END;$$;

CREATE OR REPLACE FUNCTION supersede_decision(p_old_id UUID, p_new_id UUID, p_reason TEXT DEFAULT NULL)
RETURNS VOID LANGUAGE plpgsql SET search_path = public, extensions AS $$
BEGIN
    UPDATE memory_decisions SET status='superseded', superseded_by=p_new_id, updated_at=now() WHERE id=p_old_id;
    INSERT INTO memory_compaction_log(project_id,memory_type,source_ids,target_id,reason)
    SELECT project_id,'decision',ARRAY[p_old_id],p_new_id,'superseded' FROM memory_decisions WHERE id=p_old_id;
END;$$;

-- pg_cron jobs for lifecycle management
SELECT cron.schedule('memory-aging',      '0 3 * * *',  $$ SELECT update_memory_aging(); $$);
SELECT cron.schedule('archive-sessions',  '0 2 * * *',  $$ UPDATE orchestration_sessions SET status='abandoned' WHERE status='active' AND created_at < now()-INTERVAL '90 days'; $$);
SELECT cron.schedule('contradiction-review','0 10 * * 1',$$ INSERT INTO orchestration_escalations(session_id,reason,context) SELECT NULL,'Unresolved memory contradictions',jsonb_build_object('count',COUNT(*),'project_ids',array_agg(DISTINCT project_id)) FROM memory_contradictions WHERE resolved=false AND detected_at<now()-INTERVAL '7 days' HAVING COUNT(*)>0; $$);

-- RLS
ALTER TABLE memory_age_scores         ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_retention_policies ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_compaction_log     ENABLE ROW LEVEL SECURITY;
ALTER TABLE memory_contradictions     ENABLE ROW LEVEL SECURITY;

CREATE POLICY "isolation_age_scores"    ON memory_age_scores         FOR ALL USING (project_id=current_setting('app.project_id',TRUE));
CREATE POLICY "isolation_retention"     ON memory_retention_policies FOR ALL USING (project_id=current_setting('app.project_id',TRUE));
CREATE POLICY "isolation_compaction"    ON memory_compaction_log     FOR ALL USING (project_id=current_setting('app.project_id',TRUE));
CREATE POLICY "isolation_contradictions"ON memory_contradictions      FOR ALL USING (project_id=current_setting('app.project_id',TRUE));
