#!/usr/bin/env bash
# Full bootstrap: setup + schema + verify + smoke test
set -e
echo "🚀 RuntimeOS Bootstrap"
echo "======================"
bash scripts/setup.sh
echo ""
bash scripts/verify.sh
echo ""
bash scripts/db-check.sh
echo ""
echo "Starting worker in background..."
python -m runtime.main &
WORKER_PID=$!
sleep 3
echo ""
bash scripts/smoke-test.sh
echo ""
echo "✅ Bootstrap complete! Worker PID: $WORKER_PID"
echo "Stop worker: kill $WORKER_PID"
