"""API key registry table (Phase 4: persistent auth).

Revision ID: 0003
Revises: 0002
Create Date: 2026-10-07
"""

from __future__ import annotations

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: Union[str, None] = "0002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    conn = op.get_bind()
    assert conn is not None
    json_type = "JSONB" if conn.dialect.name == "postgresql" else "JSON"
    op.execute(
        f"""
        CREATE TABLE IF NOT EXISTS api_keys (
            id         TEXT PRIMARY KEY,
            key_hash   TEXT UNIQUE NOT NULL,
            roles      {json_type} NOT NULL,
            agent_id   TEXT,
            revoked    INTEGER NOT NULL DEFAULT 0,
            expires_at TIMESTAMPTZ
        )
        """
    )
    op.execute("CREATE INDEX IF NOT EXISTS ix_keys_hash ON api_keys (key_hash)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS api_keys")
