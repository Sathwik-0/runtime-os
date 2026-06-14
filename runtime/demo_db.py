"""
RuntimeOS Demo Mode — SQLite fallback for zero-config local development.
Activated by: RUNTIME_MODE=demo in .env

No Supabase, no pgvector, no cloud DB required.
Memory uses in-process dict. State machine runs fully.
Tool execution still works if binaries are installed.

Usage:
    RUNTIME_MODE=demo python -m runtime.main
    # or
    RUNTIME_MODE=demo python -c "
    from runtime.simple import run_task
    result = run_task('demo', 'Write a Python hello world function', tier='T0')
    print(result)
    "
"""
import sqlite3
import os
import json
import logging
from contextlib import asynccontextmanager

logger = logging.getLogger(__name__)

DEMO_DB_PATH = os.getenv("DEMO_DB_PATH", "/tmp/runtime-os-demo.db")

_demo_conn: sqlite3.Connection | None = None
_memory_store: dict = {}   # in-process memory for demo (not persistent)
_sessions: dict = {}


def init_demo_db():
    global _demo_conn
    _demo_conn = sqlite3.connect(DEMO_DB_PATH, check_same_thread=False)
    _demo_conn.row_factory = sqlite3.Row
    _demo_conn.executescript("""
        CREATE TABLE IF NOT EXISTS demo_sessions (
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL,
            task_summary TEXT,
            tier TEXT,
            mode TEXT,
            status TEXT DEFAULT 'active',
            current_state INTEGER DEFAULT 1,
            output_sections TEXT DEFAULT '[]',
            total_llm_cost_usd REAL DEFAULT 0,
            total_duration_ms INTEGER DEFAULT 0,
            validation_passed INTEGER,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS demo_state_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT,
            state_name TEXT,
            duration_ms INTEGER,
            notes TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS demo_memory (
            id TEXT PRIMARY KEY,
            project_id TEXT,
            title TEXT,
            content TEXT,
            memory_type TEXT,
            confidence REAL DEFAULT 0.8,
            created_at TEXT DEFAULT (datetime('now'))
        );
    """)
    _demo_conn.commit()
    logger.info("Demo mode: SQLite database initialized at " + DEMO_DB_PATH)


def is_demo_mode() -> bool:
    return os.getenv("RUNTIME_MODE", "").lower() == "demo"


@asynccontextmanager
async def get_conn():
    """Demo mode: yields a SQLite connection wrapper that mimics asyncpg API."""
    if not _demo_conn:
        init_demo_db()
    yield DemoConnWrapper(_demo_conn)


class DemoConnWrapper:
    """Wraps SQLite to mimic asyncpg connection interface for demo mode."""
    def __init__(self, conn: sqlite3.Connection):
        self._conn = conn

    async def execute(self, query: str, *args):
        # Convert $1,$2 placeholders to ?
        sql = _pg_to_sqlite(query)
        self._conn.execute(sql, args[0] if len(args)==1 and isinstance(args[0],list) else args)
        self._conn.commit()

    async def fetchrow(self, query: str, *args):
        sql = _pg_to_sqlite(query)
        cursor = self._conn.execute(sql, args)
        row = cursor.fetchone()
        return dict(row) if row else None

    async def fetch(self, query: str, *args):
        sql = _pg_to_sqlite(query)
        cursor = self._conn.execute(sql, args)
        return [dict(r) for r in cursor.fetchall()]

    async def fetchval(self, query: str, *args):
        sql = _pg_to_sqlite(query)
        cursor = self._conn.execute(sql, args)
        row = cursor.fetchone()
        return row[0] if row else None


def _pg_to_sqlite(query: str) -> str:
    """Convert PostgreSQL $1 placeholders to SQLite ? placeholders."""
    import re
    return re.sub(r'\$\d+', '?', query)


# Demo mode memory (in-process, no embeddings needed)
def demo_recall(project_id: str, query: str, match_count: int = 5) -> list[dict]:
    """Simple keyword-based recall for demo mode."""
    if not _demo_conn:
        init_demo_db()
    cursor = _demo_conn.execute(
        "SELECT * FROM demo_memory WHERE project_id=? ORDER BY created_at DESC LIMIT ?",
        (project_id, match_count)
    )
    return [dict(r) for r in cursor.fetchall()]


def demo_write_decision(project_id: str, title: str, decision: str, **kwargs) -> str:
    """Write a decision to SQLite demo memory."""
    import uuid
    if not _demo_conn:
        init_demo_db()
    entry_id = str(uuid.uuid4())
    _demo_conn.execute(
        "INSERT OR IGNORE INTO demo_memory(id,project_id,title,content,memory_type,confidence) VALUES(?,?,?,?,?,?)",
        (entry_id, project_id, title, decision, "decision", kwargs.get("confidence", 0.8))
    )
    _demo_conn.commit()
    return entry_id
