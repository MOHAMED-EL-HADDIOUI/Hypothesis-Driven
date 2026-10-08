"""Durable event store + cost/run tables (Phase 1).

Revision ID: 0002
Revises: 0001
Create Date: 2026-10-07

Portable DDL: runs on PostgreSQL (prod) and SQLite (tests).
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0002"
down_revision: Union[str, None] = "0001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _columns(table: str) -> set[str]:
    """Existing column names, on either dialect."""
    conn = op.get_bind()
    assert conn is not None
    if conn.dialect.name == "sqlite":
        return {row[1] for row in conn.exec_driver_sql(f"PRAGMA table_info({table})").fetchall()}
    rows = conn.exec_driver_sql(
        "SELECT column_name FROM information_schema.columns WHERE table_name = '%s'" % table
    ).fetchall()
    return {row[0] for row in rows}


def _add_column(table: str, ddl: str) -> None:
    name = ddl.split()[0].strip('"')
    if name not in _columns(table):
        op.execute(f"ALTER TABLE {table} ADD COLUMN {ddl}")


def upgrade() -> None:
    conn = op.get_bind()
    assert conn is not None
    json_type = "JSONB" if conn.dialect.name == "postgresql" else "JSON"
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS cost_entries (
            id         INTEGER PRIMARY KEY,
            run_id     TEXT NOT NULL,
            task_id    TEXT NOT NULL,
            kind       TEXT NOT NULL,
            estimated  REAL NOT NULL DEFAULT 0,
            actual     REAL NOT NULL DEFAULT 0,
            charged    REAL NOT NULL DEFAULT 0,
            idem_key   TEXT UNIQUE NOT NULL
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_cost_run ON cost_entries (run_id)")
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS runs (
            run_id   TEXT PRIMARY KEY,
            manifest {json_type} NOT NULL
        )
        """
    )
    _add_column("events", "event_id TEXT")
    _add_column("events", "aggregate_id TEXT NOT NULL DEFAULT ''")
    _add_column("events", "actor_id TEXT")
    _add_column("events", "schema_version INTEGER NOT NULL DEFAULT 1")
    _add_column("events", "correlation_id TEXT NOT NULL DEFAULT ''")
    _add_column("events", "causation_id TEXT")
    _add_column("events", "checksum TEXT NOT NULL DEFAULT ''")
    _add_column("reputation", "reason TEXT NOT NULL DEFAULT ''")
    _add_column("tasks", "run_id TEXT NOT NULL DEFAULT ''")
    op.execute("CREATE INDEX IF NOT EXISTS ix_events_run ON events (run_id)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS runs")
    op.execute("DROP TABLE IF EXISTS cost_entries")
    for table, column in (
        ("events", "causation_id"),
        ("events", "correlation_id"),
        ("events", "schema_version"),
        ("events", "actor_id"),
        ("events", "aggregate_id"),
        ("events", "event_id"),
        ("events", "checksum"),
        ("reputation", "reason"),
        ("tasks", "run_id"),
    ):
        if column in _columns(table):
            op.execute(f"ALTER TABLE {table} DROP COLUMN {column}")
