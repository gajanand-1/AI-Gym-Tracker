"""
app/database/connection.py
─────────────────────────────────────────────
Thread-safe SQLite connection manager.

Usage (sync):
    with get_connection() as conn:
        conn.execute("SELECT ...")

Usage (quick execute):
    rows = db_execute("SELECT * FROM users")
"""

from __future__ import annotations

import logging
import sqlite3
import threading
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Generator

from app import config

logger = logging.getLogger(__name__)

# ── Thread-local storage for per-thread connections ───────────────────────────
_local = threading.local()


def get_db_path() -> Path:
    """Return the configured DB path, ensuring parent dirs exist."""
    path = Path(config.DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def _open_connection(db_path: Path) -> sqlite3.Connection:
    """Open a new SQLite connection with optimal settings."""
    conn = sqlite3.connect(
        str(db_path),
        check_same_thread=False,
        timeout=30.0,
        isolation_level=None,  # autocommit; we manage transactions explicitly
    )
    conn.row_factory = sqlite3.Row  # rows behave like dicts

    # Performance & safety settings
    conn.execute("PRAGMA journal_mode=WAL")       # Write-Ahead Logging
    conn.execute("PRAGMA synchronous=NORMAL")      # fsync once per checkpoint
    conn.execute("PRAGMA foreign_keys=ON")         # enforce FK constraints
    conn.execute("PRAGMA cache_size=-32000")       # 32 MB cache
    conn.execute("PRAGMA temp_store=MEMORY")       # temp tables in RAM

    logger.debug("SQLite connection opened: %s", db_path)
    return conn


def get_connection() -> sqlite3.Connection:
    """
    Return the thread-local connection, creating it on first call.
    Reconnects automatically if the connection was closed.
    """
    conn: sqlite3.Connection | None = getattr(_local, "conn", None)

    # Check if the connection is still alive
    if conn is not None:
        try:
            conn.execute("SELECT 1")
            return conn
        except sqlite3.ProgrammingError:
            logger.warning("Thread-local connection was closed; reopening.")
            conn = None

    conn = _open_connection(get_db_path())
    _local.conn = conn
    return conn


@contextmanager
def transaction() -> Generator[sqlite3.Connection, None, None]:
    """
    Context manager for explicit transactions.

        with transaction() as conn:
            conn.execute("INSERT INTO ...")
            conn.execute("UPDATE ...")
        # commits on exit, rolls back on exception
    """
    conn = get_connection()
    conn.execute("BEGIN")
    try:
        yield conn
        conn.execute("COMMIT")
    except Exception:
        conn.execute("ROLLBACK")
        raise


def db_execute(
    sql: str,
    params: tuple | list | dict = (),
    *,
    fetch: str = "all",
) -> list[sqlite3.Row] | sqlite3.Row | None:
    """
    Convenience wrapper for one-off queries.

    fetch:
        "all"  → list of rows  (default)
        "one"  → first row or None
        "none" → execute only (INSERT/UPDATE/DELETE)
    """
    conn = get_connection()
    cursor = conn.execute(sql, params)
    if fetch == "all":
        return cursor.fetchall()
    elif fetch == "one":
        return cursor.fetchone()
    else:
        return None


def db_executemany(sql: str, params_list: list[tuple | list | dict]) -> None:
    """Execute the same SQL with multiple parameter sets."""
    conn = get_connection()
    conn.executemany(sql, params_list)


def close_connection() -> None:
    """Close the thread-local connection (call at app shutdown)."""
    conn: sqlite3.Connection | None = getattr(_local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except Exception:
            pass
        _local.conn = None


def init_db() -> None:
    """
    Bootstrap the database — run schema + seed data.
    Safe to call multiple times (all statements use CREATE IF NOT EXISTS / INSERT OR IGNORE).
    """
    from app.database.schema import CREATE_INDEXES, CREATE_TABLES, SEED_DATA
    from app.database.migrations import run_migrations

    conn = get_connection()

    logger.info("Initialising database at %s", get_db_path())

    with conn:
        for stmt in CREATE_TABLES:
            conn.execute(stmt)
        for stmt in CREATE_INDEXES:
            conn.execute(stmt)
        for stmt in SEED_DATA:
            conn.execute(stmt)

    run_migrations(conn)
    logger.info("Database ready.")
