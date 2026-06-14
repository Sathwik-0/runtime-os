-- RuntimeOS — Apply All Migrations in Correct Order
-- Usage: psql $DATABASE_URL -f supabase/run_all.sql
-- Or paste combined_schema.sql into Supabase SQL Editor

\echo 'RuntimeOS: Applying schema...'
\i supabase/schema.sql
\echo 'Applying memory lifecycle tables...'
\i supabase/memory.sql
\echo 'Applying telemetry + retry + A/B tables...'
\i supabase/telemetry.sql
\echo 'Applying RLS policies...'
\i supabase/policies.sql
\echo 'Applying database functions...'
\i supabase/functions.sql
\echo 'Seeding tool registry...'
\i supabase/seed.sql
\echo 'Creating analytics views...'
\i supabase/analytics.sql
\echo ''
\echo '✅ RuntimeOS schema applied!'
\echo 'Verify: SELECT COUNT(*) FROM tool_registry;  -- should be 13'
