-- RuntimeOS Supabase Schema
-- Run this file to set up all tables, indexes, functions, and RLS policies
-- Requires: pgvector, pgmq, pg_cron extensions

-- ============================================================
-- EXTENSIONS
-- ============================================================
CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA extensions;
CREATE EXTENSION IF NOT EXISTS pgmq;
CREATE EXTENSION IF NOT EXISTS pg_cron;

-- ============================================================
-- SHARED TRIGGER FUNCTION
-- ============================================================
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER AS $$
BEGIN NEW.updated_at = now(); RETURN NEW; END;
$$ LANGUAGE plpgsql SET search_path = public, extensions;

-- ============================================================
-- MEMORY TABLES
-- ============================================================
CREATE TABLE IF NOT EXISTS memory_decisions (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    title           TEXT NOT NULL,
    decision        TEXT NOT NULL,
    rationale       TEXT NOT NULL,
    alternatives    JSONB DEFAULT '[]',
    tradeoffs       JSONB DEFAULT '[]',
    tags            TEXT[] DEFAULT '{}',
    tier            TEXT CHECK (tier IN ('T0','T1','T2','T3','T4')),
    environment     TEXT,
    confidence      FLOAT DEFAULT 0.8 CHECK (confidence BETWEEN 0.0 AND 1.0),
    evidence_source TEXT DEFAULT 'reasoning'
                    CHECK (evidence_source IN ('tool_output','human','incident','measured','reasoning')),
    validated_at    TIMESTAMPTZ,
    superseded_by   UUID REFERENCES memory_decisions(id),
    status          TEXT DEFAULT 'active'
                    CHECK (status IN ('active','deprecated','superseded','archived','invalidated')),
    content_hash    TEXT GENERATED ALWAYS AS (md5(project_id || '::' || title || '::' || decision)) STORED,
    embedding       extensions.vector(1536),
    created_at      TIMESTAMPTZ DEFAULT now(),
    updated_at      TIMESTAMPTZ DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS idx_decisions_content_hash ON memory_decisions (content_hash);
CREATE INDEX IF NOT EXISTS idx_decisions_project ON memory_decisions (project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_decisions_embedding ON memory_decisions
    USING hnsw (embedding extensions.vector_cosine_ops) WITH (m = 16, ef_construction = 64);

CREATE TABLE IF NOT EXISTS memory_incidents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    title           TEXT NOT NULL,
    severity        TEXT CHECK (severity IN ('critical','high','medium','low')),
    summary         TEXT NOT NULL,
    root_cause      TEXT,
    resolution      TEXT,
    prevention      TEXT,
    affected        TEXT[] DEFAULT '{}',
    duration_mins   INTEGER,
    tags            TEXT[] DEFAULT '{}',
    confidence      FLOAT DEFAULT 0.9,
    evidence_source TEXT DEFAULT 'incident',
    embedding       extensions.vector(1536),
    occurred_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    resolved_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_incidents_project ON memory_incidents (project_id, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_incidents_embedding ON memory_incidents
    USING hnsw (embedding extensions.vector_cosine_ops) WITH (m = 16, ef_construction = 64);

CREATE TABLE IF NOT EXISTS memory_operational (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    category        TEXT CHECK (category IN ('scaling','performance','cost','reliability','security','observability','deployment','other')),
    observation     TEXT NOT NULL,
    impact          TEXT,
    action_taken    TEXT,
    metric_before   JSONB,
    metric_after    JSONB,
    tags            TEXT[] DEFAULT '{}',
    confidence      FLOAT DEFAULT 0.7,
    evidence_source TEXT DEFAULT 'measured',
    embedding       extensions.vector(1536),
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_operational_project ON memory_operational (project_id, category, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_operational_embedding ON memory_operational
    USING hnsw (embedding extensions.vector_cosine_ops) WITH (m = 16, ef_construction = 64);

CREATE TABLE IF NOT EXISTS memory_evolution (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    version         TEXT,
    change_type     TEXT CHECK (change_type IN ('architecture','stack','migration','refactor','scaling','security','deprecation','addition')),
    description     TEXT NOT NULL,
    motivation      TEXT,
    before_state    JSONB,
    after_state     JSONB,
    risk_level      TEXT CHECK (risk_level IN ('low','medium','high','critical')),
    tags            TEXT[] DEFAULT '{}',
    embedding       extensions.vector(1536),
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_evolution_project ON memory_evolution (project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_evolution_embedding ON memory_evolution
    USING hnsw (embedding extensions.vector_cosine_ops) WITH (m = 16, ef_construction = 64);

-- ============================================================
-- ORCHESTRATION TABLES
-- ============================================================
CREATE TABLE IF NOT EXISTS orchestration_sessions (
    id                      UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id              TEXT NOT NULL,
    task_summary            TEXT NOT NULL,
    tier                    TEXT CHECK (tier IN ('T0','T1','T2','T3','T4')),
    mode                    TEXT CHECK (mode IN ('FAST','PRODUCT','AI_SYSTEMS','INFRA','AUDIT')),
    current_state           INTEGER DEFAULT 1,
    status                  TEXT DEFAULT 'active' CHECK (status IN ('active','completed','failed','escalated','abandoned')),
    shared_context          JSONB DEFAULT '{}',
    tokens_used             INTEGER DEFAULT 0,
    reasoning_depth         TEXT CHECK (reasoning_depth IN ('minimal','standard','full','governance')),
    experts_activated       TEXT[] DEFAULT '{}',
    modules_loaded          TEXT[] DEFAULT '{}',
    self_critique           JSONB DEFAULT '{}',
    output_sections         TEXT[] DEFAULT '{}',
    total_llm_cost_usd      FLOAT DEFAULT 0.0,
    total_input_tokens      INTEGER DEFAULT 0,
    total_output_tokens     INTEGER DEFAULT 0,
    total_duration_ms       INTEGER DEFAULT 0,
    tool_pass_rate          FLOAT,
    validation_passed       BOOLEAN,
    reconciliation_notes    TEXT[],
    created_at              TIMESTAMPTZ DEFAULT now(),
    completed_at            TIMESTAMPTZ,
    updated_at              TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_sessions_project ON orchestration_sessions (project_id, status, created_at DESC);

CREATE TABLE IF NOT EXISTS orchestration_state_log (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id  UUID NOT NULL REFERENCES orchestration_sessions(id) ON DELETE CASCADE,
    from_state  INTEGER,
    to_state    INTEGER NOT NULL,
    state_name  TEXT NOT NULL,
    notes       TEXT,
    duration_ms INTEGER,
    created_at  TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS orchestration_escalations (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id  UUID REFERENCES orchestration_sessions(id) ON DELETE CASCADE,
    reason      TEXT NOT NULL,
    context     JSONB DEFAULT '{}',
    resolved    BOOLEAN DEFAULT false,
    resolution  TEXT,
    created_at  TIMESTAMPTZ DEFAULT now(),
    resolved_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS tech_debt (
    id               UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id       TEXT NOT NULL,
    session_id       UUID REFERENCES orchestration_sessions(id),
    title            TEXT NOT NULL,
    description      TEXT NOT NULL,
    debt_type        TEXT CHECK (debt_type IN ('architecture','security','performance','reliability','observability','testing','documentation','dependency')),
    severity         TEXT CHECK (severity IN ('critical','high','medium','low')),
    estimated_effort TEXT CHECK (estimated_effort IN ('hours','days','weeks','months')),
    tags             TEXT[] DEFAULT '{}',
    resolved         BOOLEAN DEFAULT false,
    created_at       TIMESTAMPTZ DEFAULT now(),
    resolved_at      TIMESTAMPTZ
);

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

-- ============================================================
-- TOOL TABLES
-- ============================================================
CREATE TABLE IF NOT EXISTS tool_registry (
    name              TEXT PRIMARY KEY,
    version           TEXT NOT NULL DEFAULT '1.0.0',
    category          TEXT NOT NULL CHECK (category IN ('repo','build','test','lint','security','infra','ai_eval','observability','schema')),
    binary_path       TEXT,
    allowed_actions   TEXT[] NOT NULL,
    timeout_secs      INTEGER NOT NULL DEFAULT 30,
    max_retries       INTEGER NOT NULL DEFAULT 1,
    requires_sandbox  BOOLEAN NOT NULL DEFAULT true,
    structured_output BOOLEAN NOT NULL DEFAULT true,
    active            BOOLEAN NOT NULL DEFAULT true,
    registered_at     TIMESTAMPTZ DEFAULT now(),
    updated_at        TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS tool_execution_log (
    id             UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id     UUID REFERENCES orchestration_sessions(id) ON DELETE SET NULL,
    project_id     TEXT NOT NULL,
    tool_name      TEXT NOT NULL,
    action         TEXT NOT NULL,
    working_dir    TEXT,
    input_args     JSONB DEFAULT '{}',
    exit_code      INTEGER,
    stdout_summary TEXT,
    stderr_summary TEXT,
    structured_out JSONB,
    passed         BOOLEAN,
    duration_ms    INTEGER,
    timed_out      BOOLEAN DEFAULT false,
    created_at     TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_tool_log_session ON tool_execution_log (session_id, tool_name, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_tool_log_project ON tool_execution_log (project_id, passed, created_at DESC);

CREATE TABLE IF NOT EXISTS tool_routing_rules (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tier            TEXT NOT NULL,
    mode            TEXT NOT NULL,
    stack           TEXT NOT NULL,
    tool_sequence   TEXT[] NOT NULL,
    stop_on_failure BOOLEAN DEFAULT true,
    created_at      TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS validation_results (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id      UUID NOT NULL REFERENCES orchestration_sessions(id) ON DELETE CASCADE,
    project_id      TEXT NOT NULL,
    validation_type TEXT NOT NULL,
    tool_used       TEXT,
    passed          BOOLEAN NOT NULL,
    output          TEXT,
    error_details   TEXT,
    duration_ms     INTEGER,
    created_at      TIMESTAMPTZ DEFAULT now()
);

-- ============================================================
-- TELEMETRY TABLES
-- ============================================================
CREATE TABLE IF NOT EXISTS llm_generation_tracing (
    id                          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    session_id                  UUID REFERENCES orchestration_sessions(id) ON DELETE SET NULL,
    project_id                  TEXT NOT NULL,
    trace_id                    TEXT,
    span_id                     TEXT,
    parent_span_id              TEXT,
    gen_ai_system               TEXT NOT NULL,
    gen_ai_operation_name       TEXT NOT NULL,
    gen_ai_request_model        TEXT NOT NULL,
    gen_ai_response_model       TEXT,
    gen_ai_request_max_tokens   INTEGER,
    gen_ai_usage_input_tokens   INTEGER,
    gen_ai_usage_output_tokens  INTEGER,
    gen_ai_response_finish_reason TEXT,
    error_code                  TEXT CHECK (error_code IN ('rate_limit','context_length','refusal','malformed_output','timeout','auth_error','server_error','network_error',NULL)),
    error_message               TEXT,
    fn_name                     TEXT NOT NULL,
    duration_ms                 INTEGER,
    cost_usd                    FLOAT,
    feedback_score              FLOAT,
    feedback_recorded_at        TIMESTAMPTZ,
    created_at                  TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_llm_tracing_session ON llm_generation_tracing (session_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_llm_tracing_project ON llm_generation_tracing (project_id, gen_ai_request_model, created_at DESC);

CREATE TABLE IF NOT EXISTS eval_experiments (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      TEXT NOT NULL,
    session_id      UUID REFERENCES orchestration_sessions(id) ON DELETE SET NULL,
    experiment_name TEXT NOT NULL,
    golden_path     TEXT,
    model           TEXT NOT NULL,
    pass_rate       FLOAT NOT NULL,
    threshold       FLOAT NOT NULL DEFAULT 0.90,
    passed          BOOLEAN GENERATED ALWAYS AS (pass_rate >= threshold) STORED,
    cases_total     INTEGER NOT NULL,
    cases_passed    INTEGER NOT NULL,
    cases_failed    INTEGER NOT NULL,
    groundedness    FLOAT,
    hallucination_rate FLOAT,
    latency_p95_ms  INTEGER,
    cost_per_case   FLOAT,
    raw_results     JSONB DEFAULT '[]',
    created_at      TIMESTAMPTZ DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_eval_experiments_project ON eval_experiments (project_id, experiment_name, created_at DESC);

-- ============================================================
-- QUEUES
-- ============================================================
SELECT pgmq.create('task_queue');
SELECT pgmq.create('validation_queue');
SELECT pgmq.create('escalation_queue');
SELECT pgmq.create('dlq');
