"""SQLite persistence layer for the grok bot: workers, tasks, messages."""

import os
import sqlite3
import threading
import time

DEFAULT_DB = os.path.join(os.path.expanduser("~"), ".grokbot", "grokbot.db")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS workers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    role TEXT NOT NULL DEFAULT 'generalist',
    status TEXT NOT NULL DEFAULT 'idle',
    model TEXT,
    created_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS tasks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    assigned_worker TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    result TEXT,
    created_at REAL NOT NULL,
    finished_at REAL
);
CREATE TABLE IF NOT EXISTS messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    from_worker TEXT NOT NULL,
    to_worker TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'text',
    body TEXT NOT NULL,
    read INTEGER NOT NULL DEFAULT 0,
    created_at REAL NOT NULL
);
"""

_lock = threading.Lock()


def db_path():
    return os.environ.get("GROKBOT_DB", DEFAULT_DB)


def connect():
    path = db_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    with _lock:
        conn.executescript(_SCHEMA)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(workers)")}
        if "model" not in cols:
            conn.execute("ALTER TABLE workers ADD COLUMN model TEXT")
    return conn


# --- workers ---

def create_worker(name, role="generalist", model=None):
    with connect() as conn:
        conn.execute(
            "INSERT INTO workers (name, role, status, model, created_at) VALUES (?, ?, 'idle', ?, ?)",
            (name, role, model, time.time()),
        )
    return get_worker(name)


def get_worker(name):
    with connect() as conn:
        row = conn.execute("SELECT * FROM workers WHERE name = ?", (name,)).fetchone()
    return dict(row) if row else None


def list_workers():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM workers ORDER BY id").fetchall()
    return [dict(r) for r in rows]


def set_worker_status(name, status):
    with connect() as conn:
        conn.execute("UPDATE workers SET status = ? WHERE name = ?", (status, name))


# --- tasks ---

def create_task(title, assigned_worker, description=""):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO tasks (title, description, assigned_worker, status, created_at) "
            "VALUES (?, ?, ?, 'pending', ?)",
            (title, description, assigned_worker, time.time()),
        )
        return cur.lastrowid


def claim_next_task(worker_name):
    """Atomically claim the oldest pending task for this worker."""
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM tasks WHERE assigned_worker = ? AND status = 'pending' "
            "ORDER BY id LIMIT 1",
            (worker_name,),
        ).fetchone()
        if not row:
            return None
        conn.execute(
            "UPDATE tasks SET status = 'in_progress' WHERE id = ?", (row["id"],)
        )
        return conn.execute("SELECT * FROM tasks WHERE id = ?", (row["id"],)).fetchone()


def finish_task(task_id, status, result):
    with connect() as conn:
        conn.execute(
            "UPDATE tasks SET status = ?, result = ?, finished_at = ? WHERE id = ?",
            (status, result, time.time(), task_id),
        )


def list_tasks(worker=None, status=None):
    query = "SELECT * FROM tasks"
    clauses, params = [], []
    if worker:
        clauses.append("assigned_worker = ?")
        params.append(worker)
    if status:
        clauses.append("status = ?")
        params.append(status)
    if clauses:
        query += " WHERE " + " AND ".join(clauses)
    query += " ORDER BY id"
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def pending_count(worker=None):
    with connect() as conn:
        if worker:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM tasks WHERE assigned_worker = ? AND status = 'pending'",
                (worker,),
            ).fetchone()
        else:
            row = conn.execute(
                "SELECT COUNT(*) AS n FROM tasks WHERE status = 'pending'"
            ).fetchone()
    return row["n"]


# --- messages (inter-worker communication) ---

def send_message(from_worker, to_worker, body, kind="text"):
    with connect() as conn:
        cur = conn.execute(
            "INSERT INTO messages (from_worker, to_worker, kind, body, read, created_at) "
            "VALUES (?, ?, ?, ?, 0, ?)",
            (from_worker, to_worker, kind, body, time.time()),
        )
        return cur.lastrowid


def inbox(worker, unread_only=False):
    query = "SELECT * FROM messages WHERE to_worker = ?"
    params = [worker]
    if unread_only:
        query += " AND read = 0"
    query += " ORDER BY id"
    with connect() as conn:
        rows = conn.execute(query, params).fetchall()
    return [dict(r) for r in rows]


def mark_read(message_id):
    with connect() as conn:
        conn.execute("UPDATE messages SET read = 1 WHERE id = ?", (message_id,))


def all_messages():
    with connect() as conn:
        rows = conn.execute("SELECT * FROM messages ORDER BY id").fetchall()
    return [dict(r) for r in rows]
