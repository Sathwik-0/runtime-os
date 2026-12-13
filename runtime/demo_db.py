"""
RuntimeOS Demo Mode — SQLite storage for zero-config local runs.
Activated by: RUNTIME_MODE=demo

No Supabase, no pgvector, no OpenAI key. Everything the inline API
(runtime.simple.run_task) touches — sessions, state log, escalations,
memory, tool logs and validation results — is stored here. Memory recall
is keyword overlap instead of embeddings.

The queue worker (python -m runtime.main) needs PostgreSQL + pgmq and does
not run in demo mode. Use the inline API instead:

    RUNTIME_MODE=demo python -c "
    from runtime.simple import run_task
    print(run_task('demo', 'Write a Python hello world function', tier='T0'))
    "

Only ANTHROPIC_API_KEY is needed, for the LLM passes.
"""
import json
import logging
import os
import re
import sqlite3
import threading
import uuid

logger = logging.getLogger(__name__)

_conn: sqlite3.Connection | None = None
_lock = threading.RLock()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS orchestration_sessions (
    id                   TEXT PRIMARY KEY,
    project_id           TEXT NOT NULL,
    task_summary         TEXT NOT NULL,
    tier                 TEXT,
    mode                 TEXT,
    current_state        INTEGER DEFAULT 1,
    status               TEXT DEFAULT 'active',
    shared_context       TEXT DEFAULT '{}',
    reasoning_depth      TEXT,
    output_sections      TEXT DEFAULT '[]',
    total_llm_cost_usd   REAL DEFAULT 0,
    total_input_tokens   INTEGER DEFAULT 0,
    total_output_tokens  INTEGER DEFAULT 0,
    total_duration_ms    INTEGER DEFAULT 0,
    tool_pass_rate       REAL,
    validation_passed    INTEGER,
    reconciliation_notes TEXT DEFAULT '[]',
    created_at           TEXT DEFAULT (datetime('now')),
    completed_at         TEXT,
    updated_at           TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS orchestration_state_log (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    from_state  INTEGER,
    to_state    INTEGER NOT NULL,
    state_name  TEXT NOT NULL,
    notes       TEXT,
    duration_ms INTEGER,
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS orchestration_escalations (
    id          TEXT PRIMARY KEY,
    session_id  TEXT,
    reason      TEXT NOT NULL,
    context     TEXT DEFAULT '{}',
    resolved    INTEGER DEFAULT 0,
    created_at  TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS memory_entries (
    id              TEXT PRIMARY KEY,
    project_id      TEXT NOT NULL,
    memory_type     TEXT NOT NULL,
    title           TEXT NOT NULL,
    content         TEXT NOT NULL,
    tags            TEXT DEFAULT '[]',
    confidence      REAL DEFAULT 0.8,
    evidence_source TEXT DEFAULT 'reasoning',
    created_at      TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS tool_execution_log (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id     TEXT,
    project_id     TEXT NOT NULL,
    tool_name      TEXT NOT NULL,
    action         TEXT NOT NULL,
    working_dir    TEXT,
    exit_code      INTEGER,
    structured_out TEXT,
    passed         INTEGER,
    duration_ms    INTEGER,
    timed_out      INTEGER DEFAULT 0,
    created_at     TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS validation_results (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id      TEXT NOT NULL,
    project_id      TEXT NOT NULL,
    validation_type TEXT NOT NULL,
    tool_used       TEXT,
    passed          INTEGER NOT NULL,
    output          TEXT,
    duration_ms     INTEGER,
    created_at      TEXT DEFAULT (datetime('now'))
);
"""


def is_demo_mode() -> bool:
    return os.getenv("RUNTIME_MODE", "").lower() == "demo"


def _db_path() -> str:
    return os.getenv("DEMO_DB_PATH", "/tmp/runtime-os-demo.db")


def init_demo_db() -> None:
    global _conn
    with _lock:
        if _conn is not None:
            return
        _conn = sqlite3.connect(_db_path(), check_same_thread=False)
        _conn.row_factory = sqlite3.Row
        _conn.executescript(_SCHEMA)
        _conn.commit()
    logger.info(json.dumps({"event": "demo_db_ready", "path": _db_path()}))


def close_demo_db() -> None:
    """Close the connection (tests use this to switch DEMO_DB_PATH)."""
    global _conn
    with _lock:
        if _conn is not None:
            _conn.close()
            _conn = None


def _db() -> sqlite3.Connection:
    if _conn is None:
        init_demo_db()
    return _conn


def _write(sql: str, args: tuple = ()) -> None:
    with _lock:
        _db().execute(sql, args)
        _db().commit()


def _fetchone(sql: str, args: tuple = ()) -> dict | None:
    with _lock:
        row = _db().execute(sql, args).fetchone()
    return dict(row) if row else None


def _fetchall(sql: str, args: tuple = ()) -> list[dict]:
    with _lock:
        rows = _db().execute(sql, args).fetchall()
    return [dict(r) for r in rows]


# ── Sessions ──────────────────────────────────────────────────────────────────

def create_session(project_id: str, task: str, tier: str, mode: str,
                   shared_context: dict, reasoning_depth: str) -> str:
    session_id = str(uuid.uuid4())
    _write(
        """INSERT INTO orchestration_sessions
           (id, project_id, task_summary, tier, mode, shared_context, reasoning_depth)
           VALUES (?,?,?,?,?,?,?)""",
        (session_id, project_id, task, tier, mode, json.dumps(shared_context), reasoning_depth),
    )
    return session_id


def advance_state(session_id: str, to_state: int, state_name: str,
                  notes: str | None = None, duration_ms: int | None = None) -> None:
    row = _fetchone("SELECT current_state FROM orchestration_sessions WHERE id=?", (session_id,))
    from_state = row["current_state"] if row else None
    _write("UPDATE orchestration_sessions SET current_state=?, updated_at=datetime('now') WHERE id=?",
           (to_state, session_id))
    _write(
        """INSERT INTO orchestration_state_log
           (session_id, from_state, to_state, state_name, notes, duration_ms)
           VALUES (?,?,?,?,?,?)""",
        (session_id, from_state, to_state, state_name, notes, duration_ms),
    )


def complete_session(session_id: str, sections: list[str], usage: dict) -> None:
    total_ms = _fetchone(
        "SELECT COALESCE(SUM(duration_ms),0) AS ms FROM orchestration_state_log WHERE session_id=?",
        (session_id,),
    )["ms"]
    _write(
        """UPDATE orchestration_sessions
           SET status='completed', output_sections=?, total_input_tokens=?,
               total_output_tokens=?, total_llm_cost_usd=?, total_duration_ms=?,
               completed_at=datetime('now'), updated_at=datetime('now')
           WHERE id=?""",
        (json.dumps(sections), usage.get("input_tokens", 0), usage.get("output_tokens", 0),
         usage.get("cost_usd", 0.0), total_ms, session_id),
    )


def escalate(session_id: str, reason: str, context: dict) -> str:
    escalation_id = str(uuid.uuid4())
    _write(
        "INSERT INTO orchestration_escalations (id, session_id, reason, context) VALUES (?,?,?,?)",
        (escalation_id, session_id, reason, json.dumps(context)),
    )
    _write("UPDATE orchestration_sessions SET status='escalated', updated_at=datetime('now') WHERE id=?",
           (session_id,))
    return escalation_id


def get_session(session_id: str) -> dict | None:
    row = _fetchone("SELECT * FROM orchestration_sessions WHERE id=?", (session_id,))
    if not row:
        return None
    row["output_sections"] = json.loads(row["output_sections"] or "[]")
    row["reconciliation_notes"] = json.loads(row["reconciliation_notes"] or "[]")
    if row["validation_passed"] is not None:
        row["validation_passed"] = bool(row["validation_passed"])
    return row


def get_state_log(session_id: str) -> list[dict]:
    return _fetchall("SELECT * FROM orchestration_state_log WHERE session_id=? ORDER BY id", (session_id,))


def get_escalations(session_id: str) -> list[dict]:
    return _fetchall("SELECT * FROM orchestration_escalations WHERE session_id=?", (session_id,))


# ── Validation + tool logs ────────────────────────────────────────────────────

def log_tool_result(session_id: str | None, project_id: str, tool_name: str, action: str,
                    working_dir: str, exit_code: int, structured: dict, passed: bool,
                    duration_ms: int, timed_out: bool) -> None:
    _write(
        """INSERT INTO tool_execution_log
           (session_id, project_id, tool_name, action, working_dir, exit_code,
            structured_out, passed, duration_ms, timed_out)
           VALUES (?,?,?,?,?,?,?,?,?,?)""",
        (session_id, project_id, tool_name, action, working_dir, exit_code,
         json.dumps(structured), int(passed), duration_ms, int(timed_out)),
    )


def record_validation(session_id: str, project_id: str, results: list[dict],
                      validation_passed: bool, tool_pass_rate: float | None) -> None:
    for r in results:
        _write(
            """INSERT INTO validation_results
               (session_id, project_id, validation_type, tool_used, passed, output, duration_ms)
               VALUES (?,?,?,?,?,?,?)""",
            (session_id, project_id, r["validation_type"], r.get("tool_used"),
             int(r["passed"]), r.get("output"), r.get("duration_ms")),
        )
    _write(
        """UPDATE orchestration_sessions SET validation_passed=?, tool_pass_rate=?,
           updated_at=datetime('now') WHERE id=?""",
        (int(validation_passed), tool_pass_rate, session_id),
    )


def get_validation_results(session_id: str) -> list[dict]:
    return _fetchall("SELECT * FROM validation_results WHERE session_id=? ORDER BY id", (session_id,))


# ── Memory (keyword recall, no embeddings) ────────────────────────────────────

def write_memory(project_id: str, memory_type: str, title: str, content: str,
                 tags: list | None = None, confidence: float = 0.8,
                 evidence_source: str = "reasoning") -> str:
    entry_id = str(uuid.uuid4())
    _write(
        """INSERT INTO memory_entries
           (id, project_id, memory_type, title, content, tags, confidence, evidence_source)
           VALUES (?,?,?,?,?,?,?,?)""",
        (entry_id, project_id, memory_type, title, content, json.dumps(tags or []),
         confidence, evidence_source),
    )
    return entry_id


def _words(text: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", text.lower()) if len(w) > 2}


def recall(project_id: str, query: str, match_count: int = 5) -> list[dict]:
    """Rank this project's entries by word overlap with the query × confidence."""
    query_words = _words(query)
    rows = _fetchall("SELECT * FROM memory_entries WHERE project_id=?", (project_id,))
    scored = []
    for r in rows:
        overlap = len(query_words & _words(f"{r['title']} {r['content']}"))
        if overlap == 0:
            continue
        similarity = overlap / max(len(query_words), 1)
        r["tags"] = json.loads(r["tags"] or "[]")
        r["similarity"] = similarity
        r["ranked_score"] = similarity * (r["confidence"] or 0.8)
        scored.append(r)
    scored.sort(key=lambda r: r["ranked_score"], reverse=True)
    return scored[:match_count]
