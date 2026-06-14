#!/usr/bin/env bash
# =============================================================
# RuntimeOS — Push to GitHub
# Run this ONCE after unzipping the repo package
# =============================================================
set -e

REPO_URL="https://github.com/Sathwik-0/runtime-os.git"
GITHUB_TOKEN="${GITHUB_TOKEN:-}"

echo "🚀 RuntimeOS — Pushing to GitHub"
echo "=================================="

# Check we're in the right directory
if [ ! -f "SKILL.md" ]; then
    echo "❌ Run this script from the runtime-os root directory"
    exit 1
fi

# Init git if needed
if [ ! -d ".git" ]; then
    git init
    echo "✅ Git initialized"
fi

# Configure git
git config user.email "${GIT_EMAIL:-you@example.com}"
git config user.name "${GIT_NAME:-RuntimeOS}"

# Set remote with token if provided
if [ -n "$GITHUB_TOKEN" ]; then
    REMOTE_URL="https://${GITHUB_TOKEN}@github.com/Sathwik-0/runtime-os.git"
else
    REMOTE_URL="$REPO_URL"
fi

# Add or update remote
git remote remove origin 2>/dev/null || true
git remote add origin "$REMOTE_URL"
echo "✅ Remote set: $REPO_URL"

# Stage everything
git add -A
echo "✅ Files staged"

# Commit
git commit -m "feat: initial RuntimeOS v10.0.0 release

- SKILL.md core engine with T0-T4 tiers and 11-step state machine
- 11 runtime modules (orchestrator, memory, validation, tools, contracts, debugging, environments, ai-systems, infra, product, audit)
- Python orchestrator (anyio workers, pgmq queues, durable retry)
- TypeScript SDK client
- CLI (rtos.py)
- 20 Supabase migrations (memory, orchestration, tools, telemetry, analytics)
- Full documentation (docs/, examples/, prompts/)
- GitHub Actions CI/CD
- Docker support" 2>/dev/null || echo "⚠️  Nothing new to commit (already committed)"

# Tag the release
git tag -a v10.0.0 -m "RuntimeOS v10.0.0 — Initial public release" 2>/dev/null || echo "⚠️  Tag v10.0.0 already exists"

# Push
echo ""
echo "📤 Pushing to GitHub..."
git push -u origin main --tags 2>/dev/null || git push -u origin master --tags

echo ""
echo "✅ RuntimeOS successfully pushed to GitHub!"
echo ""
echo "Next steps:"
echo "  1. Visit: https://github.com/Sathwik-0/runtime-os"
echo "  2. Add repo description: 'AI-native engineering runtime framework for production-grade software systems'"
echo "  3. Add topics: ai, runtime, orchestration, claude, python, supabase, engineering"
echo "  4. Enable GitHub Discussions"
echo "  5. Create first Release from tag v10.0.0"
