"""Shared asyncpg connection pool — never call asyncpg.connect() directly.
In demo mode (RUNTIME_MODE=demo), uses SQLite instead of PostgreSQL.
"""
import asyncpg
import os
from contextlib import asynccontextmanager


def is_demo_mode() -> bool:
    return os.getenv("RUNTIME_MODE", "").lower() == "demo"


_pool: asyncpg.Pool | None = None


async def init_pool():
    if is_demo_mode():
        from runtime.demo_db import init_demo_db
        init_demo_db()
        return
    global _pool
    _pool = await asyncpg.create_pool(
        os.getenv("DATABASE_URL"),
        min_size=2,
        max_size=10,
        command_timeout=30,
        max_inactive_connection_lifetime=300
    )


async def close_pool():
    if is_demo_mode():
        return
    if _pool:
        await _pool.close()


@asynccontextmanager
async def get_conn():
    """Use as: async with get_conn() as conn:"""
    if is_demo_mode():
        from runtime.demo_db import get_conn as demo_get_conn
        async with demo_get_conn() as conn:
            yield conn
        return
    async with _pool.acquire() as conn:
        yield conn
