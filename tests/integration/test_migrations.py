"""Migration upgrade/downgrade cycle on SQLite (real alembic, no mocks)."""

import os
import subprocess
import sys


def _alembic(db_url: str, *args: str) -> None:
    env = dict(os.environ)
    env["ALEMBIC_DATABASE_URL"] = db_url
    proc = subprocess.run(
        [sys.executable, "-m", "alembic", *args],
        capture_output=True,
        text=True,
        timeout=180,
        env=env,
        check=False,
    )
    assert proc.returncode == 0, f"alembic {' '.join(args)} failed:\n{proc.stdout}\n{proc.stderr}"


def test_migrations_upgrade_downgrade_upgrade(tmp_path):
    db_url = f"sqlite:///{tmp_path}/mig.db"
    _alembic(db_url, "upgrade", "head")
    _alembic(db_url, "downgrade", "-1")
    _alembic(db_url, "upgrade", "head")  # re-upgrade must be safe (idempotent DDL)
    _alembic(db_url, "current")
