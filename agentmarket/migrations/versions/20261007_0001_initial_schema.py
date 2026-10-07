"""Initial schema per spec §6.

Revision ID: 0001
Revises:
Create Date: 2026-10-07

"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS accounts (
            id      TEXT PRIMARY KEY,
            kind    TEXT NOT NULL CHECK (kind IN ('agent','poster','escrow','stake','treasury')),
            balance NUMERIC(18,6) NOT NULL DEFAULT 0,
            CHECK (kind = 'treasury' OR balance >= 0)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS ledger_entries (
            id       BIGSERIAL PRIMARY KEY,
            ts       TIMESTAMPTZ NOT NULL,
            src      TEXT NOT NULL,
            dst      TEXT NOT NULL,
            amount   NUMERIC(18,6) NOT NULL CHECK (amount > 0),
            reason   TEXT NOT NULL,
            ref_task TEXT,
            idem_key TEXT UNIQUE NOT NULL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS agents (
            id     TEXT PRIMARY KEY,
            name   TEXT,
            tier   TEXT,
            card   JSONB,
            status TEXT
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS tasks (
            id          TEXT PRIMARY KEY,
            skill       TEXT,
            payload     JSONB,
            budget      NUMERIC,
            q_min       REAL,
            deadline_s  INT,
            poster_id   TEXT,
            state       TEXT,
            created_at  TIMESTAMPTZ
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS bids (
            task_id      TEXT,
            agent_id     TEXT,
            price        NUMERIC,
            eta_s        REAL,
            submitted_at TIMESTAMPTZ,
            PRIMARY KEY (task_id, agent_id)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS awards (
            task_id    TEXT PRIMARY KEY,
            agent_id   TEXT,
            pay        NUMERIC,
            stake      NUMERIC,
            awarded_at TIMESTAMPTZ
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS evaluations (
            task_id        TEXT,
            tier           INT,
            score          REAL,
            judge_id       TEXT,
            rubric_version TEXT,
            detail         JSONB
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS reputation (
            agent_id   TEXT,
            skill      TEXT,
            alpha      REAL,
            beta       REAL,
            n          INT,
            updated_at TIMESTAMPTZ,
            PRIMARY KEY (agent_id, skill)
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS price_history (
            ts     TIMESTAMPTZ,
            key    TEXT,
            price  REAL,
            demand REAL,
            supply REAL
        )
        """
    )
    op.execute(
        """
        CREATE TABLE IF NOT EXISTS events (
            seq     BIGSERIAL PRIMARY KEY,
            run_id  TEXT,
            ts      TIMESTAMPTZ,
            type    TEXT,
            payload JSONB
        )
        """
    )


def downgrade() -> None:
    for table in (
        "events",
        "price_history",
        "reputation",
        "evaluations",
        "awards",
        "bids",
        "tasks",
        "agents",
        "ledger_entries",
        "accounts",
    ):
        op.execute(f"DROP TABLE IF EXISTS {table}")
