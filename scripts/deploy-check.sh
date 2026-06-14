#!/usr/bin/env bash
# Pre-deployment checklist
set -e
source .env 2>/dev/null || true
PASS=0; FAIL=0

check() {
    if eval "$2" &>/dev/null; then
        echo "  ✅ $1"; PASS=$((PASS+1))
    else
        echo "  ❌ $1"; FAIL=$((FAIL+1))
    fi
}

echo "🔍 RuntimeOS Deployment Check"
echo "=============================="

check "ANTHROPIC_API_KEY set"        '[ -n "$ANTHROPIC_API_KEY" ]'
check "OPENAI_API_KEY set"           '[ -n "$OPENAI_API_KEY" ]'
check "DATABASE_URL set"             '[ -n "$DATABASE_URL" ]'
check "SUPABASE_SERVICE_KEY set"     '[ -n "$SUPABASE_SERVICE_KEY" ]'
check "DB reachable"                 'psql "$DATABASE_URL" -c "SELECT 1" -t'
check "pgvector enabled"             'psql "$DATABASE_URL" -t -c "SELECT extname FROM pg_extension WHERE extname='"'"'vector'"'"'"'
check "memory_decisions table"       'psql "$DATABASE_URL" -t -c "SELECT 1 FROM memory_decisions LIMIT 1"'
check "tool_registry populated"      'psql "$DATABASE_URL" -t -c "SELECT 1 FROM tool_registry LIMIT 1"'
check "Python 3.12+"                 'python3 -c "import sys; assert sys.version_info >= (3,12)"'
check "runtime deps installed"       'python3 -c "import asyncpg, anyio, anthropic, openai, pydantic"'
check "WORKING_DIR exists"           '[ -d "${WORKING_DIR:-/tmp/workspace}" ]'
check ".env not in git"              '! git ls-files --error-unmatch .env 2>/dev/null'

echo ""
echo "Result: $PASS passed, $FAIL failed"
if [ $FAIL -gt 0 ]; then
    echo "❌ Fix failures before deploying"
    exit 1
else
    echo "✅ Ready to deploy"
fi
