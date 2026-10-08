"""Zero-network proof: external connections impossible, offline commands pass."""

import json
import socket

from agentmarket.experiments.budget_estimate import estimate_campaign
from agentmarket.experiments.live_run import main as live_main
from agentmarket.experiments.phase2_check import run_checks
from agentmarket.experiments.pilot_report import summarize
from agentmarket.experiments.rehearsal import LABEL as REHEARSAL_LABEL
from agentmarket.experiments.rehearsal import main as rehearsal_main

_real_connect = socket.socket.connect


def _no_external(self, address, *args, **kwargs):
    host = address[0] if isinstance(address, tuple) else address
    if host not in ("127.0.0.1", "::1", "localhost"):
        raise AssertionError(f"external network attempted: {host}")
    return _real_connect(self, address, *args, **kwargs)


def _no_dns(*args, **kwargs):
    raise AssertionError("DNS attempted while offline")


def test_offline_surface_without_sockets(monkeypatch, tmp_path):
    monkeypatch.setattr(socket.socket, "connect", _no_external)
    monkeypatch.setattr(
        socket,
        "create_connection",
        lambda *a, **k: (_ for _ in ()).throw(AssertionError("external network attempted")),
    )
    monkeypatch.setattr(socket, "getaddrinfo", _no_dns)
    assert estimate_campaign("B")["campaign_expected_usd"] > 0
    assert live_main(["--mode", "fixture", "--tasks", "2", "--outdir", str(tmp_path / "fx")]) == 0
    assert live_main(["--mode", "mock", "--tasks", "2", "--outdir", str(tmp_path / "mo")]) == 0
    assert live_main(["--mode", "dry-run", "--tasks", "2", "--outdir", str(tmp_path / "dr")]) == 0
    rep = run_checks(include_heavy=False)
    assert rep["verdict"] == "PILOT_READY" and rep["live_execution_allowed"] is True
    assert rep["main_experiment_allowed"] is False  # no real pilot acceptance
    s = summarize(str(tmp_path / "fx"))
    assert s["completed_tasks"] + s["failed_tasks"] == 2
    assert s["total_cost_usd"] == 0.0
    assert rehearsal_main(["--outdir", str(tmp_path / "reh")]) == 0
    assert (tmp_path / "reh" / "REHEARSAL.md").read_text().startswith(f"# {REHEARSAL_LABEL}")


def test_live_record_schema_and_redaction(tmp_path):
    assert live_main(["--mode", "fixture", "--tasks", "3", "--outdir", str(tmp_path)]) == 0
    recs = [json.loads(line) for line in (tmp_path / "records.jsonl").read_text().splitlines()]
    required = (
        "task_id",
        "skill",
        "agent_id",
        "tier",
        "model",
        "bid",
        "allocation",
        "prompt_version",
        "request_id",
        "response",
        "tokens",
        "latency_ms",
        "quality_score",
        "judge",
        "payment",
        "actual_provider_cost_usd",
        "reputation",
        "agent_balance",
        "terminated",
    )
    for r in recs:
        for k in required:
            assert k in r, k
        blob = json.dumps(r)
        assert "sk-" not in blob and "api_key" not in blob and "Authorization" not in blob
    manifest = json.loads((tmp_path / "manifest.json").read_text())
    assert set(manifest["prompt_versions"]) >= {"sql", "code", "judge"}
