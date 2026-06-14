-- RuntimeOS Seed Data
-- Populates tool_registry and tool_routing_rules

INSERT INTO tool_registry (name, category, binary_path, allowed_actions, timeout_secs) VALUES
    ('tsc',      'build',    'npx',    ARRAY['typecheck'],               60),
    ('eslint',   'lint',     'npx',    ARRAY['lint','fix'],              30),
    ('ruff',     'lint',     'ruff',   ARRAY['check','format'],          30),
    ('mypy',     'lint',     'mypy',   ARRAY['typecheck'],               60),
    ('pytest',   'test',     'python', ARRAY['run','coverage'],         120),
    ('jest',     'test',     'npx',    ARRAY['run','coverage'],         120),
    ('trivy',    'security', 'trivy',  ARRAY['fs','image','repo'],       60),
    ('bandit',   'security', 'bandit', ARRAY['scan'],                    30),
    ('docker',   'build',    'docker', ARRAY['build','validate'],       120),
    ('terraform','infra',    'terraform',ARRAY['validate','plan'],        60),
    ('alembic',  'schema',   'alembic',ARRAY['check','heads','current'], 30),
    ('deepeval', 'ai_eval',  'python', ARRAY['run','hallucination'],    180),
    ('otel-check','observability','python',ARRAY['validate'],             30)
ON CONFLICT (name) DO NOTHING;

INSERT INTO tool_routing_rules (tier, mode, stack, tool_sequence, stop_on_failure) VALUES
    ('T2','PRODUCT',    'python',     ARRAY['ruff','mypy','pytest','bandit'],           true),
    ('T2','PRODUCT',    'typescript', ARRAY['tsc','eslint','jest','trivy'],             true),
    ('T2','AI_SYSTEMS', 'python',     ARRAY['ruff','mypy','pytest','deepeval'],         true),
    ('T3','AI_SYSTEMS', 'python',     ARRAY['ruff','mypy','pytest','deepeval','bandit'],true),
    ('T2','INFRA',      'docker',     ARRAY['docker','trivy'],                          true),
    ('T2','INFRA',      'terraform',  ARRAY['terraform'],                               true),
    ('T3','INFRA',      'terraform',  ARRAY['terraform','trivy'],                       true),
    ('T2','PRODUCT',    'postgres',   ARRAY['alembic'],                                 true),
    ('T4','PRODUCT',    'any',        ARRAY['trivy','bandit','alembic'],                true)
ON CONFLICT DO NOTHING;
