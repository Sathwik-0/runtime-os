"""Dispatch a multi-step orchestration task and watch it run."""
import asyncio
import time
from dotenv import load_dotenv
load_dotenv()

async def main():
    from runtime.db import init_pool, close_pool, get_conn
    from runtime.queue import send_task
    await init_pool()
    try:
        await send_task(
            project_id="orch-demo",
            task=(
                "Build a Python microservice with FastAPI, PostgreSQL, "
                "Alembic migrations, pytest tests, and Docker deployment. "
                "Include health check endpoint, structured logging, and rate limiting."
            ),
            tier="T2",
            mode="PRODUCT",
            shared_context={"environment": "startup", "scaling_assumption": "<10k"}
        )
        print("✅ Task dispatched — watching execution...")
        print("   (worker must be running: python -m runtime.main)\n")

        # Poll for session completion
        for attempt in range(30):
            await asyncio.sleep(10)
            async with get_conn() as conn:
                row = await conn.fetchrow(
                    """SELECT id, status, current_state, total_llm_cost_usd,
                              total_duration_ms, validation_passed
                       FROM orchestration_sessions
                       WHERE project_id='orch-demo'
                       ORDER BY created_at DESC LIMIT 1"""
                )
            if not row:
                print(f"  [{attempt*10}s] Waiting for session to start...")
                continue

            sid = str(row["id"])[:8]
            print(f"  [{attempt*10}s] session={sid} state={row['current_state']} status={row['status']}", end="")
            if row["total_llm_cost_usd"]:
                print(f" cost=${row['total_llm_cost_usd']:.4f}", end="")
            print()

            if row["status"] in ("completed", "failed", "escalated"):
                print(f"\n{'✅' if row['status']=='completed' else '❌'} Session {row['status']}")
                print(f"   Duration: {row['total_duration_ms']}ms")
                print(f"   Validation: {'passed' if row['validation_passed'] else 'failed'}")

                # Show state log
                from runtime.db import get_conn
                async with get_conn() as conn:
                    states = await conn.fetch(
                        """SELECT state_name, duration_ms, notes
                           FROM orchestration_state_log
                           WHERE session_id=$1 ORDER BY created_at""",
                        row["id"]
                    )
                print("\n  State timeline:")
                for s in states:
                    dur = f"{s['duration_ms']}ms" if s["duration_ms"] else "—"
                    print(f"    {s['state_name']:30} {dur:8} {(s['notes'] or '')[:50]}")
                break
    finally:
        await close_pool()

asyncio.run(main())
