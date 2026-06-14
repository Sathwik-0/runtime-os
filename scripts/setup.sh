#!/usr/bin/env bash
# RuntimeOS setup script — run once after cloning
set -e
echo "🚀 RuntimeOS Setup"
echo "=================="

# Check Python
python3 --version || { echo "❌ Python 3.12+ required"; exit 1; }

# Install deps
echo "📦 Installing Python dependencies..."
pip install -r runtime/requirements.txt

# Check .env
if [ ! -f .env ]; then
    cp .env.example .env
    echo "✅ Created .env from template — fill in your credentials"
else
    echo "✅ .env already exists"
fi

# Workspace dir
mkdir -p /tmp/workspace
echo "✅ Workspace directory ready"

echo ""
echo "✅ Setup complete!"
echo "Next steps:"
echo "  1. Edit .env with your credentials"
echo "  2. Run: bash scripts/db-check.sh"
echo "  3. Run: python -m runtime.main"
echo "  4. Run: bash scripts/smoke-test.sh"
