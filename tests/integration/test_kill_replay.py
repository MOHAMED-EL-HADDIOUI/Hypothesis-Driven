"""Kill-and-replay proof across real OS process boundaries."""

import subprocess
import sys


def test_kill_and_replay_across_processes(tmp_path):
    db_path = tmp_path / "kill.db"
    sidecar = tmp_path / "expected.json"
    db_url = f"sqlite+aiosqlite:///{db_path}"
    for phase in ("phase1", "phase2"):
        proc = subprocess.run(
            [sys.executable, "-m", "agentmarket.store.killproof", phase, db_url, str(sidecar)],
            capture_output=True,
            text=True,
            timeout=120,
            check=False,
        )
        assert proc.returncode == 0, f"{phase} failed:\n{proc.stdout}\n{proc.stderr}"
    assert "KILLPROOF OK" in proc.stdout
    assert '"settled"' in (tmp_path / "expected.json").read_text()
