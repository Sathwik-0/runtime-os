"""
RuntimeOS Worker Entry Point
Run: python -m runtime.main
"""
import anyio
import logging
import os
import json
from dotenv import load_dotenv

load_dotenv()

logging.basicConfig(
    level=os.getenv("LOG_LEVEL", "INFO"),
    format='{"ts":"%(asctime)s","lvl":"%(levelname)s","msg":"%(message)s"}'
)
logger = logging.getLogger(__name__)


async def main():
    from runtime.db import init_pool, close_pool
    from runtime.worker import start_workers

    logger.info(json.dumps({
        "event": "runtime_start",
        "version": "10.0.0",
        "concurrency": int(os.getenv("WORKER_CONCURRENCY", 4))
    }))

    await init_pool()
    try:
        await start_workers()
    finally:
        await close_pool()
        logger.info(json.dumps({"event": "runtime_stopped"}))


if __name__ == "__main__":
    anyio.run(main)
