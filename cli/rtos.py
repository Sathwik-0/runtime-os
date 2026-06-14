#!/usr/bin/env python3
"""
RuntimeOS CLI — dispatch tasks and check status.
Usage: python cli/rtos.py --help
"""
import argparse
import asyncio
import json
import os
import sys
from dotenv import load_dotenv

load_dotenv()

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def cmd_dispatch(args):
    from runtime.db import init_pool, close_pool
    from runtime.queue import send_task
    await init_pool()
    try:
        await send_task(
            project_id=args.project,
            task=args.task,
            tier=args.tier,
            mode=args.mode,
            shared_context={"environment": args.environment} if args.environment else {}
        )
        print(f"✅ Task dispatched")
        print(f"   project_id={args.project} tier={args.tier} mode={args.mode}")
        print(f"   Monitor: python cli/rtos.py status --project {args.project}")
    finally:
        await close_pool()


async def cmd_status(args):
    from runtime.db import init_pool, close_pool, get_conn
    await init_pool()
    try:
        async with get_conn() as conn:
            rows = await conn.fetch(
                """SELECT id, task_summary, tier, mode, status,
                          total_llm_cost_usd, total_duration_ms, validation_passed,
                          created_at, completed_at
                   FROM orchestration_sessions
                   WHERE project_id = $1
                   ORDER BY created_at DESC LIMIT $2""",
                args.project, args.limit
            )
        if not rows:
            print(f"No sessions found for project '{args.project}'")
            return
        print(f"\nSessions for project '{args.project}':")
        print(f"{'ID':8} {'Tier':4} {'Mode':12} {'Status':10} {'Cost':8} {'Duration':10} {'Task'}")
        print("-" * 80)
        for r in rows:
            sid = str(r["id"])[:8]
            cost = f"${r['total_llm_cost_usd']:.4f}" if r["total_llm_cost_usd"] else "—"
            dur = f"{r['total_duration_ms']}ms" if r["total_duration_ms"] else "—"
            task = (r["task_summary"] or "")[:35]
            print(f"{sid} {r['tier']:4} {r['mode']:12} {r['status']:10} {cost:8} {dur:10} {task}")
    finally:
        await close_pool()


async def cmd_costs(args):
    from runtime.db import init_pool, close_pool, get_conn
    await init_pool()
    try:
        async with get_conn() as conn:
            rows = await conn.fetch(
                """SELECT day::date, sessions, cost_usd, input_tokens, output_tokens
                   FROM v_cost_by_day
                   WHERE project_id = $1
                     AND day > now() - ($2 || ' days')::INTERVAL
                   ORDER BY day DESC""",
                args.project, str(args.days)
            )
        if not rows:
            print(f"No cost data for project '{args.project}' in last {args.days} days")
            return
        total = sum(r["cost_usd"] or 0 for r in rows)
        print(f"\nCost report for '{args.project}' (last {args.days} days):")
        print(f"{'Date':12} {'Sessions':8} {'Cost':10} {'Tokens In':12} {'Tokens Out'}")
        print("-" * 60)
        for r in rows:
            print(f"{str(r['day']):12} {r['sessions']:8} ${r['cost_usd']:.4f}   {r['input_tokens']:12} {r['output_tokens']}")
        print("-" * 60)
        print(f"{'TOTAL':12} {'':8} ${total:.4f}")
    finally:
        await close_pool()


async def cmd_tools(args):
    from runtime.db import init_pool, close_pool, get_conn
    await init_pool()
    try:
        async with get_conn() as conn:
            rows = await conn.fetch(
                """SELECT tool_name, total_runs, passed, failed, timed_out, pass_rate_pct, avg_duration_ms
                   FROM v_tool_reliability
                   WHERE project_id = $1
                   ORDER BY pass_rate_pct ASC""",
                args.project
            )
        if not rows:
            print(f"No tool data for project '{args.project}'")
            return
        print(f"\nTool reliability for '{args.project}':")
        print(f"{'Tool':15} {'Runs':6} {'Pass':6} {'Fail':6} {'Timeout':8} {'Pass%':7} {'Avg ms'}")
        print("-" * 65)
        for r in rows:
            pct = r["pass_rate_pct"] or 0
            flag = "⚠️ " if pct < 80 else "✅"
            print(f"{flag} {r['tool_name']:13} {r['total_runs']:6} {r['passed']:6} {r['failed']:6} {r['timed_out']:8} {pct:6.1f}% {r['avg_duration_ms'] or 0:6.0f}")
    finally:
        await close_pool()


async def cmd_smoke_test(args):
    print("Running smoke test...")
    os.system("bash scripts/smoke-test.sh")


def main():
    parser = argparse.ArgumentParser(
        prog="rtos",
        description="RuntimeOS CLI — dispatch tasks and monitor execution"
    )
    sub = parser.add_subparsers(dest="command")

    # dispatch
    p = sub.add_parser("dispatch", help="Dispatch a task")
    p.add_argument("--project", required=True, help="Project ID")
    p.add_argument("--task", required=True, help="Task description")
    p.add_argument("--tier", default="T2", choices=["T0","T1","T2","T3","T4"])
    p.add_argument("--mode", default="PRODUCT", choices=["FAST","PRODUCT","AI_SYSTEMS","INFRA","AUDIT"])
    p.add_argument("--environment", default=None)

    # status
    p = sub.add_parser("status", help="Check session status")
    p.add_argument("--project", required=True)
    p.add_argument("--limit", type=int, default=5)

    # costs
    p = sub.add_parser("costs", help="View cost summary")
    p.add_argument("--project", required=True)
    p.add_argument("--days", type=int, default=7)

    # tools
    p = sub.add_parser("tools", help="Tool reliability report")
    p.add_argument("--project", required=True)

    # smoke-test
    sub.add_parser("smoke-test", help="Run smoke test")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return

    cmd_map = {
        "dispatch":   cmd_dispatch,
        "status":     cmd_status,
        "costs":      cmd_costs,
        "tools":      cmd_tools,
        "smoke-test": cmd_smoke_test,
    }
    asyncio.run(cmd_map[args.command](args))


if __name__ == "__main__":
    main()
