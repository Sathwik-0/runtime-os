#!/usr/bin/env bash
# Verify all required env vars and tool binaries are present
set -e
source .env 2>/dev/null || true

echo "🔍 RuntimeOS — Environment Verification"
echo "========================================"
MISSING=0

check_var() {
    if [ -z "${!1}" ]; then
        echo "  ❌ Missing env var: $1"; MISSING=$((MISSING+1))
    else
        echo "  ✅ $1 is set"
    fi
}

check_bin() {
    if command -v "$1" &>/dev/null; then
        echo "  ✅ $1 installed ($(command -v $1))"
    else
        echo "  ⚠️  $1 not found — install with: $2"
    fi
}

echo ""
echo "── Environment Variables ──"
check_var ANTHROPIC_API_KEY
check_var OPENAI_API_KEY
check_var SUPABASE_URL
check_var SUPABASE_SERVICE_KEY
check_var DATABASE_URL

echo ""
echo "── Tool Binaries (required for T2+ validation) ──"
check_bin ruff      "pip install ruff"
check_bin mypy      "pip install mypy"
check_bin pytest    "pip install pytest pytest-json-report"
check_bin bandit    "pip install bandit"
check_bin trivy     "https://aquasecurity.github.io/trivy/latest/getting-started/installation/"
check_bin tsc       "npm install -g typescript"
check_bin eslint    "npm install -g eslint"

echo ""
echo "── Python Runtime ──"
python3 -c "import sys; v=sys.version_info; ok=v>=(3,12); print(f'  {\"✅\" if ok else \"❌\"} Python {v.major}.{v.minor} (3.12+ required)')"
python3 -c "import asyncpg; print('  ✅ asyncpg')" 2>/dev/null || echo "  ❌ asyncpg missing — pip install asyncpg"
python3 -c "import anyio; print('  ✅ anyio')" 2>/dev/null || echo "  ❌ anyio missing — pip install anyio"
python3 -c "import anthropic; print('  ✅ anthropic')" 2>/dev/null || echo "  ❌ anthropic — pip install anthropic"
python3 -c "import openai; print('  ✅ openai')" 2>/dev/null || echo "  ❌ openai — pip install openai"

echo ""
echo "── Working Directory ──"
WD="${WORKING_DIR:-/tmp/workspace}"
mkdir -p "$WD"
echo "  ✅ $WD ready"

echo ""
if [ $MISSING -eq 0 ]; then
    echo "✅ All required environment variables set"
    echo "   Run: python -m runtime.main"
else
    echo "❌ $MISSING required variable(s) missing — edit .env"
    exit 1
fi
