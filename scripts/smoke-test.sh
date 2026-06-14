#!/usr/bin/env bash
# Send a test task and verify it processes
set -e
source .env 2>/dev/null || true

echo "🔥 RuntimeOS Smoke Test"
echo "========================"

# Dispatch a T1 test task
psql "$DATABASE_URL" -c "
SELECT pgmq.send('task_queue', '{
    \"project_id\": \"smoke-test\",
    \"task\": \"Write a Python function that returns the sum of a list\",
    \"tier\": \"T1\",
    \"mode\": \"PRODUCT\",
    \"shared_context\": {\"environment\": \"local\"}
}'::jsonb);" > /dev/null

echo "✅ Task dispatched to queue"
echo "   Waiting 5 seconds for processing..."
sleep 5

# Check if session was created
RESULT=$(psql "$DATABASE_URL" -t -c "
SELECT status FROM orchestration_sessions
WHERE project_id = 'smoke-test'
ORDER BY created_at DESC LIMIT 1;" 2>/dev/null | xargs)

if [ "$RESULT" = "completed" ]; then
    echo "✅ Smoke test PASSED — session completed successfully"
elif [ "$RESULT" = "active" ]; then
    echo "⏳ Session still processing (worker may be slow)"
else
    echo "⚠️  Session status: $RESULT (check worker logs)"
fi

echo ""
echo "Query sessions: SELECT * FROM orchestration_sessions ORDER BY created_at DESC LIMIT 5;"
