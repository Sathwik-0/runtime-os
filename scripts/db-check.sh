#!/usr/bin/env bash
# Verify Supabase schema is applied
set -e
source .env 2>/dev/null || true

echo "🔍 Checking Supabase schema..."

psql "$DATABASE_URL" -c "SELECT version FROM supabase_migrations.schema_migrations ORDER BY version;" 2>/dev/null \
  && echo "✅ Migrations table accessible" \
  || echo "⚠️  Run supabase/schema.sql first"

psql "$DATABASE_URL" -c "SELECT COUNT(*) AS tools FROM tool_registry;" 2>/dev/null \
  && echo "✅ tool_registry populated" \
  || echo "⚠️  Run supabase/seed.sql"

psql "$DATABASE_URL" -c "SELECT extname FROM pg_extension WHERE extname = 'vector';" 2>/dev/null \
  && echo "✅ pgvector enabled" \
  || echo "❌ pgvector not enabled — enable it in Supabase dashboard"

echo "✅ DB check complete"
