"""
app/database/migrations.py
─────────────────────────────────────────────
Version-controlled, idempotent schema migrations.

Each migration is a dict with:
    version  — monotonically increasing integer
    name     — short description
    sql      — list of SQL statements to execute

run_migrations() checks which versions have been applied
and runs only the new ones, in order.
"""

from __future__ import annotations

import logging
import sqlite3

logger = logging.getLogger(__name__)

# ── Migration registry ────────────────────────────────────────────────────────
# Add new entries at the END only — never modify existing ones.

MIGRATIONS: list[dict] = [
    {
        "version": 1,
        "name": "initial_schema",
        "sql": [
            # schema.py already created all base tables; this just records v1
        ],
    },
    {
        "version": 2,
        "name": "add_sodium_to_meal_items",
        "sql": [
            # sodium_mg was added in initial schema — no-op migration kept for
            # installs that ran schema.py before this field existed
            "ALTER TABLE meal_items ADD COLUMN sodium_mg REAL DEFAULT 0",
        ],
    },
    {
        "version": 3,
        "name": "add_goal_data_column_placeholder",
        "sql": [
            # reserved for future goal_type extensions
        ],
    },
]


def _ensure_versions_table(conn: sqlite3.Connection) -> None:
    """Create the schema_versions tracking table if it doesn't exist."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_versions (
            version     INTEGER PRIMARY KEY,
            name        TEXT    NOT NULL,
            applied_at  TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
        """
    )


def _applied_versions(conn: sqlite3.Connection) -> set[int]:
    """Return set of already-applied migration version numbers."""
    rows = conn.execute("SELECT version FROM schema_versions").fetchall()
    return {row[0] for row in rows}


def run_migrations(conn: sqlite3.Connection) -> None:
    """
    Apply all pending migrations in order.
    Skips already-applied versions. Wraps each migration in a transaction.
    """
    _ensure_versions_table(conn)
    applied = _applied_versions(conn)

    pending = [m for m in MIGRATIONS if m["version"] not in applied]
    if not pending:
        logger.debug("No pending migrations.")
        return

    for migration in sorted(pending, key=lambda m: m["version"]):
        version = migration["version"]
        name = migration["name"]
        statements = migration["sql"]

        logger.info("Applying migration v%d: %s", version, name)
        try:
            conn.execute("BEGIN")
            for stmt in statements:
                stmt = stmt.strip()
                if not stmt:
                    continue
                try:
                    conn.execute(stmt)
                except sqlite3.OperationalError as e:
                    # "duplicate column name" is expected for idempotent ADD COLUMN
                    if "duplicate column name" in str(e).lower():
                        logger.debug("  Skipping (column already exists): %s", stmt[:60])
                    else:
                        raise

            conn.execute(
                "INSERT OR IGNORE INTO schema_versions (version, name) VALUES (?, ?)",
                (version, name),
            )
            conn.execute("COMMIT")
            logger.info("  Migration v%d applied.", version)

        except Exception as exc:
            conn.execute("ROLLBACK")
            logger.error("  Migration v%d FAILED: %s", version, exc)
            raise
