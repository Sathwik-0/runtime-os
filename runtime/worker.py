"""
RuntimeOS async worker loop.
Reads from task_queue, drives state machine, handles retries.
"""
import anyio
import signal
import os
import json
import logging

logger = logging.getLogger(__name__)
POLL_INTERVAL = 2


async def start_workers():
    concurrency = int(os.getenv("WORKER_CONCURRENCY", 4))
    shutdown = anyio.Event()

    async def _worker():
        while not shutdown.is_set():
            try:
                await process_one(shutdown)
            except Exception as e:
                logger.error(json.dumps({"event": "worker_error", "error": str(e)}))
                await anyio.sleep(5)
        logger.info(json.dumps({"event": "worker_drained"}))

    async def _signal_watcher():
        with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
            async for sig in signals:
                logger.info(json.dumps({"event": "shutdown", "signal": sig.name}))
                shutdown.set()
                break

    async with anyio.create_task_group() as tg:
        for _ in range(concurrency):
            tg.start_soon(_worker)
        tg.start_soon(_signal_watcher)

    logger.info(json.dumps({"event": "all_workers_drained"}))


async def process_one(shutdown: anyio.Event):
    from runtime.queue import read_task, ack_task, send_to_dlq, record_failure, get_retry_count
    from runtime.models import TaskPayload
    from runtime.session import create_session
    from runtime.state_machine import run

    result = await read_task(int(os.getenv("TASK_VISIBILITY_SECS", 300)))
    if result is None:
        await anyio.sleep(POLL_INTERVAL)
        return

    msg_id, payload = result

    try:
        task = TaskPayload(**payload)

        # Cost budget check
        max_cost = float(os.getenv("MAX_TASK_COST_USD", "0"))
        if max_cost > 0:
            estimates = {"T0": 0.001, "T1": 0.005, "T2": 0.05, "T3": 0.20, "T4": 0.50}
            est = estimates.get(task.tier, 0.10)
            if est > max_cost:
                logger.warning(json.dumps({
                    "event": "task_rejected_cost_budget",
                    "tier": task.tier, "estimated_usd": est, "max_usd": max_cost
                }))
                await ack_task(msg_id)
                return

        session_id = await create_session(task)
        logger.info(json.dumps({"event": "session_start", "session_id": str(session_id), "task": task.task[:80]}))
        await run(task, str(session_id))
        await ack_task(msg_id)
        logger.info(json.dumps({"event": "session_complete", "session_id": str(session_id)}))

    except Exception as e:
        logger.error(json.dumps({"event": "task_error", "msg_id": msg_id, "error": str(e)}))
        retry_count = await get_retry_count(msg_id)
        should_dlq = await record_failure(msg_id, str(e), attempt=retry_count)
        if should_dlq:
            await send_to_dlq(msg_id, payload, reason=str(e))
